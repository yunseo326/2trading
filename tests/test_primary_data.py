import json
import sys
from pathlib import Path

import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from strategy_evaluation.primary_data import _split_chain, invalid_price_reasons, nyse_sessions, price_families


def test_price_families_reverse_only_future_splits():
    idx = pd.to_datetime(["2020-08-28", "2020-08-31", "2022-08-25"])
    history = pd.DataFrame({c: [125.0, 129.0, 170.0] for c in ["Open", "High", "Low", "Close"]}, index=idx)
    history["Adj Close"] = [120.0, 124.0, 165.0]
    splits = pd.Series([4.0, 3.0], index=pd.to_datetime(["2020-08-31", "2022-08-25"]))
    got = price_families(history, splits).set_index("date")
    assert got.loc[pd.Timestamp("2020-08-28"), "split_factor"] == 12.0
    assert got.loc[pd.Timestamp("2020-08-31"), "split_factor"] == 3.0
    assert got.loc[pd.Timestamp("2022-08-25"), "split_factor"] == 1.0
    assert got.loc[pd.Timestamp("2020-08-28"), "raw_close"] == 1500.0
    assert got.loc[pd.Timestamp("2020-08-31"), "split_event"]
    assert got.loc[pd.Timestamp("2020-08-28"), "adj_close_dividend_split"] != got.loc[pd.Timestamp("2020-08-28"), "split_adj_close"]


def test_split_chain_rejects_invalid_ratio():
    actions = pd.DataFrame({"Stock Splits": [0.0, -2.0]}, index=pd.to_datetime(["2020-01-01", "2020-02-01"]))
    with pytest.raises(ValueError, match="Invalid split"):
        _split_chain(actions)


def test_empty_split_chain_has_datetime_index_for_etf_without_splits():
    splits = _split_chain(pd.DataFrame(columns=["Dividends"]))
    selected = splits[(splits.index >= pd.Timestamp("2014-01-01")) &
                      (splits.index <= pd.Timestamp("2025-12-31"))]
    assert selected.empty


def test_invalid_price_reasons_rejects_whole_security_ohlc_violation():
    row = {f"{basis}_{side}": value for basis in ("raw", "split_adj")
           for side, value in (("open", 9.0), ("high", 12.0), ("low", 10.0), ("close", 11.0))}
    reasons = invalid_price_reasons(pd.DataFrame([row]))
    assert reasons == ["RAW_OHLC_ORDER:1", "SPLIT_ADJ_OHLC_ORDER:1"]


def test_nyse_calendar_full_primary_range_and_anchors():
    sessions, audit = nyse_sessions("2014-01-01", "2025-12-31")
    assert audit["verified"]
    assert len(sessions) > 3000
    assert "2018-12-05" not in set(sessions.date)
    close = pd.to_datetime(sessions.set_index("date").loc["2025-11-28", "close_at"], utc=True)
    assert close.tz_convert("America/New_York").hour == 13
