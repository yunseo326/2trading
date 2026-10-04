import pandas as pd
import pytest
import json

from src.trading_signals.replay import _load_price, _price_groups
from src.trading_signals.universe_bundle import validate_signals
from src.trading_signals import universe_bundle
from src.trading_signals.replay import _hash_file


def test_consolidated_snapshot_is_cached_and_returns_isolated_frames(tmp_path, monkeypatch):
    pd.DataFrame([{"ticker": "A", "date": "2020-01-01", "value": 1},
                  {"ticker": "B", "date": "2020-01-01", "value": 2}]).to_csv(tmp_path / "prices.csv", index=False)
    _price_groups.cache_clear()
    original = pd.read_csv
    calls = []
    def read(*args, **kwargs):
        calls.append(args[0])
        return original(*args, **kwargs)
    monkeypatch.setattr(pd, "read_csv", read)
    a = _load_price(tmp_path, "A")
    a.loc[:, "value"] = 99
    assert _load_price(tmp_path, "A").value.iloc[0] == 1
    assert _load_price(tmp_path, "B").value.iloc[0] == 2
    assert len(calls) == 1
    with pytest.raises(ValueError, match="no prices"):
        _load_price(tmp_path, "MISSING")
    _price_groups.cache_clear()


def test_bundle_rejects_universe_time_and_duplicate_contamination():
    row = dict(atom="a", ticker="A", date="2020-01-01", signal_id="a:A:2020-01-01",
               available_at="2020-01-01T21:00:00Z")
    frame = pd.DataFrame([row])
    available = {"2020-01-01": "2020-01-01T16:00:00-05:00"}
    validate_signals(frame, {"A"}, "2020-01-01", "2020-01-02", available)
    with pytest.raises(ValueError, match="universe"):
        validate_signals(frame, {"B"}, "2020-01-01", "2020-01-02", available)
    with pytest.raises(ValueError, match="availability"):
        validate_signals(frame, {"A"}, "2020-01-01", "2020-01-02", {"2020-01-01": "2020-01-01T22:00:00Z"})
    with pytest.raises(ValueError, match="duplicate"):
        validate_signals(pd.concat([frame, frame]), {"A"}, "2020-01-01", "2020-01-02", available)
    with pytest.raises(ValueError, match="duplicate"):
        validate_signals(frame, {"A"}, "2020-01-01", "2020-01-02", available,
                         signal_ids_unique=False)


def test_build_indexes_three_runs_and_rejects_snapshot_mismatch(tmp_path, monkeypatch):
    monkeypatch.setattr(universe_bundle, "ROOT", tmp_path)
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    (snapshot / "manifest.json").write_text(json.dumps({"universe_symbols": ["A"], "universe_as_of_date": "2020-01-01"}))
    pd.DataFrame([dict(date="2020-01-01", close_at="2020-01-01T21:00:00Z")]).to_csv(snapshot / "sessions.csv", index=False)
    pd.DataFrame(columns=["ticker", "details"]).to_csv(snapshot / "exceptions.csv", index=False)
    snapshot_hash = _hash_file(snapshot / "manifest.json")
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps(dict(snapshot="snapshot", snapshot_manifest_sha256=snapshot_hash,
                                      expected_tickers=1, start_date="2020-01-01", end_date="2020-01-01",
                                      availability="NYSE_SESSION_CLOSE_NO_FORWARD_FILL")))
    output = tmp_path / "runs"
    output.mkdir()
    runs = {}
    for family in ("basic", "expanded", "panel"):
        run = output / family
        run.mkdir()
        manifest = dict(run_id=family, definition_hash=family, created_at="2020-01-01T21:00:00Z",
                        snapshot_manifest_sha256=snapshot_hash, start_date="2020-01-01",
                        end_date="2020-01-01", signal_rows=1, exception_rows=0)
        (run / "manifest.json").write_text(json.dumps(manifest))
        pd.DataFrame([dict(atom=family, ticker="A", date="2020-01-01", signal_id=family,
                           available_at="2020-01-01T21:00:00Z", version="v1", parameters_json="{}")]).to_parquet(run / "signals.parquet", index=False)
        pd.DataFrame(columns=["ticker", "category", "details"]).to_csv(run / "exceptions.csv", index=False)
        if family == "expanded":
            pd.DataFrame([dict(ticker="A", date="2020-01-01", condition=True)]).to_parquet(run / "external_atom_features.parquet", index=False)
        runs[family] = run
    bundle = universe_bundle.build(profile, runs, output)
    selection = json.loads((bundle / "core_input_selection.json").read_text())
    assert len(selection["atom_inputs"]) == 3
    assert selection["atom_inputs"][1]["wide"][0]["kind"] == "atom"
    assert len(pd.read_csv(output / "registry.csv")) == 3
    manifest["snapshot_manifest_sha256"] = "wrong"
    (runs["panel"] / "manifest.json").write_text(json.dumps(manifest))
    with pytest.raises(ValueError, match="mismatched snapshot"):
        universe_bundle.build(profile, runs, output)
