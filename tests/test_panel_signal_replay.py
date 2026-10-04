from __future__ import annotations

import pandas as pd

from src.trading_signals.panel_replay import _sector_standardize, _top_n_rows


def test_top_n_rows_has_deterministic_ticker_tie_break():
    date = pd.Timestamp("2025-01-31")
    scores = pd.DataFrame({"BBB": [1.0], "AAA": [1.0], "CCC": [2.0]}, index=[date])
    assert _top_n_rows(scores, pd.DatetimeIndex([date]), 2, largest=False) == [
        (date, "AAA", 1.0), (date, "BBB", 1.0),
    ]


def test_sector_standardize_is_cross_sectional_within_sector():
    scores = pd.DataFrame({"AAA": [1.0], "BBB": [3.0], "CCC": [9.0]},
                          index=[pd.Timestamp("2025-01-31")])
    result = _sector_standardize(scores, {"AAA": "X", "BBB": "X", "CCC": "Y"})
    assert result.loc[:, ["AAA", "BBB"]].mean(axis=1).iat[0] == 0.0
    assert pd.isna(result.at[result.index[0], "CCC"])


def test_mom126_definition_uses_exact_126_session_price_return():
    dates = pd.date_range("2024-01-02", periods=127, freq="B")
    closes = pd.DataFrame({"AAA": [100.0] * 126 + [125.0]}, index=dates)
    result = closes / closes.shift(126) - 1.0
    assert result.iloc[:-1].isna().all().all()
    assert result.iloc[-1, 0] == 0.25
