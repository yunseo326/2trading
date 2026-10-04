import json

import pandas as pd
import pytest

from daily_one_click import validate_channel_snapshot, validate_price_completeness


KEYS = ["ticker", "event_date", "side", "channel", "mult", "bar_idx"]


def _write_snapshot(tmp_path, trade_event_date="2024-01-02"):
    events = pd.DataFrame({
        "ticker": ["AAA", "BBB"], "date": pd.to_datetime(["2024-01-02", "2024-01-03"]),
        "side": ["below", "above"], "channel": ["rmse", "atr"], "mult": [2.0, 1.5],
        "bar_idx": [10, 11], "source": ["channel", "channel"],
        "fit_mode": ["rolling", "rolling"],
    })
    events_path = tmp_path / "events.parquet";events.to_parquet(events_path)
    below = pd.DataFrame({
        "ticker": ["AAA"], "event_date": [trade_event_date], "side": ["below"],
        "channel": ["rmse"], "mult": [2.0], "bar_idx": [10],
        "bar_idx_mismatch": [False], "close_mismatch_pct": [0.0],
    })
    above = pd.DataFrame({
        "ticker": ["BBB"], "event_date": ["2024-01-03"], "side": ["above"],
        "channel": ["atr"], "mult": [1.5], "bar_idx": [11],
        "bar_idx_mismatch": [False], "close_mismatch_pct": [0.0],
    })
    for side, frame in (("below", below), ("above", above)):
        frame.to_csv(tmp_path / f"channel_daily_backtest_{side}.csv", index=False)
        (tmp_path / f"channel_daily_backtest_{side}_skipped.csv").write_text("", encoding="utf-8")
    return events_path


def test_daily_snapshot_accepts_exact_one_to_one_chain(tmp_path):
    events_path = _write_snapshot(tmp_path)
    validate_channel_snapshot(events_path, results_dir=tmp_path)


def test_daily_snapshot_rejects_old_event_output(tmp_path):
    events_path = _write_snapshot(tmp_path, trade_event_date="2023-12-29")
    with pytest.raises(SystemExit, match="missing=1, unknown=1"):
        validate_channel_snapshot(events_path, results_dir=tmp_path)


def test_price_completeness_allows_and_reports_small_stale_subset(tmp_path):
    cache = tmp_path / "prices";cache.mkdir()
    for ticker, latest in (("AAA", "2026-09-10"), ("BBB", "2026-09-09")):
        pd.DataFrame({"Close": [1.0]}, index=pd.to_datetime([latest])).to_parquet(
            cache / f"{ticker}_1d_10y.parquet"
        )
    report = tmp_path / "quality.json"

    result = validate_price_completeness(
        "2026-09-10", tickers=["AAA", "BBB"], cache_dir=cache,
        report_path=report, max_incomplete_ratio=.5,
    )

    payload = json.loads(report.read_text(encoding="utf-8"))
    assert result["status"] == "partial"
    assert payload["complete_count"] == 1
    assert payload["issues"] == [
        {"ticker": "BBB", "reason": "stale", "latest_date": "2026-09-09"}
    ]


def test_price_completeness_stops_on_broad_outage(tmp_path):
    cache = tmp_path / "prices";cache.mkdir()
    pd.DataFrame({"Close": [1.0]}, index=pd.to_datetime(["2026-09-09"])).to_parquet(
        cache / "AAA_1d_10y.parquet"
    )

    with pytest.raises(SystemExit, match="incomplete>5%"):
        validate_price_completeness(
            "2026-09-10", tickers=["AAA", "BBB"], cache_dir=cache,
            report_path=tmp_path / "quality.json",
        )
