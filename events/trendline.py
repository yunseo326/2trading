"""
events/trendline.py
===================
`strategy/trendlines_with_breaks.py`의 break_up / break_down 신호를 채널 이벤트와
**같은 스키마**로 변환한다.

여기는 포팅할 게 없다. `build_trendlines_realtime()`이 이미 룩어헤드를 제거한
버전이라(피벗 확정 시점을 length봉 뒤로 미룸) 그대로 쓰면 된다.

결과 라벨(reversion 판정)을 채널 이벤트와 같은 방식으로 매기기 위해 상태 배열을
하나 만든다:
    close > upper_realtime  →  +1 (상단 이탈)
    close < lower_realtime  →  -1 (하단 이탈)
    그 외                   →   0 (라인 사이)

주의: **이벤트 시점**은 어디까지나 지표의 break_up/break_down이다. 위 상태 배열은
"그 뒤에 라인 안으로 돌아왔나"를 재는 데만 쓴다. 둘이 딱 맞아떨어지지 않을 수
있는데(지표 쪽은 upos/dnos 래치가 새 피벗에서 리셋되므로), 의도된 것이다.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from config import TRENDLINES_CONFIG, TrendlinesConfig
from events.labels import label_events
from strategy.trendlines_with_breaks import build_trendlines_realtime


def _outside_state(piv: pd.DataFrame) -> np.ndarray:
    """라인 대비 위치를 -1/0/+1로. 라인이 아직 없는 구간(NaN)은 0으로 둔다."""
    close = piv["Close"].to_numpy(float)
    upper = piv["upper_realtime"].to_numpy(float)
    lower = piv["lower_realtime"].to_numpy(float)

    out = np.zeros(len(close), dtype=np.int8)
    out[~np.isnan(upper) & (close > upper)] = 1
    out[~np.isnan(lower) & (close < lower)] = -1
    return out


def scan_trendline_events(
    ticker: str,
    df: pd.DataFrame,
    timeframe: str,
    horizon: int,
    ext_pct: float,
    fwd_bars: tuple[int, ...],
    cfg: TrendlinesConfig = TRENDLINES_CONFIG,
) -> list[dict]:
    """break_up / break_down을 이벤트 행으로 변환한다.

    df는 `fetch_price_data_cached()`가 주는 대문자 컬럼 OHLCV.
    """
    if len(df) < cfg.length * 3:
        return []

    piv = build_trendlines_realtime(df, cfg)
    outside = _outside_state(piv)
    close = piv["Close"].to_numpy(float)

    out: list[dict] = []
    for col, side, label in (("break_up", 1, "above"), ("break_down", -1, "below")):
        for i in np.flatnonzero(piv[col].to_numpy(bool)):
            i = int(i)
            band = piv["upper_realtime" if side > 0 else "lower_realtime"].iloc[i]
            if not np.isfinite(band):
                continue
            entry = float(close[i])

            row = {
                "ticker": ticker,
                "date": piv.index[i],
                "timeframe": timeframe,
                "source": "trendline",
                "channel": "",
                "mult": float(cfg.mult),
                "fit_mode": "realtime",
                "side": label,
                "bar_idx": i,
                "close": entry,
                "trend_price": float(band),
                "band_edge": float(band),
                "dev_pct": (entry / float(band) - 1.0) * 100.0 * side,
            }
            row.update(
                label_events(close, outside, i, side, horizon, ext_pct, fwd_bars)
            )
            out.append(row)

    return out
