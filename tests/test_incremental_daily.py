from __future__ import annotations

import json
from datetime import date
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest

import daily_one_click as daily
import features.fundamentals as fundamentals
from config import ML_REGRESSION_CONFIG
from events.channel import build_series_from_ohlcv, scan_channel_events


def _prices(n=620):
    rng = np.random.default_rng(326)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0004, 0.018, n)))
    close[410:414] *= 1.18
    return pd.DataFrame(
        {
            "Open": close * 0.998,
            "High": close * 1.012,
            "Low": close * 0.988,
            "Close": close,
            "Volume": np.full(n, 1_000_000),
        },
        index=pd.bdate_range("2024-01-02", periods=n),
    )


def test_incremental_channel_tail_matches_full_fixed_anchor_grid():
    prices = _prices()
    start = len(prices) - 80
    full = build_series_from_ohlcv(
        "TEST", prices, "1d", fit_mode="rolling", ml_cfg=ML_REGRESSION_CONFIG,
        window=250, refit_every=21,
    )
    incremental = build_series_from_ohlcv(
        "TEST", prices, "1d", fit_mode="rolling", ml_cfg=ML_REGRESSION_CONFIG,
        window=250, refit_every=21, start_idx=start - 1,
    )
    assert full is not None and incremental is not None
    np.testing.assert_allclose(full.trend_log[start - 1 :], incremental.trend_log[start - 1 :], equal_nan=True)
    np.testing.assert_allclose(full.rmse[start - 1 :], incremental.rmse[start - 1 :], equal_nan=True)
    np.testing.assert_allclose(full.atr[start - 1 :], incremental.atr[start - 1 :], equal_nan=True)

    full_events = scan_channel_events(full, 60, 10.0, (5, 10, 20, 60))
    incremental_events = scan_channel_events(
        incremental, 60, 10.0, (5, 10, 20, 60), start_idx=start,
    )
    expected = [row for row in full_events if row["bar_idx"] >= start]
    assert incremental_events == expected


def test_same_market_session_is_noop(monkeypatch, tmp_path):
    monkeypatch.setattr(daily, "latest_market_date", lambda: pd.Timestamp("2026-09-04"))
    monkeypatch.setattr(
        daily,
        "read_or_bootstrap_state",
        lambda: {"last_market_session": "2026-09-04"},
    )
    state_path = tmp_path / "state.json"
    state_path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(daily, "STATE_PATH", state_path)
    monkeypatch.setattr(daily, "run", lambda *args: (_ for _ in ()).throw(AssertionError(args)))
    daily.run_incremental()


def test_weekend_after_friday_is_noop(monkeypatch, tmp_path):
    monkeypatch.setattr(daily, "latest_market_date", lambda: pd.Timestamp("2026-09-04"))
    monkeypatch.setattr(
        daily,
        "read_or_bootstrap_state",
        lambda: {"last_market_session": "2026-09-04"},
    )
    state_path = tmp_path / "state.json"
    state_path.write_text("{}", encoding="utf-8")
    monkeypatch.setattr(daily, "STATE_PATH", state_path)
    monkeypatch.setattr(daily, "publish_dashboard", lambda: (_ for _ in ()).throw(AssertionError()))
    daily.run_incremental()


def test_publish_rebuilds_recommendations_before_daily_dashboard(monkeypatch):
    calls = []
    monkeypatch.setattr(daily, "run", lambda *args: calls.append(args))
    monkeypatch.setattr(daily, "validate_recommendations", lambda: calls.append(("validate_recommendations",)))
    monkeypatch.setattr(daily, "validate_dashboard", lambda *args: calls.append(("validate_dashboard", *args)))
    monkeypatch.setattr(
        daily.subprocess,
        "run",
        lambda *args, **kwargs: SimpleNamespace(stdout=""),
    )

    daily.publish_dashboard()

    assert calls[0] == ("build_best5_recommendation_manager.py",)
    assert calls[1] == ("validate_recommendations",)
    assert calls[2] == ("build_daily_best5_dashboard.py",)
    assert calls[3] == ("validate_dashboard", None)
    assert calls[4][0:5] == (
        "publish_report.py",
        "--html",
        "reports/best5_recommendation_manager.html",
        "--slug",
        "best5-recommendation-manager",
    )
    assert calls[5][0:5] == (
        "publish_report.py",
        "--html",
        "reports/best5-daily-dashboard.html",
        "--slug",
        "best5-daily-dashboard",
    )


def test_earnings_outage_does_not_replace_good_snapshot(monkeypatch, tmp_path):
    cache_dir = tmp_path / "earnings"
    cache_dir.mkdir()
    snapshot = cache_dir / f"earnings_{date.today().isoformat()}.json"
    original = {"AAA": ["2026-08-01"], "BBB": ["2026-08-02"]}
    snapshot.write_text(json.dumps(original), encoding="utf-8")
    monkeypatch.setattr(fundamentals, "CACHE_DIR", cache_dir)
    monkeypatch.setattr(fundamentals, "fetch_earnings_dates", lambda ticker: [])

    with pytest.raises(RuntimeError, match="snapshot rejected"):
        fundamentals.load_earnings_dates(["AAA", "BBB"], max_age_days=-1)

    assert json.loads(snapshot.read_text(encoding="utf-8")) == original
