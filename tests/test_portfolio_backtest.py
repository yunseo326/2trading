from unittest.mock import patch

import pandas as pd

from portfolio_backtest import POLICIES, PortfolioPolicy, load_trades, simulate_portfolio


def test_load_trades_accepts_blank_result_file():
    with patch("portfolio_backtest.pd.read_csv", side_effect=pd.errors.EmptyDataError):
        result = load_trades("unused.csv")
    assert result.empty
    assert {"event_date", "entry_date", "exit_date", "return_pct"}.issubset(result.columns)


def test_unique_ticker_rejects_overlapping_position():
    trades = pd.DataFrame({
        "ticker": ["AAA", "AAA", "BBB"],
        "entry_date": pd.to_datetime(["2024-01-02", "2024-01-03", "2024-01-03"]),
        "exit_date": pd.to_datetime(["2024-01-10", "2024-01-11", "2024-01-08"]),
        "return_pct": [10.0, 20.0, 5.0],
        "dev_pct": [1.0, 2.0, 1.0],
    })
    _, summary = simulate_portfolio(trades, POLICIES[0], unique_ticker=True)
    assert summary["n_accepted"] == 2
    assert summary["n_rejected_duplicate"] == 1


def test_selection_score_priorities_choose_opposite_candidates():
    trades = pd.DataFrame({
        "ticker": ["AAA", "BBB"],
        "entry_date": pd.to_datetime(["2024-01-02", "2024-01-02"]),
        "exit_date": pd.to_datetime(["2024-01-10", "2024-01-10"]),
        "return_pct": [10.0, -10.0],
        "dev_pct": [1.0, 1.0],
        "selection_score": [1.0, 2.0],
    })
    asc = PortfolioPolicy("asc", 1, 1.0, "score_asc")
    desc = PortfolioPolicy("desc", 1, 1.0, "score_desc")
    _, asc_summary = simulate_portfolio(trades, asc)
    _, desc_summary = simulate_portfolio(trades, desc)
    assert asc_summary["final_capital"] == 110_000
    assert desc_summary["final_capital"] == 90_000


def test_sector_round_robin_fills_distinct_sectors_first():
    trades = pd.DataFrame({
        "ticker": ["AAA", "AAB", "BBB"],
        "entry_date": pd.to_datetime(["2024-01-02"] * 3),
        "exit_date": pd.to_datetime(["2024-01-10"] * 3),
        "return_pct": [10.0, 10.0, -10.0],
        "dev_pct": [1.0, 1.0, 1.0],
        "sector": ["A", "A", "B"],
    })
    policy = PortfolioPolicy("sector", 2, 0.5, "sector_round_robin")
    _, summary = simulate_portfolio(trades, policy)
    assert summary["n_accepted"] == 2
    assert summary["final_capital"] == 100_000
