"""Adapt immutable atomic-signal runs to the Core feature contract.

Sparse atoms remain events: an atom is present only on its signal session.  The
Core strategy therefore uses ``feature_max_age_sessions=0`` by default for
entry atoms.  This module does not infer, forward-fill, or recompute signals.
"""
from __future__ import annotations

from hashlib import sha256
from pathlib import Path
import json

import pandas as pd

from .snapshot import read_table


CORE_FEATURE_COLUMNS = (
    "ticker", "date", "feature", "value", "available_at",
    "feature_version", "source_event_id",
)


def atom_feature_name(atom: str) -> str:
    return f"atom::{atom}"


def atom_score_feature_name(atom: str) -> str:
    return f"atom_score::{atom}"


def wide_feature_name(column: str, category: object | None = None) -> str:
    base = f"wide::{column}"
    return base if category is None else f"{base}=={category}"


def _hash(path: Path) -> str:
    digest = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def _resolve_run(path: str | Path, project_root: Path) -> Path:
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = project_root / candidate
    candidate = candidate.resolve()
    if not candidate.is_dir():
        raise FileNotFoundError(f"Atomic-signal run not found: {candidate}")
    return candidate


def load_sparse_atom_features(spec: dict, project_root: Path) -> tuple[pd.DataFrame, dict]:
    """Load an explicit atom allow-list and expose it as point-in-time features."""
    allowed = {"run_path", "atoms", "include_scores", "wide"}
    if set(spec) - allowed:
        raise ValueError(f"Unknown atom input fields: {set(spec) - allowed}")
    if not isinstance(spec.get("run_path"), str) or not spec["run_path"]:
        raise ValueError("atom_inputs[].run_path must be a nonempty path")
    atoms = spec.get("atoms")
    if not isinstance(atoms, list) or not atoms or any(not isinstance(a, str) or not a for a in atoms):
        raise ValueError("atom_inputs[].atoms must be a nonempty list of atom names")
    if len(atoms) != len(set(atoms)):
        raise ValueError("atom_inputs[].atoms cannot contain duplicates")

    run = _resolve_run(spec.get("run_path", ""), project_root)
    signal_path = run / ("signals.parquet" if (run / "signals.parquet").exists() else "signals.csv")
    manifest_path = run / "manifest.json"
    if not signal_path.exists() or not manifest_path.exists():
        raise FileNotFoundError(f"Atomic run requires signals and manifest files: {run}")

    signals = read_table(signal_path)
    required = {"ticker", "date", "available_at", "signal_id", "atom", "version"}
    if not required.issubset(signals):
        raise ValueError(f"Atomic signals missing columns: {required - set(signals)}")
    chosen = signals.loc[signals.atom.isin(atoms)].copy()
    missing = sorted(set(atoms) - set(chosen.atom.unique()))
    if missing:
        raise ValueError(f"Requested atoms absent from run: {missing}")
    if chosen.duplicated(["ticker", "atom", "available_at"]).any():
        raise ValueError("Atomic run has ambiguous ticker/atom/available_at rows")
    if not chosen.available_at.astype(str).str.contains(r"(?:Z|[+-]\d{2}:\d{2})$", regex=True).all():
        raise ValueError("Atomic available_at requires an explicit timezone")

    base = pd.DataFrame({
        "ticker": chosen.ticker.astype(str),
        "date": chosen.date,
        "feature": chosen.atom.map(atom_feature_name),
        "value": 1.0,
        "available_at": chosen.available_at,
        "feature_version": chosen.version.astype(str),
        "source_event_id": chosen.signal_id.astype(str),
    })
    frames = [base]
    if spec.get("include_scores", True) and "score" in chosen:
        scored = chosen[pd.to_numeric(chosen.score, errors="coerce").notna()].copy()
        if not scored.empty:
            frames.append(pd.DataFrame({
                "ticker": scored.ticker.astype(str),
                "date": scored.date,
                "feature": scored.atom.map(atom_score_feature_name),
                "value": pd.to_numeric(scored.score),
                "available_at": scored.available_at,
                "feature_version": scored.version.astype(str),
                "source_event_id": scored.signal_id.astype(str),
            }))
    rows = pd.concat(frames, ignore_index=True)[list(CORE_FEATURE_COLUMNS)]
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    audit = {
        "run_path": str(run),
        "run_id": manifest.get("run_id"),
        "atoms": atoms,
        "include_scores": bool(spec.get("include_scores", True)),
        "signals_file": signal_path.name,
        "signals_sha256": _hash(signal_path),
        "manifest_sha256": _hash(manifest_path),
        "selected_signal_rows": int(len(chosen)),
        "core_feature_rows": int(len(rows)),
    }
    return rows, audit


def load_wide_atom_features(spec: dict, wide: dict, project_root: Path,
                            session_closes: dict[str, str]) -> tuple[pd.DataFrame, dict]:
    """Melt an explicit allow-list from a causal wide atom table.

    Numeric and boolean columns retain their value as ``wide::<column>``.
    Categorical columns become one-hot state features named
    ``wide::<column>==<state>``.  Nothing is forward-filled.
    """
    if not {"file", "columns"}.issubset(wide) or set(wide) - {"file", "columns", "kind"}:
        raise ValueError("Each wide input requires file/columns and optional kind")
    filename = wide["file"]
    columns = wide["columns"]
    kind = wide.get("kind", "feature")
    if kind not in {"feature", "atom"}:
        raise ValueError("wide.kind must be feature or atom")
    if not isinstance(filename, str) or not filename or Path(filename).name != filename:
        raise ValueError("wide.file must be a filename inside the atom run")
    if (not isinstance(columns, list) or not columns
            or any(not isinstance(c, str) or not c for c in columns)
            or len(columns) != len(set(columns))):
        raise ValueError("wide.columns must be a nonempty unique list")
    run = _resolve_run(spec["run_path"], project_root)
    path = run / filename
    manifest_path = run / "manifest.json"
    if not path.is_file() or not manifest_path.is_file():
        raise FileNotFoundError(f"Wide atom input or manifest not found: {path}")
    requested_columns = ["ticker", "date", *columns]
    frame = (pd.read_parquet(path, columns=requested_columns)
             if path.suffix == ".parquet" else read_table(path)[requested_columns])
    required = {"ticker", "date", *columns}
    if not required.issubset(frame):
        raise ValueError(f"Wide atom input missing columns: {required - set(frame)}")
    if frame.duplicated(["ticker", "date"]).any():
        raise ValueError("Wide atom input has duplicate ticker/date rows")
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    version = str(manifest.get("feature_contract") or manifest.get("run_id") or "unversioned")
    run_id = str(manifest.get("run_id") or "unknown-run")
    dates = frame.date.astype(str)
    unavailable_dates = sorted(set(dates) - set(session_closes))
    if unavailable_dates:
        raise ValueError(f"Wide atom dates missing session close timestamps: {unavailable_dates[:5]}")
    available = dates.map(session_closes)
    rows = []
    encodings = {}
    for column in columns:
        values = frame[column]
        valid = values.notna()
        if kind == "atom" and not pd.api.types.is_bool_dtype(values.dtype):
            raise ValueError(f"wide kind=atom requires boolean columns: {column}")
        if pd.api.types.is_bool_dtype(values.dtype) or pd.api.types.is_numeric_dtype(values.dtype):
            numeric = values.astype(float)
            part = pd.DataFrame({
                "ticker": frame.loc[valid, "ticker"].astype(str),
                "date": dates[valid],
                "feature": atom_feature_name(column) if kind == "atom" else wide_feature_name(column),
                "value": numeric[valid],
                "available_at": available[valid],
            })
            encodings[column] = "BOOLEAN_0_1" if pd.api.types.is_bool_dtype(values.dtype) else "NUMERIC"
        else:
            text = values.astype("string")
            categories = sorted(text[valid].unique().tolist())
            if len(categories) > 256:
                raise ValueError(f"Categorical wide feature has too many states: {column}")
            part = pd.DataFrame({
                "ticker": frame.loc[valid, "ticker"].astype(str),
                "date": dates[valid],
                "feature": text[valid].map(lambda value: wide_feature_name(column, value)),
                "value": 1.0,
                "available_at": available[valid],
            })
            encodings[column] = {"type": "CATEGORICAL_ONE_HOT", "states": categories}
        part["feature_version"] = version
        part["source_event_id"] = [f"{run_id}:{column}:{ticker}:{day}"
                                           for ticker, day in zip(part.ticker, part.date)]
        rows.append(part[list(CORE_FEATURE_COLUMNS)])
    result = pd.concat(rows, ignore_index=True)
    if result[list(CORE_FEATURE_COLUMNS)].isna().any().any():
        raise ValueError("Wide atom conversion produced null Core identity or values")
    audit = {
        "run_path": str(run),
        "run_id": manifest.get("run_id"),
        "wide_file": filename,
        "wide_columns": columns,
        "kind": kind,
        "encodings": encodings,
        "wide_file_sha256": _hash(path),
        "manifest_sha256": _hash(manifest_path),
        "source_rows": int(len(frame)),
        "core_feature_rows": int(len(result)),
    }
    return result, audit


def load_core_feature_inputs(definition: dict, snapshot_dir: Path, project_root: Path) -> tuple[pd.DataFrame, list[dict]]:
    """Combine ordinary snapshot features with explicitly selected atom events."""
    snapshot_dir = Path(snapshot_dir)
    frames: list[pd.DataFrame] = []
    feature_path = snapshot_dir / ("features.parquet" if (snapshot_dir / "features.parquet").exists() else "features.csv")
    if feature_path.exists():
        frames.append(read_table(feature_path))

    sessions = pd.read_csv(snapshot_dir / "sessions.csv")
    session_closes = dict(zip(sessions.date.astype(str), sessions.close_at.astype(str)))
    specs = definition.get("atom_inputs", [])
    if not isinstance(specs, list):
        raise ValueError("atom_inputs must be a list")
    audit = []
    for spec in specs:
        if not isinstance(spec, dict):
            raise ValueError("Each atom_inputs item must be an object")
        if not isinstance(spec.get("run_path"), str) or not spec["run_path"]:
            raise ValueError("atom_inputs[].run_path must be a nonempty path")
        run = _resolve_run(spec["run_path"], project_root)
        run_manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
        expected_snapshot_hash = run_manifest.get("snapshot_manifest_sha256")
        if expected_snapshot_hash and expected_snapshot_hash != _hash(snapshot_dir / "manifest.json"):
            raise ValueError("Atom input snapshot differs from Core price snapshot; regenerate atoms on the same snapshot")
        if "atoms" not in spec and "wide" not in spec:
            raise ValueError("Each atom input requires atoms, wide, or both")
        if "atoms" in spec:
            rows, item = load_sparse_atom_features(spec, project_root)
            frames.append(rows)
            audit.append(item)
        wide_inputs = spec.get("wide", [])
        if not isinstance(wide_inputs, list):
            raise ValueError("atom_inputs[].wide must be a list")
        for wide in wide_inputs:
            if not isinstance(wide, dict):
                raise ValueError("Each wide input must be an object")
            rows, item = load_wide_atom_features(spec, wide, project_root, session_closes)
            frames.append(rows)
            audit.append(item)
    if not frames:
        raise FileNotFoundError("No snapshot features or atom_inputs were supplied")
    combined = pd.concat(frames, ignore_index=True)
    if combined.duplicated(["ticker", "feature", "available_at"]).any():
        raise ValueError("Combined Core inputs contain ambiguous feature observations")
    return combined, audit
