import json
from pathlib import Path

import pandas as pd
import pytest

from strategy_evaluation.atom_eda import rebuild_atom_eda_registry, run_atom_eda
from strategy_evaluation.storage import file_hash


def _fixture(tmp_path: Path):
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    (snapshot / "manifest.json").write_text(json.dumps({"universe_symbols": ["AAA", "BBB"]}), encoding="utf-8")
    pd.DataFrame({"date": pd.date_range("2020-01-01", periods=4)}).to_csv(snapshot / "sessions.csv", index=False)
    prices = pd.DataFrame([
        {"ticker": ticker, "date": date, "split_adj_close": base + offset}
        for ticker, base in (("AAA", 10), ("BBB", 20))
        for offset, date in enumerate(pd.date_range("2020-01-01", periods=4))
    ])
    prices.to_csv(snapshot / "prices.csv", index=False)
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps({
        "snapshot": str(snapshot), "snapshot_manifest_sha256": file_hash(snapshot / "manifest.json"),
        "start_date": "2020-01-01", "end_date": "2020-01-04",
        "survivorship_bias": "TEST",
    }), encoding="utf-8")
    atom_root = tmp_path / "atoms"
    sparse_run, wide_run = atom_root / "sparse", atom_root / "wide"
    sparse_run.mkdir(parents=True)
    wide_run.mkdir(parents=True)
    pd.DataFrame({"ticker": ["AAA", "BBB"], "date": ["2020-01-01", "2020-01-02"],
                  "atom": ["event", "event"], "score": [1.0, 2.0]}).to_parquet(sparse_run / "signals.parquet", index=False)
    pd.DataFrame({"ticker": ["AAA", "AAA", "BBB", "BBB"],
                  "date": ["2020-01-01", "2020-01-02"] * 2,
                  "flag": [True, False, False, True], "value": [1.0, 2.0, 3.0, None]}).to_parquet(wide_run / "wide.parquet", index=False)
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps([
        {"id": "event", "family": "basic", "storage": "signals.parquet", "run_id": "sparse", "kind": "SPARSE_EVENT_OR_SELECTION"},
        {"id": "flag", "family": "expanded", "storage": "wide.parquet", "run_id": "wide", "kind": "bool"},
        {"id": "value", "family": "expanded", "storage": "wide.parquet", "run_id": "wide", "kind": "double"},
    ]), encoding="utf-8")
    return snapshot, profile, atom_root, catalog


def test_atom_eda_writes_versioned_outputs_for_sparse_bool_and_numeric(tmp_path):
    _, profile, atom_root, catalog = _fixture(tmp_path)
    output = run_atom_eda(["event", "flag", "value"], catalog_path=catalog, profile_path=profile,
                          output_root=tmp_path / "results", horizons=(1, 2), atom_root=atom_root)
    manifest = json.loads((output / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["status"] == "COMPLETED"
    assert manifest["scope"] == "DESCRIPTIVE_EDA_AND_OVERLAPPING_FORWARD_RETURNS_NOT_A_BACKTEST"
    summary = pd.read_csv(output / "summary.csv").set_index("atom")
    assert summary.loc["event", "active_or_observed_count"] == 2
    assert summary.loc["flag", "active_or_observed_count"] == 2
    assert summary.loc["value", "non_null_count"] == 3
    forward = pd.read_csv(output / "forward_returns.csv")
    event_1 = forward[(forward.atom == "event") & (forward.horizon_sessions == 1)].iloc[0]
    assert event_1["mean_return"] == pytest.approx(((11 / 10 - 1) + (22 / 21 - 1)) / 2)
    assert (output / "analysis_report.html").exists()
    registry = pd.read_csv(output.parent / "registry.csv")
    assert registry.loc[0, "run_id"] == output.name


def test_atom_eda_rejects_unknown_atom_before_loading_data(tmp_path):
    _, profile, atom_root, catalog = _fixture(tmp_path)
    with pytest.raises(ValueError, match="Unknown atom ID or selector"):
        run_atom_eda(["missing"], catalog_path=catalog, profile_path=profile,
                     output_root=tmp_path / "results", atom_root=atom_root)


def test_atom_eda_requires_storage_selector_for_ambiguous_catalog_id(tmp_path):
    _, profile, atom_root, catalog = _fixture(tmp_path)
    rows = json.loads(catalog.read_text(encoding="utf-8"))
    rows.append({"id": "event", "family": "expanded", "storage": "wide.parquet",
                 "run_id": "wide", "kind": "bool"})
    catalog.write_text(json.dumps(rows), encoding="utf-8")
    with pytest.raises(ValueError, match="Ambiguous atom ID"):
        run_atom_eda(["event"], catalog_path=catalog, profile_path=profile,
                     output_root=tmp_path / "results", atom_root=atom_root)


def test_atom_eda_registry_rebuilds_from_manifests(tmp_path):
    root = tmp_path / "eda"
    run = root / "run-1"
    run.mkdir(parents=True)
    (run / "manifest.json").write_text(json.dumps({
        "eda_contract": "ATOM_EDA_V1", "run_id": "run-1", "status": "COMPLETED",
        "requested_atoms": ["a", "b"], "horizons_sessions": [1, 5],
    }), encoding="utf-8")
    registry = rebuild_atom_eda_registry(root)
    row = pd.read_csv(registry).iloc[0]
    assert row.run_id == "run-1"
    assert row.atom_count == 2
