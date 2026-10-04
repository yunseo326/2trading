"""Validate and index atom runs sharing the immutable Core universe contract."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import json
from pathlib import Path

import pandas as pd
import pyarrow.compute as pc
import pyarrow.parquet as pq

from .atoms import ATOM_PARAMETERS
from .external_components import compile_external_definitions
from .expanded_replay import COMPONENTS
from .replay import ROOT, _hash_file, _update_signal_registry


def validate_signals(frame, symbols, start, end, available, *, signal_ids_unique=True):
    if frame.duplicated(["atom", "ticker", "date"]).any() or not signal_ids_unique:
        raise ValueError("duplicate atomic signal keys")
    if not set(frame.ticker).issubset(symbols):
        raise ValueError("signals outside selected universe")
    if not frame.date.between(start, end).all():
        raise ValueError("signals outside selected interval")
    expected = frame.date.map(available)
    if expected.isna().any() or not pd.to_datetime(frame.available_at, utc=True).equals(
            pd.to_datetime(expected, utc=True).rename("available_at")):
        raise ValueError("signal availability differs from snapshot close")


def build(profile_path: Path, runs: dict[str, Path], output_root: Path) -> Path:
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    snapshot = ROOT / profile["snapshot"]
    snapshot_hash = _hash_file(snapshot / "manifest.json")
    if snapshot_hash != profile["snapshot_manifest_sha256"]:
        raise ValueError("profile snapshot hash mismatch")
    source = json.loads((snapshot / "manifest.json").read_text(encoding="utf-8"))
    symbols = set(source["universe_symbols"])
    if len(symbols) != profile["expected_tickers"]:
        raise ValueError("profile universe size mismatch")
    sessions = pd.read_csv(snapshot / "sessions.csv")
    available = dict(zip(sessions.date.astype(str), sessions.close_at))
    catalog, inputs, summaries, exceptions, registry_entries = [], [], {}, [], []
    external_definitions = compile_external_definitions(COMPONENTS)
    external_rules = {component["atom"]: {"strategy": definition["strategy"], "label": component["label"]}
                      for definition in external_definitions for component in definition["components"]}
    for family, run in runs.items():
        run = run.resolve()
        manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
        if manifest["snapshot_manifest_sha256"] != snapshot_hash:
            raise ValueError(f"{family}: mismatched snapshot")
        if (manifest["start_date"], manifest["end_date"]) != (profile["start_date"], profile["end_date"]):
            raise ValueError(f"{family}: mismatched interval")
        signal_path = run / "signals.parquet"
        signal_ids = pq.read_table(signal_path, columns=["signal_id"])["signal_id"]
        signal_ids_unique = pc.count_distinct(signal_ids).as_py() == len(signal_ids)
        del signal_ids
        signal = pd.read_parquet(signal_path, columns=[
            "atom", "ticker", "date", "available_at", "version", "parameters_json",
        ])
        validate_signals(signal, symbols, profile["start_date"], profile["end_date"], available,
                         signal_ids_unique=signal_ids_unique)
        sparse = []
        for atom, group in signal.groupby("atom", sort=True):
            # Composite outputs are retained as audit oracles, not atomic entries.
            if atom.startswith("external__"):
                continue
            sparse.append(atom)
            catalog.append({"id": atom, "family": family, "storage": "signals.parquet",
                            "run_id": manifest["run_id"], "kind": "SPARSE_EVENT_OR_SELECTION",
                            "definition_hash": manifest["definition_hash"],
                            "version": sorted(group.version.dropna().astype(str).unique()),
                            "parameters": sorted(group.parameters_json.dropna().astype(str).unique()),
                            "signal_rows": len(group), "available_at": profile["availability"],
                            "warmup": {"parameters": ATOM_PARAMETERS.get(atom, {}),
                                       "policy": "RULE_SPECIFIC; NO_FILL_BEFORE_VALID_OBSERVATION"},
                            "external_rule": external_rules.get(atom),
                            "rule_source": f"src/trading_signals/{'atoms' if family == 'basic' else family + '_replay'}.py",
                            "status": "GENERATED_ON_CORE_SNAPSHOT"})
        spec = {"run_path": str(run.relative_to(ROOT)).replace('\\', '/'), "atoms": sparse,
                "include_scores": True, "wide": []}
        hashes = {"manifest.json": _hash_file(run / "manifest.json"),
                  "signals.parquet": _hash_file(run / "signals.parquet")}
        for filename in ("atom_features.parquet", "external_atom_features.parquet", "panel_atom_features.parquet"):
            path = run / filename
            if not path.exists():
                continue
            schema = pq.read_schema(path)
            keys = pd.read_parquet(path, columns=["ticker", "date"])
            if keys.duplicated(["ticker", "date"]).any() or not set(keys.ticker).issubset(symbols):
                raise ValueError(f"{family}: invalid wide keys")
            if not keys.date.between(profile["start_date"], profile["end_date"]).all():
                raise ValueError(f"{family}: wide interval mismatch")
            if keys.date.map(available).isna().any():
                raise ValueError(f"{family}: wide dates outside snapshot sessions")
            # Prices are provided by Core; duplicate close columns across replay
            # families are not atomic inputs. Sector is mapping metadata.
            columns = [name for name in schema.names if name not in
                       ("ticker", "date", "close", "high", "sector")]
            kind = "atom" if filename == "external_atom_features.parquet" else "feature"
            spec["wide"].append({"file": filename, "columns": columns, "kind": kind})
            for column in columns:
                catalog.append({"id": column, "family": family, "storage": filename,
                                "run_id": manifest["run_id"], "kind": str(schema.field(column).type),
                                "definition_hash": manifest["definition_hash"],
                                "external_rule": external_rules.get(column),
                                "version": manifest.get("feature_contract", "external_components_v1"),
                                "parameters": manifest.get("parameters", {}),
                                "calculation_config": {key: manifest[key] for key in
                                                       ("factor_windows", "pca_configs", "factor_price_contract", "stock_price_contract")
                                                       if key in manifest},
                                "available_at": profile["availability"],
                                "warmup": "RULE_SPECIFIC; RETAIN_NULL_AND_UNAVAILABLE",
                                "rule_source": "src/trading_signals/external_atomic.py" if kind == "atom" else f"src/trading_signals/{family}_replay.py",
                                "status": "GENERATED_ON_CORE_SNAPSHOT"})
            hashes[filename] = _hash_file(path)
        inputs.append(spec)
        errors = pd.read_csv(run / "exceptions.csv")
        for row in errors.to_dict("records"):
            exceptions.append({"family": family, **row})
        summaries[family] = {"run_id": manifest["run_id"], "files": hashes,
                             "signal_rows": len(signal), "signal_tickers": int(signal.ticker.nunique()),
                             "exceptions": len(errors), "factor_hashes": manifest.get("factor_hashes", {})}
        parity_path = run / "atomic_parity/manifest.json"
        if family == "expanded" and parity_path.exists():
            parity = json.loads(parity_path.read_text(encoding="utf-8"))
            if parity["exact_matches"] != 32:
                raise ValueError("external saved component parity incomplete")
            summaries[family]["saved_component_parity"] = parity
            external_definitions = json.loads((run / "atomic_parity/external_strategy_definitions.json").read_text(encoding="utf-8"))
        index_manifest = {**manifest, "atoms": sparse,
                          "signal_tickers": int(signal.ticker.nunique()),
                          "universe_as_of_date": source.get("universe_as_of_date")}
        registry_entries.append(index_manifest)
    destination = output_root / (datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "_core_universe_bundle")
    destination.mkdir(exist_ok=False)
    source_exceptions = pd.read_csv(snapshot / source.get("exceptions_file", "exceptions.csv"))
    for row in source_exceptions.to_dict("records"):
        exceptions.append({"family": "snapshot", **row})
    result = {"profile": profile, "profile_sha256": _hash_file(profile_path), "runs": summaries,
              "snapshot_file_hashes": {p.name: _hash_file(p) for p in
                                       (snapshot / "manifest.json", snapshot / "sessions.csv", snapshot / "prices.csv")
                                       if p.exists()},
              "code_hashes": {str(p.relative_to(ROOT)).replace('\\', '/'): _hash_file(p)
                              for p in sorted((ROOT / "src/trading_signals").rglob("*.py"))},
              "source_exception_rows": len(source_exceptions),
              "catalog_rows": len(catalog), "backtest_executed": False,
              "historical_parity": "NOT_ASSERTED_ACROSS_DIFFERENT_SNAPSHOTS"}
    for filename, obj in (("manifest.json", result), ("atom_catalog.json", catalog),
                          ("external_strategy_definitions.json", external_definitions),
                          ("core_input_selection.json", {"atom_inputs": inputs})):
        (destination / filename).write_text(json.dumps(obj, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
    pd.DataFrame(exceptions).to_csv(destination / "exceptions.csv", index=False)
    for entry in registry_entries:
        _update_signal_registry(output_root, entry)
    return destination


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--profile", type=Path, default=ROOT / "experiments/profiles/atom_universe_v1.json")
    for family in ("basic", "expanded", "panel"):
        parser.add_argument("--" + family, type=Path, required=True)
    parser.add_argument("--output-root", type=Path, default=ROOT / "experiments/signal_atoms")
    args = parser.parse_args()
    print(build(args.profile, {f: getattr(args, f) for f in ("basic", "expanded", "panel")}, args.output_root))


if __name__ == "__main__":
    main()
