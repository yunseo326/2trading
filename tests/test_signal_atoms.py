from __future__ import annotations

import numpy as np
import pandas as pd

from src.trading_signals.atoms import collect_signal_atoms
from src.trading_signals.replay import build_overlap_summary


def _prices(n: int = 45) -> pd.DataFrame:
    dates = pd.bdate_range("2020-01-01", periods=n)
    close = np.linspace(100.0, 110.0, n)
    frame = pd.DataFrame({
        "date": dates,
        "split_adj_open": close - 0.2,
        "split_adj_high": close + 1.0,
        "split_adj_low": close - 1.0,
        "split_adj_close": close,
        "volume": 1_000_000,
    })
    return frame


def _available(frame: pd.DataFrame) -> pd.Series:
    dates = pd.to_datetime(frame.date)
    return pd.Series([f"{day.date()}T16:00:00-05:00" for day in dates], index=dates)


def test_donchian_is_prior_twenty_day_high_and_signal_ids_are_unique():
    frame = _prices()
    frame.loc[30, "split_adj_close"] = frame.loc[:29, "split_adj_high"].max() + 2.0
    result = collect_signal_atoms("AAA", frame, _available(frame), ["donchian20_breakout"])
    row = result[result.date.eq(pd.Timestamp(frame.loc[30, "date"]).date().isoformat())].iloc[0]
    assert row.reference_value == frame.loc[10:29, "split_adj_high"].max()
    assert result.signal_id.is_unique


def test_nr7_uses_previous_completed_range_window():
    frame = _prices()
    frame.loc[20:26, "split_adj_high"] = frame.loc[20:26, "split_adj_close"] + 2.0
    frame.loc[20:26, "split_adj_low"] = frame.loc[20:26, "split_adj_close"] - 2.0
    frame.loc[26, "split_adj_high"] = frame.loc[26, "split_adj_close"] + 0.1
    frame.loc[26, "split_adj_low"] = frame.loc[26, "split_adj_close"] - 0.1
    frame.loc[27, "split_adj_close"] = frame.loc[26, "split_adj_high"] + 1.0
    result = collect_signal_atoms("AAA", frame, _available(frame), ["s13_nr7_breakout"])
    assert pd.Timestamp(frame.loc[27, "date"]).date().isoformat() in set(result.date)


def test_future_changes_do_not_change_past_bollinger_atoms():
    frame = _prices(80)
    frame.loc[35, "split_adj_close"] *= 0.80
    full = collect_signal_atoms("AAA", frame, _available(frame), ["bollinger_lower_break"])
    changed = frame.copy()
    for column in ("split_adj_open", "split_adj_high", "split_adj_low", "split_adj_close"):
        changed.loc[60:, column] *= 5.0
    altered = collect_signal_atoms("AAA", changed, _available(changed), ["bollinger_lower_break"])
    cutoff = pd.Timestamp(frame.loc[59, "date"]).date().isoformat()
    assert full[full.date <= cutoff].signal_id.tolist() == altered[altered.date <= cutoff].signal_id.tolist()


def test_overlap_summary_joins_only_same_ticker_and_date():
    signals = pd.DataFrame([
        {"atom": "a", "ticker": "AAA", "date": "2020-01-01"},
        {"atom": "a", "ticker": "BBB", "date": "2020-01-01"},
        {"atom": "b", "ticker": "AAA", "date": "2020-01-01"},
        {"atom": "b", "ticker": "AAA", "date": "2020-01-02"},
    ])
    row = build_overlap_summary(signals).iloc[0]
    assert row.overlap_count == 1
    assert row.left_overlap_pct == 50.0
    assert row.right_overlap_pct == 50.0
