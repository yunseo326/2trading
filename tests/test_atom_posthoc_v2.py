import json
from pathlib import Path

import numpy as np
import pandas as pd

from strategy_evaluation.atom_posthoc_v2 import (
    CONTRACT, _compare_v1, _native_frame, load_mapping, validate_mapping, verify_run,
)
from strategy_evaluation.atom_posthoc import _rule_search
from strategy_evaluation.storage import file_hash
from strategy_evaluation.atom_posthoc_v2_native import external_native_panel
from tools.build_atom_posthoc_v2_mapping import build


ROOT = Path(__file__).resolve().parent.parent


def test_real_mapping_has_exact_175_selectors_and_matches_builder():
    stored = load_mapping(ROOT / "experiments/profiles/atom_posthoc_feature_map_v2.json")
    generated = build()
    assert stored == generated
    selectors = [item["selector"] for item in stored["mappings"]]
    assert len(selectors) == len(set(selectors)) == 175
    assert all(item["confidence"] in {"HIGH", "MEDIUM", "MAPPING_BLOCKED"} for item in stored["mappings"])
    external = [item for item in stored["mappings"] if item["source_storage"] == "external_atom_features.parquet"]
    assert len(external) == 58  # one external selector is among V1's six explicit native profiles
    assert all(item["confidence"] == "MEDIUM" for item in external)
    assert all(any(feature["source_type"] == "RECOMPUTED_COLUMN" for feature in item["features"])
               for item in external)


def test_real_mapping_sources_columns_and_hashes_are_valid():
    profile = json.loads((ROOT / "experiments/profiles/atom_posthoc_v2.json").read_text(encoding="utf-8"))
    mapping = load_mapping(profile["mapping_registry"])
    assert validate_mapping(mapping, profile["atoms"], (ROOT / profile["atom_root"]).resolve()) == []


def test_native_direct_reuse_normalization_and_future_invariance(tmp_path):
    atom_root = tmp_path / "atoms"; run = atom_root / "r1"; run.mkdir(parents=True)
    dates = pd.to_datetime(["2020-01-02", "2020-01-03"])
    source = pd.DataFrame({"ticker": ["A", "A"], "date": dates,
                           "state": [1.0, 9.0], "level": [90.0, 999.0], "close": [100.0, 1000.0]})
    path = run / "wide.parquet"; source.to_parquet(path, index=False)
    mapping = {"selector": "state", "source_run_id": "r1", "source_storage": "wide.parquet",
               "source_sha256": file_hash(path), "confidence": "HIGH", "evidence": "stored",
               "causal_basis": "same-day close", "available_at": "NYSE_SESSION_CLOSE_NO_FORWARD_FILL",
               "features": [
                   {"name": "native_value", "source_type": "ATOM_VALUE", "source_column": "state", "transform": "numeric"},
                   {"name": "native_level_distance", "source_type": "WIDE_COLUMN", "source_column": "level", "transform": "relative_to_close"},
               ]}
    events = pd.DataFrame({"ticker": ["A"], "date": [dates[0]], "value": [1.0]})
    first, lineage = _native_frame(mapping, events, atom_root)
    assert first.native_value.iloc[0] == 1.0
    assert np.isclose(first.native_level_distance.iloc[0], -0.1, rtol=0, atol=1e-15)
    source.loc[1, ["state", "level", "close"]] = [9999, 1, 1]
    source.to_parquet(path, index=False)
    second, _ = _native_frame(mapping, events, atom_root)
    pd.testing.assert_frame_equal(first, second)
    assert lineage[0]["confidence"] == "HIGH"


def test_blocked_mapping_requires_code_and_reason(tmp_path):
    payload = {"contract": "ATOM_POSTHOC_FEATURE_MAP_V2", "mappings": [{
        "selector": "x", "confidence": "MAPPING_BLOCKED", "failure_code": None,
        "failure_reason": None, "features": [], "source_run_id": "none", "source_storage": "none",
    }]}
    issues = validate_mapping(payload, ["x"], tmp_path)
    assert any("lacks reason" in item for item in issues)


def test_categorical_native_feature_uses_equality_predicates(tmp_path):
    atom_root = tmp_path / "atoms"; run = atom_root / "r1"; run.mkdir(parents=True)
    dates = pd.date_range("2020-01-02", periods=60, freq="D")
    source = pd.DataFrame({"ticker": ["A"] * 60, "date": dates,
                           "quarter": ([1, 2, 3, 4] * 15)})
    source.to_parquet(run / "wide.parquet", index=False)
    mapping = {"selector": "quarter", "source_run_id": "r1", "source_storage": "wide.parquet",
               "source_sha256": file_hash(run / "wide.parquet"), "confidence": "HIGH",
               "evidence": "stored", "causal_basis": "calendar", "available_at": "SESSION_CLOSE",
               "features": [{"name": "native_value", "source_type": "ATOM_VALUE",
                             "source_column": "quarter", "transform": "categorical"}]}
    events = source.rename(columns={"quarter": "value"})
    native, _ = _native_frame(mapping, events, atom_root)
    assert native.native_value.dtype == object
    frame = native.assign(atom_value=events.value, raw_return=np.linspace(-.1, .1, 60))
    audit, _, _ = _rule_search(frame, ["atom_value", "native_value"], "DERIVED_STATE_NUMERIC", 2, 20)
    assert audit
    assert any(any(p["feature"] == "native_value" and p["op"] in {"==", "!="}
                   for p in row["predicates"]) for row in audit)


def test_sparse_infinite_native_values_can_be_normalized_for_search():
    values = pd.Series([1.0, np.inf, -np.inf, 2.0])
    normalized = pd.to_numeric(values, errors="coerce").replace([np.inf, -np.inf], np.nan)
    edges = sorted(set(normalized.dropna().quantile([0, .5, 1]).tolist()))
    bins = pd.cut(normalized, edges, include_lowest=True, duplicates="drop")
    assert bins.notna().sum() == 2


def test_all_missing_numeric_feature_has_no_invalid_bin_edges():
    numeric = pd.Series([np.nan, np.inf, -np.inf]).replace([np.inf, -np.inf], np.nan)
    raw_edges = numeric.dropna().quantile([0, .5, 1]).tolist()
    edges = sorted({float(x) for x in raw_edges if pd.notna(x) and np.isfinite(float(x))})
    bins = pd.Series("ALL", index=numeric.index) if len(edges) <= 1 else pd.cut(numeric, edges)
    assert not edges
    assert bins.eq("ALL").all()


def test_boolean_native_feature_is_categorical_for_rule_search(tmp_path):
    atom_root = tmp_path / "atoms"; run = atom_root / "r1"; run.mkdir(parents=True)
    dates = pd.date_range("2020-01-02", periods=60, freq="D")
    source = pd.DataFrame({"ticker": ["A"] * 60, "date": dates,
                           "flag": ([True, False] * 30)})
    source.to_parquet(run / "wide.parquet", index=False)
    mapping = {"selector": "flag", "source_run_id": "r1", "source_storage": "wide.parquet",
               "source_sha256": file_hash(run / "wide.parquet"), "confidence": "HIGH",
               "evidence": "stored", "causal_basis": "same-day", "available_at": "SESSION_CLOSE",
               "features": [{"name": "native_flag", "source_type": "ATOM_VALUE",
                             "source_column": "flag", "transform": "boolean"}]}
    events = source.rename(columns={"flag": "value"})
    native, _ = _native_frame(mapping, events, atom_root)
    assert native.native_flag.dtype == object
    frame = native.assign(raw_return=np.linspace(-.1, .1, 60))
    audit, _, _ = _rule_search(frame, ["native_flag"], "SPARSE_EVENT", 2, 20)
    assert audit
    assert all(p["op"] in {"==", "!="} for row in audit for p in row["predicates"])


def test_external_recomputation_parity_and_future_invariance():
    dates = pd.date_range("2020-01-01", periods=300, freq="B")
    close = 100 + np.linspace(0, 20, len(dates)) + np.sin(np.arange(len(dates)) / 7)
    prices = pd.DataFrame({"ticker": "A", "date": dates,
                           "split_adj_open": close * .99, "split_adj_high": close * 1.01,
                           "split_adj_low": close * .98, "split_adj_close": close,
                           "volume": 1_000_000 + (np.arange(len(dates)) % 25) * 100_000})
    atoms = {"external_component__S1_gap_and_go__rvol20_2x",
             "external_component__S22_rsi_adx_ibs__rising_edge"}
    first = external_native_panel(prices, atoms)
    expected_rvol = prices.volume.iloc[100] / prices.volume.iloc[80:100].mean()
    assert np.isclose(first.rvol20.iloc[100], expected_rvol)
    assert set(atoms).issubset(first.columns)
    changed = prices.copy()
    changed.loc[changed.index[-1], ["split_adj_open", "split_adj_high", "split_adj_low", "split_adj_close", "volume"]] *= 10
    second = external_native_panel(changed, atoms)
    pd.testing.assert_frame_equal(first.iloc[:-1].reset_index(drop=True), second.iloc[:-1].reset_index(drop=True))


def test_v1_comparison_checks_population_and_outcomes(tmp_path):
    baseline = tmp_path / "v1"; baseline.mkdir()
    row = {"atom": "x", "horizon_sessions": 1}
    for field in ("source_occurrence_count", "evaluable_count", "end_of_period_missing_count",
                  "price_missing_count", "spy_missing_count"):
        row[field] = 10
    for field in ("mean_return", "median_return", "positive_rate", "p10_return", "p90_return",
                  "cvar10_return", "mean_spy_excess_return", "mean_universe_excess_return", "mean_mae", "mean_mfe"):
        row[field] = 0.1
    pd.DataFrame([row]).to_csv(baseline / "summary.csv", index=False)
    current = pd.DataFrame([row])
    assert _compare_v1(current, baseline).population_contract_match.all()
    current.loc[0, "mean_return"] = 0.2
    compared = _compare_v1(current, baseline)
    assert not compared.population_contract_match.iloc[0]
    assert "mean_return" in compared.mismatch_fields.iloc[0]


def test_verify_running_is_not_ready(tmp_path):
    run = tmp_path / "run"; run.mkdir()
    (run / "manifest.json").write_text(json.dumps({"posthoc_contract": CONTRACT, "run_id": "x", "status": "RUNNING"}), encoding="utf-8")
    assert verify_run(run)["verification_status"] == "NOT_READY"
