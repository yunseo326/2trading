from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from strategy_evaluation.posthoc_all_universe import (
    _full_universe_returns, _summary_rows, universe_complement,
)


def test_exact_complement_reuses_167_without_overlap():
    all_tickers = [f"T{i:03d}" for i in range(500)] + ["SPY"]
    base = all_tickers[:167]
    remainder = universe_complement(all_tickers, base)
    assert len(remainder) == 333
    assert set(base).isdisjoint(remainder)
    assert set(base) | set(remainder) == set(all_tickers) - {"SPY"}


def test_bad_parent_universe_fails_closed():
    with pytest.raises(ValueError, match="exact 500"):
        universe_complement(["A", "B", "SPY"], ["A"])


def test_full_500_benchmark_uses_date_pair_and_available_constituents():
    dates = pd.to_datetime(["2024-01-02", "2024-01-03"])
    prices = pd.DataFrame({"ticker": ["A", "B", "A", "B"],
                           "date": [dates[0], dates[0], dates[1], dates[1]],
                           "split_adj_close": [100, 200, 110, 180]})
    trades = pd.DataFrame({"date": [dates[0], dates[0]], "exit_date": [dates[1], pd.NaT],
                           "status": ["COMPLETED", "OPEN_AT_END"]})
    result = _full_universe_returns(trades, prices, ["A", "B"])
    assert result.iloc[0] == pytest.approx(0.0)
    assert np.isnan(result.iloc[1])


def test_merged_summary_recalculates_from_both_shards():
    trades = pd.DataFrame({"strategy": ["S", "S"], "r_multiple": [1.0, 1.0],
                           "status": ["COMPLETED", "COMPLETED"], "raw_return": [0.1, -0.1],
                           "holding_sessions": [2, 4], "mae": [-0.02, -0.08], "mfe": [0.12, 0.02],
                           "spy_excess_return": [0.08, -0.12], "universe_excess_return": [0.09, -0.09]})
    row = _summary_rows(trades, "strategy", ["S"], [1.0]).iloc[0]
    assert row.entry_count == 2
    assert row.completed_count == 2
    assert row.mean_return == pytest.approx(0.0)
    assert row.mean_holding_sessions == pytest.approx(3.0)


def test_blocked_atom_stays_blocked_after_merge():
    row = _summary_rows(pd.DataFrame(), "atom", ["state"], [1.0], {"state": "FEATURE_STATE_NOT_ENTRY_EVENT"}).iloc[0]
    assert row.mapping_status == "MAPPING_BLOCKED"
    assert row.entry_count == 0
    assert row.failure_code == "FEATURE_STATE_NOT_ENTRY_EVENT"
