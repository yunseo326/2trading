import json
from datetime import date

import numpy as np
import pandas as pd

from strategy_evaluation.atom_inputs import load_sparse_atom_features, load_wide_atom_features, load_core_feature_inputs
from strategy_evaluation.combinations import FeatureCombinationStrategy, matches
from strategy_evaluation.storage import run_experiment
from src.trading_signals.external_components import compile_component_expression
from src.trading_signals.external_atomic import component_atom, single_name_parity
from tests.test_strategy_evaluation_core import definition as core_definition, engine, provider_for, write_fixture


def write_atom_run(path):
    path.mkdir()
    pd.DataFrame([
        dict(ticker="AAA", date="2026-09-08", available_at="2026-09-08T16:00:00-04:00",
             signal_id="a1", atom="alpha", version="v1", score=2.0),
        dict(ticker="AAA", date="2026-09-09", available_at="2026-09-09T16:00:00-04:00",
             signal_id="b1", atom="beta", version="v1", score=3.0),
        dict(ticker="AAA", date="2026-09-10", available_at="2026-09-10T16:00:00-04:00",
             signal_id="a2", atom="alpha", version="v1", score=4.0),
        dict(ticker="AAA", date="2026-09-10", available_at="2026-09-10T16:00:00-04:00",
             signal_id="b2", atom="beta", version="v1", score=5.0),
    ]).to_csv(path / "signals.csv", index=False)
    pd.DataFrame([
        dict(ticker="AAA", date="2026-09-08", rsi_14=25.0),
        dict(ticker="AAA", date="2026-09-09", rsi_14=45.0),
        dict(ticker="AAA", date="2026-09-10", rsi_14=20.0),
    ]).to_csv(path / "atom_features.csv", index=False)
    (path / "manifest.json").write_text(json.dumps({"run_id": "atom-test"}), encoding="utf-8")


def write_wide_atom_run(path):
    path.mkdir()
    pd.DataFrame([
        dict(ticker="AAA", date="2026-09-08", rsi_14=25.0, below_rmse2=True, channel_state="below"),
        dict(ticker="AAA", date="2026-09-09", rsi_14=45.0, below_rmse2=False, channel_state="inside"),
        dict(ticker="AAA", date="2026-09-10", rsi_14=20.0, below_rmse2=True, channel_state="below"),
    ]).to_csv(path / "atom_features.csv", index=False)
    (path / "manifest.json").write_text(json.dumps({
        "run_id": "wide-test", "feature_contract": "WIDE_TEST_V1"
    }), encoding="utf-8")


def definition(entry):
    return dict(strategy_name="atom test", strategy_code="ATOM_TEST", version="v1",
                required_lookback_sessions=1,
                parameters={"entry": entry, "max_holding_sessions": 1,
                            "feature_max_age_sessions": 0,
                            "allow_multiple_lots_per_ticker": False})


def test_single_atom_rule_is_first_class():
    assert matches({"atom": "alpha"}, {"atom::alpha": 1.0})
    assert not matches({"atom": "alpha"}, {"atom::beta": 1.0})


def test_external_component_expression_keeps_single_and_all_distinct():
    single = compile_component_expression("A1", "external__A1", "donchian_high_20")
    composite = compile_component_expression("A2", "external__A2", "roc_90 & close_above_sma_50 & rising_edge")
    assert single["entry_rule"] == {"atom": component_atom("A1", "donchian_high_20")}
    assert composite["entry_rule"] == {"all": [
        {"atom": component_atom("A2", "roc_90")},
        {"atom": component_atom("A2", "close_above_sma_50")},
        {"atom": component_atom("A2", "rising_edge")},
    ]}
    assert single["component_status"] == "IMPLEMENTED_PENDING_FULL_UNIVERSE_PARITY"


def test_all_single_name_components_recompose_preserved_entries_exactly():
    rng = np.random.default_rng(42)
    dates = pd.bdate_range("2022-01-03", periods=420)
    close = 100 * np.exp(np.cumsum(rng.normal(0.0003, 0.018, len(dates))))
    opened = close * (1 + rng.normal(0, .006, len(dates)))
    high = np.maximum(opened, close) * (1 + rng.uniform(.001, .025, len(dates)))
    low = np.minimum(opened, close) * (1 - rng.uniform(.001, .025, len(dates)))
    frame = pd.DataFrame({"open": opened, "high": high, "low": low, "close": close,
                          "volume": rng.integers(100_000, 5_000_000, len(dates))}, index=dates)
    parity = single_name_parity(frame)
    assert len(parity) == 28
    assert parity.exact_match.all(), parity[~parity.exact_match].to_dict("records")


def test_atom_adapter_and_core_support_single_and_multiple_atoms(tmp_path):
    run = tmp_path / "atom-run"
    write_atom_run(run)
    rows, audit = load_sparse_atom_features(
        {"run_path": str(run), "atoms": ["alpha", "beta"]}, tmp_path)
    assert audit["selected_signal_rows"] == 4
    assert {"atom::alpha", "atom::beta", "atom_score::alpha", "atom_score::beta"} == set(rows.feature)

    provider = provider_for(["2026-09-08", "2026-09-09", "2026-09-10"])
    single = FeatureCombinationStrategy(definition({"atom": "alpha"}), rows,
                                        provider.session_closes, ["AAA"])
    single_result = engine(provider).run(single)
    assert single_result.positions.entry_date.tolist() == [date(2026, 9, 8), date(2026, 9, 10)]

    conjunction = FeatureCombinationStrategy(
        definition({"all": [{"atom": "alpha"}, {"atom": "beta"}]}), rows,
        provider.session_closes, ["AAA"])
    conjunction_result = engine(provider).run(conjunction)
    assert conjunction_result.positions.entry_date.tolist() == [date(2026, 9, 10)]


def test_atom_adapter_rejects_unknown_atom(tmp_path):
    run = tmp_path / "atom-run"
    write_atom_run(run)
    try:
        load_sparse_atom_features({"run_path": str(run), "atoms": ["missing"]}, tmp_path)
    except ValueError as exc:
        assert "absent" in str(exc)
    else:
        raise AssertionError("unknown atom must be rejected")


def test_core_rejects_atoms_from_a_different_price_snapshot(tmp_path):
    snapshot, run = tmp_path / "snapshot", tmp_path / "atom-run"
    write_fixture(snapshot)
    write_atom_run(run)
    (run / "manifest.json").write_text(json.dumps({
        "run_id": "different-snapshot", "snapshot_manifest_sha256": "wrong-input"
    }), encoding="utf-8")
    try:
        load_core_feature_inputs({"atom_inputs": [{"run_path": str(run), "atoms": ["alpha"]}]},
                                 snapshot, tmp_path)
    except ValueError as exc:
        assert "differs from Core price snapshot" in str(exc)
    else:
        raise AssertionError("Core must not silently join different input universes")


def test_wide_atoms_preserve_numeric_boolean_and_categorical_states(tmp_path):
    run = tmp_path / "wide-run"
    write_wide_atom_run(run)
    rows, audit = load_wide_atom_features(
        {"run_path": str(run)},
        {"file": "atom_features.csv", "columns": ["rsi_14", "below_rmse2", "channel_state"]},
        tmp_path,
        {day: f"{day}T20:00:00Z" for day in ("2026-09-08", "2026-09-09", "2026-09-10")},
    )
    assert audit["encodings"]["rsi_14"] == "NUMERIC"
    assert audit["encodings"]["below_rmse2"] == "BOOLEAN_0_1"
    assert set(rows.feature) == {
        "wide::rsi_14", "wide::below_rmse2",
        "wide::channel_state==below", "wide::channel_state==inside",
    }
    provider = provider_for(["2026-09-08", "2026-09-09", "2026-09-10"])
    d = definition({"all": [
        {"feature": "wide::rsi_14", "op": "lt", "value": 30},
        {"feature": "wide::channel_state==below", "op": "eq", "value": 1},
    ]})
    result = engine(provider).run(FeatureCombinationStrategy(d, rows, provider.session_closes, ["AAA"]))
    assert result.positions.entry_date.tolist() == [date(2026, 9, 8), date(2026, 9, 10)]

    atom_rows, atom_audit = load_wide_atom_features(
        {"run_path": str(run)},
        {"file": "atom_features.csv", "columns": ["below_rmse2"], "kind": "atom"},
        tmp_path,
        {day: f"{day}T20:00:00Z" for day in ("2026-09-08", "2026-09-09", "2026-09-10")},
    )
    assert atom_audit["kind"] == "atom"
    assert atom_rows.feature.unique().tolist() == ["atom::below_rmse2"]


def test_run_experiment_consumes_atom_run_and_records_hashes(tmp_path):
    snapshot = tmp_path / "snapshot"
    atom_run = tmp_path / "atom-run"
    write_fixture(snapshot)
    write_atom_run(atom_run)
    definition = core_definition()
    definition["strategy_code"] = "SINGLE_ATOM"
    definition["experiment_id"] = "single_atom_core"
    definition["parameters"] = {
        "entry": {"all": [
            {"atom": "alpha"},
            {"feature": "wide::rsi_14", "op": "lt", "value": 30},
        ]},
        "max_holding_sessions": 1,
        "feature_max_age_sessions": 0,
        "allow_multiple_lots_per_ticker": False,
    }
    definition["atom_inputs"] = [{
        "run_path": str(atom_run),
        "atoms": ["alpha"],
        "wide": [{"file": "atom_features.csv", "columns": ["rsi_14"]}],
    }]
    folder = run_experiment(definition, snapshot, tmp_path / "experiments")
    metadata = json.loads((folder / "run_config.json").read_text(encoding="utf-8"))
    assert metadata["run_status"] == "COMPLETED"
    assert metadata["atom_inputs"][0]["run_id"] == "atom-test"
    assert len(metadata["atom_inputs"][0]["signals_sha256"]) == 64
    assert metadata["atom_inputs"][1]["wide_columns"] == ["rsi_14"]
    trades = pd.read_parquet(folder / "trades.parquet")
    assert trades.entry_date.astype(str).tolist() == ["2026-09-08", "2026-09-10"]
