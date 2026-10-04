"""Replay only external components; read the price table once, not per ticker."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from concurrent.futures import ProcessPoolExecutor
import json
from pathlib import Path
import uuid

import pandas as pd

from .atoms import _normalise_prices
from .expanded_replay import _lower, _panel_signals, COMPONENTS
from .external_atomic import component_atom, single_component_frames
from .external_atomic_audit import audit
from .replay import _hash_file
from .vendor.external_price_strategies import strategies as preserved


def _calculate(payload):
    ticker, raw, start, end = payload
    parity_rows = []
    frame = _lower(_normalise_prices(raw))
    part = pd.DataFrame({"ticker": ticker, "date": frame.index.strftime("%Y-%m-%d")})
    frames = single_component_frames(frame)
    for name, components in frames.items():
        rebuilt = components.all(axis=1)
        oracle_entry = preserved.SINGLE_NAME[name](frame)["entry"].eq(1)
        in_scope = frame.index.strftime("%Y-%m-%d") >= start
        in_scope &= frame.index.strftime("%Y-%m-%d") <= end
        mismatch = rebuilt.ne(oracle_entry) & in_scope
        parity_rows.append({"ticker": ticker, "strategy": name,
                            "component_count": len(components.columns),
                            "oracle_signals": int((oracle_entry & in_scope).sum()),
                            "rebuilt_signals": int((rebuilt & in_scope).sum()),
                            "mismatch_rows": int(mismatch.sum()),
                            "exact_match": bool(not mismatch.any())})
        for label in components:
            part[component_atom(name, label)] = components[label].to_numpy(bool)
    component_part = part[part.date.between(start, end)]
    panel_part = pd.DataFrame({"ticker": ticker, "date": frame.index,
                                     "close": frame.close.to_numpy(), "high": frame.high.to_numpy()})
    return component_part, panel_part, parity_rows


def replay(snapshot: Path, oracle: Path, output_root: Path, start: str, end: str) -> Path:
    snapshot = snapshot.resolve()
    manifest = json.loads((snapshot / "manifest.json").read_text(encoding="utf-8"))
    price_path = snapshot / ("prices.parquet" if (snapshot / "prices.parquet").exists() else "prices.csv")
    oracle_manifest = json.loads((oracle / "manifest.json").read_text(encoding="utf-8"))
    if oracle_manifest.get("snapshot_manifest_sha256") != _hash_file(snapshot / "manifest.json"):
        raise ValueError("Use the same input manifest as the parity oracle; do not compare different universes")
    source_files = {}
    if (snapshot / "parts").is_dir():
        parts = []
        for ticker in manifest["universe_symbols"]:
            path = snapshot / "parts" / f"{ticker}.csv"
            if not path.exists():
                raise FileNotFoundError(f"Missing explicit snapshot part: {ticker}")
            parts.append(pd.read_csv(path).assign(ticker=ticker))
            source_files[f"parts/{ticker}.csv"] = _hash_file(path)
        prices = pd.concat(parts, ignore_index=True)
    else:
        prices = pd.read_parquet(price_path) if price_path.suffix == ".parquet" else pd.read_csv(price_path)
        source_files[price_path.name] = _hash_file(price_path)
    sessions = pd.read_csv(snapshot / "sessions.csv")
    available = dict(zip(sessions.date.astype(str), sessions.close_at.astype(str)))
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "_" + uuid.uuid4().hex[:12]
    destination = output_root.resolve() / run_id
    destination.mkdir(parents=True, exist_ok=False)
    component_parts, panel_parts, parity_rows = [], [], []
    universe = set(manifest["universe_symbols"])
    payloads = [(ticker, raw, start, end) for ticker, raw in prices.groupby("ticker", sort=True) if ticker in universe]
    with ProcessPoolExecutor(max_workers=4) as pool:
        for number, (component_part, panel_part, parity) in enumerate(pool.map(_calculate, payloads), 1):
            component_parts.append(component_part)
            panel_parts.append(panel_part)
            parity_rows.extend(parity)
            if number % 50 == 0:
                print(f"external components: {number} tickers", flush=True)
    component_features = pd.concat(component_parts, ignore_index=True)
    panel_signals = _panel_signals(pd.concat(panel_parts, ignore_index=True), available)
    panel_signals = panel_signals[panel_signals.date.between(start, end)].copy()
    panel_signals["atom"] = [component_atom(str(atom).removeprefix("external__"),
                                           COMPONENTS[str(atom).removeprefix("external__")])
                             for atom in panel_signals.atom]
    panel_signals["signal_id"] = [f"{atom}:{ticker}:{day}" for atom, ticker, day in
                                  zip(panel_signals.atom, panel_signals.ticker, panel_signals.date)]
    panel_signals["signal_kind"] = "ATOMIC_PANEL_SELECTION"
    panel_signals["version"] = "external_components_v1"
    component_features.to_parquet(destination / "external_atom_features.parquet", index=False)
    panel_signals.to_parquet(destination / "signals.parquet", index=False)
    parity = pd.DataFrame(parity_rows)
    parity.to_csv(destination / "external_component_parity.csv", index=False)
    code_files = list(Path(__file__).parent.rglob("*.py"))
    meta = {"run_id": run_id, "created_at": datetime.now(timezone.utc).isoformat(),
            "start_date": start, "end_date": end,
            "feature_contract": "WIDE_EXTERNAL_COMPONENT_ATOMS_V1",
            "snapshot_manifest_sha256": _hash_file(snapshot / "manifest.json"),
            "input_price_hashes": source_files,
            "code_hashes": {str(path.relative_to(Path(__file__).parent)): _hash_file(path) for path in code_files},
            "feature_rows": len(component_features), "single_name_components": len(component_features.columns) - 2,
            "panel_component_rows": len(panel_signals), "ticker_count": component_features.ticker.nunique(),
            "mismatch_rows": int(parity.mismatch_rows.sum())}
    (destination / "manifest.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    if not parity.exact_match.all():
        raise ValueError("Atomic single-name parity failed")
    audit(destination, oracle, destination / "atomic_parity")
    return destination


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--oracle-run", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, default=Path("experiments/signal_atoms"))
    parser.add_argument("--start", default="2015-01-01")
    parser.add_argument("--end", default="2025-12-31")
    args = parser.parse_args()
    print(replay(args.snapshot, args.oracle_run, args.output_root, args.start, args.end))


if __name__ == "__main__":
    main()
