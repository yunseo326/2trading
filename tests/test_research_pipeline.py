import json
from pathlib import Path

import pandas as pd
import pytest

from strategy_evaluation.analysis import analyze_run
import strategy_evaluation.pipeline as pipeline
from src.trading_signals.atoms import ATOM_PARAMETERS, ATOM_VERSIONS


def _write_atom_run(root: Path, *, snapshot="snap", code="code", parameters=None):
    run = root / "run-1"
    run.mkdir(parents=True)
    atom = "donchian20_breakout"
    (run / "signals.parquet").write_bytes(b"required-file")
    (run / "manifest.json").write_text(json.dumps({
        "run_id": run.name, "snapshot_manifest_sha256": snapshot,
        "start_date": "2020-01-01", "end_date": "2020-12-31", "atoms": [atom],
        "atom_versions": {atom: ATOM_VERSIONS[atom]},
        "parameters": {atom: parameters or ATOM_PARAMETERS[atom]},
    }), encoding="utf-8")
    (run / "pipeline_provenance.json").write_text(json.dumps({
        "generation_status": "SUCCESS", "generator_code_hashes": {"generator": code},
        "output_hashes": {"signals.parquet": pipeline.file_hash(run / "signals.parquet")},
    }), encoding="utf-8")
    return run


def test_exact_atom_reuse_rejects_snapshot_parameter_and_code_mismatch(tmp_path, monkeypatch):
    atom = "donchian20_breakout"
    root = tmp_path / "atoms"
    run = _write_atom_run(root)
    catalog = {("basic", atom): {"family": "basic", "id": atom, "storage": "signals.parquet"}}
    profile = {"snapshot_manifest_sha256": "snap", "start_date": "2020-01-01", "end_date": "2020-12-31"}
    monkeypatch.setattr(pipeline, "_generator_hashes", lambda family: {"generator": "code"})
    assert pipeline.find_exact_atom_run("basic", [atom], profile, catalog, root) == run.resolve()
    changed = dict(profile, snapshot_manifest_sha256="different")
    assert pipeline.find_exact_atom_run("basic", [atom], changed, catalog, root) is None
    changed = dict(profile, end_date="2021-01-01")
    assert pipeline.find_exact_atom_run("basic", [atom], changed, catalog, root) is None
    monkeypatch.setattr(pipeline, "_generator_hashes", lambda family: {"generator": "changed"})
    assert pipeline.find_exact_atom_run("basic", [atom], profile, catalog, root) is None
    monkeypatch.setattr(pipeline, "_generator_hashes", lambda family: {"generator": "code"})
    manifest = json.loads((run / "manifest.json").read_text())
    manifest["parameters"][atom] = {"lookback": 99}
    (run / "manifest.json").write_text(json.dumps(manifest), encoding="utf-8")
    assert pipeline.find_exact_atom_run("basic", [atom], profile, catalog, root) is None


def _write_core_run(path: Path, run_id: str, snapshot: str, cost: float, returns):
    path.mkdir(parents=True)
    trades = pd.DataFrame({
        "status": ["COMPLETED"] * len(returns), "trade_return": returns,
        "gross_trade_return": [value + cost for value in returns],
        "transaction_cost_return": [-cost] * len(returns),
        "holding_days": [2, 4][:len(returns)],
        "holding_day_return": [value / days for value, days in zip(returns, [2, 4])],
    })
    trades.to_parquet(path / "trades.parquet", index=False)
    (path / "run_config.json").write_text(json.dumps({
        "run_id": run_id, "run_status": "COMPLETED", "snapshot_id": snapshot,
        "effective_backtest": {"start_date": "2020-01-01", "end_date": "2020-12-31",
                               "execution_model": "SAME_DAY_CLOSE_RESEARCH_ONLY",
                               "round_trip_cost_rate": cost},
    }), encoding="utf-8")
    pd.DataFrame([{"trade_count": len(returns), "mean_trade_return": sum(returns) / len(returns)}]).to_csv(
        path / "scorecard.csv", index=False)


def test_analysis_recomputes_trade_holding_metrics_and_marks_non_comparable(tmp_path):
    current, baseline = tmp_path / "current", tmp_path / "baseline"
    _write_core_run(current, "current", "snapshot-a", .002, [.10, -.02])
    _write_core_run(baseline, "baseline", "snapshot-b", .001, [.04, .02])
    summary = analyze_run(current, tmp_path / "analysis", baseline)
    assert summary["metrics"]["mean_trade_return"] == pytest.approx(.04)
    assert summary["metrics"]["mean_holding_day_return"] == pytest.approx(.0225)
    assert summary["comparison_status"] == "NON_COMPARABLE"
    assert set(summary["non_comparable_reasons"]) == {"snapshot_id", "round_trip_cost_rate"}
    comparison = pd.read_csv(tmp_path / "analysis" / "comparison.csv")
    assert set(comparison.comparison_status) == {"NON_COMPARABLE"}


def test_pipeline_atom_inputs_omit_empty_sparse_allow_list(tmp_path, monkeypatch):
    run = tmp_path / "expanded-run"
    run.mkdir()
    monkeypatch.setattr(pipeline, "ROOT", tmp_path)
    catalog = [
        {"id": "wide_a", "family": "expanded", "storage": "external_atom_features.parquet"},
        {"id": "wide_b", "family": "expanded", "storage": "external_atom_features.parquet"},
    ]

    result = pipeline._atom_inputs(
        {"expanded": run},
        {"expanded": ["wide_a", "wide_b"]},
        catalog,
    )

    assert len(result) == 1
    assert "atoms" not in result[0]
    assert result[0]["wide"] == [{
        "file": "external_atom_features.parquet",
        "columns": ["wide_a", "wide_b"],
        "kind": "atom",
    }]


def test_generation_failure_preserves_manifest_and_does_not_start_backtest(tmp_path, monkeypatch):
    snapshot = tmp_path / "snapshot"
    snapshot.mkdir()
    snapshot_manifest = {"universe_symbols": ["AAA"]}
    (snapshot / "manifest.json").write_text(json.dumps(snapshot_manifest), encoding="utf-8")
    digest = pipeline.file_hash(snapshot / "manifest.json")
    profile = tmp_path / "profile.json"
    profile.write_text(json.dumps({
        "snapshot": str(snapshot), "snapshot_manifest_sha256": digest, "expected_tickers": 1,
        "start_date": "2020-01-01", "end_date": "2020-12-31",
    }), encoding="utf-8")
    strategy = tmp_path / "strategy.json"
    strategy.write_text("{}", encoding="utf-8")
    output = tmp_path / "pipeline-runs"
    request = tmp_path / "pipeline.json"
    request.write_text(json.dumps({
        "pipeline_id": "failure-case", "snapshot_profile": str(profile),
        "atom_requirements": [{"id": "donchian20_breakout", "family": "basic"}],
        "strategy_definition": str(strategy), "analysis": {"mode": "self"},
        "output_root": str(output),
    }), encoding="utf-8")
    catalog = [{"id": "donchian20_breakout", "family": "basic", "storage": "signals.parquet"}]
    monkeypatch.setattr(pipeline, "_load_catalog", lambda: catalog)
    monkeypatch.setattr(pipeline, "find_exact_atom_run", lambda *args, **kwargs: None)
    monkeypatch.setattr(pipeline, "rebuild_pipeline_registry", lambda *args, **kwargs: tmp_path / "registry.csv")
    called = []
    def fail_generator(*args):
        raise FileNotFoundError("source unavailable")
    with pytest.raises(FileNotFoundError, match="source unavailable"):
        pipeline.run_pipeline(request, generator=fail_generator,
                              backtest_runner=lambda *args: called.append(True))
    manifest_path = next(output.glob("*/pipeline_manifest.json"))
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    assert manifest["final_status"] == "DATA_BLOCKED"
    assert manifest["stages"]["backtest"]["status"] == "PENDING"
    assert called == []
