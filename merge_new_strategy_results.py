"""Replace selected strategy/version rows in one research run with a validated rerun."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd

from backtest_new_strategies import build_report, lot_namespace

ROOT = Path(__file__).parent
RESULTS = ROOT / "results"
REPORTS = ROOT / "reports"
KEY = ["strategy", "version"]


def _read(prefix: str, suffix: str) -> pd.DataFrame:
    path = RESULTS / f"{prefix}_{suffix}.csv"
    if not path.is_file() or path.stat().st_size == 0:
        return pd.DataFrame()
    return pd.read_csv(path)


def _replace(base: pd.DataFrame, overlay: pd.DataFrame) -> pd.DataFrame:
    if overlay.empty:
        return base
    if not set(KEY).issubset(overlay.columns):
        return pd.concat([base, overlay], ignore_index=True).drop_duplicates()
    overlay_keys = pd.MultiIndex.from_frame(overlay[KEY].astype(str))
    if not base.empty and set(KEY).issubset(base.columns):
        base_keys = pd.MultiIndex.from_frame(base[KEY].astype(str))
        base = base.loc[~base_keys.isin(overlay_keys)]
    return pd.concat([base, overlay], ignore_index=True)


def _namespace_lots(frame: pd.DataFrame) -> pd.DataFrame:
    if frame.empty or not {"strategy", "version", "lot_id"}.issubset(frame.columns):
        return frame
    frame = frame.copy()
    old = frame.lot_id.astype(str).str.rsplit("-", n=1).str[-1]
    prefix = [lot_namespace(s, v) for s, v in zip(frame.strategy, frame.version)]
    frame["lot_id"] = [f"{p}-{suffix}" for p, suffix in zip(prefix, old)]
    return frame


def merge(base_prefix: str, overlay_prefix: str, output_prefix: str) -> dict[str, Path]:
    suffixes = ("config", "candidates", "trades", "summary", "annual", "nav",
                "exceptions", "data_quality", "status")
    merged: dict[str, pd.DataFrame] = {}
    for suffix in suffixes:
        base = _read(base_prefix, suffix)
        overlay = _read(overlay_prefix, suffix)
        if suffix == "data_quality":
            frame = pd.concat([base, overlay], ignore_index=True)
            frame = frame.drop_duplicates("ticker", keep="last") if "ticker" in frame else frame
        elif suffix == "exceptions":
            # Overlay contains full data-source exceptions plus RMSE-specific exceptions.
            frame = pd.concat([base, overlay], ignore_index=True).drop_duplicates()
        else:
            frame = _replace(base, overlay)
        if suffix in {"candidates", "trades"}:
            frame = _namespace_lots(frame)
        merged[suffix] = frame
        path = RESULTS / f"{output_prefix}_{suffix}.csv"
        frame.to_csv(path, index=False)

    statuses = merged["status"]
    summaries = merged["summary"]
    nav = merged["nav"]
    equities = {
        (strategy, version): group.copy()
        for (strategy, version), group in nav.groupby(KEY, sort=False)
    } if not nav.empty else {}
    config = merged["config"]
    start = pd.to_datetime(config.start).min()
    end = pd.to_datetime(config.end).max()
    report = REPORTS / f"{output_prefix}.html"
    build_report(summaries, statuses, equities, report, start, end, merged["exceptions"])
    return {suffix: RESULTS / f"{output_prefix}_{suffix}.csv" for suffix in suffixes} | {
        "report": report
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_prefix")
    parser.add_argument("overlay_prefix")
    parser.add_argument("output_prefix")
    args = parser.parse_args()
    for kind, path in merge(args.base_prefix, args.overlay_prefix, args.output_prefix).items():
        print(f"[{kind}] {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
