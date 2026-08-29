from unittest.mock import patch

import pandas as pd

from portfolio_backtest import POLICIES, load_trades, simulate_portfolio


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
