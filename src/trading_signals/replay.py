"""Replay independent signal atoms over a frozen current-universe snapshot."""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from itertools import combinations
from functools import lru_cache
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import pandas as pd

from .atoms import ATOM_PARAMETERS, ATOM_VERSIONS, DEFAULT_ATOMS, SIGNAL_COLUMNS, collect_signal_atoms


ROOT = Path(__file__).resolve().parents[2]


def _hash_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


@lru_cache(maxsize=1)
def _price_groups(snapshot_text: str) -> dict[str, pd.DataFrame]:
    """Read an immutable consolidated snapshot once per worker, not per ticker."""
    frame = pd.read_csv(Path(snapshot_text) / "prices.csv")
    return {str(ticker): rows for ticker, rows in frame.groupby("ticker", sort=False)}


def _load_price(snapshot: Path, ticker: str) -> pd.DataFrame:
    part = snapshot / "parts" / f"{ticker}.csv"
    if part.exists():
        return pd.read_csv(part)
    groups = _price_groups(str(snapshot.resolve()))
    if ticker not in groups:
        raise ValueError(f"snapshot has no prices for {ticker}")
    return groups[ticker].copy()


def _process_one(payload: tuple[str, str, tuple[str, ...], dict[str, str]]) -> tuple[str, pd.DataFrame | None, str | None]:
    snapshot_text, ticker, atoms, available_values = payload
    try:
        price = _load_price(Path(snapshot_text), ticker)
        index = pd.to_datetime(list(available_values)).tz_localize(None).normalize()
        available_at = pd.Series(list(available_values.values()), index=index)
        return ticker, collect_signal_atoms(ticker, price, available_at, atoms), None
    except Exception as exc:
        return ticker, None, f"{type(exc).__name__}: {exc}"


def build_overlap_summary(signals: pd.DataFrame) -> pd.DataFrame:
    """Count same-ticker, same-date intersections without creating a strategy."""
    columns = ["left_atom", "right_atom", "left_count", "right_count", "overlap_count",
               "left_overlap_pct", "right_overlap_pct", "jaccard"]
    keys = {
        atom: set(zip(group["ticker"].astype(str), group["date"].astype(str)))
        for atom, group in signals.groupby("atom", sort=True)
    }
    rows = []
    for left, right in combinations(sorted(keys), 2):
        overlap = len(keys[left] & keys[right])
        union = len(keys[left] | keys[right])
        rows.append({
            "left_atom": left, "right_atom": right,
            "left_count": len(keys[left]), "right_count": len(keys[right]),
            "overlap_count": overlap,
            "left_overlap_pct": overlap / len(keys[left]) * 100.0 if keys[left] else 0.0,
            "right_overlap_pct": overlap / len(keys[right]) * 100.0 if keys[right] else 0.0,
            "jaccard": overlap / union if union else 0.0,
        })
    return pd.DataFrame(rows, columns=columns)


def write_run_indexes(destination: Path, signals: pd.DataFrame) -> None:
    build_overlap_summary(signals).to_csv(destination / "overlap_summary.csv", index=False)


def _update_signal_registry(output_root: Path, manifest: dict) -> None:
    path = output_root / "registry.csv"
    row = pd.DataFrame([{
        "run_id": manifest["run_id"], "created_at": manifest["created_at"],
        "definition_hash": manifest["definition_hash"],
        "snapshot_manifest_sha256": manifest["snapshot_manifest_sha256"],
        "universe_as_of_date": manifest["universe_as_of_date"],
        "start_date": manifest["start_date"], "end_date": manifest["end_date"],
        "atoms": "|".join(manifest["atoms"]), "signal_rows": manifest["signal_rows"],
        "signal_tickers": manifest["signal_tickers"], "exception_rows": manifest["exception_rows"],
        "relative_path": manifest["run_id"],
    }])
    if path.exists():
        previous = pd.read_csv(path)
        previous = previous[previous["run_id"].astype(str).ne(manifest["run_id"])]
        row = pd.concat([previous, row], ignore_index=True)
    row.sort_values("created_at").to_csv(path, index=False)


def replay_snapshot(
    snapshot: Path,
    output_root: Path,
    start: str,
    end: str,
    atoms: tuple[str, ...] = DEFAULT_ATOMS,
    workers: int = 1,
) -> Path:
    snapshot = snapshot.resolve()
    manifest_path = snapshot / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    universe = list(manifest["universe_symbols"])
    sessions = pd.read_csv(snapshot / "sessions.csv")
    sessions["date"] = pd.to_datetime(sessions["date"]).dt.tz_localize(None).dt.normalize()
    available_at = pd.Series(sessions["close_at"].to_numpy(), index=sessions["date"])

    definition = {
        "experiment_id": "core_signal_atoms_current_universe",
        "stage": "SIGNAL_COLLECTION",
        "snapshot": str(snapshot),
        "snapshot_manifest_sha256": _hash_file(manifest_path),
        "universe_name": manifest.get("universe_name"),
        "universe_as_of_date": manifest.get("universe_as_of_date"),
        "survivorship_bias": "CURRENT_CONSTITUENTS_REPLAYED_HISTORICALLY",
        "start_date": str(start),
        "end_date": str(end),
        "atoms": list(atoms),
        "atom_versions": {name: ATOM_VERSIONS[name] for name in atoms},
        "parameters": {name: ATOM_PARAMETERS[name] for name in atoms},
        "combination_policy": "NONE_ATOMS_STORED_INDEPENDENTLY",
        "execution_policy": "NONE_SIGNAL_ONLY",
    }
    definition_hash = hashlib.sha256(
        json.dumps(definition, sort_keys=True, separators=(",", ":")).encode()
    ).hexdigest()
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    run_id = f"{stamp}_{definition_hash[:12]}"
    destination = output_root.resolve() / run_id
    destination.mkdir(parents=True, exist_ok=False)

    signals: list[pd.DataFrame] = []
    exceptions: list[dict] = []
    source_exceptions = snapshot / manifest.get("exceptions_file", "exceptions.csv")
    if source_exceptions.exists():
        for row in pd.read_csv(source_exceptions).to_dict("records"):
            exceptions.append({
                "ticker": row.get("ticker"), "category": "SOURCE_DATA_EXCEPTION",
                "details": row.get("details"), "action": row.get("action"),
            })

    available_values = {day.date().isoformat(): value for day, value in available_at.items()}
    payloads = [(str(snapshot), ticker, atoms, available_values) for ticker in universe]
    if workers < 1:
        raise ValueError("workers must be >= 1")
    if workers == 1:
        generated = map(_process_one, payloads)
    else:
        pool = ProcessPoolExecutor(max_workers=workers)
        generated = pool.map(_process_one, payloads, chunksize=1)
    try:
        for ticker, rows, error in generated:
            if error is not None:
                exceptions.append({
                    "ticker": ticker, "category": "SIGNAL_GENERATION_EXCEPTION",
                    "details": error, "action": "LEFT_AS_EXCEPTION_NO_BACKFILL",
                })
            elif rows is not None and not rows.empty:
                rows = rows[rows["date"].between(start, end)]
                signals.append(rows)
    finally:
        if workers != 1:
            pool.shutdown()

    combined = (pd.concat(signals, ignore_index=True) if signals
                else pd.DataFrame(columns=SIGNAL_COLUMNS))
    combined = combined.sort_values(["date", "ticker", "atom", "signal_id"]).reset_index(drop=True)
    if combined["signal_id"].duplicated().any():
        raise ValueError("duplicate signal_id")
    if combined.duplicated(["atom", "ticker", "date"]).any():
        raise ValueError("duplicate atom-ticker-date")
    if combined["available_at"].isna().any() or combined["available_at"].eq("nan").any():
        raise ValueError("missing available_at")

    combined.to_csv(destination / "signals.csv", index=False)
    try:
        combined.to_parquet(destination / "signals.parquet", index=False)
        parquet_status = "WRITTEN"
    except Exception as exc:
        parquet_status = f"NOT_WRITTEN:{type(exc).__name__}"
    summary = (combined.groupby("atom", as_index=False)
               .agg(signal_count=("signal_id", "size"), ticker_count=("ticker", "nunique"),
                    first_date=("date", "min"), last_date=("date", "max")))
    summary.to_csv(destination / "summary.csv", index=False)
    write_run_indexes(destination, combined)
    pd.DataFrame(exceptions, columns=["ticker", "category", "details", "action"]).to_csv(
        destination / "exceptions.csv", index=False
    )
    definition.update({
        "run_id": run_id, "definition_hash": definition_hash,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "requested_tickers": len(universe),
        "signal_rows": len(combined),
        "signal_tickers": int(combined["ticker"].nunique()) if not combined.empty else 0,
        "exception_rows": len(exceptions), "parquet_status": parquet_status,
        "workers": workers,
    })
    (destination / "manifest.json").write_text(
        json.dumps(definition, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    _update_signal_registry(output_root.resolve(), definition)
    return destination


def main() -> None:
    parser = argparse.ArgumentParser(description="Replay composable signal atoms")
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, default=ROOT / "experiments" / "signal_atoms")
    parser.add_argument("--start", default="2015-01-01")
    parser.add_argument("--end", default="2025-12-31")
    parser.add_argument("--atoms", nargs="+", choices=DEFAULT_ATOMS, default=list(DEFAULT_ATOMS))
    parser.add_argument("--workers", type=int, default=1)
    args = parser.parse_args()
    print(replay_snapshot(args.snapshot, args.output_root, args.start, args.end, tuple(args.atoms), args.workers))


if __name__ == "__main__":
    main()
