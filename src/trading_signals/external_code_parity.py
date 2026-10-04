"""Verify vendored external price strategies against their preserved sources."""

from __future__ import annotations

import argparse
import ast
import importlib.util
import json
from pathlib import Path
import sys

import pandas as pd
import numpy as np

from .atoms import _normalise_prices
from .expanded_replay import PANEL_EXTERNAL, SINGLE_EXTERNAL, _lower
from .replay import _load_price


ROOT = Path(__file__).resolve().parents[2]


def _load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise ImportError(path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def _preserved_modules(source: Path):
    old_path = list(sys.path)
    old_indicators = sys.modules.get("indicators")
    try:
        sys.path.insert(0, str(source))
        indicators = _load_module("_parity_external_indicators", source / "indicators.py")
        sys.modules["indicators"] = indicators
        strategies = _load_module("_parity_external_strategies", source / "strategies.py")
        tree = ast.parse((source / "swing_screens.py").read_text(encoding="utf-8"))
        wanted = {"formation_return_12_1", "rebalance_dates",
                  "momentum_12_1_selections", "week52_high_proximity_selections"}
        subset = ast.Module(body=[node for node in tree.body
                                  if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef))
                                  and node.name in wanted], type_ignores=[])
        namespace = {"pd": pd, "np": np, "TRADING_DAYS_PER_MONTH": 21,
                     "_FREQ_MAP": {"M": "ME", "Q": "QE"}}
        exec(compile(ast.fix_missing_locations(subset), str(source / "swing_screens.py"), "exec"),
             namespace)
        class SwingFunctions:
            pass
        swing = SwingFunctions()
        for name in wanted:
            setattr(swing, name, namespace[name])
        return strategies, swing
    finally:
        sys.path[:] = old_path
        if old_indicators is None:
            sys.modules.pop("indicators", None)
        else:
            sys.modules["indicators"] = old_indicators


def _metric(name: str, internal: set[tuple[str, str]],
            external: set[tuple[str, str]]) -> tuple[dict, list[dict]]:
    overlap = internal & external; union = internal | external
    row = {
        "strategy": name, "internal_keys": len(internal), "external_keys": len(external),
        "overlap_keys": len(overlap),
        "external_recall_pct": len(overlap) / len(external) * 100 if external else None,
        "internal_precision_pct": len(overlap) / len(internal) * 100 if internal else None,
        "jaccard_pct": len(overlap) / len(union) * 100 if union else 100.0,
        "exact_match": internal == external,
    }
    differences = [
        {"strategy": name, "ticker": ticker, "date": date, "side": side}
        for side, keys in (("EXTERNAL_ONLY", external - internal),
                           ("INTERNAL_ONLY", internal - external))
        for ticker, date in sorted(keys)
    ]
    return row, differences


def compare(run: Path, snapshot: Path, source: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    internal_rows = pd.read_parquet(run / "signals.parquet",
                                    columns=["atom", "ticker", "date"])
    manifest = json.loads((snapshot / "manifest.json").read_text(encoding="utf-8"))
    tickers = list(manifest["universe_symbols"])
    strategies, swing = _preserved_modules(source)
    external: dict[str, set[tuple[str, str]]] = {name: set() for name in SINGLE_EXTERNAL + PANEL_EXTERNAL}
    panel_parts, universe = [], {}
    for ticker in tickers:
        raw = _load_price(snapshot, ticker)
        frame = _lower(_normalise_prices(raw))
        universe[ticker] = frame
        panel_parts.append(frame.close.rename(ticker))
        for name in SINGLE_EXTERNAL:
            result = strategies.SINGLE_NAME[name](frame)
            dates = frame.index[result.entry.fillna(0).to_numpy() == 1]
            external[name].update((ticker, pd.Timestamp(d).date().isoformat()) for d in dates)
    panel = pd.concat(panel_parts, axis=1).sort_index()
    for name, fn, first in (
        ("A3_cross_sectional_momentum", strategies.CROSS_SECTIONAL["A3_cross_sectional_momentum"], 90),
        ("C3_low_volatility", strategies.CROSS_SECTIONAL["C3_low_volatility"], 20),
    ):
        weights = fn(panel)
        for date in panel.index[first::20]:
            picks = weights.loc[date]
            external[name].update((str(t), pd.Timestamp(date).date().isoformat())
                                  for t in picks.index[picks > 0])
    s23 = swing.momentum_12_1_selections(panel, top_pct=0.25, freq="M")
    for date, picks in s23.items():
        external["S23_momentum_12_1"].update(
            (str(t), pd.Timestamp(date).date().isoformat()) for t in picks)
    s24 = swing.week52_high_proximity_selections(universe, 0.05, 0.10, "M")
    for date, picks in s24.items():
        external["S24_week52_high_proximity"].update(
            (str(t), pd.Timestamp(date).date().isoformat()) for t in picks)

    rows, differences = [], []
    comparison_start = internal_rows.date.min()
    comparison_end = internal_rows.date.max()
    for name in SINGLE_EXTERNAL + PANEL_EXTERNAL:
        atom = f"external__{name}"
        subset = internal_rows[internal_rows.atom.eq(atom)]
        internal = set(zip(subset.ticker.astype(str), subset.date.astype(str)))
        reference = {key for key in external[name]
                     if comparison_start <= key[1] <= comparison_end}
        row, diff = _metric(name, internal, reference)
        row.update({"comparison_start": comparison_start, "comparison_end": comparison_end})
        rows.append(row); differences.extend(diff)
    return pd.DataFrame(rows), pd.DataFrame(differences)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--source", type=Path, default=Path(r"C:\Users\SAMSUNG\trading"))
    args = parser.parse_args()
    summary, differences = compare(args.run, args.snapshot, args.source)
    summary.to_csv(args.run / "external_code_signal_parity.csv", index=False)
    pd.DataFrame(differences, columns=["strategy", "ticker", "date", "side"]).to_csv(
        args.run / "external_code_signal_parity_exceptions.csv", index=False)
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
