"""
trendlines_with_breaks.py
==========================
"Trendlines with Breaks [LuxAlgo]"의 Python 재구현.

수식/로직 설명은 trendlines_with_breaks.md 를 함께 참고하세요.
조절 파라미터는 전부 config.py 의 TrendlinesConfig 에서 관리합니다.

주의:
- 피벗 확정(중앙값이 좌우 대칭으로 최댓값/최솟값인지)은 벡터화했지만,
  이후 추세선 갱신은 순차적(recursive) 로직이라 for 루프로 구현했습니다.
  데이터가 매우 길면(수만 봉) 느릴 수 있습니다 — 필요시 numba 등으로 최적화 가능.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import yfinance as yf

from config import TrendlinesConfig, DataConfig, TRENDLINES_CONFIG, DATA_CONFIG, MULTI_TIMEFRAME_INTERVALS
from data_fetch import fetch_price_data, fetch_multi_timeframe_data


# ─────────────────────────────────────────────────────────────
# 데이터 가져오기 (data_fetch.py로 이동됨 — 여기서는 import만)
# ─────────────────────────────────────────────────────────────
# fetch_price_data, fetch_multi_timeframe_data 는 data_fetch.py 참고


# ─────────────────────────────────────────────────────────────
# 1. 피벗(스윙 하이/로우) 감지
# ─────────────────────────────────────────────────────────────
def find_pivots(df: pd.DataFrame, length: int) -> pd.DataFrame:
    """
    ta.pivothigh(length, length) / ta.pivotlow(length, length) 재현.
    좌우 length봉을 포함한 (2*length+1)봉짜리 윈도우에서,
    가운데 봉이 최댓값/최솟값이면 피벗으로 확정.

    반환: 원본 df에 'is_ph', 'is_pl', 'ph_price', 'pl_price' 컬럼 추가.
    """
    out = df.copy()
    window = 2 * length + 1

    # 중앙 정렬 rolling max/min
    roll_max = out["High"].rolling(window, center=True).max()
    roll_min = out["Low"].rolling(window, center=True).min()

    out["is_ph"] = out["High"] == roll_max
    out["is_pl"] = out["Low"] == roll_min

    # 윈도우가 완전하지 않은 구간(양 끝)은 판정 불가 → False 처리
    incomplete = out["High"].rolling(window, center=True).count() < window
    out.loc[incomplete, ["is_ph", "is_pl"]] = False

    out["ph_price"] = np.where(out["is_ph"], out["High"], np.nan)
    out["pl_price"] = np.where(out["is_pl"], out["Low"], np.nan)

    return out


# ─────────────────────────────────────────────────────────────
# 2. 기울기(slope) 계산
# ─────────────────────────────────────────────────────────────
def compute_slope_series(df: pd.DataFrame, cfg: TrendlinesConfig) -> pd.Series:
    """
    calc_method에 따라 매 봉마다의 slope 값을 계산.
    로그 사용 시 close를 log(close)로 치환한 뒤 계산합니다.
    """
    close = np.log(df["Close"]) if cfg.use_log else df["Close"]
    length = cfg.length

    if cfg.calc_method == "atr":
        high, low, prev_close = df["High"], df["Low"], df["Close"].shift(1)
        if cfg.use_log:
            high, low, prev_close = np.log(df["High"]), np.log(df["Low"]), np.log(df["Close"]).shift(1)
        tr = pd.concat([
            high - low,
            (high - prev_close).abs(),
            (low - prev_close).abs(),
        ], axis=1).max(axis=1)
        atr = tr.rolling(length).mean()  # Pine ta.atr는 RMA를 쓰지만 근사로 단순이동평균 사용
        slope = atr / length * cfg.mult

    elif cfg.calc_method == "stdev":
        slope = close.rolling(length).std(ddof=0) / length * cfg.mult

    elif cfg.calc_method == "linreg":
        n = pd.Series(np.arange(len(df)), index=df.index)
        sma_cn = (close * n).rolling(length).mean()
        sma_c = close.rolling(length).mean()
        sma_n = n.rolling(length).mean()
        var_n = n.rolling(length).var(ddof=0)
        slope = (sma_cn - sma_c * sma_n).abs() / var_n / 2 * cfg.mult

    else:
        raise ValueError(f"알 수 없는 calc_method: {cfg.calc_method}")

    return slope


# ─────────────────────────────────────────────────────────────
# 3. 추세선 순차 갱신 + 4. 실시간 환산 + 5. 돌파 판정
# ─────────────────────────────────────────────────────────────
def _run_trendline_core(
    is_ph: np.ndarray,
    is_pl: np.ndarray,
    ph_prices: np.ndarray,
    pl_prices: np.ndarray,
    close_vals: np.ndarray,
    slope_vals: np.ndarray,
    length: int,
) -> dict[str, np.ndarray]:
    """
    재귀적 추세선 갱신 루프 본체. build_trendlines()(회고적, 피벗을 t 시점에 바로 반영)와
    build_trendlines_realtime()(피벗을 t+length 시점에 반영 — is_ph/is_pl/ph_prices/
    pl_prices를 미리 length만큼 shift해서 넘김)가 이 함수를 공유합니다. 계산 로직 자체는
    두 경우 모두 동일하고, "피벗 정보를 몇 번째 봉부터 알 수 있다고 볼지"만 입력 배열의
    shift 여부로 결정됩니다.
    """
    n = len(close_vals)
    upper = np.zeros(n)
    lower = np.zeros(n)
    slope_ph = np.zeros(n)
    slope_pl = np.zeros(n)
    upos = np.zeros(n, dtype=int)
    dnos = np.zeros(n, dtype=int)

    for t in range(n):
        s = slope_vals[t] if not np.isnan(slope_vals[t]) else 0.0

        # 상단선(upper) 갱신
        if is_ph[t]:
            slope_ph[t] = s
            upper[t] = ph_prices[t]
        else:
            prev_upper = upper[t - 1] if t > 0 else (ph_prices[t] if not np.isnan(ph_prices[t]) else close_vals[t])
            prev_slope_ph = slope_ph[t - 1] if t > 0 else 0.0
            slope_ph[t] = prev_slope_ph
            upper[t] = prev_upper - prev_slope_ph

        # 하단선(lower) 갱신
        if is_pl[t]:
            slope_pl[t] = s
            lower[t] = pl_prices[t]
        else:
            prev_lower = lower[t - 1] if t > 0 else (pl_prices[t] if not np.isnan(pl_prices[t]) else close_vals[t])
            prev_slope_pl = slope_pl[t - 1] if t > 0 else 0.0
            slope_pl[t] = prev_slope_pl
            lower[t] = prev_lower + prev_slope_pl

        # 실시간 환산 값 기준 돌파 판정
        realtime_upper = upper[t] - slope_ph[t] * length
        realtime_lower = lower[t] + slope_pl[t] * length

        if is_ph[t]:
            upos[t] = 0
        elif close_vals[t] > realtime_upper:
            upos[t] = 1
        else:
            upos[t] = upos[t - 1] if t > 0 else 0

        if is_pl[t]:
            dnos[t] = 0
        elif close_vals[t] < realtime_lower:
            dnos[t] = 1
        else:
            dnos[t] = dnos[t - 1] if t > 0 else 0

    return {
        "upper": upper,
        "lower": lower,
        "slope_ph": slope_ph,
        "slope_pl": slope_pl,
        "upper_realtime": upper - slope_ph * length,
        "lower_realtime": lower + slope_pl * length,
        "upos": upos,
        "dnos": dnos,
    }


def _finalize_trendlines(piv: pd.DataFrame, core: dict[str, np.ndarray], cfg: TrendlinesConfig) -> pd.DataFrame:
    """_run_trendline_core()의 결과를 piv에 병합하고 break_up/break_down, use_log 지수화까지 적용."""
    for key, val in core.items():
        piv[key] = val
    piv["break_up"] = (piv["upos"].diff() > 0)
    piv["break_down"] = (piv["dnos"].diff() > 0)

    if cfg.use_log:
        for col in ["upper", "lower", "upper_realtime", "lower_realtime"]:
            piv[f"{col}_price"] = np.exp(piv[col])

    return piv


def build_trendlines(df: pd.DataFrame, cfg: TrendlinesConfig) -> pd.DataFrame:
    """
    피벗 감지 → slope 계산 → 순차적 라인 갱신 → 돌파 판정까지 전체 파이프라인.
    반환 컬럼:
        upper, lower               : (backpaint 기준) 라인 값
        upper_realtime, lower_realtime : 실시간(non-backpaint) 환산 값
        upos, dnos                 : 돌파 상태 (0 또는 1)
        break_up, break_down       : 돌파가 "발생한" 순간(bool)

    주의: 이 함수는 시점 t의 피벗 여부(is_ph/is_pl)를 find_pivots()가 중앙정렬 윈도우로
    계산한 값 그대로, t 시점에 바로 반영합니다. 즉 t가 피벗인지 알려면 사실 t+length
    시점까지의 데이터가 필요한데, 이 함수는 그 정보를 t 시점에 이미 아는 것처럼
    계산합니다 — 차트를 회고적으로(전체 데이터를 다 갖고) 그릴 때는 문제 없지만,
    실전 매매/백테스트처럼 "그 시점에 실제로 알 수 있었던 정보만" 써야 하는 경우에는
    룩어헤드가 됩니다. 그런 용도에는 build_trendlines_realtime()을 쓰세요.
    """
    piv = find_pivots(df, cfg.length)
    slope_series = compute_slope_series(piv, cfg)
    close_vals = (np.log(piv["Close"]) if cfg.use_log else piv["Close"]).values

    core = _run_trendline_core(
        piv["is_ph"].values, piv["is_pl"].values,
        piv["ph_price"].values, piv["pl_price"].values,
        close_vals, slope_series.values, cfg.length,
    )
    return _finalize_trendlines(piv, core, cfg)


def build_trendlines_realtime(df: pd.DataFrame, cfg: TrendlinesConfig) -> pd.DataFrame:
    """
    build_trendlines()와 계산 로직은 동일하지만, 피벗 확정 시점의 룩어헤드를 제거한 버전.
    실전 매매/백테스트에는 이 함수를 써야 합니다.

    find_pivots()는 좌우 대칭 rolling(center=True) 윈도우를 쓰기 때문에, 시점 t가
    피벗인지는 사실 t+length 시점이 되어야 확정됩니다(trendlines_with_breaks.md 1번
    참고). 그래서 is_ph/is_pl/ph_price/pl_price를 cfg.length만큼 뒤로 shift해서,
    "피벗이 발생한 시점"이 아니라 "피벗이 확정되어 실제로 알 수 있게 된 시점"에만
    반영되도록 만듭니다. slope_series는 이미 trailing rolling이라 shift가 필요 없습니다
    (그래서 shift하지 않습니다).

    Series.shift(k)는 new[s] = old[s-k]이므로, 앞의 length봉은 NaN이 됩니다 — "아직
    확정된 피벗 정보가 없다"는 뜻이라 False/no-op으로 처리합니다(실제 매매 첫 length봉
    구간에 신호가 없는 것과 동일한 현상이며 정상입니다).
    """
    piv = find_pivots(df, cfg.length)
    slope_series = compute_slope_series(piv, cfg)
    close_vals = (np.log(piv["Close"]) if cfg.use_log else piv["Close"]).values

    is_ph_rt = piv["is_ph"].shift(cfg.length).fillna(False).astype(bool).values
    is_pl_rt = piv["is_pl"].shift(cfg.length).fillna(False).astype(bool).values
    ph_price_rt = piv["ph_price"].shift(cfg.length).values
    pl_price_rt = piv["pl_price"].shift(cfg.length).values

    core = _run_trendline_core(
        is_ph_rt, is_pl_rt, ph_price_rt, pl_price_rt,
        close_vals, slope_series.values, cfg.length,
    )
    return _finalize_trendlines(piv, core, cfg)


def compute_atr(df: pd.DataFrame, length: int) -> pd.Series:
    """
    Raw-price 기준 True Range/ATR (단순이동평균 근사). compute_slope_series()의 'atr'
    분기와 같은 공식이지만, 그쪽은 slope(=ATR/length*mult)만 반환하고 use_log에 따라
    로그 가격 기준으로도 계산되는 반면, 이 함수는 항상 원본 가격 기준 ATR 값 자체를
    반환합니다 (손절폭처럼 달러 단위 거리가 필요한 곳에 사용).
    """
    high, low, prev_close = df["High"], df["Low"], df["Close"].shift(1)
    tr = pd.concat([
        high - low,
        (high - prev_close).abs(),
        (low - prev_close).abs(),
    ], axis=1).max(axis=1)
    return tr.rolling(length).mean()


# ─────────────────────────────────────────────────────────────
# 멀티 타임프레임: 일봉/주봉/월봉을 한 번에 계산
# ─────────────────────────────────────────────────────────────
def build_trendlines_multi_timeframe(
    ticker: str,
    cfg: TrendlinesConfig,
    intervals: list[str] | None = None,
    length_override: dict[str, int] | None = None,
) -> dict[str, pd.DataFrame]:
    """
    여러 interval(일봉/주봉/월봉 등)에 대해 각각 추세선을 계산합니다.

    length_override : interval별로 다른 length(피벗 감지 좌우 봉수)를 쓰고 싶을 때.
                       예: {"1d": 14, "1wk": 10, "1mo": 6}
                       지정하지 않으면 모든 interval에 cfg.length를 동일하게 적용합니다.
                       (일봉 기준 14는 "14일"이지만 월봉에 그대로 쓰면 "14개월"이 되어
                       의미가 크게 달라지므로, 타임프레임에 맞게 조정하는 걸 권장합니다.)

    긴 기간을 다룰 때 굳이 일봉 수백~수천 개를 순회할 필요가 없다면,
    intervals=["1mo"] 처럼 월봉만 지정하면 계산량이 크게 줄어듭니다.
    """
    if intervals is None:
        intervals = MULTI_TIMEFRAME_INTERVALS

    data_by_tf = fetch_multi_timeframe_data(ticker, intervals)

    results: dict[str, pd.DataFrame] = {}
    for interval, df in data_by_tf.items():
        tf_cfg = cfg
        if length_override and interval in length_override:
            # dataclass를 복사해서 length만 교체 (원본 cfg는 건드리지 않음)
            from dataclasses import replace
            tf_cfg = replace(cfg, length=length_override[interval])

        try:
            results[interval] = build_trendlines(df, tf_cfg)
        except Exception as e:
            print(f"[경고] interval='{interval}' 계산 실패: {e}")
            continue

    return results


# ─────────────────────────────────────────────────────────────
# 실행 예시
# ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    # ── 단일 타임프레임 (기존 방식) ──
    df = fetch_price_data(DATA_CONFIG)
    result = build_trendlines(df, TRENDLINES_CONFIG)

    print(f"[단일 타임프레임] 티커: {DATA_CONFIG.ticker}  (기간: {DATA_CONFIG.period}, 간격: {DATA_CONFIG.interval}, 총 {len(df)}봉)")
    print(f"파라미터: length={TRENDLINES_CONFIG.length}, method={TRENDLINES_CONFIG.calc_method}, "
          f"use_log={TRENDLINES_CONFIG.use_log}")

    breaks_up = result[result["break_up"]]
    breaks_down = result[result["break_down"]]
    print(f"\n상단 돌파(상승 브레이크아웃) 발생 횟수: {len(breaks_up)}")
    print(f"하단 돌파(하락 브레이크아웃) 발생 횟수: {len(breaks_down)}")

    last = result.iloc[-1]
    print(f"최신({result.index[-1].date()}) 상단선(실시간): {last['upper_realtime']:.2f}")
    print(f"최신({result.index[-1].date()}) 하단선(실시간): {last['lower_realtime']:.2f}")

    # ── 멀티 타임프레임 (일봉/주봉/월봉 동시 계산) ──
    print("\n" + "=" * 60)
    print(f"[멀티 타임프레임] {MULTI_TIMEFRAME_INTERVALS} 동시 계산")
    print("=" * 60)
    # 타임프레임별로 다른 length를 쓰고 싶다면 length_override로 조정 가능.
    # 예시: 일봉 14일 / 주봉 10주 / 월봉 6개월 정도로 스케일 감각을 맞춤.
    length_map = {"1d": 14, "1wk": 10, "1mo": 6}
    multi_results = build_trendlines_multi_timeframe(
        DATA_CONFIG.ticker, TRENDLINES_CONFIG, length_override=length_map
    )
    for interval, r in multi_results.items():
        bu = r[r["break_up"]]
        bd = r[r["break_down"]]
        last = r.iloc[-1]
        print(f"\n--- {interval} (length={length_map.get(interval, TRENDLINES_CONFIG.length)}) ---")
        print(f"구간: {r.index[0].date()} ~ {r.index[-1].date()} (총 {len(r)}봉)")
        print(f"상단 돌파: {len(bu)}회 | 하단 돌파: {len(bd)}회")
        print(f"최신 상단선(실시간): {last['upper_realtime']:.2f} | "
              f"최신 하단선(실시간): {last['lower_realtime']:.2f}")
