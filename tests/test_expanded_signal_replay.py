from __future__ import annotations

import numpy as np
import pandas as pd

from src.trading_signals.expanded_replay import _feature_frame, _panel_signals, _sparse_priority_signals
from src.trading_signals.primitives.patterns import rmse_support_reentry_events


def _feature_rows(states: list[str], closes: list[float]) -> pd.DataFrame:
    dates = pd.bdate_range("2024-01-02", periods=len(states))
    frame = pd.DataFrame({
        "ticker": "AAA",
        "date": dates,
        "close": closes,
        "trendbreak_up": False,
        "trendbreak_down": False,
        "multiple_low_retouch_ols": False,
        "multiple_low_retouch_robust": False,
    })
    for family in ("rmse", "atr"):
        for key in ("1_5", "2_0"):
            frame[f"channel_{family}_{key}_state"] = "inside"
            frame[f"channel_{family}_{key}_lower"] = 100.0
            frame[f"channel_{family}_{key}_upper"] = 120.0
    frame["channel_rmse_1_5_state"] = states
    return frame


def test_rmse_touch_is_a_bounded_lower_transition_atom():
    features = _feature_rows(["inside", "below", "below", "inside", "below"],
                             [110.0, 95.0, 94.0, 105.0, 80.0])
    available = {d.date().isoformat(): f"{d.date()}T16:00:00-05:00" for d in features.date}
    signals = _sparse_priority_signals(features, available)
    touches = signals[signals.atom.eq("rmse_1_5_below_touch")]
    assert touches.date.tolist() == [features.date.iloc[1].date().isoformat()]
    assert touches.signal_id.is_unique


def test_panel_signal_ids_are_unique():
    dates = pd.bdate_range("2020-01-02", periods=280)
    parts = []
    for number, ticker in enumerate(("AAA", "BBB", "CCC"), start=1):
        close = np.linspace(100.0, 100.0 + number * 40.0, len(dates))
        parts.append(pd.DataFrame({"ticker": ticker, "date": dates,
                                   "close": close, "high": close * 1.07}))
    features = pd.concat(parts, ignore_index=True)
    available = {d.date().isoformat(): f"{d.date()}T16:00:00-05:00" for d in dates}
    signals = _panel_signals(features, available)
    assert signals.signal_id.is_unique
    assert set(signals.atom).issubset({
        "external__A3_cross_sectional_momentum", "external__C3_low_volatility",
        "external__S23_momentum_12_1", "external__S24_week52_high_proximity",
    })


def test_short_history_keeps_channel_schema_unavailable():
    dates = pd.bdate_range("2025-01-02", periods=40)
    close = np.linspace(100.0, 110.0, len(dates))
    raw = pd.DataFrame({"date": dates, "split_adj_open": close - 0.5,
                        "split_adj_high": close + 1.0, "split_adj_low": close - 1.0,
                        "split_adj_close": close, "volume": 1_000_000})
    features = _feature_frame("NEW", raw, [])
    channel_columns = [c for c in features if c.startswith("channel_") and c.endswith("_state")]
    assert len(channel_columns) == 4
    assert all(features[c].eq("unavailable").all() for c in channel_columns)


def test_rmse_support_reentry_freezes_anchor_and_respects_wait_window():
    close = pd.Series([110, 94, 93, 101, 100, 100, 100, 100, 100, 100, 100, 100], dtype=float)
    low = pd.Series([109, 93, 92, 99, 99, 99, 99, 99, 99, 99, 99, 98], dtype=float)
    state = pd.Series(["inside", "below", "below", "inside", "inside", "inside",
                       "inside", "inside", "inside", "inside", "inside", "inside"])
    # The later support changes, but the break-day value (100) remains the anchor.
    support = pd.Series([100, 100, 80, 80, 80, 80, 80, 80, 80, 80, 80, 80], dtype=float)

    wait5 = rmse_support_reentry_events(close, low, state, support, 5)
    assert wait5.signal.tolist() == [False, False, False, True] + [False] * 8
    assert wait5.anchor_support.iloc[3] == 100
    assert wait5.wait_sessions.iloc[3] == 2

    late_close = close.copy()
    late_close.iloc[3:11] = 99
    wait5_late = rmse_support_reentry_events(late_close, low, state, support, 5)
    wait20_late = rmse_support_reentry_events(late_close, low, state, support, 20)
    assert not wait5_late.signal.any()
    assert wait20_late.signal.iloc[11]
    assert wait20_late.wait_sessions.iloc[11] == 10


def test_rmse_support_reentry_is_prefix_invariant():
    close = pd.Series([110, 94, 93, 101, 105, 90, 102], dtype=float)
    low = close - 1
    state = pd.Series(["inside", "below", "below", "inside", "inside", "inside", "inside"])
    support = pd.Series([100] * len(close), dtype=float)
    full = rmse_support_reentry_events(close, low, state, support, 20)
    prefix = rmse_support_reentry_events(close.iloc[:4], low.iloc[:4], state.iloc[:4], support.iloc[:4], 20)
    pd.testing.assert_frame_equal(full.iloc[:4].reset_index(drop=True), prefix.reset_index(drop=True))
