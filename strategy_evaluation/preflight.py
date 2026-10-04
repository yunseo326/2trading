"""Read-only readiness checks; declarations are not proof of provider semantics."""
from datetime import date
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .snapshot import load_snapshot, read_table


class InputReadinessError(ValueError):
    """Well-formed input is not yet approved for a real-data research run."""


def inspect_snapshot(directory, start, end, warmup=220):
    directory = Path(directory)
    start, end = date.fromisoformat(str(start)), date.fromisoformat(str(end))
    if end < start or warmup < 1:
        raise ValueError("Invalid evaluation interval or warmup")
    findings = []
    def add(code, details):
        findings.append(dict(code=code, details=details))
    try:
        provider, manifest = load_snapshot(directory)
    except (ValueError, KeyError, TypeError, FileNotFoundError) as exc:
        return dict(status="BLOCKED", findings=[dict(code="INPUT_CONTRACT", details=str(exc))])
    if manifest.get("synthetic", False):
        add("SYNTHETIC_ONLY", "Synthetic input cannot activate real Primary validation")
    # Require an actual audit record as well as the manifest's basis label.
    provenance = directory / "provenance.json"
    if not provenance.exists():
        add("PROVENANCE_MISSING", "Record provider extraction, price semantics and independent calendar verification")
    else:
        evidence = json.loads(provenance.read_text(encoding="utf-8"))
        for key in ("provider_source", "extracted_at", "raw_price_definition", "split_adjustment_method",
                    "calendar_source", "calendar_version", "verification_evidence"):
            if not evidence.get(key):
                add("PROVENANCE_FIELD_MISSING", key)
        if evidence.get("review_status") != "VERIFIED":
            add("PROVENANCE_NOT_VERIFIED", "Extraction semantics have not been reviewed")
    sessions = provider._sessions
    if not sessions or sessions[0] > start or sessions[-1] < end:
        add("CALENDAR_COVERAGE", "Calendar must cover evaluation bounds (use session endpoints)")
    if sum(d < start for d in sessions) < warmup:
        add("WARMUP_CALENDAR", f"Need {warmup} pre-evaluation sessions")
    if "SPY" not in provider.frames:
        add("BENCHMARK_MISSING", "SPY is required for Core regime classification")
    prices = read_table(directory / ("prices.parquet" if (directory / "prices.parquet").exists() else "prices.csv"))
    cols = [f"{p}_{s}" for p in ("raw", "split_adj") for s in ("open", "high", "low", "close")]
    values = prices[cols].apply(pd.to_numeric, errors="coerce").to_numpy(dtype=float)
    invalid = (~np.isfinite(values) | (values <= 0)).any(axis=1)
    if invalid.any():
        add("INVALID_PRICE_ROWS", int(invalid.sum()))
    for prefix in ("raw", "split_adj"):
        low, high = prices[f"{prefix}_low"], prices[f"{prefix}_high"]
        inconsistent = (low > high)
        for side in ("open", "close"):
            inconsistent |= (prices[f"{prefix}_{side}"] < low) | (prices[f"{prefix}_{side}"] > high)
        if inconsistent.any():
            add("OHLC_ORDER", dict(basis=prefix, rows=int(inconsistent.sum())))
    factor = pd.to_numeric(prices.split_factor, errors="coerce")
    if (~np.isfinite(factor) | (factor <= 0)).any():
        add("INVALID_SPLIT_FACTOR", "Factors must be finite and positive")
    if "split_ratio_event" in prices:
        ratio = pd.to_numeric(prices.split_ratio_event, errors="coerce")
        bad_event_ratio = prices.split_event.astype(bool) & (~np.isfinite(ratio) | ratio.le(0))
        stray_ratio = ~prices.split_event.astype(bool) & ratio.fillna(0).ne(0)
        if bad_event_ratio.any() or stray_ratio.any():
            add("INVALID_SPLIT_EVENT_RATIO", {"event_rows": int(bad_event_ratio.sum()),
                                               "non_event_rows": int(stray_ratio.sum())})
    # The ratio raw/split-only must be one constant across all OHLC sides on a
    # row. This catches dividend-adjusted values mislabeled as split-only.
    ratios = pd.DataFrame({side: prices[f"raw_{side}"] / prices[f"split_adj_{side}"]
                           for side in ("open", "high", "low", "close")})
    inconsistent_ratio = ratios.max(axis=1).sub(ratios.min(axis=1)).abs().gt(1e-8)
    factor_mismatch = ratios.close.sub(factor).abs().gt(1e-8 * factor.clip(lower=1))
    if inconsistent_ratio.any() or factor_mismatch.any():
        add("PRICE_FAMILY_SPLIT_PARITY", {"ohlc_ratio_rows": int(inconsistent_ratio.sum()),
                                          "factor_rows": int(factor_mismatch.sum())})
    # Missing observations remain exceptions; do not fill them or drop tickers silently.
    coverage = []
    for ticker in sorted(set(manifest["universe_symbols"]) | {"SPY"}):
        frame = provider.frames.get(ticker)
        observed = set() if frame is None else set(frame.index.date)
        metadata = provider.metadata(ticker)
        expected = [d for d in sessions if start <= d <= end and
                    (metadata.listing_date is None or d >= metadata.listing_date)]
        coverage.append(dict(ticker=ticker, missing_sessions=len(set(expected)-observed),
                             warmup_observations=sum(d < start for d in observed)))
        if ticker == "SPY" and (len(set(expected)-observed) or sum(d < start for d in observed) < warmup):
            add("BENCHMARK_COVERAGE", "SPY must cover evaluation and required warmup")
    return dict(status="BLOCKED" if findings else "READY_FOR_PILOT", findings=findings,
                coverage=coverage, start=str(start), end=str(end),
                note="Readiness is not evidence of profitability or absence of survivorship bias")


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()
    result = inspect_snapshot(args.snapshot, args.start, args.end)
    Path(args.output).write_text(json.dumps(result, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")
    print(result["status"])
    raise SystemExit(0 if result["status"] == "READY_FOR_PILOT" else 2)


if __name__ == "__main__":
    main()
