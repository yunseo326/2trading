"""
events/channel.py
=================
추세 채널(RANSAC 로그회귀) 이탈 이벤트 생성.

`artifact/sp500_screener.html`의 JS를 Python으로 옮긴 것:
    computeTR / rollingATR / windowAverageATR  (:998-1046)  → log_true_range / rolling_log_atr / window_average_atr
    EVENT_CONFIGS                              (:2186)      → EVENT_CONFIGS
    scanEventsForSeries                        (:2242)      → scan_channel_events

JS 대비 달라진 점은 딱 하나, **적합 모드**다.

    fit_mode="static"   기존 방식. 구간 전체를 한 번에 적합해 직선 하나를 쓴다.
                        아티팩트 재현·시각화용. 중간 시점의 이탈을 미래 데이터로
                        그린 선으로 판정하므로 **예측 분석에는 쓰면 안 된다.**

    fit_mode="rolling"  시점 t의 채널을 t까지의 데이터로만 적합한다(룩어헤드 없음).
                        `window`봉 창으로 적합하고 `refit_every`봉마다 재적합하며,
                        재적합 사이에는 직전 계수를 그대로 연장해 쓴다.
                        선행 지표 분석·백테스트는 이쪽을 쓴다.

두 모드는 채널 폭(rmse/atr)을 **봉별 배열**로 통일해서 표현하므로,
스캐너(`scan_channel_events`)는 어느 모드인지 몰라도 된다. static 모드에서는
그 배열이 상수로 채워질 뿐이다.
"""

from __future__ import annotations

from dataclasses import dataclass, replace

import numpy as np
import pandas as pd

from config import ML_REGRESSION_CONFIG, MLRegressionConfig
from events.labels import label_events
from strategy.ml_regression_trend import fit_ransac_trend

# JS와 동일: 창 기준과 전체기간 기준의 "ATR ×2.0"이 같은 의미를 갖도록 길이를 고정한다.
FULL_ATR_LENGTH = 14


@dataclass(frozen=True)
class EventConfig:
    channel: str  # "rmse" | "atr"
    mult: float

    @property
    def key(self) -> str:
        return f"{self.channel}{self.mult:.1f}"


# artifact/sp500_screener.html:2186 과 동일한 4종
EVENT_CONFIGS: tuple[EventConfig, ...] = (
    EventConfig("rmse", 1.5),
    EventConfig("rmse", 2.0),
    EventConfig("atr", 1.5),
    EventConfig("atr", 2.0),
)


@dataclass
class ChannelSeries:
    """스캐너가 먹는 표준 시계열. 적합 모드 차이를 여기서 전부 흡수한다."""

    ticker: str
    dates: pd.DatetimeIndex
    close: np.ndarray      # 원가격
    trend_log: np.ndarray  # 로그공간 추세선 값 (봉별)
    rmse: np.ndarray       # 로그공간 채널 반폭 기준값 (봉별). 미확정 구간은 NaN
    atr: np.ndarray        # 로그공간 ATR (봉별). 계산 불가면 NaN
    timeframe: str         # "1d" | "1mo"
    fit_mode: str          # "static" | "rolling"

    @property
    def n(self) -> int:
        return len(self.close)


# ─────────────────────────────────────────────────────────────
# 로그공간 True Range / ATR — JS computeTR / rollingATR / windowAverageATR
# ─────────────────────────────────────────────────────────────
def log_true_range(high: np.ndarray, low: np.ndarray, close: np.ndarray) -> np.ndarray:
    """로그 가격 기준 True Range.

    주의: `strategy/trendlines_with_breaks.py:compute_atr()`는 **원가격** 기준이라
    다른 값이다. 채널 폭에는 이쪽(로그)을 써야 JS 결과와 맞는다.
    """
    log_h, log_l, log_c = np.log(high), np.log(low), np.log(close)
    tr = np.empty(len(high), dtype=float)
    tr[0] = log_h[0] - log_l[0]
    if len(high) > 1:
        prev_c = log_c[:-1]
        tr[1:] = np.maximum(
            log_h[1:] - log_l[1:],
            np.maximum(np.abs(log_h[1:] - prev_c), np.abs(log_l[1:] - prev_c)),
        )
    return tr


def rolling_log_atr(tr: np.ndarray, length: int) -> np.ndarray:
    """단순이동평균 ATR. 앞쪽 length-1개는 NaN (JS의 null과 같은 자리)."""
    out = np.full(len(tr), np.nan)
    if len(tr) < length:
        return out
    csum = np.cumsum(np.insert(tr, 0, 0.0))
    out[length - 1 :] = (csum[length:] - csum[:-length]) / length
    return out


def window_average_atr(tr: np.ndarray, length: int) -> float:
    """구간 전체 rolling ATR의 평균 — 상수 폭 밴드 하나.

    RMSE가 구간을 요약하는 스칼라 하나이므로 ATR도 스칼라 하나로 맞춰
    공정 비교가 되게 한 것(JS 주석 :1021-1023과 같은 의도).
    """
    series = rolling_log_atr(tr, length)
    valid = series[~np.isnan(series)]
    return float(valid.mean()) if len(valid) else np.nan


# ─────────────────────────────────────────────────────────────
# 채널 적합
# ─────────────────────────────────────────────────────────────
def _fit_window(df: pd.DataFrame, ml_cfg: MLRegressionConfig) -> tuple[float, float, float]:
    """창 하나에 RANSAC 적합 → (slope, intercept, rmse).

    `use_full_range=True`로 넘겨서 `fit_ransac_trend`가 threshold까지 이 창 안에서만
    계산하게 한다. (`fit_ransac_trend`는 threshold를 인자로 받은 df 전체에서 뽑기
    때문에, 창을 잘라 넘기지 않으면 그 자체가 룩어헤드가 된다.)
    """
    fit = fit_ransac_trend(df, replace(ml_cfg, use_full_range=True))
    return fit["slope"], fit["intercept"], fit["rmse"]


def _fit_static(
    df: pd.DataFrame, ml_cfg: MLRegressionConfig, atr_length: int
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    n = len(df)
    slope, intercept, rmse = _fit_window(df, ml_cfg)
    trend_log = slope * np.arange(n, dtype=float) + intercept

    tr = log_true_range(
        df["High"].to_numpy(float), df["Low"].to_numpy(float), df["Close"].to_numpy(float)
    )
    atr_value = window_average_atr(tr, atr_length)

    return trend_log, np.full(n, rmse), np.full(n, atr_value)


def _fit_rolling(
    df: pd.DataFrame,
    ml_cfg: MLRegressionConfig,
    window: int,
    refit_every: int,
    atr_length: int,
    start_idx: int | None = None,
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """시점 t의 채널을 t까지의 데이터로만 적합한다.

    창 [t-window+1, t]로 적합한 계수를 t부터 다음 재적합 직전까지 연장해서 쓴다.
    적합 실패(RANSAC inlier 부족)는 직전 성공 계수를 그대로 이어 쓴다 — 실시간
    운용에서도 마지막으로 성립한 채널을 계속 쓰게 되므로 그쪽이 현실에 가깝다.
    """
    n = len(df)
    trend_log = np.full(n, np.nan)
    rmse_arr = np.full(n, np.nan)
    atr_arr = np.full(n, np.nan)

    if n < window:
        return trend_log, rmse_arr, atr_arr

    high = df["High"].to_numpy(float)
    low = df["Low"].to_numpy(float)
    close = df["Close"].to_numpy(float)
    tr = log_true_range(high, low, close)  # TR[i]는 i, i-1만 쓰므로 룩어헤드 없음

    # 재적합 시점은 **시계열 시작점에 고정된 격자**로만 잡는다.
    # "마지막 봉에도 최신 적합을 붙여주자"는 유혹이 있지만 그러면 안 된다 —
    # 같은 시점 t의 채널이 계산을 언제 돌렸느냐에 따라 달라져서, 과거 이벤트
    # 데이터셋이 그 시점에 실제로 보였을 값과 어긋난다. 격자를 고정하면
    # 어느 시점에서 잘라 계산해도 그 이전 구간의 값이 완전히 같다(접두사 일관성).
    anchors = list(range(window - 1, n, refit_every))

    # 증분 갱신에서는 start_idx를 포함하는 마지막 고정 격자 anchor부터만
    # 계산한다. 슬라이스의 0을 기준으로 격자를 다시 만들면 과거 전체 계산과
    # 다른 채널이 되므로 반드시 원본 시계열의 전역 bar_idx를 유지한다.
    first_anchor_pos = 0
    if start_idx is not None and anchors:
        target = max(window - 1, min(int(start_idx), n - 1))
        first_anchor_pos = max(
            0, min(len(anchors) - 1, (target - (window - 1)) // refit_every)
        )

        # 시작 anchor 적합이 실패하면 전체 계산은 그보다 앞선 마지막 성공
        # 계수를 이어 쓴다. 같은 동작을 재현하기 위해 성공 anchor까지 역탐색한다.
        seed_pos = first_anchor_pos
        while seed_pos > 0:
            t = anchors[seed_pos]
            try:
                _fit_window(df.iloc[t - window + 1 : t + 1], ml_cfg)
                break
            except (RuntimeError, ValueError):
                seed_pos -= 1
        first_anchor_pos = seed_pos

    last: tuple[float, float, float] | None = None

    for a_i in range(first_anchor_pos, len(anchors)):
        t = anchors[a_i]
        win_start = t - window + 1
        try:
            slope, intercept, rmse = _fit_window(df.iloc[win_start : t + 1], ml_cfg)
            last = (slope, intercept, rmse)
        except (RuntimeError, ValueError):
            if last is None:
                continue  # 아직 한 번도 성립한 적 없으면 이 구간은 비워 둔다
            slope, intercept, rmse = last

        # 이 계수가 유효한 구간: [t, 다음 anchor 직전]
        seg_end = anchors[a_i + 1] if a_i + 1 < len(anchors) else n
        seg = np.arange(t, seg_end)
        trend_log[seg] = slope * (seg - win_start) + intercept
        rmse_arr[seg] = rmse
        atr_arr[seg] = window_average_atr(tr[win_start : t + 1], atr_length)

    return trend_log, rmse_arr, atr_arr


def build_series_from_ohlcv(
    ticker: str,
    df: pd.DataFrame,
    timeframe: str,
    fit_mode: str = "rolling",
    ml_cfg: MLRegressionConfig = ML_REGRESSION_CONFIG,
    window: int = 250,
    refit_every: int = 21,
    atr_length: int = FULL_ATR_LENGTH,
    start_idx: int | None = None,
) -> ChannelSeries | None:
    """OHLCV DataFrame(대문자 컬럼) → 스캐너가 먹는 ChannelSeries.

    df는 `data_fetch.fetch_price_data_cached()`가 주는 형태를 그대로 받는다
    (DatetimeIndex + Open/High/Low/Close/Volume).
    """
    if len(df) < max(atr_length + 1, ml_cfg.min_inliers + 1):
        return None

    if fit_mode == "static":
        trend_log, rmse_arr, atr_arr = _fit_static(df, ml_cfg, atr_length)
    elif fit_mode == "rolling":
        trend_log, rmse_arr, atr_arr = _fit_rolling(
            df, ml_cfg, window, refit_every, atr_length, start_idx=start_idx
        )
    else:
        raise ValueError(f"알 수 없는 fit_mode: {fit_mode!r} (static | rolling)")

    if np.all(np.isnan(trend_log)):
        return None

    return ChannelSeries(
        ticker=ticker,
        dates=df.index,
        close=df["Close"].to_numpy(float),
        trend_log=trend_log,
        rmse=rmse_arr,
        atr=atr_arr,
        timeframe=timeframe,
        fit_mode=fit_mode,
    )


# ─────────────────────────────────────────────────────────────
# 이벤트 스캔 — JS scanEventsForSeries(:2242)
# ─────────────────────────────────────────────────────────────
def scan_channel_events(
    s: ChannelSeries,
    horizon: int,
    ext_pct: float,
    fwd_bars: tuple[int, ...],
    configs: tuple[EventConfig, ...] = EVENT_CONFIGS,
    start_idx: int | None = None,
) -> list[dict]:
    """채널을 벗어나는 '순간'만 이벤트로 모은다.

    밖에 머무는 동안 매 바를 세면 긴 추세 하나가 수십 건으로 부풀어 통계가
    망가진다. JS(:2262)와 동일하게 **안→밖 전이만** 이벤트로 친다.
    """
    out: list[dict] = []
    log_close = np.log(s.close)

    for cfg in configs:
        base = s.rmse if cfg.channel == "rmse" else s.atr
        half = base * cfg.mult

        dev = log_close - s.trend_log
        # 채널이 미확정인 구간(NaN)은 '내부'로 둬서 이벤트가 생기지 않게 한다.
        valid = ~np.isnan(half) & ~np.isnan(dev) & (half > 0)
        outside = np.zeros(s.n, dtype=np.int8)
        outside[valid & (dev > half)] = 1
        outside[valid & (dev < -half)] = -1

        # 안(0) → 밖(±1) 전이 지점
        transitions = np.flatnonzero((outside[1:] != 0) & (outside[:-1] == 0)) + 1
        if start_idx is not None:
            transitions = transitions[transitions >= int(start_idx)]

        for i in transitions:
            i = int(i)
            side = int(outside[i])
            entry = float(s.close[i])
            trend_price = float(np.exp(s.trend_log[i]))
            band_edge = float(np.exp(s.trend_log[i] + side * half[i]))

            row = {
                "ticker": s.ticker,
                "date": s.dates[i],
                "timeframe": s.timeframe,
                "source": "channel",
                "channel": cfg.channel,
                "mult": cfg.mult,
                "fit_mode": s.fit_mode,
                "side": "above" if side > 0 else "below",
                "bar_idx": i,
                "close": entry,
                "trend_price": trend_price,
                "band_edge": band_edge,
                "dev_pct": (entry / band_edge - 1.0) * 100.0 * side,
            }
            row.update(
                label_events(s.close, outside, i, side, horizon, ext_pct, fwd_bars)
            )
            out.append(row)

    return out
