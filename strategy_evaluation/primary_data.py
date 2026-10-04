"""Build and audit a frozen Yahoo/NYSE real-data snapshot.

Yahoo labels its ordinary historical OHLC as split-adjusted (but not dividend
adjusted).  The Core needs both that family and the nominal price that was
quoted on the day.  Nominal prices are reconstructed only from a separately
queried, complete split chain; failures remain explicit exceptions.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import sys

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parent.parent
RUNTIME_PACKAGES = ROOT / ".runtime_pkgs"
RESEARCH_RUNTIME = ROOT / "research_runtime"
if RESEARCH_RUNTIME.exists():
    while str(RESEARCH_RUNTIME) in sys.path:
        sys.path.remove(str(RESEARCH_RUNTIME))
    sys.path.insert(0, str(RESEARCH_RUNTIME))
if RUNTIME_PACKAGES.exists() and str(RUNTIME_PACKAGES) not in sys.path:
    sys.path.append(str(RUNTIME_PACKAGES))
# A previous partial target install can leave an empty namespace module cached.
# Discard only that unusable namespace so the pinned package above is imported.
for _calendar_package in ("pandas_market_calendars", "exchange_calendars"):
    _loaded = sys.modules.get(_calendar_package)
    if _loaded is not None and getattr(_loaded, "__file__", None) is None:
        del sys.modules[_calendar_package]


@dataclass(frozen=True)
class BuildResult:
    directory: Path
    status: str
    rows: int
    symbols_ok: int
    symbols_exception: int


def _nth_weekday(year: int, month: int, weekday: int, n: int) -> pd.Timestamp:
    days = pd.date_range(f"{year}-{month:02d}-01", periods=31, freq="D")
    days = days[days.month == month]
    return days[days.weekday == weekday][n - 1]


def _observed(day: pd.Timestamp, saturday_previous: bool = True) -> pd.Timestamp:
    if day.weekday() == 5:
        return day - pd.Timedelta(days=1) if saturday_previous else day
    if day.weekday() == 6:
        return day + pd.Timedelta(days=1)
    return day


def _rules_calendar(start: str, end: str) -> pd.DataFrame:
    """Deterministic NYSE holiday rules for the pinned 2014-2025 scope."""
    from dateutil.easter import easter

    start_ts, end_ts = pd.Timestamp(start), pd.Timestamp(end)
    closed: set[pd.Timestamp] = {pd.Timestamp("2018-12-05"), pd.Timestamp("2025-01-09")}
    thanksgiving: dict[int, pd.Timestamp] = {}
    independence_observed: dict[int, pd.Timestamp] = {}
    for year in range(start_ts.year - 1, end_ts.year + 2):
        new_year = pd.Timestamp(year, 1, 1)
        # NYSE does not close on the preceding Friday when Jan 1 is Saturday.
        if new_year.weekday() != 5:
            closed.add(_observed(new_year))
        closed.add(_nth_weekday(year, 1, 0, 3))   # MLK
        closed.add(_nth_weekday(year, 2, 0, 3))   # Washington's Birthday
        closed.add(pd.Timestamp(easter(year)) - pd.Timedelta(days=2))
        may = pd.date_range(f"{year}-05-01", f"{year}-05-31", freq="D")
        closed.add(may[may.weekday == 0][-1])       # Memorial Day
        if year >= 2022:
            closed.add(_observed(pd.Timestamp(year, 6, 19)))
        independence_observed[year] = _observed(pd.Timestamp(year, 7, 4))
        closed.add(independence_observed[year])
        closed.add(_nth_weekday(year, 9, 0, 1))    # Labor Day
        thanksgiving[year] = _nth_weekday(year, 11, 3, 4)
        closed.add(thanksgiving[year])
        closed.add(_observed(pd.Timestamp(year, 12, 25)))
    days = pd.date_range(start_ts, end_ts, freq="B")
    days = days[~days.isin(closed)]
    early: set[pd.Timestamp] = set()
    day_set = set(days)
    for year in range(start_ts.year, end_ts.year + 1):
        for candidate in (thanksgiving[year] + pd.Timedelta(days=1), pd.Timestamp(year, 12, 24)):
            if candidate in day_set:
                early.add(candidate)
        july_third = pd.Timestamp(year, 7, 3)
        if july_third in day_set:
            early.add(july_third)
    local_open = pd.DatetimeIndex([d + pd.Timedelta(hours=9, minutes=30) for d in days]).tz_localize("America/New_York")
    local_close = pd.DatetimeIndex([d + pd.Timedelta(hours=13 if d in early else 16) for d in days]).tz_localize("America/New_York")
    return pd.DataFrame({"date": days.strftime("%Y-%m-%d"),
                         "open_at": [d.isoformat() for d in local_open],
                         "close_at": [d.isoformat() for d in local_close]})


def nyse_sessions(start: str, end: str, require_library_parity: bool = False) -> tuple[pd.DataFrame, dict]:
    """Return rule-built sessions and, when available, two-library parity."""
    sessions = _rules_calendar(start, end)
    primary_dates = set(sessions.date)
    closes_ny = pd.to_datetime(sessions.close_at, utc=True).dt.tz_convert("America/New_York")
    primary_early = set(sessions.loc[closes_ny.dt.hour.lt(16), "date"])
    library_error = None
    session_difference: list[str] = []
    early_difference: list[str] = []
    try:
        import pandas_market_calendars as mcal
        import exchange_calendars as xcals
        primary = mcal.get_calendar("NYSE").schedule(start_date=start, end_date=end)
        xcal = xcals.get_calendar("XNYS")
        alternate = xcal.sessions_in_range(start, end)
        pmc_dates = {d.strftime("%Y-%m-%d") for d in primary.index}
        alt_dates = {d.strftime("%Y-%m-%d") for d in alternate}
        session_difference = sorted((primary_dates ^ pmc_dates) | (primary_dates ^ alt_dates))
        pmc_early = {idx.strftime("%Y-%m-%d") for idx, close in primary.market_close.items()
                     if close.tz_convert("America/New_York").hour < 16}
        alt_closes = xcal.schedule.loc[pd.Timestamp(start):pd.Timestamp(end), "close"]
        alt_early = {idx.strftime("%Y-%m-%d") for idx, close in alt_closes.items()
                     if close.tz_convert("America/New_York").hour < 16}
        early_difference = sorted((primary_early ^ pmc_early) | (primary_early ^ alt_early))
    except Exception as exc:
        library_error = f"{type(exc).__name__}: {exc}"
        if require_library_parity:
            raise RuntimeError(f"Independent calendar libraries unavailable: {library_error}") from exc

    # Official NYSE yearly calendars identify these representative closures and
    # 13:00 closes.  They guard against a library/library agreement hiding a
    # common one-day shift or early-close omission.
    official_closed_anchors = {
        "2015-04-03", "2018-12-05", "2020-07-03", "2021-12-24",
        "2022-06-20", "2025-12-25",
    }
    official_early_anchors = {
        "2015-11-27", "2018-07-03", "2020-11-27", "2023-11-24", "2025-11-28",
    }
    audit = {
        "primary": "project NYSE holiday/early-close rules pinned to 2014-2025",
        "alternates": ["pandas_market_calendars:NYSE", "exchange_calendars:XNYS"],
        "session_count": len(sessions),
        "session_date_symmetric_difference": session_difference,
        "early_close_symmetric_difference": early_difference,
        "library_parity_error": library_error,
        "official_closed_anchor_failures": sorted(official_closed_anchors & primary_dates),
        "official_early_anchor_failures": sorted(official_early_anchors - primary_early),
        "early_close_dates": sorted(primary_early),
    }
    audit["verified"] = (library_error is None or not require_library_parity) and not any(audit[k] for k in (
        "session_date_symmetric_difference", "early_close_symmetric_difference",
        "official_closed_anchor_failures", "official_early_anchor_failures"))
    if not audit["verified"]:
        raise ValueError(f"NYSE calendar parity failed: {audit}")
    return sessions, audit


def _split_chain(actions: pd.DataFrame) -> pd.Series:
    if actions.empty or "Stock Splits" not in actions:
        return pd.Series(dtype=float, index=pd.DatetimeIndex([], name="date"))
    splits = pd.to_numeric(actions["Stock Splits"], errors="coerce")
    splits.index = pd.to_datetime(splits.index).tz_localize(None).normalize()
    splits = splits[splits.ne(0)].sort_index()
    if splits.empty:
        return splits
    if (~np.isfinite(splits) | splits.le(0)).any() or splits.index.duplicated().any():
        raise ValueError("Invalid split chain")
    return splits


def price_families(history: pd.DataFrame, full_splits: pd.Series) -> pd.DataFrame:
    """Convert Yahoo split-only OHLC to explicit split-only and nominal raw families."""
    h = history.copy()
    if isinstance(h.columns, pd.MultiIndex):
        h.columns = h.columns.get_level_values(0)
    h.index = pd.to_datetime(h.index).tz_localize(None).normalize()
    needed = ["Open", "High", "Low", "Close"]
    if not set(needed).issubset(h):
        raise ValueError(f"Yahoo response missing OHLC: {set(needed) - set(h)}")
    h = h.loc[:, needed + [c for c in ("Adj Close", "Volume", "Stock Splits", "Dividends") if c in h]]
    h = h[~h.index.duplicated(keep="last")].sort_index()
    splits = full_splits.copy()
    splits.index = pd.to_datetime(splits.index).tz_localize(None).normalize()
    # A split is reflected in nominal trading prices on its effective date, so
    # only strictly later events are reversed for that row.
    future_factor = pd.Series(1.0, index=h.index)
    for split_date, ratio in splits.items():
        future_factor.loc[future_factor.index < split_date] *= float(ratio)
    out = pd.DataFrame(index=h.index)
    for side, source in (("open", "Open"), ("high", "High"), ("low", "Low"), ("close", "Close")):
        out[f"split_adj_{side}"] = pd.to_numeric(h[source], errors="coerce")
        out[f"raw_{side}"] = out[f"split_adj_{side}"] * future_factor
    out["split_factor"] = future_factor
    out["split_event"] = out.index.isin(splits.index)
    out["split_ratio_event"] = pd.Series(splits, index=out.index).fillna(0.0)
    out["adj_close_dividend_split"] = pd.to_numeric(h.get("Adj Close"), errors="coerce")
    out["volume"] = pd.to_numeric(h.get("Volume"), errors="coerce")
    out.index.name = "date"
    return out.reset_index()


def invalid_price_reasons(prices: pd.DataFrame) -> list[str]:
    reasons = []
    cols = [f"{basis}_{side}" for basis in ("raw", "split_adj")
            for side in ("open", "high", "low", "close")]
    values = prices[cols].apply(pd.to_numeric, errors="coerce")
    if (~np.isfinite(values.to_numpy()) | values.le(0).to_numpy()).any():
        reasons.append("NONFINITE_OR_NONPOSITIVE_PRICE")
    for basis in ("raw", "split_adj"):
        low, high = prices[f"{basis}_low"], prices[f"{basis}_high"]
        bad = low.gt(high) | prices[f"{basis}_open"].lt(low) | prices[f"{basis}_open"].gt(high)
        bad |= prices[f"{basis}_close"].lt(low) | prices[f"{basis}_close"].gt(high)
        if bad.any():
            reasons.append(f"{basis.upper()}_OHLC_ORDER:{int(bad.sum())}")
    return reasons


def _anchor_checks(ticker: str, prices: pd.DataFrame) -> list[dict]:
    # Nominal closes are publicly visible pre-split anchors. Tolerance covers
    # Yahoo's binary float representation, not a semantic mismatch.
    anchors = {
        ("AAPL", "2020-08-28"): 499.23,
        ("TSLA", "2020-08-28"): 2213.40,
    }
    checks = []
    for (symbol, day), expected in anchors.items():
        if ticker != symbol:
            continue
        row = prices.loc[pd.to_datetime(prices.date).eq(pd.Timestamp(day))]
        actual = None if row.empty else float(row.raw_close.iloc[0])
        checks.append({"ticker": ticker, "date": day, "expected_nominal_close": expected,
                       "actual_nominal_close": actual,
                       "passed": actual is not None and abs(actual - expected) <= 0.05})
    return checks


def build_primary_snapshot(
    destination: str | Path,
    universe_csv: str | Path,
    start: str = "2014-01-01",
    end: str = "2025-12-31",
    symbols: list[str] | None = None,
    resume: bool = False,
) -> BuildResult:
    import yfinance as yf

    destination = Path(destination)
    marker = destination / ".incomplete"
    if destination.exists() and not (resume and marker.exists()):
        raise FileExistsError(f"Refusing to overwrite completed/non-resumable directory: {destination}")
    destination.mkdir(parents=True, exist_ok=resume)
    marker.touch(exist_ok=True)
    parts = destination / "parts"
    parts.mkdir(exist_ok=True)
    sessions, calendar_audit = nyse_sessions(start, end, require_library_parity=True)
    universe = pd.read_csv(universe_csv, keep_default_na=False)
    requested = symbols or universe.ticker.astype(str).tolist()
    requested = list(dict.fromkeys(requested))
    if "SPY" not in requested:
        requested.append("SPY")

    rows, securities, exceptions, split_audit, anchors = [], [], [], [], []
    checkpoint_exceptions = destination / "exceptions.checkpoint.csv"
    if resume and checkpoint_exceptions.exists():
        exceptions = pd.read_csv(checkpoint_exceptions, keep_default_na=False).to_dict("records")
    processed = {str(row["ticker"]) for row in exceptions}
    for part in sorted(parts.glob("*.csv")):
        ticker = part.stem
        converted = pd.read_csv(part, parse_dates=["date"])
        rows.append(converted)
        processed.add(ticker)
        meta_path = part.with_suffix(".json")
        saved = json.loads(meta_path.read_text(encoding="utf-8"))
        securities.append(saved["security"])
        split_audit.append(saved["split_audit"])
        anchors.extend(saved["anchors"])
    extraction_end = (pd.Timestamp(end) + pd.Timedelta(days=1)).strftime("%Y-%m-%d")
    for ticker in requested:
        if ticker in processed:
            continue
        yahoo_ticker = ticker.replace(".", "-")
        try:
            obj = yf.Ticker(yahoo_ticker)
            history = obj.history(start=start, end=extraction_end, interval="1d", auto_adjust=False,
                                  actions=True, repair=False)
            actions = obj.get_actions(period="max")
            full_splits = _split_chain(actions)
            in_history = _split_chain(history)
            relevant = full_splits[(full_splits.index >= pd.Timestamp(start)) &
                                   (full_splits.index <= pd.Timestamp(end))]
            parity = relevant.equals(in_history.reindex(relevant.index).dropna())
            converted = price_families(history, full_splits)
            converted.insert(0, "ticker", ticker)
            converted = converted[pd.to_datetime(converted.date).between(start, end)]
            converted = converted[converted.date.dt.strftime("%Y-%m-%d").isin(set(sessions.date))]
            if converted.empty:
                raise ValueError("no in-range regular-session prices")
            invalid = invalid_price_reasons(converted)
            if invalid:
                raise ValueError(";".join(invalid))
            ticker_anchors = _anchor_checks(ticker, converted)
            split_record = {"ticker": ticker, "full_split_events": len(full_splits),
                            "in_range_split_events": len(relevant), "history_action_parity": parity,
                            "split_chain": [{"date": str(d.date()), "ratio": float(v)}
                                            for d, v in full_splits.items()]}
            anchors.extend(ticker_anchors)
            split_audit.append(split_record)
            first = pd.to_datetime(converted.date).min().date().isoformat()
            security = {"ticker": ticker, "listing_date": first, "delisting_date": "",
                        "listing_date_source": "INFERRED"}
            securities.append(security)
            converted.to_csv(parts / f"{ticker}.csv", index=False)
            (parts / f"{ticker}.json").write_text(json.dumps({"security": security,
                "split_audit": split_record, "anchors": ticker_anchors}, indent=2) + "\n", encoding="utf-8")
            rows.append(converted)
        except Exception as exc:
            exceptions.append({"ticker": ticker, "provider_ticker": yahoo_ticker,
                               "exception": type(exc).__name__, "details": str(exc),
                               "action": "LEFT_AS_EXCEPTION_NO_ALIAS_OR_BACKFILL"})
            pd.DataFrame(exceptions).to_csv(checkpoint_exceptions, index=False)

    if not rows:
        raise RuntimeError("No provider prices were accepted")
    prices = pd.concat(rows, ignore_index=True).sort_values(["ticker", "date"])
    accepted = sorted(prices.ticker.unique())
    anchor_ok = bool(anchors) and all(item["passed"] for item in anchors)
    split_ok = all(item["history_action_parity"] for item in split_audit)
    spy_ok = "SPY" in accepted and not prices.loc[prices.ticker.eq("SPY"), "date"].duplicated().any()
    verified = calendar_audit["verified"] and anchor_ok and split_ok and spy_ok

    # CSV avoids coupling the immutable input to a pyarrow extension registry;
    # snapshot.py supports either CSV or Parquet with the same contract.
    prices.to_csv(destination / "prices.csv", index=False)
    sessions.to_csv(destination / "sessions.csv", index=False)
    pd.DataFrame(securities).to_csv(destination / "securities.csv", index=False)
    pd.DataFrame(exceptions, columns=["ticker", "provider_ticker", "exception", "details", "action"]).to_csv(
        destination / "exceptions.csv", index=False)
    audit = {"calendar": calendar_audit, "split_chains": split_audit, "nominal_price_anchors": anchors,
             "accepted_symbols": accepted, "exceptions": exceptions, "verified": verified}
    (destination / "audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    manifest = {
        "provider": "Yahoo Finance via yfinance 1.7.0",
        "calendar_source": "NYSE", "universe_name": "Current S&P 500",
        "universe_as_of_date": Path(universe_csv).stem.rsplit("_", 1)[-1],
        "universe_symbols": [t for t in requested if t != "SPY" and t in accepted],
        "price_basis": "RAW_AND_SPLIT_ONLY", "synthetic": False,
        "exceptions_file": "exceptions.csv", "audit_file": "audit.json",
    }
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    evidence_hash = sha256((destination / "audit.json").read_bytes()).hexdigest()
    provenance = {
        "provider_source": "Yahoo Finance chart endpoint through yfinance 1.7.0",
        "extracted_at": datetime.now(timezone.utc).isoformat(),
        "raw_price_definition": "Nominal OHLC quoted on each session; reconstructed by reversing every strictly later split in the complete provider split chain",
        "split_adjustment_method": "Yahoo ordinary OHLC retained as split-only; Adj Close retained separately and never used as split-only",
        "calendar_source": "NYSE schedule independently compared between pandas_market_calendars NYSE and exchange_calendars XNYS",
        "calendar_version": "pandas_market_calendars 5.1.1 / exchange_calendars 4.13.2",
        "verification_evidence": {"audit_file": "audit.json", "sha256": evidence_hash,
                                  "official_anchor_source": "NYSE yearly calendars; Yahoo historical-data split semantics; AAPL/TSLA 2020 split anchors"},
        "review_status": "VERIFIED" if verified else "BLOCKED",
    }
    (destination / "provenance.json").write_text(json.dumps(provenance, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    marker.unlink()
    return BuildResult(destination, provenance["review_status"], len(prices), len(accepted), len(exceptions))


def derive_eligible_snapshot(source: str | Path, destination: str | Path) -> BuildResult:
    """Exclude whole securities with invalid provider bars; never repair values or rows."""
    import shutil
    source, destination = Path(source), Path(destination)
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite snapshot: {destination}")
    destination.mkdir(parents=True)
    prices = pd.read_csv(source / "prices.csv", parse_dates=["date"])
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    audit = json.loads((source / "audit.json").read_text(encoding="utf-8"))
    provenance = json.loads((source / "provenance.json").read_text(encoding="utf-8"))
    securities = pd.read_csv(source / "securities.csv", keep_default_na=False)
    prior_exceptions = pd.read_csv(source / "exceptions.csv", keep_default_na=False).to_dict("records")
    excluded = []
    for ticker, group in prices.groupby("ticker", sort=True):
        reasons = invalid_price_reasons(group)
        if reasons:
            excluded.append({"ticker": ticker, "provider_ticker": ticker,
                             "exception": "PROVIDER_PRICE_CONTRACT_VIOLATION",
                             "details": ";".join(reasons),
                             "action": "WHOLE_SECURITY_EXCLUDED_NO_VALUE_OR_ROW_REPAIR"})
    excluded_symbols = {row["ticker"] for row in excluded}
    if not excluded_symbols:
        raise ValueError("No invalid securities found; derivation would be an unexplained copy")
    prices = prices[~prices.ticker.isin(excluded_symbols)].copy()
    securities = securities[~securities.ticker.isin(excluded_symbols)].copy()
    manifest["universe_symbols"] = [t for t in manifest["universe_symbols"] if t not in excluded_symbols]
    manifest["parent_snapshot"] = str(source.resolve())
    manifest["whole_security_exclusions"] = sorted(excluded_symbols)
    audit["derived_exclusions"] = excluded
    audit["accepted_symbols"] = sorted(prices.ticker.unique())
    audit["exceptions"] = prior_exceptions + excluded
    provenance["extracted_at"] = datetime.now(timezone.utc).isoformat()
    provenance["derivation"] = "Whole-security exclusion only; no provider value or row repaired"
    provenance["parent_audit_sha256"] = sha256((source / "audit.json").read_bytes()).hexdigest()
    prices.to_csv(destination / "prices.csv", index=False)
    securities.to_csv(destination / "securities.csv", index=False)
    pd.DataFrame(prior_exceptions + excluded).to_csv(destination / "exceptions.csv", index=False)
    for name in ("sessions.csv",):
        shutil.copy2(source / name, destination / name)
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    (destination / "audit.json").write_text(json.dumps(audit, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    provenance["verification_evidence"] = {"audit_file": "audit.json",
        "sha256": sha256((destination / "audit.json").read_bytes()).hexdigest(),
        "parent_snapshot": str(source.resolve())}
    (destination / "provenance.json").write_text(json.dumps(provenance, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    return BuildResult(destination, provenance["review_status"], len(prices),
                       prices.ticker.nunique(), len(prior_exceptions) + len(excluded))


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument("--destination", required=True)
    parser.add_argument("--universe", default=str(ROOT / "cache/universe/sp500_2026-09-15.csv"))
    parser.add_argument("--start", default="2014-01-01")
    parser.add_argument("--end", default="2025-12-31")
    parser.add_argument("--symbols", nargs="*")
    parser.add_argument("--resume", action="store_true")
    parser.add_argument("--derive-from")
    args = parser.parse_args()
    if args.derive_from:
        result = derive_eligible_snapshot(args.derive_from, args.destination)
    else:
        result = build_primary_snapshot(args.destination, args.universe, args.start, args.end, args.symbols, args.resume)
    print(json.dumps({**result.__dict__, "directory": str(result.directory)}, default=str))


if __name__ == "__main__":
    main()
