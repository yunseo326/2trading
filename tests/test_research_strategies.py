from __future__ import annotations

import numpy as np
import pandas as pd

from backtest_new_strategies import (
    POLICY,
    fixed_hold_rank_trades,
    lot_namespace,
    monthly_rank_trades,
    version_specs,
)
from portfolio_backtest import simulate_portfolio
from strategy.research_strategies import (
    TradeRule,
    causal_factor_residuals,
    causal_pca_residuals,
    confirmed_trend_retouch,
    event_trades,
    rolling_rmse_lower_state,
)


def prices(n=80, start="2020-01-01", seed=1):
    rng = np.random.default_rng(seed)
    idx = pd.bdate_range(start, periods=n)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0005, 0.01, n)))
    return pd.DataFrame({
        "Open": close * (1 + rng.normal(0, 0.001, n)),
        "High": close * 1.01, "Low": close * 0.99, "Close": close,
        "Volume": 1_000_000,
    }, index=idx)


def test_factor_residual_is_prefix_consistent_and_uses_t_minus_one_fit():
    idx = pd.bdate_range("2020-01-01", periods=50)
    market = pd.Series(np.linspace(-0.01, 0.02, len(idx)), index=idx)
    sector = pd.Series(np.sin(np.arange(len(idx))) / 100, index=idx)
    stock = pd.DataFrame({"AAA": 0.002 + 1.2 * market + 0.7 * sector}, index=idx)
    full = causal_factor_residuals(stock, market, pd.DataFrame({"Tech": sector}),
                                   {"AAA": "Tech"}, window=12)
    changed = stock.copy()
    changed.iloc[35:] += 2.0
    part = causal_factor_residuals(changed.iloc[:35], market.iloc[:35],
                                   pd.DataFrame({"Tech": sector.iloc[:35]}),
                                   {"AAA": "Tech"}, window=12)
    np.testing.assert_allclose(full.AAA.iloc[:35], part.AAA, atol=1e-12, equal_nan=True)
    assert abs(full.AAA.iloc[20]) < 1e-12


def test_pca_is_prefix_consistent():
    rng = np.random.default_rng(2)
    idx = pd.bdate_range("2020-01-01", periods=90)
    common = rng.normal(0, 0.01, (len(idx), 2))
    loadings = rng.normal(size=(2, 8))
    values = common @ loadings + rng.normal(0, 0.002, (len(idx), 8))
    frame = pd.DataFrame(values, index=idx, columns=[f"T{i}" for i in range(8)])
    full, _ = causal_pca_residuals(frame, 20, 2, refit_every=5, min_universe=5)
    part, _ = causal_pca_residuals(frame.iloc[:63], 20, 2, refit_every=5, min_universe=5)
    np.testing.assert_allclose(full.iloc[:63], part, atol=1e-12, equal_nan=True)


def test_residual_rmse_state_has_boolean_flags_and_is_prefix_consistent():
    rng = np.random.default_rng(9)
    idx = pd.bdate_range("2020-01-01", periods=150)
    level = pd.Series(np.cumsum(rng.normal(0, 0.02, len(idx))), index=idx)
    full = rolling_rmse_lower_state(level, window=40, refit_every=10)
    part = rolling_rmse_lower_state(level.iloc[:117], window=40, refit_every=10)
    assert full.below.dtype == bool
    assert full.inside.dtype == bool
    for col in ("trend", "rmse", "below", "inside"):
        np.testing.assert_allclose(full[col].iloc[:117], part[col], equal_nan=True)


def test_confirmed_low_is_not_used_before_right_hand_window_finishes():
    n = 55
    idx = pd.bdate_range("2020-01-01", periods=n)
    close = np.linspace(110, 140, n)
    low = close - 1
    for pos, value in ((8, 90), (20, 95), (32, 100)):
        low[pos] = value
        close[pos] = value + 1
    frame = pd.DataFrame({"Open": close, "High": close + 2, "Low": low,
                          "Close": close, "Volume": 1}, index=idx)
    feature = confirmed_trend_retouch(frame, right=3, robust=False, min_r2=0.0)
    assert feature.trend.iloc[:35].isna().all()
    assert feature.trend.iloc[35:].notna().any()


def test_event_trade_enters_and_exits_on_next_open_and_lots_are_independent():
    frame = prices(20)
    idx = frame.index
    signal = pd.Series(False, index=idx)
    signal.iloc[[3, 5]] = True
    exit_signal = pd.Series(False, index=idx)
    exit_signal.iloc[8] = True
    score = pd.Series(1.0, index=idx)
    trades, errors = event_trades("AAA", frame, signal, exit_signal, score,
                                  TradeRule("S", "V", 10), idx[0], idx[-1])
    assert not errors
    assert len(trades) == 2
    assert trades[0]["entry_date"] == idx[4]
    assert trades[1]["entry_date"] == idx[6]
    assert trades[0]["exit_date"] == idx[9]
    assert trades[1]["exit_date"] == idx[9]


def test_ten_duplicate_lots_allowed_and_eleventh_rejected():
    frame = prices(15)
    idx = frame.index
    candidates = pd.DataFrame([{
        "strategy": "S", "version": "V", "lot_id": f"L{i}", "ticker": "AAA",
        "event_date": idx[0], "signal_date": idx[0], "entry_date": idx[1],
        "entry_price": frame.Open.iloc[1], "exit_date": idx[10],
        "exit_price": frame.Open.iloc[10], "exit_reason": "fixed", "exit_timing": "open",
        "return_pct": (frame.Open.iloc[10] / frame.Open.iloc[1] - 1) * 100,
        "selection_score": 11 - i,
    } for i in range(11)])
    accepted = []
    _, summary = simulate_portfolio(candidates, POLICY, unique_ticker=False,
                                    price_data={"AAA": frame}, accepted_sink=accepted)
    assert summary["n_accepted"] == 10
    assert summary["max_concurrent_positions"] == 10
    assert len({row["lot_id"] for row in accepted}) == 10


def test_monthly_rebalance_uses_signal_following_open():
    frame = prices(90)
    scores = pd.DataFrame({"AAA": 1.0}, index=frame.index)
    trades, _ = monthly_rank_trades(scores, {"AAA": frame}, "S", "V",
                                    frame.index[0], frame.index[-1], top_n=1)
    assert trades
    first = trades[0]
    month_end_pos = frame.index.get_loc(first["signal_date"])
    assert first["entry_date"] == frame.index[month_end_pos + 1]
    assert first["exit_date"] > first["entry_date"]


def test_pead_versions_are_explicitly_data_blocked_specs():
    pead = [s for s in version_specs() if s.group == "pead"]
    assert {s.version for s in pead} == {"PEAD_Only", "Revision_Only", "PEAD_Plus_Revision"}
    assert all(s.parameters["status_reason"] == "POINT_IN_TIME_ESTIMATE_DATA_UNAVAILABLE"
               for s in pead)


def test_policy_is_exactly_ten_equal_slots_and_allows_duplicates():
    assert POLICY.max_positions == 10
    assert POLICY.position_pct == 0.10
    assert POLICY.priority == "score_desc"


def test_lot_namespace_distinguishes_same_version_across_strategies():
    assert lot_namespace("Sector Residual RMSE2", "OLS60") != lot_namespace(
        "Sector-factor Residual Mean Reversion", "OLS60"
    )
