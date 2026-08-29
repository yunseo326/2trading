"""
events/bollinger.py
====================
볼린저 밴드(로그공간 이동평균 ± N*표준편차) 이탈 이벤트 생성.

`events/channel.py`의 RANSAC 채널과 스캔 로직(안→밖 전이만 이벤트로 잡기,
라벨링)은 동일하게 재사용하되, 채널 자체는 롤링 회귀가 아니라 단순 이동평균이라
"재적합" 개념이 없다 — 매 봉마다 직전 `period`봉 평균/표준편차를 그대로 쓰므로
애초에 룩어헤드가 없다(정지 grid 앵커링이 필요한 RANSAC과 다른 점).

로그공간을 쓰는 이유: RANSAC 채널(`events/channel.py`)과 같은 공간에서 이탈폭을
정의해야 두 지표의 `dev_pct`가 같은 척도로 비교된다. 표준 볼린저(원가격 SMA/STD)와는
수치가 미세하게 다를 수 있지만, 주가처럼 양의 값에서는 로그-SMA가 사실상 표준
볼린저의 근사치다.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd

from events.labels import label_events

DEFAULT_PERIOD = 20
DEFAULT_MULTS: tuple[float, ...] = (1.5, 2.0)


@dataclass
class BollingerSeries:
    """스캐너가 먹는 표준 시계열. `events/channel.py::ChannelSeries`와 같은 모양."""

    ticker: str
    dates: pd.DatetimeIndex
    close: np.ndarray   # 원가격
    sma_log: np.ndarray  # 로그공간 이동평균 (봉별). 앞쪽 period-1개는 NaN
    std_log: np.ndarray  # 로그공간 이동표준편차 (봉별). 앞쪽 period-1개는 NaN
    timeframe: str       # "1d" | "1mo"

    @property
    def n(self) -> int:
        return len(self.close)


def build_bollinger_series(
    ticker: str, df: pd.DataFrame, timeframe: str, period: int = DEFAULT_PERIOD
) -> BollingerSeries | None:
    """OHLCV DataFrame(대문자 컬럼) → 스캐너가 먹는 BollingerSeries.

    df는 `data_fetch.fetch_price_data_cached()`가 주는 형태를 그대로 받는다
    (DatetimeIndex + Open/High/Low/Close/Volume).
    """
    if len(df) < period + 1:
        return None

    log_close = pd.Series(np.log(df["Close"].to_numpy(float)), index=df.index)
    sma_log = log_close.rolling(period).mean().to_numpy()
    # ddof=1(표본표준편차) — pandas 기본값, 원 Bollinger 관례와 실질적으로 동일.
    std_log = log_close.rolling(period).std().to_numpy()

    if np.all(np.isnan(sma_log)):
        return None

    return BollingerSeries(
        ticker=ticker,
        dates=df.index,
        close=df["Close"].to_numpy(float),
        sma_log=sma_log,
        std_log=std_log,
        timeframe=timeframe,
    )


def scan_bollinger_events(
    s: BollingerSeries,
    horizon: int,
    ext_pct: float,
    fwd_bars: tuple[int, ...],
    mults: tuple[float, ...] = DEFAULT_MULTS,
) -> list[dict]:
    """밴드를 벗어나는 '순간'만 이벤트로 모은다 (`scan_channel_events`와 동일 방식)."""
    out: list[dict] = []
    log_close = np.log(s.close)

    for mult in mults:
        half = s.std_log * mult

        dev = log_close - s.sma_log
        valid = ~np.isnan(half) & ~np.isnan(dev) & (half > 0)
        outside = np.zeros(s.n, dtype=np.int8)
        outside[valid & (dev > half)] = 1
        outside[valid & (dev < -half)] = -1

        transitions = np.flatnonzero((outside[1:] != 0) & (outside[:-1] == 0)) + 1

        for i in transitions:
            i = int(i)
            side = int(outside[i])
            entry = float(s.close[i])
            trend_price = float(np.exp(s.sma_log[i]))
            band_edge = float(np.exp(s.sma_log[i] + side * half[i]))

            row = {
                "ticker": s.ticker,
                "date": s.dates[i],
                "timeframe": s.timeframe,
                "source": "bollinger",
                "channel": "bollinger",
                "mult": mult,
                "fit_mode": "rolling",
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
