from __future__ import annotations

import json

import pandas as pd

import data_fetch
import fetch_daily_prices as fetch
import universe


def test_download_quality_report_preserves_failed_ticker_and_latest_date(monkeypatch, tmp_path):
    path = tmp_path / "quality.json"
    monkeypatch.setattr(fetch, "QUALITY_REPORT", path)
    failed = [{
        "ticker": "SYK", "reason": "download_failed",
        "latest_date": "2026-09-09", "detail": "temporary outage",
    }]

    fetch.write_quality_report(pd.Timestamp("2026-09-10"), 503, failed)

    payload = json.loads(path.read_text(encoding="utf-8"))
    assert payload["complete_count"] == 502
    assert payload["issues"] == failed


def test_market_date_retries_reference_then_uses_fallback(monkeypatch):
    calls = []

    def fake_download(ticker, **kwargs):
        calls.append(ticker)
        if ticker == "QQQ":
            return pd.DataFrame({"Close": [1.0]}, index=pd.to_datetime(["2026-09-10"]))
        return pd.DataFrame()

    monkeypatch.setattr(data_fetch.yf, "download", fake_download)
    result = data_fetch.latest_market_date(attempts=2, retry_delay_seconds=0)

    assert result == pd.Timestamp("2026-09-10")
    assert calls == ["SPY", "SPY", "QQQ"]


def test_daily_usable_universe_excludes_quality_issues(monkeypatch, tmp_path):
    full = pd.DataFrame({"ticker": ["AAA", "BBB"], "name": ["A", "B"]})
    monkeypatch.setattr(universe, "load_sp500_universe", lambda **kwargs: full)
    quality_path = tmp_path / "quality.json"
    quality_path.write_text(json.dumps({
        "expected_market_date": "2026-09-10",
        "issues": [{"ticker": "BBB", "reason": "download_failed"}],
    }), encoding="utf-8")

    usable, quality = universe.load_daily_usable_universe(quality_path=quality_path)

    assert usable.ticker.tolist() == ["AAA"]
    assert quality["issues"][0]["ticker"] == "BBB"
