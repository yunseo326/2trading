"""Compare atom keys with the replayable legacy candidate ledgers."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
LEGACY = {
    "s8_volatility_breakout": ROOT / "results" / "top5_s8_2010_2026_trades.parquet",
    "s13_nr7_breakout": ROOT / "results" / "top5_s13_2010_2026_trades.parquet",
    "donchian20_breakout": ROOT / "results" / "top5_s3_2010_2026_trades.parquet",
}


def validate(run_directory: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    run_directory = run_directory.resolve()
    signals = pd.read_parquet(run_directory / "signals.parquet")
    start, end = signals["date"].min(), signals["date"].max()
    summaries: list[dict] = []
    mismatches: list[dict] = []
    for atom, path in LEGACY.items():
        legacy = pd.read_parquet(path, columns=["ticker", "event_date"])
        legacy["date"] = pd.to_datetime(legacy["event_date"]).dt.strftime("%Y-%m-%d")
        legacy = legacy[legacy["date"].between(start, end)]
        new_keys = set(zip(signals.loc[signals["atom"].eq(atom), "ticker"],
                           signals.loc[signals["atom"].eq(atom), "date"]))
        old_keys = set(zip(legacy["ticker"], legacy["date"]))
        intersection = new_keys & old_keys
        summaries.append({
            "atom": atom, "new_count": len(new_keys), "legacy_count": len(old_keys),
            "intersection_count": len(intersection),
            "legacy_recall_pct": len(intersection) / len(old_keys) * 100.0 if old_keys else 0.0,
            "new_match_pct": len(intersection) / len(new_keys) * 100.0 if new_keys else 0.0,
            "interpretation": "KEY_PARITY_ONLY_NOT_EXIT_OR_RETURN_PARITY",
        })
        for origin, keys in (("NEW_ONLY", new_keys - old_keys), ("LEGACY_ONLY", old_keys - new_keys)):
            mismatches.extend({"atom": atom, "ticker": ticker, "date": date, "origin": origin}
                              for ticker, date in sorted(keys))
    summary = pd.DataFrame(summaries)
    exceptions = pd.DataFrame(mismatches, columns=["atom", "ticker", "date", "origin"])
    summary.to_csv(run_directory / "legacy_signal_parity.csv", index=False)
    exceptions.to_csv(run_directory / "legacy_signal_parity_exceptions.csv", index=False)
    return summary, exceptions


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("run_directory", type=Path)
    args = parser.parse_args()
    summary, exceptions = validate(args.run_directory)
    print(summary.to_string(index=False))
    print(f"mismatches={len(exceptions)}")


if __name__ == "__main__":
    main()
