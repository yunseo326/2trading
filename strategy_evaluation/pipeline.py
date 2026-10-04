"""Single official orchestration path for atom-based strategy research."""
from __future__ import annotations

from collections import defaultdict
from copy import deepcopy
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import uuid

import pandas as pd
import pyarrow.parquet as pq

from .analysis import analyze_run
from .storage import ROOT, file_hash, run_experiment, write_json

STATES = {"PENDING", "RUNNING", "REUSED", "COMPLETED", "DATA_BLOCKED", "FAILED"}
FAMILIES = {"basic", "expanded", "panel"}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _resolve(path: str | Path, base: Path = ROOT) -> Path:
    value = Path(path)
    return (value if value.is_absolute() else base / value).resolve()


def _generator_hashes(family: str) -> dict[str, str]:
    names = {
        "basic": ("atoms.py", "replay.py"),
        "expanded": ("expanded_replay.py", "external_atomic.py", "external_components.py",
                     "atoms.py", "replay.py"),
        "panel": ("panel_replay.py", "atoms.py", "replay.py"),
    }[family]
    base = ROOT / "src" / "trading_signals"
    result = {f"src/trading_signals/{name}": file_hash(base / name) for name in names}
    for path in sorted((base / "primitives").glob("*.py")):
        result[path.relative_to(ROOT).as_posix()] = file_hash(path)
    if family == "expanded":
        for name in ("indicators.py", "strategies.py"):
            path = base / "vendor" / "external_price_strategies" / name
            result[path.relative_to(ROOT).as_posix()] = file_hash(path)
    return result


def _load_catalog() -> list[dict]:
    catalogs = sorted((ROOT / "experiments" / "signal_atoms").glob("*_core_universe_bundle/atom_catalog.json"))
    if not catalogs:
        raise FileNotFoundError("No Core atom catalog is available")
    return json.loads(catalogs[-1].read_text(encoding="utf-8"))


def _requirements(items) -> dict[str, list[str]]:
    grouped: dict[str, list[str]] = defaultdict(list)
    if not isinstance(items, list) or not items:
        raise ValueError("atom_requirements must be a nonempty list")
    for item in items:
        if not isinstance(item, dict) or item.get("family") not in FAMILIES:
            raise ValueError("Each atom requirement needs a supported family")
        atoms = item.get("atoms") if "atoms" in item else [item.get("id")]
        if not isinstance(atoms, list) or not atoms or any(not isinstance(x, str) or not x for x in atoms):
            raise ValueError("Each atom requirement needs id or nonempty atoms")
        grouped[item["family"]].extend(atoms)
    return {family: sorted(set(atoms)) for family, atoms in grouped.items()}


def _catalog_index(catalog: list[dict]) -> dict[tuple[str, str], dict]:
    index = {}
    for row in catalog:
        key = (row["family"], row["id"])
        # Some event atoms also expose their underlying daily boolean column.
        # The atom ID contract selects the sparse event; wide features remain
        # selectable when their ID is unique in the catalog.
        if key not in index or row["storage"] == "signals.parquet":
            index[key] = row
    return index


def _required_files(family: str, atoms: list[str], catalog_index: dict) -> set[str]:
    files = {"manifest.json"}
    for atom in atoms:
        row = catalog_index.get((family, atom))
        if row is None:
            raise ValueError(f"Atom absent from Core catalog: {family}/{atom}")
        files.add(row["storage"])
    return files


def _bundle_proof(run: Path, family: str, current_hashes: dict) -> bool:
    for manifest_path in sorted((ROOT / "experiments" / "signal_atoms").glob("*_core_universe_bundle/manifest.json"), reverse=True):
        bundle = json.loads(manifest_path.read_text(encoding="utf-8"))
        record = bundle.get("runs", {}).get(family, {})
        if record.get("run_id") != run.name:
            continue
        if any(not (run / name).is_file() or file_hash(run / name) != digest
               for name, digest in record.get("files", {}).items()):
            continue
        code = bundle.get("code_hashes", {})
        if all(code.get(name) == digest for name, digest in current_hashes.items()):
            return True
    return False


def _success_and_code_match(run: Path, family: str, manifest: dict, current_hashes: dict) -> bool:
    provenance = run / "pipeline_provenance.json"
    if provenance.is_file():
        value = json.loads(provenance.read_text(encoding="utf-8"))
        output_hashes = value.get("output_hashes", {})
        outputs_match = bool(output_hashes) and all(
            (run / name).is_file() and file_hash(run / name) == digest
            for name, digest in output_hashes.items()
        )
        return (value.get("generation_status") == "SUCCESS"
                and value.get("generator_code_hashes") == current_hashes and outputs_match)
    if _bundle_proof(run, family, current_hashes):
        return True
    return False


def _atoms_present(run: Path, atoms: list[str], catalog_index: dict, family: str) -> bool:
    sparse = [a for a in atoms if catalog_index[(family, a)]["storage"] == "signals.parquet"]
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    available = set(manifest.get("atoms", []))
    summary = run / "summary.csv"
    if summary.is_file() and sparse:
        frame = pd.read_csv(summary, usecols=lambda c: c == "atom")
        if "atom" in frame:
            available.update(frame.atom.astype(str))
    if not set(sparse).issubset(available):
        return False
    for atom in atoms:
        row = catalog_index[(family, atom)]
        if row["storage"] != "signals.parquet":
            if atom not in pq.read_schema(run / row["storage"]).names:
                return False
    return True


def _auxiliary_matches(family: str, manifest: dict) -> bool:
    if family == "expanded":
        earnings = ROOT / "cache" / "earnings" / "earnings_2026-09-06.json"
        expected = file_hash(earnings) if earnings.is_file() else None
        return manifest.get("earnings_cache_sha256") == expected
    if family == "panel":
        universe = ROOT / "cache" / "universe" / "sp500_2026-09-15.csv"
        factor_root = ROOT / "cache" / "prices"
        if not universe.is_file() or manifest.get("universe_sha256") != file_hash(universe):
            return False
        expected = {}
        for ticker in ("SPY", "XLC", "XLY", "XLP", "XLE", "XLF", "XLV", "XLI", "XLK", "XLB", "XLRE", "XLU"):
            path = factor_root / f"{ticker}_1d_20y.parquet"
            if not path.is_file():
                return False
            expected[ticker] = file_hash(path)
        return manifest.get("factor_hashes") == expected
    return True


def find_exact_atom_run(family: str, atoms: list[str], profile: dict,
                        catalog_index: dict, atom_root: Path | None = None) -> Path | None:
    """Return only a fully matching, successful atom run."""
    atom_root = Path(atom_root or ROOT / "experiments" / "signal_atoms")
    current_hashes = _generator_hashes(family)
    from src.trading_signals.atoms import ATOM_PARAMETERS, ATOM_VERSIONS
    for manifest_path in sorted(atom_root.glob("*/manifest.json"), reverse=True):
        run = manifest_path.parent
        try:
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            if manifest.get("snapshot_manifest_sha256") != profile["snapshot_manifest_sha256"]:
                continue
            if (manifest.get("start_date"), manifest.get("end_date")) != (profile["start_date"], profile["end_date"]):
                continue
            if any(not (run / name).is_file() for name in _required_files(family, atoms, catalog_index)):
                continue
            if family == "basic" and any(
                manifest.get("atom_versions", {}).get(atom) != ATOM_VERSIONS.get(atom)
                or manifest.get("parameters", {}).get(atom) != ATOM_PARAMETERS.get(atom) for atom in atoms
            ):
                continue
            if not _success_and_code_match(run, family, manifest, current_hashes):
                continue
            if not _auxiliary_matches(family, manifest) or not _atoms_present(run, atoms, catalog_index, family):
                continue
            return run.resolve()
        except (KeyError, ValueError, OSError, json.JSONDecodeError):
            continue
    return None


def _generate(family: str, atoms: list[str], snapshot: Path, profile: dict, atom_root: Path) -> Path:
    if family == "basic":
        from src.trading_signals.replay import replay_snapshot
        run = replay_snapshot(snapshot, atom_root, profile["start_date"], profile["end_date"], atoms=tuple(atoms), workers=1)
    elif family == "expanded":
        from src.trading_signals.expanded_replay import replay
        run = replay(snapshot, atom_root, profile["start_date"], profile["end_date"], 1)
    else:
        from src.trading_signals.panel_replay import replay
        run = replay(snapshot, atom_root, ROOT / "cache/universe/sp500_2026-09-15.csv",
                     ROOT / "cache/prices", profile["start_date"], profile["end_date"], 1)
    output_names = ("manifest.json", "signals.parquet", "atom_features.parquet",
                    "external_atom_features.parquet", "panel_atom_features.parquet")
    write_json(run / "pipeline_provenance.json", {
        "generation_status": "SUCCESS", "family": family, "created_at": _now(),
        "generator_code_hashes": _generator_hashes(family),
        "output_hashes": {name: file_hash(run / name) for name in output_names if (run / name).is_file()},
    })
    return Path(run).resolve()


def _atom_inputs(resolved: dict[str, Path], requirements: dict[str, list[str]], catalog: list[dict]) -> list[dict]:
    index = _catalog_index(catalog)
    result = []
    for family, atoms in requirements.items():
        sparse, wide = [], defaultdict(list)
        for atom in atoms:
            row = index[(family, atom)]
            if row["storage"] == "signals.parquet":
                sparse.append(atom)
            else:
                wide[row["storage"]].append(atom)
        spec = {"run_path": resolved[family].relative_to(ROOT).as_posix()
                if resolved[family].is_relative_to(ROOT) else str(resolved[family]),
                "include_scores": True, "wide": []}
        # A family may be requested entirely through wide atom/feature columns.
        # Omitting the sparse key is required because the Core input contract
        # deliberately rejects an explicitly empty ``atoms`` allow-list.
        if sparse:
            spec["atoms"] = sparse
        for filename, columns in sorted(wide.items()):
            kind = "atom" if filename == "external_atom_features.parquet" else "feature"
            spec["wide"].append({"file": filename, "columns": sorted(columns), "kind": kind})
        result.append(spec)
    return result


def resolve_run(run_id: str, root: Path | None = None) -> Path:
    matches = []
    for path in (root or ROOT / "experiments").glob("*/*/run_config.json"):
        try:
            if json.loads(path.read_text(encoding="utf-8")).get("run_id") == run_id:
                matches.append(path.parent.resolve())
        except (OSError, json.JSONDecodeError):
            pass
    if len(matches) != 1:
        raise FileNotFoundError(f"Expected one completed baseline_run_id={run_id}; found {len(matches)}")
    return matches[0]


def rebuild_pipeline_registry(output_root: Path | None = None) -> Path:
    output_root = Path(output_root or ROOT / "experiments" / "pipeline_runs").resolve()
    rows = []
    for path in sorted(output_root.glob("*/pipeline_manifest.json")):
        value = json.loads(path.read_text(encoding="utf-8"))
        rows.append({
            "pipeline_id": value.get("pipeline_id"), "pipeline_run_id": value.get("pipeline_run_id"),
            "strategy": value.get("strategy_name"), "snapshot_id": value.get("snapshot_id"),
            "reused_atom_run_ids": "|".join(value.get("reused_atom_run_ids", [])),
            "generated_atom_run_ids": "|".join(value.get("generated_atom_run_ids", [])),
            "backtest_run_id": value.get("backtest_run_id"), "baseline_run_id": value.get("baseline_run_id"),
            "final_status": value.get("final_status"), "pipeline_path": str(path.parent),
        })
    destination = ROOT / "experiments" / "pipeline_registry.csv"
    temporary = destination.with_name(".pipeline_registry.tmp.csv")
    pd.DataFrame(rows).to_csv(temporary, index=False)
    temporary.replace(destination)
    return destination


def run_pipeline(definition_path: Path, *, generator=None, backtest_runner=run_experiment) -> Path:
    definition_path = Path(definition_path).resolve()
    definition = json.loads(definition_path.read_text(encoding="utf-8"))
    required = {"pipeline_id", "snapshot_profile", "atom_requirements", "strategy_definition", "analysis"}
    if not required.issubset(definition):
        raise ValueError(f"Missing pipeline fields: {required - set(definition)}")
    analysis = definition["analysis"]
    if analysis.get("mode") not in {"self", "compare"}:
        raise ValueError("analysis.mode must be self or compare")
    if analysis["mode"] == "compare" and not analysis.get("baseline_run_id"):
        raise ValueError("compare mode requires baseline_run_id")
    pipeline_run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "_" + uuid.uuid4().hex[:12]
    output_root = _resolve(definition.get("output_root", "experiments/pipeline_runs"))
    folder = output_root / pipeline_run_id
    folder.mkdir(parents=True, exist_ok=False)
    manifest = {
        "pipeline_id": definition["pipeline_id"], "pipeline_run_id": pipeline_run_id,
        "created_at": _now(), "definition_path": str(definition_path), "final_status": "RUNNING",
        "snapshot_id": None, "reused_atom_run_ids": [], "generated_atom_run_ids": [],
        "effective_strategy_definition": None, "backtest_run_id": None,
        "baseline_run_id": analysis.get("baseline_run_id"), "analysis_outputs": [],
        "stages": {name: {"status": "PENDING"} for name in ("snapshot", "atoms", "backtest", "analysis")},
    }
    manifest_path = folder / "pipeline_manifest.json"

    def save():
        write_json(manifest_path, manifest)
        rebuild_pipeline_registry(output_root)

    save()
    try:
        manifest["stages"]["snapshot"] = {"status": "RUNNING", "started_at": _now()}; save()
        profile_path = _resolve(definition["snapshot_profile"])
        profile = json.loads(profile_path.read_text(encoding="utf-8"))
        snapshot = _resolve(profile["snapshot"])
        actual_hash = file_hash(snapshot / "manifest.json")
        if actual_hash != profile["snapshot_manifest_sha256"]:
            raise ValueError("Snapshot profile manifest hash mismatch")
        source_manifest = json.loads((snapshot / "manifest.json").read_text(encoding="utf-8"))
        if len(source_manifest["universe_symbols"]) != profile["expected_tickers"]:
            raise ValueError("Snapshot profile ticker count mismatch")
        manifest["snapshot_id"] = snapshot.name
        manifest["snapshot_manifest_sha256"] = actual_hash
        manifest["stages"]["snapshot"] = {"status": "COMPLETED", "finished_at": _now()}; save()

        requirements = _requirements(definition["atom_requirements"])
        catalog = _load_catalog(); catalog_index = _catalog_index(catalog)
        manifest["stages"]["atoms"] = {"status": "RUNNING", "families": {}}; save()
        resolved = {}
        atom_root = ROOT / "experiments" / "signal_atoms"
        for family, atoms in requirements.items():
            run = find_exact_atom_run(family, atoms, profile, catalog_index, atom_root)
            if run is not None:
                status = "REUSED"; manifest["reused_atom_run_ids"].append(run.name)
            else:
                run = (generator or _generate)(family, atoms, snapshot, profile, atom_root)
                status = "COMPLETED"; manifest["generated_atom_run_ids"].append(run.name)
            resolved[family] = run
            manifest["stages"]["atoms"]["families"][family] = {
                "status": status, "run_id": run.name, "requested_atoms": atoms,
            }; save()
        manifest["stages"]["atoms"]["status"] = (
            "REUSED" if not manifest["generated_atom_run_ids"] else "COMPLETED")
        manifest["stages"]["atoms"]["finished_at"] = _now(); save()

        strategy_path = _resolve(definition["strategy_definition"])
        strategy = json.loads(strategy_path.read_text(encoding="utf-8"))
        if "atom_inputs" in strategy:
            raise ValueError("strategy_definition must not pin atom run paths; pipeline injects atom_inputs")
        strategy["atom_inputs"] = _atom_inputs(resolved, requirements, catalog)
        strategy["pipeline_run_id"] = pipeline_run_id
        effective = folder / "effective_strategy_definition.json"
        write_json(effective, strategy)
        manifest["strategy_name"] = strategy.get("strategy_name")
        manifest["effective_strategy_definition"] = str(effective)

        manifest["stages"]["backtest"] = {"status": "RUNNING", "started_at": _now()}; save()
        backtest_folder = Path(backtest_runner(strategy, snapshot, ROOT / "experiments")).resolve()
        backtest_config = json.loads((backtest_folder / "run_config.json").read_text(encoding="utf-8"))
        manifest["backtest_run_id"] = backtest_config["run_id"]
        manifest["backtest_run_path"] = str(backtest_folder)
        manifest["stages"]["backtest"] = {"status": "COMPLETED", "finished_at": _now()}; save()

        manifest["stages"]["analysis"] = {"status": "RUNNING", "started_at": _now()}; save()
        baseline = resolve_run(analysis["baseline_run_id"]) if analysis["mode"] == "compare" else None
        analysis_folder = folder / "analysis"
        summary = analyze_run(backtest_folder, analysis_folder, baseline)
        manifest["analysis_outputs"] = [str(path) for path in sorted(analysis_folder.iterdir())]
        manifest["comparison_status"] = summary["comparison_status"]
        manifest["stages"]["analysis"] = {"status": "COMPLETED", "finished_at": _now()}
        manifest["final_status"] = "COMPLETED"
    except Exception as exc:
        from .preflight import InputReadinessError
        status = "DATA_BLOCKED" if isinstance(exc, (FileNotFoundError, InputReadinessError)) else "FAILED"
        manifest["final_status"] = status
        manifest["error"] = f"{type(exc).__name__}: {exc}"
        for name in ("snapshot", "atoms", "backtest", "analysis"):
            if manifest["stages"][name].get("status") == "RUNNING":
                manifest["stages"][name].update(status=status, finished_at=_now(), error=manifest["error"])
                break
        raise
    finally:
        manifest["finished_at"] = _now(); save()
    return folder
