"""
features/patterns.py
=====================
가격 패턴 기반 선행지표 (수평 지지/저항, 피보나치 되돌림, 더블바텀/더블탑).

피벗(스윙 고점/저점) 기반 지표는 전부 `strategy/trendlines_with_breaks.py`의
`find_pivots()`(중앙정렬 rolling, **룩어헤드 있음**)를 그대로 쓰지 않고, 그 결과를
`length`봉만큼 뒤로 shift해서 "피벗이 실제로 확정되어 알 수 있게 된 시점"부터만
반영한다 — `build_trendlines_realtime()`이 쓰는 것과 동일한 보정이다.

피보나치는 피벗 대신 trailing rolling max/min(High/Low)을 쓴다 — 이쪽은 애초에
중앙정렬이 아니라 shift 보정이 필요 없다(구조적으로 인과적).
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from .trendlines import find_pivots

# 피보나치 되돌림 표준 레벨(%). 되돌림 위치를 구간(zone)으로 분류할 때 경계로 쓴다.
FIB_LEVELS = (0.0, 23.6, 38.2, 50.0, 61.8, 78.6, 100.0)
FIB_ZONE_LABELS = ("0-23.6%", "23.6-38.2%", "38.2-50%", "50-61.8%", "61.8-78.6%", "78.6-100%")


def realtime_pivots(df: pd.DataFrame, length: int) -> pd.DataFrame:
    """`find_pivots()` + `length`봉 shift로 룩어헤드 없는 피벗 시계열을 만든다.

    반환 컬럼: is_ph_rt, is_pl_rt, ph_price_rt, pl_price_rt (df와 같은 인덱스).
    앞의 `length`봉은 아직 확정된 피벗이 없다는 뜻이라 False/NaN.
    """
    piv = find_pivots(df, length)
    is_ph_rt = piv["is_ph"].shift(length).fillna(False).astype(bool)
    is_pl_rt = piv["is_pl"].shift(length).fillna(False).astype(bool)
    ph_price_rt = piv["ph_price"].shift(length)
    pl_price_rt = piv["pl_price"].shift(length)
    return pd.DataFrame({
        "is_ph_rt": is_ph_rt.to_numpy(),
        "is_pl_rt": is_pl_rt.to_numpy(),
        "ph_price_rt": ph_price_rt.to_numpy(),
        "pl_price_rt": pl_price_rt.to_numpy(),
    })


def _bars_since_last_true(is_true: np.ndarray) -> np.ndarray:
    """각 시점에서 마지막으로 True였던 시점까지의 봉 수. 한 번도 True가 없었으면 NaN."""
    idx = np.arange(len(is_true), dtype=float)
    last_true_idx = np.where(is_true, idx, np.nan)
    last_true_idx = pd.Series(last_true_idx).ffill().to_numpy()
    return idx - last_true_idx


def support_resistance_features(df: pd.DataFrame, pivots: pd.DataFrame, lookback: int = 120) -> pd.DataFrame:
    """가장 최근 확정 피벗을 지지/저항선으로 보고 현재가와의 거리를 잰다.

    `lookback`봉보다 오래된 피벗은 "너무 낡아서 더는 유효한 지지/저항이 아니다"로
    보고 NaN 처리한다.
    """
    close = df["Close"].to_numpy(float)
    is_ph = pivots["is_ph_rt"].to_numpy()
    is_pl = pivots["is_pl_rt"].to_numpy()
    ph_price = pivots["ph_price_rt"].to_numpy()
    pl_price = pivots["pl_price_rt"].to_numpy()

    last_resistance = pd.Series(ph_price).ffill().to_numpy()
    last_support = pd.Series(pl_price).ffill().to_numpy()

    age_ph = _bars_since_last_true(is_ph)
    age_pl = _bars_since_last_true(is_pl)
    last_resistance = np.where((~np.isnan(age_ph)) & (age_ph <= lookback), last_resistance, np.nan)
    last_support = np.where((~np.isnan(age_pl)) & (age_pl <= lookback), last_support, np.nan)

    with np.errstate(invalid="ignore", divide="ignore"):
        dist_to_resistance_pct = (last_resistance - close) / close * 100.0
        dist_to_support_pct = (close - last_support) / close * 100.0

    return pd.DataFrame({
        "resistance_level": last_resistance,
        "support_level": last_support,
        "dist_to_resistance_pct": dist_to_resistance_pct,
        "dist_to_support_pct": dist_to_support_pct,
    })


def rmse_support_reentry_events(
    close: pd.Series,
    low: pd.Series,
    rmse_state: pd.Series,
    support: pd.Series,
    max_wait_sessions: int,
) -> pd.DataFrame:
    """Confirm a support reclaim after an RMSE2 lower-channel break.

    The support anchor is frozen at the lower-break session, so a later pivot
    cannot rewrite the setup.  A setup becomes eligible only after price has
    traded at or below that frozen support.  Its first later close back at or
    above support is the entry event, provided it occurs within the requested
    number of market sessions.  Multiple setups may overlap, but the output
    is deduplicated to at most one ticker/session signal and only setups
    confirmed on that session are consumed.
    """
    if max_wait_sessions < 1:
        raise ValueError("max_wait_sessions must be positive")
    if not (len(close) == len(low) == len(rmse_state) == len(support)):
        raise ValueError("reentry inputs must have equal length")

    close_values = pd.to_numeric(close, errors="coerce").to_numpy(float)
    low_values = pd.to_numeric(low, errors="coerce").to_numpy(float)
    support_values = pd.to_numeric(support, errors="coerce").to_numpy(float)
    state = rmse_state.astype(str).to_numpy()
    previous = np.empty(len(state), dtype=object)
    previous[0] = "unavailable"
    previous[1:] = state[:-1]
    breaks = (state == "below") & (previous == "inside")

    signal = np.zeros(len(state), dtype=bool)
    anchor = np.full(len(state), np.nan)
    break_index = np.full(len(state), np.nan)
    wait_sessions = np.full(len(state), np.nan)
    distance_pct = np.full(len(state), np.nan)
    active: list[dict[str, float | int | bool]] = []

    for pos in range(len(state)):
        active = [item for item in active
                  if pos - int(item["break_index"]) <= max_wait_sessions]
        confirmed = []
        for item in active:
            level = float(item["support"])
            if np.isfinite(low_values[pos]) and low_values[pos] <= level:
                item["breached"] = True
            if bool(item["breached"]) and np.isfinite(close_values[pos]) and close_values[pos] >= level:
                confirmed.append(item)
        if confirmed:
            # Prefer the newest valid setup.  It uses the most recently known
            # causal support while remaining deterministic for overlapping breaks.
            chosen = max(confirmed, key=lambda item: int(item["break_index"]))
            level = float(chosen["support"])
            signal[pos] = True
            anchor[pos] = level
            break_index[pos] = int(chosen["break_index"])
            wait_sessions[pos] = pos - int(chosen["break_index"])
            distance_pct[pos] = (close_values[pos] / level - 1.0) * 100.0
            confirmed_ids = {id(item) for item in confirmed}
            active = [item for item in active if id(item) not in confirmed_ids]

        if breaks[pos] and np.isfinite(support_values[pos]) and support_values[pos] > 0:
            level = float(support_values[pos])
            active.append({
                "support": level,
                "break_index": pos,
                "breached": bool(np.isfinite(low_values[pos]) and low_values[pos] <= level),
            })

    return pd.DataFrame({
        "signal": signal,
        "anchor_support": anchor,
        "break_index": break_index,
        "wait_sessions": wait_sessions,
        "distance_pct": distance_pct,
    }, index=close.index)


def fibonacci_features(df: pd.DataFrame, lookback: int = 120) -> pd.DataFrame:
    """최근 `lookback`봉의 고가/저가 범위를 스윙으로 보고 피보나치 되돌림 위치를 잰다.

    trailing rolling(현재 봉 포함, 과거만 봄)이라 구조적으로 인과적 — shift 불필요.
    """
    high = df["High"].to_numpy(float)
    low = df["Low"].to_numpy(float)
    close = df["Close"].to_numpy(float)

    swing_high = pd.Series(high).rolling(lookback).max().to_numpy()
    swing_low = pd.Series(low).rolling(lookback).min().to_numpy()
    rng = swing_high - swing_low

    with np.errstate(invalid="ignore", divide="ignore"):
        fib_pct = np.where(rng > 0, (close - swing_low) / rng * 100.0, np.nan)

    bins = list(FIB_LEVELS)
    zone = pd.cut(fib_pct, bins=bins, labels=FIB_ZONE_LABELS, include_lowest=True)

    return pd.DataFrame({
        "swing_high": swing_high,
        "swing_low": swing_low,
        "fib_pct": fib_pct,
        "fib_zone": np.asarray(zone, dtype=object),
    })


def _pivot_points(is_piv: np.ndarray, price: np.ndarray) -> list[tuple[int, float]]:
    idx = np.flatnonzero(is_piv)
    return list(zip(idx.tolist(), price[idx].tolist()))


def double_pattern_features(
    df: pd.DataFrame,
    pivots: pd.DataFrame,
    tolerance_pct: float = 1.5,
    min_rebound_pct: float = 3.0,
    confirm_window: int = 10,
) -> pd.DataFrame:
    """더블바텀(두 저점이 비슷한 가격 + 사이에 반등)/더블탑(두 고점 + 사이에 눌림)을 찾는다.

    확정 시점(두 번째 피벗이 확정된 봉)부터 `confirm_window`봉 동안 True로 표시한다
    (그 뒤엔 패턴 정보로서의 신선도가 떨어진다고 보고 끈다). 피벗 자체가 이미
    `length`봉 지연 반영이라 이 함수 안에서는 추가 shift가 필요 없다.
    """
    n = len(df)
    high = df["High"].to_numpy(float)
    low = df["Low"].to_numpy(float)

    is_pl = pivots["is_pl_rt"].to_numpy()
    pl_price = pivots["pl_price_rt"].to_numpy()
    is_ph = pivots["is_ph_rt"].to_numpy()
    ph_price = pivots["ph_price_rt"].to_numpy()

    near_double_bottom = np.zeros(n, dtype=bool)
    lows = _pivot_points(is_pl, pl_price)
    for (idx1, p1), (idx2, p2) in zip(lows, lows[1:]):
        if abs(p2 - p1) / p1 * 100.0 > tolerance_pct:
            continue
        if idx2 <= idx1 + 1:
            continue
        peak_between = high[idx1 + 1 : idx2].max()
        rebound = (peak_between - min(p1, p2)) / min(p1, p2) * 100.0
        if rebound >= min_rebound_pct:
            near_double_bottom[idx2 : min(n, idx2 + confirm_window)] = True

    near_double_top = np.zeros(n, dtype=bool)
    highs = _pivot_points(is_ph, ph_price)
    for (idx1, p1), (idx2, p2) in zip(highs, highs[1:]):
        if abs(p2 - p1) / p1 * 100.0 > tolerance_pct:
            continue
        if idx2 <= idx1 + 1:
            continue
        trough_between = low[idx1 + 1 : idx2].min()
        pullback = (max(p1, p2) - trough_between) / max(p1, p2) * 100.0
        if pullback >= min_rebound_pct:
            near_double_top[idx2 : min(n, idx2 + confirm_window)] = True

    return pd.DataFrame({
        "near_double_bottom": near_double_bottom,
        "near_double_top": near_double_top,
    })
