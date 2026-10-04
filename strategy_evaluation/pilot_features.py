"""Cheap causal baseline features, reusable by the existing JSON combination engine."""
import numpy as np
import pandas as pd


def sma_distance_features(prices, sessions, window=20):
    if isinstance(window, bool) or not isinstance(window, int) or window < 2:
        raise ValueError("window must be an integer >= 2")
    if prices.duplicated(["ticker", "date"]).any():
        raise ValueError("Duplicate ticker-date prices")
    dates = pd.to_datetime(sessions.date)
    if dates.duplicated().any() or not dates.is_monotonic_increasing:
        raise ValueError("Sessions must be unique and sorted")
    if not sessions.close_at.astype(str).str.contains(r"(?:Z|[+-]\d{2}:\d{2})$", regex=True).all():
        raise ValueError("Session close timestamps need timezone")
    closes = pd.to_datetime(sessions.close_at, utc=True)
    if list(closes.dt.tz_convert("America/New_York").dt.date) != list(dates.dt.date):
        raise ValueError("Session close date mismatch")
    output = []
    for ticker, group in prices.groupby("ticker", sort=True):
        group = group.copy()
        group.index = pd.to_datetime(group.date)
        if not set(group.index).issubset(set(dates)):
            raise ValueError("Prices outside calendar")
        close = pd.to_numeric(group.split_adj_close, errors="coerce").reindex(pd.DatetimeIndex(dates))
        close = close.where(np.isfinite(close) & (close > 0))
        # Reindex first: a missing session invalidates the window, rather than silently shortening time.
        mean = close.rolling(window, min_periods=window).mean()
        distance = close / mean - 1
        for idx, value in enumerate(distance):
            if not np.isfinite(value):
                continue
            day = dates.iloc[idx].date().isoformat()
            output.append(dict(ticker=ticker, date=day, feature="sma_distance", value=float(value),
                               available_at=closes.iloc[idx].isoformat(), feature_version=f"sma{window}_v1",
                               source_event_id=f"{ticker}:{day}:sma{window}_v1"))
    return pd.DataFrame(output, columns=["ticker", "date", "feature", "value", "available_at",
                                         "feature_version", "source_event_id"])


def prepare_pilot(source, destination, start, end):
    """Create a new snapshot with a cheap baseline; never modify the source bundle."""
    import json
    import shutil
    from pathlib import Path
    from .snapshot import load_snapshot, read_table
    source, destination = Path(source), Path(destination)
    _, manifest = load_snapshot(source)
    prices = read_table(source / ("prices.parquet" if (source / "prices.parquet").exists() else "prices.csv"))
    features = sma_distance_features(prices, pd.read_csv(source / "sessions.csv"))
    if features.empty:
        raise ValueError("No pilot features: at least 20 consecutive valid sessions required")
    definition = dict(source_project="2trading", source_family="engine_validation",
                      strategy_code="SMA20_PILOT", strategy_name="SMA20 pipeline pilot", version="v1",
                      experiment_id="sma20_pipeline_pilot", stage="BASELINE",
                      hypothesis="Close above trailing SMA20 yields same-close candidates without future prices",
                      changes="Technical baseline only; not RMSE2/S3/S8 migration or profitability selection",
                      validation_plan="Check independent SMA calculation, 5-session exits, open lots and slot rejection",
                      required_lookback_sessions=20,
                      parameters=dict(entry=dict(feature="sma_distance", op="gt", value=0),
                                      rank_feature="sma_distance", max_holding_sessions=5,
                                      feature_max_age_sessions=0),
                      backtest=dict(start_date=str(start), end_date=str(end)))
    destination.mkdir(parents=True, exist_ok=False)
    for name in ("manifest.json", "sessions.csv", "securities.csv", "prices.csv", "prices.parquet", "provenance.json"):
        if (source / name).exists():
            shutil.copy2(source / name, destination / name)
    # Keep the pilot portable across pandas/pyarrow builds. Snapshot loading
    # treats features.csv and features.parquet identically.
    features.to_csv(destination / "features.csv", index=False)
    (destination / "pilot_definition.json").write_text(json.dumps(definition, indent=2)+"\n", encoding="utf-8")
    return definition


def main():
    import argparse
    parser=argparse.ArgumentParser()
    parser.add_argument("--snapshot", required=True)
    parser.add_argument("--destination", required=True)
    parser.add_argument("--start", required=True)
    parser.add_argument("--end", required=True)
    args=parser.parse_args()
    prepare_pilot(args.snapshot,args.destination,args.start,args.end)
    print(args.destination)


if __name__ == "__main__":
    main()
