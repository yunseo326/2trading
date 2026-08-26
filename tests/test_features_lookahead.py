"""
test_features_lookahead.py
===========================
RSI/일목균형표 피처에 룩어헤드가 없는지, 공식이 맞는지 검증한다.

핵심 명제(접두사 일관성)는 `tests/test_events_lookahead.py`와 동일: 시계열을
시점 t에서 잘라 계산한 결과가 전체 데이터로 계산한 결과의 앞부분과 완전히
같아야 한다. 여기에 더해 "미래를 안 봤다"만으로는 부족하므로(공식 자체가
틀렸을 수 있음), 독립적으로 손으로 짠 계산과도 대조한다.

실행: pytest tests/test_features_lookahead.py -v
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from features.calendar import add_calendar_features  # noqa: E402
from features.technical import (  # noqa: E402
    compute_ichimoku_raw,
    compute_rsi,
    ichimoku_features,
)

RSI_PERIOD = 14
TENKAN, KIJUN, SENKOU_B = 9, 26, 52


def synthetic_ohlcv(n: int = 400, seed: int = 7) -> pd.DataFrame:
    """`tests/test_events_lookahead.py`와 같은 생성기(의도적으로 복제 — 테스트
    전용 픽스처라 공유보다 독립성이 낫다)."""
    rng = np.random.default_rng(seed)
    drift = np.linspace(0.0, 0.6, n)
    shock = np.where(np.arange(n) > int(n * 0.7), -0.45, 0.0)
    log_close = 4.0 + drift + shock + np.cumsum(rng.normal(0, 0.012, n))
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


# ─────────────────────────────────────────────────────────────
# 독립 재구현 — 공식 자체가 맞는지 (접두사 일관성으로는 못 잡음)
# ─────────────────────────────────────────────────────────────
def naive_wilder_rsi(close: np.ndarray, period: int = RSI_PERIOD) -> np.ndarray:
    """pandas `ewm(alpha=1/period, adjust=False)`와 같은 재귀를 순수 파이썬
    for-loop로 손으로 푼 것. 벡터화 구현과 별개 경로로 짜서 대조용으로 쓴다."""
    n = len(close)
    alpha = 1.0 / period
    diff = np.diff(close)
    gains = np.clip(diff, 0.0, None)
    losses = np.clip(-diff, 0.0, None)

    avg_gain = np.full(n, np.nan)
    avg_loss = np.full(n, np.nan)
    avg_gain[1] = gains[0]
    avg_loss[1] = losses[0]
    for i in range(2, n):
        avg_gain[i] = alpha * gains[i - 1] + (1 - alpha) * avg_gain[i - 1]
        avg_loss[i] = alpha * losses[i - 1] + (1 - alpha) * avg_loss[i - 1]

    out = np.full(n, np.nan)
    for i in range(period, n):
        ag, al = avg_gain[i], avg_loss[i]
        if ag == 0.0 and al == 0.0:
            out[i] = 50.0
        elif al == 0.0:
            out[i] = 100.0
        else:
            rs = ag / al
            out[i] = 100.0 - 100.0 / (1.0 + rs)
    return out


def test_rsi_formula_matches_naive_loop(df):
    """접두사 일관성과 별개로, 공식 자체가 맞는지 독립 구현과 대조."""
    vectorized = compute_rsi(df, RSI_PERIOD).to_numpy()
    naive = naive_wilder_rsi(df["Close"].to_numpy(), RSI_PERIOD)
    # 경계 근처(min_periods 전환 지점)는 두 구현의 시작 인덱스 정의가 미세하게
    # 갈릴 수 있어 제외하고, 충분히 지난 구간에서 값 자체가 일치하는지만 본다.
    start = RSI_PERIOD + 10
    np.testing.assert_allclose(vectorized[start:], naive[start:], rtol=1e-9, atol=1e-9)


def test_ichimoku_tenkan_kijun_senkou_b_match_manual_slice(df):
    ichi = compute_ichimoku_raw(df, TENKAN, KIJUN, SENKOU_B)
    high, low = df["High"].to_numpy(), df["Low"].to_numpy()
    i = 200

    expected_tenkan = (high[i - TENKAN + 1 : i + 1].max() + low[i - TENKAN + 1 : i + 1].min()) / 2
    expected_kijun = (high[i - KIJUN + 1 : i + 1].max() + low[i - KIJUN + 1 : i + 1].min()) / 2
    expected_senkou_b = (high[i - SENKOU_B + 1 : i + 1].max() + low[i - SENKOU_B + 1 : i + 1].min()) / 2
    expected_senkou_a = (expected_tenkan + expected_kijun) / 2

    assert ichi["tenkan"].iloc[i] == pytest.approx(expected_tenkan)
    assert ichi["kijun"].iloc[i] == pytest.approx(expected_kijun)
    assert ichi["senkou_b"].iloc[i] == pytest.approx(expected_senkou_b)
    assert ichi["senkou_a"].iloc[i] == pytest.approx(expected_senkou_a)


# ─────────────────────────────────────────────────────────────
# 접두사 일관성 = 룩어헤드 없음
# ─────────────────────────────────────────────────────────────
@pytest.mark.parametrize("cut", [100, 233, 300, 399])
def test_rsi_is_prefix_consistent(df, cut):
    full = compute_rsi(df, RSI_PERIOD).to_numpy()
    part = compute_rsi(df.iloc[:cut], RSI_PERIOD).to_numpy()
    np.testing.assert_allclose(full[:cut], part, rtol=0, atol=0, equal_nan=True)


@pytest.mark.parametrize("cut", [100, 233, 300, 399])
def test_ichimoku_raw_is_prefix_consistent(df, cut):
    full = compute_ichimoku_raw(df, TENKAN, KIJUN, SENKOU_B)
    part = compute_ichimoku_raw(df.iloc[:cut], TENKAN, KIJUN, SENKOU_B)
    for col in ("tenkan", "kijun", "senkou_a", "senkou_b"):
        np.testing.assert_allclose(
            full[col].to_numpy()[:cut], part[col].to_numpy(),
            rtol=0, atol=0, equal_nan=True, err_msg=f"{col}가 절단 시점에 따라 달라짐",
        )


@pytest.mark.parametrize("cut", [200, 320])
def test_ichimoku_derived_features_are_prefix_consistent(df, cut):
    """파생 카테고리 피처까지 접두사 일관성을 가지는지 — 전체 프레임 통계에
    의존하는 숨은 버그(예: cloud_pos_pct clip이 전역 min/max를 쓰는 실수)를 잡는다."""
    full_ichi = compute_ichimoku_raw(df, TENKAN, KIJUN, SENKOU_B)
    full_feat = ichimoku_features(df, full_ichi)

    part_df = df.iloc[:cut]
    part_ichi = compute_ichimoku_raw(part_df, TENKAN, KIJUN, SENKOU_B)
    part_feat = ichimoku_features(part_df, part_ichi)

    for col in ("cloud_top", "cloud_bottom", "cloud_pos_pct", "tenkan_kijun_diff_pct"):
        np.testing.assert_allclose(
            full_feat[col].to_numpy()[:cut], part_feat[col].to_numpy(),
            rtol=0, atol=1e-9, equal_nan=True, err_msg=f"{col}가 절단 시점에 따라 달라짐",
        )
    for col in ("price_vs_cloud", "tenkan_kijun_state"):
        a = full_feat[col].to_numpy()[:cut]
        b = part_feat[col].to_numpy()
        assert list(a) == list(b), f"{col}가 절단 시점에 따라 달라짐"


# ─────────────────────────────────────────────────────────────
# 기본 성질
# ─────────────────────────────────────────────────────────────
def test_rsi_bounds(df):
    rsi = compute_rsi(df, RSI_PERIOD).dropna()
    assert (rsi >= 0).all() and (rsi <= 100).all()


def test_rsi_leading_nans(df):
    rsi = compute_rsi(df, RSI_PERIOD)
    assert rsi.iloc[:RSI_PERIOD].isna().all()
    assert rsi.iloc[RSI_PERIOD:].notna().all()


def test_calendar_features_match_index(df):
    cal = add_calendar_features(df)
    np.testing.assert_array_equal(cal["month"].to_numpy(), df.index.month.to_numpy())
    np.testing.assert_array_equal(cal["quarter"].to_numpy(), df.index.quarter.to_numpy())
    np.testing.assert_array_equal(cal["day_of_week"].to_numpy(), df.index.dayofweek.to_numpy())
