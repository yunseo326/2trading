"""Offline, explicit-price snapshot adapter. No provider fallback/download."""
from datetime import date
from pathlib import Path
import json
import pandas as pd

from .data_provider import InMemoryDataProvider
from .interfaces import SecurityMetadata


def read_table(path):
    return pd.read_parquet(path) if Path(path).suffix == ".parquet" else pd.read_csv(path)


def load_snapshot(directory):
    directory = Path(directory)
    manifest = json.loads((directory / "manifest.json").read_text(encoding="utf-8"))
    for field in ("provider", "calendar_source", "universe_name", "universe_as_of_date", "universe_symbols", "price_basis"):
        if field not in manifest:
            raise ValueError(f"snapshot manifest missing {field}")
    if manifest["price_basis"] != "RAW_AND_SPLIT_ONLY":
        raise ValueError("Snapshot must provide raw and split-only prices; legacy adjusted prices are not accepted")
    if manifest["calendar_source"] != "NYSE" and not manifest.get("synthetic", False):
        raise ValueError("Production snapshots require NYSE regular-session calendar")
    calendar = pd.read_csv(directory / "sessions.csv")
    if not calendar.close_at.astype(str).str.contains(r"(?:Z|[+-]\d{2}:\d{2})$", regex=True).all():
        raise ValueError("Session close_at requires an explicit timezone")
    closes = pd.to_datetime(calendar.close_at, utc=True)
    dates = pd.to_datetime(calendar.date).dt.date.tolist()
    if dates != sorted(set(dates)) or closes.dt.tz_convert("America/New_York").dt.date.tolist() != dates:
        raise ValueError("Invalid session dates or close timestamps")
    metadata = pd.read_csv(directory / "securities.csv", keep_default_na=False)
    if metadata.ticker.duplicated().any():
        raise ValueError("Duplicate security metadata")
    meta = {}
    for row in metadata.to_dict("records"):
        if row.get("listing_date_source") not in {"PROVIDER", "INFERRED"}:
            raise ValueError("listing_date_source must be PROVIDER or INFERRED")
        meta[row["ticker"]] = SecurityMetadata(row["ticker"],
            date.fromisoformat(row["listing_date"]) if row["listing_date"] else None,
            date.fromisoformat(row["delisting_date"]) if row.get("delisting_date") else None,
            row["listing_date_source"])
    prices = read_table(directory / ("prices.parquet" if (directory / "prices.parquet").exists() else "prices.csv"))
    if prices.duplicated(["ticker", "date"]).any():
        raise ValueError("Duplicate ticker-date prices")
    required = {f"{p}_{s}" for p in ("raw", "split_adj") for s in ("open", "high", "low", "close")}
    if not required.issubset(prices.columns) or not {"split_factor", "split_event"}.issubset(prices.columns):
        raise ValueError("Missing price families or split metadata")
    for col in required:
        if (pd.to_numeric(prices[col], errors="coerce") <= 0).any():
            raise ValueError(f"Nonpositive price in {col}")
    if not set(prices.split_event.dropna().unique()).issubset({True, False, 0, 1}):
        raise ValueError("split_event must be boolean")
    frames = {ticker: part.drop(columns="ticker").set_index("date") for ticker, part in prices.groupby("ticker")}
    if not set(pd.to_datetime(prices.date).dt.date).issubset(dates):
        raise ValueError("Price dates must be members of the supplied regular-session calendar")
    for ticker, security in list(meta.items()):
        if security.listing_date is None and ticker in frames:
            first = pd.to_datetime(frames[ticker].index).min().date()
            meta[ticker] = SecurityMetadata(ticker, first, security.delisting_date, "INFERRED")
    universe = manifest["universe_symbols"]
    if not universe or len(universe) != len(set(universe)) or not set(universe).issubset(meta):
        raise ValueError("Universe must be nonempty, unique and have security metadata")
    provider = InMemoryDataProvider(frames, dates, meta, manifest["calendar_source"])
    provider.name = manifest["provider"]
    provider.session_closes = dict(zip(dates, closes))
    provider.warnings = [dict(ticker=t, reason="LISTING_DATE_INFERRED")
                         for t, m in meta.items() if m.listing_date_source == "INFERRED"]
    return provider, manifest
