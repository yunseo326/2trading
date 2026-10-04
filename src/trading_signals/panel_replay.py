"""Replay causal panel-based residual, PCA, and sector signal atoms.

The estimators are the already-tested research primitives: factor and PCA
models fit through t-1 and produce a residual for t.  Continuous panel values
are stored wide by ticker/session; threshold transitions and cross-sectional
Top-10 selections are stored as sparse signal rows.
"""

from __future__ import annotations

import argparse
from concurrent.futures import ProcessPoolExecutor
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path

import numpy as np
import pandas as pd

from .primitives.research import (
    SECTOR_ETFS,
    causal_factor_residuals,
    causal_pca_residuals,
    cumulative_residual_level,
    log_returns,
    month_end_signal_dates,
    normalize_ohlcv,
    rolling_rmse_lower_state,
    rolling_zscore,
)
from .atoms import _normalise_prices
from .replay import _hash_file, _load_price


ROOT = Path(__file__).resolve().parents[2]
FACTOR_WINDOWS = (60, 120)
PCA_CONFIGS = ((60, 3), (120, 3), (60, 5))


def _stack(frame: pd.DataFrame, name: str) -> pd.Series:
    out = frame.rename_axis(index="date", columns="ticker").stack()
    out.name = name
    return out


def _channel_worker(payload: tuple[str, str, pd.Series]):
    label, ticker, level = payload
    try:
        state = rolling_rmse_lower_state(level, window=250, refit_every=21, mult=2.0)
        z = rolling_zscore(level, 60)
        return label, ticker, state.trend, state.rmse, state.below, z, None
    except Exception as exc:
        return label, ticker, None, None, None, None, f"{type(exc).__name__}: {exc}"


def _top_n_rows(scores: pd.DataFrame, dates: pd.DatetimeIndex, n: int,
                largest: bool) -> list[tuple[pd.Timestamp, str, float]]:
    rows: list[tuple[pd.Timestamp, str, float]] = []
    for date in dates:
        if date not in scores.index:
            continue
        values = scores.loc[date].dropna().rename_axis("ticker").reset_index(name="score")
        if values.empty:
            continue
        values["ticker"] = values.ticker.astype(str)
        values = values.sort_values(["score", "ticker"],
                                    ascending=[not largest, True], kind="mergesort").head(n)
        rows.extend((pd.Timestamp(date), str(r.ticker), float(r.score))
                    for r in values.itertuples(index=False))
    return rows


def _sector_relative(closes: pd.DataFrame, sector_closes: pd.DataFrame,
                     ticker_to_sector: dict[str, str], lookback: int) -> pd.DataFrame:
    stock = closes / closes.shift(lookback) - 1.0
    out = pd.DataFrame(np.nan, index=closes.index, columns=closes.columns)
    for ticker in closes:
        sector = ticker_to_sector.get(str(ticker))
        if sector in sector_closes:
            out[ticker] = stock[ticker] - (
                sector_closes[sector] / sector_closes[sector].shift(lookback) - 1.0
            )
    return out


def _sector_standardize(scores: pd.DataFrame,
                        ticker_to_sector: dict[str, str]) -> pd.DataFrame:
    out = pd.DataFrame(np.nan, index=scores.index, columns=scores.columns)
    groups: dict[str, list[str]] = {}
    for ticker in scores:
        groups.setdefault(ticker_to_sector.get(str(ticker), "UNKNOWN"), []).append(str(ticker))
    for tickers in groups.values():
        block = scores[tickers]
        std = block.std(axis=1, ddof=0).replace(0, np.nan)
        out[tickers] = block.sub(block.mean(axis=1), axis=0).div(std, axis=0)
    return out


def _signal_rows(atom: str, selected: list[tuple[pd.Timestamp, str, float]],
                 available: dict[str, str], close: pd.DataFrame, kind: str,
                 parameters: dict, direction: str = "LONG") -> list[dict]:
    rows = []
    encoded = json.dumps(parameters, sort_keys=True)
    for date, ticker, score in selected:
        day = date.date().isoformat()
        price = close.at[date, ticker] if date in close.index and ticker in close else np.nan
        rows.append({
            "ticker": ticker, "date": day, "available_at": available.get(day),
            "signal_id": f"{atom}:{ticker}:{day}", "atom": atom,
            "signal_kind": kind, "direction": direction, "score": score,
            "close": float(price) if np.isfinite(price) else np.nan,
            "reference_value": np.nan, "distance_pct": np.nan,
            "version": "causal_panel_atoms_v1", "parameters_json": encoded,
            "component_atoms": atom,
        })
    return rows


def _load_inputs(snapshot: Path, universe_path: Path, factor_root: Path):
    manifest = json.loads((snapshot / "manifest.json").read_text(encoding="utf-8"))
    tickers = list(manifest["universe_symbols"])
    sessions = pd.read_csv(snapshot / "sessions.csv")
    calendar = pd.DatetimeIndex(pd.to_datetime(sessions.date)).sort_values()
    available = dict(zip(sessions.date.astype(str), sessions.close_at.astype(str)))
    closes = pd.DataFrame(index=calendar, columns=tickers, dtype=float)
    exceptions = []
    for ticker in tickers:
        try:
            frame = _normalise_prices(_load_price(snapshot, ticker))
            closes[ticker] = frame.Close.reindex(calendar)
        except Exception as exc:
            exceptions.append({"ticker": ticker, "category": "PRICE_READ_FAILED",
                               "details": f"{type(exc).__name__}: {exc}"})
    universe = pd.read_csv(universe_path)
    ticker_to_sector = universe.set_index("ticker").sector.astype(str).to_dict()
    missing_sector = sorted(set(tickers) - set(ticker_to_sector))
    for ticker in missing_sector:
        exceptions.append({"ticker": ticker, "category": "SECTOR_MAPPING_MISSING", "details": ""})
    factors = {}
    factor_hashes = {}
    for ticker in ("SPY", *SECTOR_ETFS.values()):
        path = factor_root / f"{ticker}_1d_20y.parquet"
        if not path.exists():
            raise FileNotFoundError(f"factor cache missing: {path}")
        frame = normalize_ohlcv(pd.read_parquet(path))
        factors[ticker] = frame.Close.reindex(calendar)
        factor_hashes[ticker] = _hash_file(path)
    return manifest, closes, pd.DataFrame(factors, index=calendar), ticker_to_sector, available, exceptions, factor_hashes


def replay(snapshot: Path, output_root: Path, universe_path: Path, factor_root: Path,
           start: str, end: str, workers: int) -> Path:
    snapshot = snapshot.resolve(); output_root = output_root.resolve()
    universe_path = universe_path.resolve(); factor_root = factor_root.resolve()
    (manifest_source, closes, factor_closes, ticker_to_sector, available,
     exceptions, factor_hashes) = _load_inputs(snapshot, universe_path, factor_root)
    returns = log_returns(closes)
    factor_returns = log_returns(factor_closes)
    sector_returns = pd.DataFrame({
        sector: factor_returns[etf] for sector, etf in SECTOR_ETFS.items()
    }, index=closes.index)
    sector_closes = pd.DataFrame({
        sector: factor_closes[etf] for sector, etf in SECTOR_ETFS.items()
    }, index=closes.index)

    feature_frames: dict[str, pd.DataFrame] = {}
    levels: dict[str, pd.DataFrame] = {}
    for window in FACTOR_WINDOWS:
        residual = causal_factor_residuals(
            returns, factor_returns["SPY"], sector_returns, ticker_to_sector, window,
        )
        label = f"sector_ols{window}"
        feature_frames[f"{label}_residual"] = residual
        levels[label] = cumulative_residual_level(residual)

    for window, components in PCA_CONFIGS:
        residual, errs = causal_pca_residuals(
            returns, window, components, refit_every=21, min_universe=100,
        )
        label = f"pca{window}_k{components}"
        feature_frames[f"{label}_residual"] = residual
        levels[label] = cumulative_residual_level(residual)
        for err in errs:
            exceptions.append({"ticker": "", "category": err.get("category"),
                               "details": f"{label}:{err.get('date')}:{err.get('detail')}"})

    payloads = [(label, str(ticker), level[ticker])
                for label, level in levels.items() for ticker in level.columns]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for label, ticker, trend, rmse, below, z, error in pool.map(
                _channel_worker, payloads, chunksize=8):
            if error:
                exceptions.append({"ticker": ticker, "category": "PANEL_FEATURE_FAILED",
                                   "details": f"{label}:{error}"})
                continue
            for suffix, values in (("level", levels[label][ticker]), ("trend", trend),
                                   ("rmse", rmse), ("below_rmse2", below), ("z60", z)):
                key = f"{label}_{suffix}"
                if key not in feature_frames:
                    feature_frames[key] = pd.DataFrame(
                        np.nan, index=closes.index, columns=closes.columns, dtype=float
                    )
                feature_frames[key][ticker] = values

    rel5 = _sector_relative(closes, sector_closes, ticker_to_sector, 5)
    rel20 = _sector_relative(closes, sector_closes, ticker_to_sector, 20)
    blend = (rel5.rank(axis=1, pct=True) + rel20.rank(axis=1, pct=True)) / 2.0
    feature_frames.update({"sector_relative_5d": rel5, "sector_relative_20d": rel20,
                           "sector_relative_blend_rank": blend})

    for lookback, skip, name in ((252, 21, "12_1"), (189, 21, "9_1"), (252, 42, "12_2")):
        raw = closes.shift(skip) / closes.shift(lookback) - 1.0
        feature_frames[f"sector_neutral_momentum_{name}"] = _sector_standardize(raw, ticker_to_sector)
    for lookback in (21, 63, 126):
        feature_frames[f"residual_momentum_{lookback}d"] = (
            feature_frames["sector_ols60_residual"].rolling(lookback, min_periods=lookback).sum()
        )
    # Legacy XS_MOM/MOM126 is an absolute 126-session price return ranked
    # cross-sectionally at month end.  Keep it distinct from both the
    # sector-neutral and factor-residual momentum families.
    feature_frames["cross_sectional_momentum_126d"] = closes / closes.shift(126) - 1.0

    keys = _stack(closes, "close").dropna().index
    features = pd.DataFrame(index=keys)
    features["close"] = _stack(closes, "close").reindex(keys)
    for name, frame in feature_frames.items():
        features[name] = _stack(frame, name).reindex(keys)
    features = features.reset_index()
    features["sector"] = features.ticker.map(ticker_to_sector)
    features["date"] = pd.to_datetime(features.date).dt.strftime("%Y-%m-%d")
    features = features[features.date.between(start, end)].sort_values(["ticker", "date"])

    signal_rows: list[dict] = []
    for label in levels:
        below = feature_frames[f"{label}_below_rmse2"].fillna(False).astype(bool)
        transition = below & ~below.shift(1, fill_value=False)
        selected = [(pd.Timestamp(d), str(t), float(
            (feature_frames[f"{label}_trend"].at[d, t] - 2 * feature_frames[f"{label}_rmse"].at[d, t]
             - feature_frames[f"{label}_level"].at[d, t]) / feature_frames[f"{label}_rmse"].at[d, t]))
                    for d, t in transition.stack()[lambda x: x].index]
        atom = f"{label}_rmse2_lower_break"
        signal_rows += _signal_rows(atom, selected, available, closes, "PANEL_EVENT",
                                    {"channel_window": 250, "refit_every": 21, "mult": 2.0})
        z = feature_frames[f"{label}_z60"]
        zcross = z.lt(-2.0) & ~z.shift(1).lt(-2.0).fillna(False)
        selected = [(pd.Timestamp(d), str(t), float(-z.at[d, t]))
                    for d, t in zcross.stack()[lambda x: x].index]
        atom = f"{label}_z60_below_neg2"
        signal_rows += _signal_rows(atom, selected, available, closes, "PANEL_EVENT",
                                    {"z_window": 60, "threshold": -2.0})

    daily_dates = closes.index[(closes.index >= pd.Timestamp(start)) & (closes.index <= pd.Timestamp(end))]
    for name, frame, params in (
        ("sector_reversal_bottom10_5d", rel5, {"lookback": 5, "bottom_n": 10}),
        ("sector_reversal_bottom10_20d", rel20, {"lookback": 20, "bottom_n": 10}),
        ("sector_reversal_bottom10_blend5d20d", blend,
         {"lookbacks": [5, 20], "weights": [0.5, 0.5], "bottom_n": 10}),
    ):
        selected = _top_n_rows(frame, daily_dates, 10, largest=False)
        signal_rows += _signal_rows(name, selected, available, closes, "PANEL_SELECTION", params)

    monthly_dates = month_end_signal_dates(daily_dates)
    for name in ("12_1", "9_1", "12_2"):
        frame = feature_frames[f"sector_neutral_momentum_{name}"]
        atom = f"sector_neutral_momentum_top10_{name}"
        signal_rows += _signal_rows(atom, _top_n_rows(frame, monthly_dates, 10, True),
                                    available, closes, "PANEL_SELECTION",
                                    {"version": name, "top_n": 10, "rebalance": "monthly"})
    for lookback in (21, 63, 126):
        frame = feature_frames[f"residual_momentum_{lookback}d"]
        atom = f"sector_residual_momentum_top10_{lookback}d"
        signal_rows += _signal_rows(atom, _top_n_rows(frame, monthly_dates, 10, True),
                                    available, closes, "PANEL_SELECTION",
                                    {"factor_window": 60, "lookback": lookback,
                                     "top_n": 10, "rebalance": "monthly"})
    xs_frame = feature_frames["cross_sectional_momentum_126d"]
    signal_rows += _signal_rows(
        "cross_sectional_momentum_top10_126d",
        _top_n_rows(xs_frame, monthly_dates, 10, True),
        available, closes, "PANEL_SELECTION",
        {"lookback": 126, "top_n": 10, "rebalance": "monthly"},
    )
    signals = pd.DataFrame(signal_rows)
    signals = signals[signals.date.between(start, end)].sort_values(["date", "ticker", "atom"])
    if features.duplicated(["ticker", "date"]).any():
        raise ValueError("duplicate panel feature keys")
    if signals.signal_id.duplicated().any():
        raise ValueError("duplicate panel signal ids")

    definition = {
        "experiment_id": "panel_residual_pca_sector_atoms", "start_date": start, "end_date": end,
        "universe_as_of_date": manifest_source.get("universe_as_of_date"),
        "snapshot_manifest_sha256": _hash_file(snapshot / "manifest.json"),
        "panel_replay_sha256": _hash_file(Path(__file__)),
        "research_primitives_sha256": _hash_file(Path(__file__).parent / "primitives" / "research.py"),
        "universe_sha256": _hash_file(universe_path), "factor_hashes": factor_hashes,
        "factor_price_contract": "legacy_auto_adjusted_cache",
        "stock_price_contract": "primary_split_adjusted_snapshot",
        "feature_contract": "WIDE_CAUSAL_PANEL_ATOMS_V1",
        "factor_windows": list(FACTOR_WINDOWS), "pca_configs": [list(x) for x in PCA_CONFIGS],
    }
    digest = hashlib.sha256(json.dumps(definition, sort_keys=True).encode()).hexdigest()
    run_id = f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}_{digest[:12]}"
    destination = output_root / run_id; destination.mkdir(parents=True, exist_ok=False)
    features.to_parquet(destination / "panel_atom_features.parquet", index=False)
    signals.to_parquet(destination / "signals.parquet", index=False)
    signals.groupby(["signal_kind", "atom"], as_index=False).agg(
        signal_count=("signal_id", "size"), ticker_count=("ticker", "nunique"),
        first_date=("date", "min"), last_date=("date", "max")
    ).to_csv(destination / "summary.csv", index=False)
    pd.DataFrame(exceptions, columns=["ticker", "category", "details"]).to_csv(
        destination / "exceptions.csv", index=False)
    definition.update({
        "run_id": run_id, "definition_hash": digest,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "requested_tickers": len(closes.columns), "feature_rows": len(features),
        "feature_columns": len(features.columns), "signal_rows": len(signals),
        "signal_atoms": int(signals.atom.nunique()), "exception_rows": len(exceptions),
    })
    (destination / "manifest.json").write_text(
        json.dumps(definition, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return destination


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, default=ROOT / "experiments" / "signal_atoms")
    parser.add_argument("--universe", type=Path, default=ROOT / "cache" / "universe" / "sp500_2026-09-15.csv")
    parser.add_argument("--factor-root", type=Path, default=ROOT / "cache" / "prices")
    parser.add_argument("--start", default="2015-01-01"); parser.add_argument("--end", default="2025-12-31")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args()
    print(replay(args.snapshot, args.output_root, args.universe, args.factor_root,
                 args.start, args.end, args.workers))


if __name__ == "__main__":
    main()
