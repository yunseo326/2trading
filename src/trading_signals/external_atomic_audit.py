"""Audit independently stored external components against canonical entries."""
from __future__ import annotations

import argparse
import hashlib
import json
from pathlib import Path

import pandas as pd

from .expanded_replay import COMPONENTS, SINGLE_EXTERNAL, PANEL_EXTERNAL
from .external_atomic import component_atom
from .external_components import compile_external_definitions


def keys(frame):
    return set(zip(frame.ticker.astype(str), frame.date.astype(str)))


def audit(run: Path, oracle_run: Path, destination: Path) -> Path:
    run, oracle_run, destination = run.resolve(), oracle_run.resolve(), destination.resolve()
    destination.mkdir(parents=True, exist_ok=False)
    signals = pd.read_parquet(run / "signals.parquet")
    oracle = pd.read_parquet(oracle_run / "signals.parquet")
    definitions = compile_external_definitions(COMPONENTS)
    rows, differences = [], []
    source = run / "external_atom_features.parquet"
    for definition in definitions:
        name = definition["strategy"]
        if name in SINGLE_EXTERNAL:
            columns = [c["atom"] for c in definition["components"]]
            frame = pd.read_parquet(source, columns=["ticker", "date", *columns])
            rebuilt_keys = keys(frame.loc[frame[columns].all(axis=1)])
            definition["input_selection"] = {"wide": [{
                "file": "external_atom_features.parquet", "columns": columns, "kind": "atom"
            }]}
        else:
            atom = component_atom(name, COMPONENTS[name])
            rebuilt_keys = keys(signals.loc[signals.atom.eq(atom)])
            definition["input_selection"] = {"atoms": [atom]}
        oracle_keys = keys(oracle.loc[oracle.atom.eq(definition["composite_atom"])])
        extra, missing = rebuilt_keys - oracle_keys, oracle_keys - rebuilt_keys
        matched = not extra and not missing
        rows.append({"strategy": name, "component_count": len(definition["components"]),
                     "oracle_rows": len(oracle_keys), "recomposed_rows": len(rebuilt_keys),
                     "new_only": len(extra), "oracle_only": len(missing), "exact_match": matched})
        definition["component_status"] = "EXACT_ENTRY_KEY_PARITY" if matched else "PARITY_FAILED"
        for kind, unmatched in (("NEW_ONLY", extra), ("ORACLE_ONLY", missing)):
            differences.extend({"strategy": name, "ticker": ticker, "date": day, "kind": kind}
                               for ticker, day in sorted(unmatched))
    report = pd.DataFrame(rows)
    report.to_csv(destination / "external_atomic_parity.csv", index=False)
    pd.DataFrame(differences, columns=["strategy", "ticker", "date", "kind"]).to_csv(
        destination / "external_atomic_parity_exceptions.csv", index=False)
    (destination / "external_strategy_definitions.json").write_text(
        json.dumps(definitions, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    manifest = {
        "run_path": str(run), "oracle_run_path": str(oracle_run),
        "strategies": len(rows), "exact_matches": int(report.exact_match.sum()),
        "strategy_scoped_components": sum(len(d["components"]) for d in definitions),
        "scope": "ENTRY_KEY_PARITY_NOT_EXIT_FILL_OR_RETURN_PARITY",
        "source_sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
    }
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    if not report.exact_match.all():
        raise ValueError("External atomic entry parity failed; inspect saved exceptions")
    return destination


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", type=Path, required=True)
    parser.add_argument("--oracle-run", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    print(audit(args.run, args.oracle_run, args.output))


if __name__ == "__main__":
    main()
