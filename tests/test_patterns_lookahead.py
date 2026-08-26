"""
test_patterns_lookahead.py
============================
수평 지지/저항·피보나치·더블바텀/탑에 룩어헤드가 없는지, 패턴 탐지 로직이
맞는지 검증한다. `tests/test_events_lookahead.py`/`test_features_lookahead.py`와
같은 접두사 일관성 원칙을 쓴다.

실행: pytest tests/test_patterns_lookahead.py -v
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from features.patterns import (  # noqa: E402
    double_pattern_features,
    fibonacci_features,
    realtime_pivots,
    support_resistance_features,
)

LENGTH = 14
LOOKBACK = 60


def synthetic_ohlcv(n: int = 400, seed: int = 11) -> pd.DataFrame:
    rng = np.random.default_rng(seed)
    drift = np.linspace(0.0, 0.5, n)
    log_close = 4.0 + drift + np.cumsum(rng.normal(0, 0.012, n))
    close = np.exp(log_close)
    spread = close * rng.uniform(0.004, 0.02, n)
    high = close + spread
    low = close - spread
    open_ = close * (1 + rng.normal(0, 0.004, n))
    idx = pd.bdate_range("2015-01-01", periods=n)
    return pd.DataFrame(
        {"Open": open_, "High": high, "Low": low, "Close": close,
         "Volume": rng.integers(1e6, 5e6, n)},
        index=idx,
    )


@pytest.fixture(scope="module")
def df() -> pd.DataFrame:
    return synthetic_ohlcv()


def double_bottom_ohlcv() -> pd.DataFrame:
    """W자 모양(더블바텀)을 명시적으로 심은 합성 시계열.

    바 인덱스: 0..29 하락 → 30 저점1(100) → 31..49 반등(peak 120) →
    50..69 하락 → 70 저점2(101, 저점1과 1% 이내) → 71.. 반등 유지.
    """
    n = 120
    close = np.empty(n)
    close[0:31] = np.linspace(140, 100, 31)
    close[31:51] = np.linspace(100, 120, 20)
    close[51:71] = np.linspace(120, 101, 20)
    close[71:] = np.linspace(101, 130, n - 71)
    high = close + 0.5
    low = close - 0.5
    open_ = close.copy()
    idx = pd.bdate_range("2015-01-01", periods=n)
    return pd.DataFrame(
        {"Open": open_, "High": high, "Low": low, "Close": close,
         "Volume": np.full(n, 1_000_000)},
        index=idx,
    )


# ─────────────────────────────────────────────────────────────
# 접두사 일관성 = 룩어헤드 없음
# ─────────────────────────────────────────────────────────────
@pytest.mark.parametrize("cut", [150, 233, 300, 399])
def test_realtime_pivots_prefix_consistent(df, cut):
    full = realtime_pivots(df, LENGTH)
    part = realtime_pivots(df.iloc[:cut], LENGTH)
    for col in ("is_ph_rt", "is_pl_rt"):
        np.testing.assert_array_equal(full[col].to_numpy()[:cut], part[col].to_numpy())
    for col in ("ph_price_rt", "pl_price_rt"):
        np.testing.assert_allclose(full[col].to_numpy()[:cut], part[col].to_numpy(), equal_nan=True)


@pytest.mark.parametrize("cut", [150, 300, 399])
def test_support_resistance_prefix_consistent(df, cut):
    full_piv = realtime_pivots(df, LENGTH)
    full = support_resistance_features(df, full_piv, LOOKBACK)
    part_df = df.iloc[:cut]
    part_piv = realtime_pivots(part_df, LENGTH)
    part = support_resistance_features(part_df, part_piv, LOOKBACK)
    for col in ("dist_to_resistance_pct", "dist_to_support_pct"):
        np.testing.assert_allclose(
            full[col].to_numpy()[:cut], part[col].to_numpy(),
            equal_nan=True, err_msg=f"{col}가 절단 시점에 따라 달라짐",
        )


@pytest.mark.parametrize("cut", [150, 300, 399])
def test_fibonacci_prefix_consistent(df, cut):
    full = fibonacci_features(df, LOOKBACK)
    part = fibonacci_features(df.iloc[:cut], LOOKBACK)
    np.testing.assert_allclose(
        full["fib_pct"].to_numpy()[:cut], part["fib_pct"].to_numpy(), equal_nan=True,
    )


@pytest.mark.parametrize("cut", [200, 320])
def test_double_pattern_prefix_consistent(df, cut):
    full_piv = realtime_pivots(df, LENGTH)
    full = double_pattern_features(df, full_piv)
    part_df = df.iloc[:cut]
    part_piv = realtime_pivots(part_df, LENGTH)
    part = double_pattern_features(part_df, part_piv)
    for col in ("near_double_bottom", "near_double_top"):
        a, b = full[col].to_numpy()[:cut], part[col].to_numpy()
        assert list(a) == list(b), f"{col}가 절단 시점에 따라 달라짐"


# ─────────────────────────────────────────────────────────────
# 기본 성질 / 패턴 탐지 정확성
# ─────────────────────────────────────────────────────────────
def test_fibonacci_pct_bounds(df):
    fib = fibonacci_features(df, LOOKBACK)
    valid = fib["fib_pct"].dropna()
    assert (valid >= -1e-6).all() and (valid <= 100 + 1e-6).all()


def test_no_pivots_before_length(df):
    piv = realtime_pivots(df, LENGTH)
    assert not piv["is_ph_rt"].iloc[:LENGTH].any()
    assert not piv["is_pl_rt"].iloc[:LENGTH].any()


def test_double_bottom_detected_on_w_shape():
    """명시적으로 심은 W자 패턴에서 더블바텀이 실제로 잡히는지 확인."""
    d = double_bottom_ohlcv()
    piv = realtime_pivots(d, length=5)
    pat = double_pattern_features(d, piv, tolerance_pct=2.0, min_rebound_pct=5.0, confirm_window=15)
    assert pat["near_double_bottom"].any(), "심어둔 W자 패턴에서 더블바텀이 검출되지 않음"
    # 더블탑은 이 데이터에 없어야 한다(명확한 M자가 없음).
    assert not pat["near_double_top"].any()


def test_double_pattern_requires_similar_price():
    """두 번째 저점이 없는(한 번만 저점을 찍고 계속 상승하는) 시계열에서는
    더블바텀이 잡히면 안 된다."""
    n = 120
    close = np.empty(n)
    close[0:31] = np.linspace(140, 100, 31)   # 저점 1회(인덱스 30)
    close[31:] = np.linspace(100, 160, n - 31)  # 그 뒤로는 계속 상승만
    high = close + 0.5
    low = close - 0.5
    idx = pd.bdate_range("2015-01-01", periods=n)
    d = pd.DataFrame(
        {"Open": close.copy(), "High": high, "Low": low, "Close": close,
         "Volume": np.full(n, 1_000_000)},
        index=idx,
    )
    piv = realtime_pivots(d, length=5)
    pat = double_pattern_features(d, piv, tolerance_pct=2.0, min_rebound_pct=5.0, confirm_window=15)
    assert not pat["near_double_bottom"].any()
