"""Offline earnings distance calculation; no provider or cache access."""
import numpy as np
import pandas as pd

def days_since_earnings(dates_index, earnings_dates: list[str]) -> np.ndarray:
    """각 봉 날짜 기준 '그날 또는 그 이전' 가장 최근 실적발표일로부터 지난 일수.
    이력이 아직 없으면 NaN. `searchsorted`로 봉마다 이분탐색 — 벡터화."""
    n = len(dates_index)
    if not earnings_dates:
        return np.full(n, np.nan)

    edates = pd.to_datetime(sorted(earnings_dates))
    if getattr(edates, "tz", None) is not None:
        edates = edates.tz_localize(None)
    bar_dates = pd.to_datetime(dates_index)
    if getattr(bar_dates, "tz", None) is not None:
        bar_dates = bar_dates.tz_localize(None)

    pos = np.searchsorted(edates.values, bar_dates.values, side="right") - 1
    out = np.full(n, np.nan)
    valid = pos >= 0
    out[valid] = (bar_dates.values[valid] - edates.values[pos[valid]]) / np.timedelta64(1, "D")
    return out

