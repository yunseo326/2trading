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
    _, summary = simulate_portfolio(trades, POLICIES[0], unique_ticker=True, mark_to_market=False)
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
    _, asc_summary = simulate_portfolio(trades, asc, mark_to_market=False)
    _, desc_summary = simulate_portfolio(trades, desc, mark_to_market=False)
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
    _, summary = simulate_portfolio(trades, policy, mark_to_market=False)
    assert summary["n_accepted"] == 2
    assert summary["final_capital"] == 100_000


def _prices(values):
    index = pd.to_datetime([x[0] for x in values])
    return pd.DataFrame({"Open": [x[1] for x in values],
                         "Close": [x[2] for x in values]}, index=index)


def test_daily_mtm_captures_unrealized_drawdown():
    trades = pd.DataFrame({
        "ticker": ["AAA"], "entry_date": pd.to_datetime(["2024-01-02"]),
        "entry_price": [100.0], "exit_date": pd.to_datetime(["2024-01-05"]),
        "exit_price": [110.0], "return_pct": [10.0], "exit_reason": ["horizon"],
    })
    prices = {"AAA": _prices([
        ("2024-01-02", 100, 100), ("2024-01-03", 100, 50),
        ("2024-01-04", 50, 80), ("2024-01-05", 80, 110),
    ])}
    equity, summary = simulate_portfolio(
        trades, PortfolioPolicy("all", 1, 1.0, "fifo"), price_data=prices
    )
    assert summary["valuation_mode"] == "daily_mark_to_market"
    assert summary["risk_metrics_valid"] is True
    assert summary["max_dd_pct"] == -50.0
    assert summary["final_capital"] == 110_000
    assert equity.loc[equity.date.eq(pd.Timestamp("2024-01-03")), "nav"].item() == 50_000


def test_intraday_exit_cash_is_not_reused_at_same_open():
    base = pd.DataFrame({
        "ticker": ["AAA", "BBB"],
        "entry_date": pd.to_datetime(["2024-01-02", "2024-01-03"]),
        "entry_price": [100.0, 100.0],
        "exit_date": pd.to_datetime(["2024-01-03", "2024-01-04"]),
        "exit_price": [100.0, 100.0], "return_pct": [0.0, 0.0],
        "exit_reason": ["target", "horizon"],
    })
    prices = {
        "AAA": _prices([("2024-01-02", 100, 100), ("2024-01-03", 100, 100),
                        ("2024-01-04", 100, 100)]),
        "BBB": _prices([("2024-01-02", 100, 100), ("2024-01-03", 100, 100),
                        ("2024-01-04", 100, 100)]),
    }
    policy = PortfolioPolicy("one", 1, 1.0, "fifo")
    _, intraday = simulate_portfolio(base, policy, price_data=prices)
    open_exit = base.copy();open_exit.loc[0, "exit_timing"] = "open"
    _, at_open = simulate_portfolio(open_exit, policy, price_data=prices)
    assert intraday["n_accepted"] == 1
    assert at_open["n_accepted"] == 2
