from __future__ import annotations

import pandas as pd
import pytest

from strategy_evaluation.strategy_exit_posthoc import select_universe, simulate_ticker
from tools.build_strategy_exit_registry import CUSTOM, build


def _prices(rows):
    index = pd.date_range("2024-01-02", periods=len(rows), freq="B")
    return pd.DataFrame(rows, columns=["open", "high", "low", "close"], index=index), index


def _signals(index, stop=95.0, exits=()):
    frame = pd.DataFrame({"entry": 0, "stop_price": float("nan"), "exit_signal": False}, index=index)
    frame.iloc[0, frame.columns.get_loc("entry")] = 1
    frame.iloc[0, frame.columns.get_loc("stop_price")] = stop
    for position in exits:
        frame.iloc[position, frame.columns.get_loc("exit_signal")] = True
    return frame


def test_registry_covers_single_name_scope_and_resolves_ambiguities():
    registry = build()
    rows = {row["strategy"]: row for row in registry["strategies"]}
    assert len(rows) == 28
    assert {name: rows[name]["signal_function"] for name in CUSTOM} == CUSTOM
    assert rows["S21_rsi2_sma200_connors_exit"]["max_holding_sessions"] == 5
    assert rows["S22_rsi_adx_ibs"]["max_holding_sessions"] is None
    assert all(row["targets_r"] == [1.0, 2.0, 3.0] for row in rows.values())
    excluded = next(item for item in registry["resolved_assumptions"] if item["code"] == "CROSS_SECTIONAL_EXCLUDED")
    assert set(excluded["strategies"]) == {
        "A3_cross_sectional_momentum", "C3_low_volatility",
        "S23_momentum_12_1", "S24_week52_high_proximity",
    }


def test_universe_selection_is_exact_deterministic_and_never_trades_spy():
    tickers = [f"T{i:03d}" for i in range(500)] + ["SPY", "T001"]
    first = select_universe(tickers, 167, 20260922)
    assert first == select_universe(list(reversed(tickers)), 167, 20260922)
    assert len(first) == len(set(first)) == 167
    assert "SPY" not in first


def test_same_bar_stop_wins_over_target_and_uses_gap_aware_fill():
    price, dates = _prices([
        (100, 101, 99, 100),
        (93, 107, 92, 100),
    ])
    trade = simulate_ticker(price, _signals(dates), [dates[0]], "demo", 1.0, None).iloc[0]
    assert trade.exit_reason == "STOP"
    assert trade.exit_price == 93.0
    assert trade.raw_return == pytest.approx(-0.07)


def test_one_two_three_r_targets_use_the_source_stop_distance():
    price, dates = _prices([
        (100, 101, 99, 100),
        (100, 116, 99, 110),
    ])
    signal = _signals(dates)
    trades = [simulate_ticker(price, signal, [dates[0]], "demo", r, None).iloc[0] for r in (1.0, 2.0, 3.0)]
    assert [row.target_price for row in trades] == [105.0, 110.0, 115.0]
    assert [row.exit_price for row in trades] == [105.0, 110.0, 115.0]


def test_rule_exit_precedes_max_hold_and_future_prices_cannot_change_closed_trade():
    price, dates = _prices([
        (100, 101, 99, 100),
        (100, 102, 98, 101),
        (101, 103, 99, 102),
        (102, 150, 50, 120),
    ])
    signal = _signals(dates, stop=90.0, exits=(2,))
    before = simulate_ticker(price, signal, [dates[0]], "demo", 3.0, 2).iloc[0]
    mutated = price.copy()
    mutated.loc[dates[3], ["open", "high", "low", "close"]] = [1, 1000, 1, 999]
    after = simulate_ticker(mutated, signal, [dates[0]], "demo", 3.0, 2).iloc[0]
    assert before.exit_reason == "RULE_EXIT"
    assert before.exit_date == dates[2]
    assert before.to_dict() == after.to_dict()
