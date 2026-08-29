from unittest.mock import patch

import pandas as pd

from portfolio_backtest import load_trades


def test_load_trades_accepts_blank_result_file():
    with patch("portfolio_backtest.pd.read_csv", side_effect=pd.errors.EmptyDataError):
        result = load_trades("unused.csv")
    assert result.empty
    assert {"event_date", "entry_date", "exit_date", "return_pct"}.issubset(result.columns)
