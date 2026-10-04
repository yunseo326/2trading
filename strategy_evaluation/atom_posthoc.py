"""ATOM_POSTHOC_V1: reproducible, full-period post-hoc diagnostics for canonical atoms.

This is deliberately separate from Core backtests and ATOM_EDA_V1.  It describes
overlapping close-to-close events; it never promotes a rule into the atom catalog.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from html import escape
from pathlib import Path
import itertools
import json
import math
import os
import platform
import socket
import sys
import time
import traceback
import uuid

import numpy as np
import pandas as pd

from .atom_eda import (_load_catalog, _read_atom, _resolve, _select_entries,
                       _event_rows, catalog_selectors, SPARSE_KIND)
from .storage import file_hash, write_json


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_OUTPUT_ROOT = ROOT / "experiments/atom_posthoc_runs"
CONTRACT = "ATOM_POSTHOC_V1"
SEMANTIC_CATEGORICAL = {"month", "quarter", "day_of_week"}
OUTPUT_TABLES = [
    "summary.csv", "regime_metrics.csv", "time_metrics.csv", "feature_bins.csv",
    "feature_importance.csv", "candidate_rules.csv", "candidate_stability.csv",
    "top_bottom_examples.csv", "concentration.csv", "data_quality.csv",
    "model_diagnostics.csv", "fold_assignments.csv", "rule_search_audit.csv",
    "feature_specifications.csv",
]
REQUIRED_FILES = OUTPUT_TABLES + ["candidate_definitions.json", "analysis_report.html", "manifest.json"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _number(value):
    try:
        return None if pd.isna(value) or not np.isfinite(value) else float(value)
    except TypeError:
        return None


def _hash_json(value) -> str:
    return sha256(json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode()).hexdigest()


def _write_csv(path: Path, rows: list[dict]) -> None:
    pd.DataFrame(rows).to_csv(path, index=False)


def _semantic_kind(entry: dict) -> str:
    if entry["id"] in SEMANTIC_CATEGORICAL:
        return "DERIVED_STATE_CATEGORICAL"
    kind = entry.get("kind")
    if kind == SPARSE_KIND:
        return "SPARSE_EVENT"
    if kind == "bool":
        return "BOOLEAN_STATE"
    if kind in {"double", "float", "float64", "int8", "int16", "int32", "int64"}:
        return "DERIVED_STATE_NUMERIC"
    return "DERIVED_STATE_CATEGORICAL"


def _regime_series(spy: pd.DataFrame) -> pd.Series:
    """Vector equivalent of RegimeClassifier, including its 220-session gate."""
    close = spy["split_adj_close"].astype(float)
    dma = close.rolling(200, min_periods=200).mean()
    prior = dma.shift(20)
    valid = np.arange(len(spy)) >= 219
    result = np.full(len(spy), "UNKNOWN", dtype=object)
    bull = valid & (close.to_numpy() > dma.to_numpy()) & (dma.to_numpy() > prior.to_numpy())
    bear = valid & (close.to_numpy() < dma.to_numpy()) & (dma.to_numpy() < prior.to_numpy())
    side = valid & np.isfinite(close.to_numpy()) & np.isfinite(dma.to_numpy()) & np.isfinite(prior.to_numpy()) & ~bull & ~bear
    result[bull], result[bear], result[side] = "BULL", "BEAR", "SIDEWAYS"
    return pd.Series(result, index=spy.index)


def _load_context(snapshot: Path, definition: dict):
    cols = ["ticker", "date", "split_adj_open", "split_adj_high", "split_adj_low",
            "split_adj_close", "volume"]
    prices = pd.read_csv(snapshot / "prices.csv", usecols=cols)
    prices["date"] = pd.to_datetime(prices.date)
    start, end = pd.Timestamp(definition["start_date"]), pd.Timestamp(definition["end_date"])
    # Keep the snapshot warm-up so signal-day features at the start remain causal.
    prices = prices[prices.date <= end].sort_values(["ticker", "date"]).reset_index(drop=True)
    g = prices.groupby("ticker", sort=False, group_keys=False)
    close, high, low, opn, volume = (prices[c].astype(float) for c in
                                     ("split_adj_close", "split_adj_high", "split_adj_low", "split_adj_open", "volume"))
    prev = g.split_adj_close.shift(1).astype(float)
    tr = pd.concat([(high-low), (high-prev).abs(), (low-prev).abs()], axis=1).max(axis=1)
    # Wilder ATR: EWM alpha=1/14, min_periods=14, no future data.
    atr = tr.groupby(prices.ticker, sort=False).transform(
        lambda x: x.ewm(alpha=1/14, adjust=False, min_periods=14).mean())
    feat = prices[["ticker", "date"]].copy()
    feat["atr14_pct"] = atr / close
    feat["atr14_pct_change_5"] = feat.groupby(prices.ticker).atr14_pct.pct_change(5)
    for n in (5, 20, 60):
        feat[f"return_{n}"] = g.split_adj_close.pct_change(n)
    for n in (20, 50, 200):
        sma = g.split_adj_close.transform(lambda x, n=n: x.rolling(n, min_periods=n).mean())
        feat[f"sma{n}_distance"] = close / sma - 1
    for n in (20, 252):
        prior_high = g.split_adj_high.transform(lambda x, n=n: x.rolling(n, min_periods=n).max())
        feat[f"high{n}_distance"] = close / prior_high - 1
    feat["prior_range"] = (high-low) / prev
    feat["gap"] = opn / prev - 1
    feat["intraday_return"] = close / opn - 1
    feat["close_location"] = (close-low) / (high-low).replace(0, np.nan)
    feat["volume_multiple_20"] = volume / g.volume.transform(lambda x: x.rolling(20, min_periods=20).mean())
    feat["dollar_liquidity_20"] = (close*volume).groupby(prices.ticker).transform(
        lambda x: x.rolling(20, min_periods=20).mean())

    spy = prices[prices.ticker.eq("SPY")].set_index("date").sort_index()
    spy_close = spy.split_adj_close.astype(float)
    for n in (5, 20, 60):
        feat[f"spy_return_{n}"] = feat.date.map(spy_close.pct_change(n))
    feat["spy_volatility_20"] = feat.date.map(spy_close.pct_change().rolling(20, min_periods=20).std())
    feat["market_regime"] = feat.date.map(_regime_series(spy))

    sessions = pd.DatetimeIndex(pd.read_csv(snapshot / "sessions.csv", usecols=["date"]).date.pipe(pd.to_datetime).drop_duplicates().sort_values())
    sessions = sessions[(sessions >= start) & (sessions <= end)]
    base = prices[prices.date.between(start, end)].copy()
    return base, feat[feat.date.between(start, end)].copy(), spy_close, sessions


def _outcomes(events: pd.DataFrame, prices: pd.DataFrame, spy_close: pd.Series,
              sessions: pd.DatetimeIndex, horizon: int) -> pd.DataFrame:
    mapping = pd.Series(sessions, index=sessions).shift(-horizon)
    work = events.copy()
    work["target_date"] = work.date.map(mapping)
    px = prices.set_index(["ticker", "date"])
    keys0 = pd.MultiIndex.from_arrays([work.ticker, work.date])
    keys1 = pd.MultiIndex.from_arrays([work.ticker, work.target_date])
    entry = px.split_adj_close.reindex(keys0).to_numpy(float)
    future = px.split_adj_close.reindex(keys1).to_numpy(float)
    work["raw_return"] = future / entry - 1
    spy0, spy1 = work.date.map(spy_close), work.target_date.map(spy_close)
    work["spy_excess_return"] = work.raw_return - (spy1.to_numpy()/spy0.to_numpy()-1)
    # Same-date investable universe comparison (SPY is excluded).
    investable = prices[~prices.ticker.eq("SPY")].copy()
    all_target = investable.date.map(mapping)
    pxi = prices.set_index(["ticker", "date"]).split_adj_close
    all_future = pxi.reindex(pd.MultiIndex.from_arrays([investable.ticker, all_target])).to_numpy(float)
    investable["fwd"] = all_future / investable.split_adj_close.to_numpy(float) - 1
    market = investable.groupby("date").fwd.agg(["mean", "count"])
    universe_size = investable.groupby("date").ticker.nunique()
    work["universe_excess_return"] = work.raw_return - work.date.map(market["mean"])
    work["universe_comparison_count"] = work.date.map(market["count"])
    work["universe_missing_rate"] = 1 - work.universe_comparison_count / work.date.map(universe_size)
    # Close-entry excursion starts on the next session, never on signal-day high/low.
    lows, highs = [], []
    for step in range(1, horizon + 1):
        d = work.date.map(pd.Series(sessions, index=sessions).shift(-step))
        key = pd.MultiIndex.from_arrays([work.ticker, d])
        lows.append(px.split_adj_low.reindex(key).to_numpy(float)/entry-1)
        highs.append(px.split_adj_high.reindex(key).to_numpy(float)/entry-1)
    low_stack, high_stack = np.vstack(lows), np.vstack(highs)
    low_valid, high_valid = np.isfinite(low_stack).any(axis=0), np.isfinite(high_stack).any(axis=0)
    work["mae"], work["mfe"] = np.nan, np.nan
    work.loc[low_valid, "mae"] = np.nanmin(low_stack[:, low_valid], axis=0)
    work.loc[high_valid, "mfe"] = np.nanmax(high_stack[:, high_valid], axis=0)
    return work


def _metrics(values: pd.Series) -> dict:
    x = pd.to_numeric(values, errors="coerce").dropna()
    if x.empty:
        return {k: None for k in ("mean_return", "median_return", "positive_rate", "p10_return",
                                   "p90_return", "cvar10_return", "positive_return_sum", "negative_return_sum")}
    p10 = x.quantile(.10)
    return {"mean_return": _number(x.mean()), "median_return": _number(x.median()),
            "positive_rate": _number(x.gt(0).mean()), "p10_return": _number(p10),
            "p90_return": _number(x.quantile(.90)), "cvar10_return": _number(x[x <= p10].mean()),
            "positive_return_sum": _number(x[x > 0].sum()), "negative_return_sum": _number(x[x < 0].sum())}


def _trimmed(values: pd.Series, pct: float) -> float | None:
    x = pd.to_numeric(values, errors="coerce").dropna().sort_values(ascending=False)
    positive = x[x > 0]
    remove = int(math.ceil(len(x) * pct))
    if remove:
        x = x.drop(positive.head(remove).index)
    return _number(x.mean()) if len(x) else None


def _predicate_mask(frame: pd.DataFrame, predicate: dict) -> pd.Series:
    value = frame[predicate["feature"]]
    known = value.notna()
    op, target = predicate["op"], predicate["value"]
    if op == "<=": mask = value <= target
    elif op == ">=": mask = value >= target
    elif op == "<": mask = value < target
    elif op == ">": mask = value > target
    elif op == "==": mask = value.astype(str) == str(target)
    elif op == "!=": mask = value.astype(str) != str(target)
    else: raise ValueError(op)
    # Unknown never passes, including != (the DSL equivalent of NOT/equality exclusion).
    return known & mask.fillna(False)


def _candidate_predicates(frame: pd.DataFrame, features: list[str], semantic: str) -> list[dict]:
    predicates = []
    for feature in features:
        values = frame[feature]
        if feature == "atom_value" and semantic == "DERIVED_STATE_CATEGORICAL" or values.dtype == object:
            for value in values.dropna().astype(str).value_counts().head(20).index:
                predicates.append({"feature": feature, "op": "==", "value": value, "role": "include"})
                predicates.append({"feature": feature, "op": "!=", "value": value, "role": "exclude"})
        else:
            numeric = pd.to_numeric(values, errors="coerce").dropna()
            for quantile, raw in numeric.quantile([.10, .25, .50, .75, .90]).dropna().items():
                value = float(raw)
                predicates.append({"feature": feature, "op": "<=", "value": value, "quantile": float(quantile), "role": "include"})
                predicates.append({"feature": feature, "op": ">=", "value": value, "quantile": float(quantile), "role": "include"})
                predicates.append({"feature": feature, "op": ">", "value": value, "quantile": float(quantile), "role": "exclude"})
                predicates.append({"feature": feature, "op": "<", "value": value, "quantile": float(quantile), "role": "exclude"})
    return predicates


def _rule_search(frame: pd.DataFrame, features: list[str], semantic: str, minimum: int,
                 max_rules: int = 5000):
    preds = _candidate_predicates(frame, features, semantic)
    masks = [_predicate_mask(frame, p).to_numpy() for p in preds]
    definitions = []
    # Singles, include pairs, and include + explicit exclude. Deterministic cap is in the profile.
    include_ids = [i for i, p in enumerate(preds) if p["role"] == "include"]
    exclude_ids = [i for i, p in enumerate(preds) if p["role"] == "exclude"]
    specs = [((i,), ()) for i in include_ids] + [((), (j,)) for j in exclude_ids]
    specs += [((i, j), ()) for i, j in itertools.combinations(include_ids, 2)
              if preds[i]["feature"] != preds[j]["feature"]]
    specs += [((i,), (j,)) for i in include_ids for j in exclude_ids
              if preds[i]["feature"] != preds[j]["feature"]]
    if semantic.startswith("DERIVED_STATE"):
        # A state atom candidate must retain an explicit original-value state/bin condition.
        specs = [spec for spec in specs if any(preds[i]["feature"] == "atom_value" for i in spec[0])]
    specs = specs[:max_rules]
    baseline = frame.raw_return.mean()
    for includes, excludes in specs:
        mask = np.ones(len(frame), dtype=bool)
        for i in includes + excludes:
            mask &= masks[i]
        chosen = frame.loc[mask, "raw_return"].dropna()
        predicates = [dict(preds[i], role="include") for i in includes] + [dict(preds[i], role="exclude") for i in excludes]
        rid = _hash_json(predicates)[:16]
        status = "ELIGIBLE" if len(chosen) >= minimum else "MIN_SAMPLE"
        met = _metrics(chosen)
        definitions.append({"rule_id": rid, "predicates": predicates, "count": int(len(chosen)),
                            "status": status, "improvement": _number(chosen.mean()-baseline) if len(chosen) else None, **met})
    eligible = [r for r in definitions if r["status"] == "ELIGIBLE"]
    eligible.sort(key=lambda r: (-(r["mean_return"] if r["mean_return"] is not None else -np.inf),
                                 -(r["median_return"] if r["median_return"] is not None else -np.inf),
                                 -r["count"], r["rule_id"]))
    winner = eligible[0] if eligible else None
    selection = "SELECTED"
    if winner is None:
        selection = "NO_ELIGIBLE_RULE"
    elif winner["mean_return"] <= baseline:
        selection = "NO_IMPROVEMENT"
    return definitions, winner, selection


def _paired_block_bootstrap(frame: pd.DataFrame, selected: pd.Series, sessions: pd.DatetimeIndex,
                            *, block: int, resamples: int, seed: int) -> dict:
    """Calendar-block paired CI; dates with no events remain zero-count calendar days."""
    calendar = sessions[(sessions >= frame.date.min()) & (sessions <= frame.date.max())]
    base = frame.groupby("date").raw_return.agg(["sum", "count"]).reindex(calendar, fill_value=0)
    cand = frame[selected].groupby("date").raw_return.agg(["sum", "count"]).reindex(calendar, fill_value=0)
    rng = np.random.default_rng(seed); draws_b, draws_c, draws_d = [], [], []
    starts = np.arange(max(1, len(calendar)-block+1))
    blocks_needed = math.ceil(len(calendar)/block)
    for _ in range(resamples):
        idx = np.concatenate([np.arange(s, min(s+block, len(calendar))) for s in rng.choice(starts, blocks_needed, replace=True)])[:len(calendar)]
        bn, bd = base["sum"].to_numpy()[idx].sum(), base["count"].to_numpy()[idx].sum()
        cn, cd = cand["sum"].to_numpy()[idx].sum(), cand["count"].to_numpy()[idx].sum()
        b = bn/bd if bd else np.nan; c = cn/cd if cd else np.nan
        draws_b.append(b); draws_c.append(c); draws_d.append(c-b)
    def ci(x):
        x = np.asarray(x, float); x = x[np.isfinite(x)]
        return [_number(np.quantile(x, .025)), _number(np.quantile(x, .975))] if len(x) else [None, None]
    return {"baseline_mean_ci95": ci(draws_b), "candidate_mean_ci95": ci(draws_c), "improvement_ci95": ci(draws_d),
            "resamples": resamples, "calendar_block_sessions": block, "interpretation": "POSTHOC_PAIRED_INTERNAL_CI_NOT_OOS"}


def _sensitivity_rows(frame: pd.DataFrame, winner: dict, minimum: int) -> list[dict]:
    rows = []
    for pred_no, pred in enumerate(winner["predicates"]):
        if "quantile" not in pred: continue
        for delta in (-.05, .05):
            changed = [dict(p) for p in winner["predicates"]]
            q = min(.99, max(.01, float(pred["quantile"])+delta))
            changed[pred_no]["value"] = float(pd.to_numeric(frame[pred["feature"]], errors="coerce").quantile(q))
            changed[pred_no]["quantile"] = q
            mask = np.ones(len(frame), bool)
            for item in changed: mask &= _predicate_mask(frame, item).to_numpy()
            values = frame.loc[mask, "raw_return"].dropna()
            rows.append({"test": "THRESHOLD_QUANTILE_SHIFT", "excluded": f"predicate_{pred_no}:{delta:+.2f}",
                         "count": int(len(values)), "minimum_sample_met": bool(len(values) >= minimum),
                         "improvement": _number(values.mean()-frame.raw_return.mean()) if len(values) else None})
    return rows


def _date_folds(frame: pd.DataFrame, horizon: int) -> tuple[pd.Series, list[dict]]:
    dates = pd.DatetimeIndex(sorted(frame.date.dropna().unique()))
    blocks = np.array_split(dates, 5)
    mapping, rows = {}, []
    for fold, block in enumerate(blocks):
        for date in block:
            mapping[pd.Timestamp(date)] = fold
            rows.append({"date": pd.Timestamp(date).date().isoformat(), "fold": fold,
                         "validation_start": pd.Timestamp(block[0]).date().isoformat(),
                         "validation_end": pd.Timestamp(block[-1]).date().isoformat(),
                         "purge_sessions": horizon})
    return frame.date.map(mapping), rows


def _models(frame: pd.DataFrame, features: list[str], horizon: int, seed: int, limit: int):
    diagnostics, importance = [], []
    usable = frame.dropna(subset=["raw_return"]).copy()
    if len(usable) < 100 or len(usable) > limit:
        reason = "INSUFFICIENT_SAMPLE" if len(usable) < 100 else "RESOURCE_GUARD"
        return [{"model": name, "status": reason, "count": len(usable)} for name in
                ("ridge", "hist_gradient_boosting_regression", "logistic_regression", "hist_gradient_boosting_classification")], importance
    try:
        from sklearn.compose import ColumnTransformer
        from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
        from sklearn.impute import SimpleImputer
        from sklearn.inspection import permutation_importance
        from sklearn.linear_model import LogisticRegression, Ridge
        from sklearn.metrics import average_precision_score, brier_score_loss, mean_absolute_error, r2_score
        from sklearn.pipeline import make_pipeline
        from sklearn.preprocessing import OneHotEncoder, StandardScaler
        numeric = [c for c in features if c != "market_regime" and pd.api.types.is_numeric_dtype(usable[c])]
        categorical = [c for c in features if c not in numeric]
        folds, _ = _date_folds(usable, horizon)
        for fold in sorted(folds.dropna().unique()):
            valid = folds.eq(fold)
            vstart = usable.loc[valid, "date"].min()
            # Embargo/purge every training outcome whose measurement end reaches validation start.
            train = ~valid & (usable.target_date < vstart)
            if train.sum() < 50 or valid.sum() < 20:
                continue
            pre = ColumnTransformer([
                ("num", make_pipeline(SimpleImputer(strategy="median"), StandardScaler()), numeric),
                ("cat", make_pipeline(SimpleImputer(strategy="most_frequent"), OneHotEncoder(handle_unknown="ignore", sparse_output=False)), categorical),
            ])
            xtr, xva = usable.loc[train, features], usable.loc[valid, features]
            ytr, yva = usable.loc[train, "raw_return"], usable.loc[valid, "raw_return"]
            boundary = ytr.quantile(.10)
            configs = [
                ("ridge", Ridge(alpha=1.0), "reg"),
                ("hist_gradient_boosting_regression", HistGradientBoostingRegressor(max_iter=100, early_stopping=False, random_state=seed), "reg"),
                ("logistic_regression", LogisticRegression(max_iter=500, random_state=seed), "clf"),
                ("hist_gradient_boosting_classification", HistGradientBoostingClassifier(max_iter=100, early_stopping=False, random_state=seed), "clf"),
            ]
            for name, model, task in configs:
                pipe = make_pipeline(pre, model)
                target = ytr if task == "reg" else ytr.le(boundary).astype(int)
                pipe.fit(xtr, target)
                if task == "reg":
                    pred = pipe.predict(xva)
                    row = {"model": name, "fold": int(fold), "status": "OK", "mae": mean_absolute_error(yva, pred),
                           "baseline_mae": mean_absolute_error(yva, np.full(len(yva), ytr.mean())), "r2": r2_score(yva, pred)}
                    scoring = "neg_mean_absolute_error"
                else:
                    actual = yva.le(boundary).astype(int)
                    if actual.nunique() < 2:
                        diagnostics.append({"model": name, "fold": int(fold), "status": "ONE_CLASS"}); continue
                    pred = pipe.predict_proba(xva)[:, 1]
                    row = {"model": name, "fold": int(fold), "status": "OK",
                           "pr_auc": average_precision_score(actual, pred), "base_rate": actual.mean(),
                           "brier": brier_score_loss(actual, pred),
                           "baseline_brier": brier_score_loss(actual, np.full(len(actual), target.mean())),
                           "bottom_decile_boundary_train": boundary,
                           "negative_share_in_bottom_decile_validation": yva[actual.eq(1)].lt(0).mean()}
                    scoring = "neg_brier_score"
                diagnostics.append(row)
                # Raw-feature grouped permutation importance: permute one input column at a time.
                baseline_score = (-row["mae"] if task == "reg" else -row["brier"])
                rng = np.random.default_rng(seed + int(fold))
                for feature in features:
                    xp = xva.copy(); xp[feature] = rng.permutation(xp[feature].to_numpy())
                    pp = pipe.predict(xp) if task == "reg" else pipe.predict_proba(xp)[:, 1]
                    score = -mean_absolute_error(yva, pp) if task == "reg" else -brier_score_loss(actual, pp)
                    importance.append({"model": name, "fold": int(fold), "feature": feature,
                                       "importance": baseline_score-score, "method": "VALIDATION_FOLD_PERMUTATION_GROUPED_RAW_FEATURE"})
        if not diagnostics:
            diagnostics.append({"model": "all", "status": "NO_VALID_TEMPORAL_FOLD"})
    except Exception as exc:
        diagnostics.append({"model": "all", "status": "MODEL_ERROR", "error": f"{type(exc).__name__}: {exc}"})
    return diagnostics, importance


def _feature_specs() -> list[dict]:
    specs = {
        "atr14_pct": ("fraction", "Wilder ATR14 / close", 14), "atr14_pct_change_5": ("fraction", "5-session change in ATR14%", 19),
        "return_5": ("fraction", "close / close[-5] - 1", 5), "return_20": ("fraction", "close / close[-20] - 1", 20),
        "return_60": ("fraction", "close / close[-60] - 1", 60), "sma20_distance": ("fraction", "close / SMA20 - 1", 20),
        "sma50_distance": ("fraction", "close / SMA50 - 1", 50), "sma200_distance": ("fraction", "close / SMA200 - 1", 200),
        "high20_distance": ("fraction", "close / rolling high20 - 1", 20), "high252_distance": ("fraction", "close / rolling high252 - 1", 252),
        "prior_range": ("fraction", "(high-low)/previous close", 1), "gap": ("fraction", "open/previous close-1", 1),
        "intraday_return": ("fraction", "close/open-1", 0), "close_location": ("fraction", "(close-low)/(high-low)", 0),
        "volume_multiple_20": ("ratio", "volume / mean volume20", 20), "dollar_liquidity_20": ("currency", "mean(close*volume,20)", 20),
        "spy_return_5": ("fraction", "SPY close return 5", 5), "spy_return_20": ("fraction", "SPY close return 20", 20),
        "spy_return_60": ("fraction", "SPY close return 60", 60), "spy_volatility_20": ("fraction", "SPY daily return std20", 20),
        "market_regime": ("category", "Core SPY 200DMA level+slope; SIDEWAYS includes neutral/transition", 220),
    }
    return [{"feature": key, "unit": unit, "formula": formula, "warmup_sessions": warm,
             "includes_signal_day": True, "availability": "SIGNAL_DAY_CLOSE",
             "missing_policy": "UNKNOWN_EXCLUDED_FROM_PREDICATE",
             "causal": True, "implementation": "strategy_evaluation/atom_posthoc.py"}
            for key, (unit, formula, warm) in specs.items()]


def rebuild_registry(output_root: Path | str = DEFAULT_OUTPUT_ROOT) -> Path:
    root = _resolve(output_root); root.mkdir(parents=True, exist_ok=True)
    rows = []
    for path in sorted(root.glob("*/manifest.json")):
        m = json.loads(path.read_text(encoding="utf-8"))
        if m.get("posthoc_contract") != CONTRACT: continue
        counts = m.get("progress", {})
        rows.append({"run_id": m.get("run_id"), "status": m.get("status"), "created_at": m.get("created_at"),
                     "finished_at": m.get("finished_at"), "atom_count": len(m.get("requested_atoms", [])),
                     "completed_units": counts.get("completed_units", 0), "expected_units": counts.get("expected_units", 0),
                     "definition_sha256": m.get("definition_sha256"), "run_path": str(path.parent.resolve())})
    pd.DataFrame(rows, columns=["run_id", "status", "created_at", "finished_at", "atom_count", "completed_units",
                                "expected_units", "definition_sha256", "run_path"]).to_csv(root / "registry.csv", index=False)
    return root / "registry.csv"


def status_run(run_directory: Path | str) -> dict:
    run = _resolve(run_directory); m = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    progress = m.get("progress", {})
    return {"run_id": m.get("run_id"), "run_path": str(run), "status": m.get("status"),
            "stage": progress.get("stage"), "current_unit": progress.get("current_unit"),
            "completed_units": progress.get("completed_units", 0), "expected_units": progress.get("expected_units", 0),
            "success": progress.get("success", 0), "insufficient_sample": progress.get("insufficient_sample", 0),
            "data_blocked": progress.get("data_blocked", 0), "errors": progress.get("errors", 0),
            "last_updated_at": progress.get("last_updated_at", m.get("created_at"))}


def verify_run(run_directory: Path | str) -> dict:
    run = _resolve(run_directory); issues = []
    if not (run / "manifest.json").exists():
        return {"verification_status": "FAIL", "issues": ["missing manifest.json"]}
    m = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    if m.get("status") != "COMPLETED":
        return {"verification_status": "NOT_READY", "run_id": m.get("run_id"), "status": m.get("status"), "issues": []}
    for name in REQUIRED_FILES:
        if not (run / name).exists(): issues.append(f"missing {name}")
    for path, expected in m.get("input_hashes", {}).items():
        p = Path(path)
        if not p.exists() or file_hash(p) != expected: issues.append(f"input hash mismatch: {path}")
    for name, expected in m.get("output_hashes", {}).items():
        if not (run / name).exists() or file_hash(run / name) != expected: issues.append(f"output hash mismatch: {name}")
    summary = pd.read_csv(run / "summary.csv") if (run / "summary.csv").exists() else pd.DataFrame()
    expected = len(m.get("requested_atoms", [])) * len(m.get("horizons_sessions", []))
    if len(summary) != expected: issues.append(f"processing units {len(summary)} != {expected}")
    if not summary.empty and summary[["atom", "horizon_sessions"]].duplicated().any(): issues.append("duplicate atom/horizon units")
    rules = pd.read_csv(run / "candidate_rules.csv") if (run / "candidate_rules.csv").exists() else pd.DataFrame()
    if not rules.empty:
        bad = rules[(rules.selection_status.eq("SELECTED")) & (rules.candidate_count < rules.minimum_candidate_count)]
        if len(bad): issues.append("selected candidate below minimum sample")
    return {"verification_status": "PASS" if not issues else "FAIL", "run_id": m.get("run_id"),
            "atom_count": len(m.get("requested_atoms", [])), "processing_units": len(summary),
            "expected_units": expected, "issues": issues}


def _report(run: Path, manifest: dict, summary: pd.DataFrame, candidates: pd.DataFrame):
    links = " · ".join(f"<a href='{escape(name)}'>{escape(name)}</a>" for name in REQUIRED_FILES if name != "analysis_report.html")
    atom_links = []
    detail = run / "atoms"; detail.mkdir(exist_ok=True)
    for atom, group in summary.groupby("atom"):
        name = sha256(atom.encode()).hexdigest()[:12] + ".html"
        (detail / name).write_text("<!doctype html><meta charset='utf-8'><h1>"+escape(atom)+"</h1>"+
            group.fillna("N/A").to_html(index=False)+"<p>사후 내부 진단이며 OOS 또는 인과 증거가 아닙니다.</p>", encoding="utf-8")
        atom_links.append(f"<li><a href='atoms/{name}'>{escape(atom)}</a></li>")
    warning = ("전체기간 사후 내부 진단입니다. 시간순 OOS가 아니며 선택 편향을 제거하지 않습니다. "
               "현재 S&P 500 구성종목의 과거 재생에는 생존편향이 있습니다. 수익률은 비용·배당 없는 split-adjusted 종가 가격수익률이며 "
               "신호일 종가 진입을 가정합니다. 수익률 합계는 포트폴리오 수익률이 아니고 MAE는 포트폴리오 MDD가 아닙니다.")
    (run / "analysis_report.html").write_text(
        "<!doctype html><html lang='ko'><meta charset='utf-8'><title>Atom Post-hoc</title><style>body{font:14px sans-serif;max-width:1500px;margin:30px auto}table{border-collapse:collapse;font-size:12px}td,th{padding:5px;border:1px solid #ddd}.warn{background:#fff1cc;padding:14px}</style>"
        f"<h1>Atom post-hoc {escape(manifest['run_id'])}</h1><div class='warn'>{escape(warning)}</div>"
        f"<h2>처리 단위</h2>{summary.fillna('N/A').to_html(index=False)}<h2>후보</h2>{candidates.fillna('N/A').to_html(index=False)}"
        f"<h2>Atom 상세</h2><ul>{''.join(atom_links)}</ul><p>{links}</p></html>", encoding="utf-8")


def run_posthoc(definition_path: Path | str, *, resume_run_id: str | None = None) -> Path:
    started = time.perf_counter(); definition_path = _resolve(definition_path)
    definition = json.loads(definition_path.read_text(encoding="utf-8"))
    if definition.get("contract") != CONTRACT: raise ValueError(f"definition contract must be {CONTRACT}")
    catalog_path = _resolve(definition["catalog"]); profile_path = _resolve(definition["atom_universe_profile"])
    catalog = _load_catalog(catalog_path); requested = definition["atoms"]
    selected = _select_entries(catalog, requested)
    horizons = tuple(sorted(set(map(int, definition["horizons_sessions"]))))
    output_root = _resolve(definition.get("output_root", DEFAULT_OUTPUT_ROOT)); output_root.mkdir(parents=True, exist_ok=True)
    profile = json.loads(profile_path.read_text(encoding="utf-8")); snapshot = _resolve(profile["snapshot"])
    atom_root = _resolve(definition.get("atom_root", "experiments/signal_atoms"))
    code_paths = [Path(__file__), Path(__file__).with_name("__main__.py"), Path(__file__).with_name("regime.py")]
    source_paths = sorted({(atom_root / entry["run_id"] / entry["storage"]).resolve() for _, entry in selected})
    source_manifests = sorted({(atom_root / entry["run_id"] / "manifest.json").resolve() for _, entry in selected
                               if (atom_root / entry["run_id"] / "manifest.json").exists()})
    input_hashes = {str(p): file_hash(p) for p in [definition_path, catalog_path, profile_path, snapshot/"manifest.json", snapshot/"prices.csv", snapshot/"sessions.csv"] + code_paths + source_paths + source_manifests}
    if file_hash(snapshot/"manifest.json") != profile["snapshot_manifest_sha256"]: raise ValueError("snapshot manifest hash mismatch")
    environment = {"python": sys.version, "platform": platform.platform(), "hostname": socket.gethostname(),
                   "numpy": np.__version__, "pandas": pd.__version__}
    os.environ.setdefault("LOKY_MAX_CPU_COUNT", str(os.cpu_count() or 1))
    try:
        import sklearn
        environment["scikit_learn"] = sklearn.__version__
    except ImportError:
        environment["scikit_learn"] = None
    if resume_run_id:
        run = output_root / resume_run_id; manifest_path = run / "manifest.json"
        if not manifest_path.exists(): raise ValueError("resume run does not exist")
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("status") == "COMPLETED": raise ValueError("completed run cannot be resumed")
        if manifest.get("input_hashes") != input_hashes: raise ValueError("resume input/code/environment hashes differ")
        if manifest.get("environment") != environment: raise ValueError("resume execution environment differs")
        run_id = resume_run_id
    else:
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")+"_"+uuid.uuid4().hex[:12]
        run = output_root/run_id; run.mkdir(parents=True, exist_ok=False)
        manifest = {"posthoc_contract": CONTRACT, "run_id": run_id, "status": "RUNNING", "created_at": _now(),
                    "definition_path": str(definition_path), "definition_sha256": file_hash(definition_path),
                    "requested_atoms": requested, "horizons_sessions": list(horizons), "input_hashes": input_hashes,
                    "price_basis": "SPLIT_ADJUSTED_CLOSE_NO_DIVIDENDS_NO_COSTS", "scope": "FULL_PERIOD_POSTHOC_NOT_OOS_NOT_BACKTEST",
                    "seed": definition["seed"], "environment": environment,
                    "atom_sources": [{"selector": selector, "run_id": entry["run_id"], "storage": entry["storage"],
                                      "source_path": str((atom_root/entry["run_id"]/entry["storage"]).resolve()),
                                      "source_sha256": input_hashes[str((atom_root/entry["run_id"]/entry["storage"]).resolve())]}
                                     for selector, entry in selected],
                    "progress": {"stage": "INITIALIZING", "completed_units": 0, "expected_units": len(requested)*len(horizons),
                                 "success": 0, "insufficient_sample": 0, "data_blocked": 0, "errors": 0, "last_updated_at": _now()}}
    print(f"run_id={run_id}\noutput_path={run.resolve()}", flush=True)
    lock = run/"RUNNING.lock"
    if resume_run_id and lock.exists():
        try:
            old_pid = int(lock.read_text(encoding="ascii").strip())
            os.kill(old_pid, 0)
        except (ValueError, ProcessLookupError, PermissionError, OSError):
            lock.unlink(missing_ok=True)
        else:
            raise RuntimeError("run is already active")
    try:
        fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        os.write(fd, str(os.getpid()).encode("ascii")); os.close(fd)
    except FileExistsError:
        raise RuntimeError("run is already active")
    write_json(run/"manifest.json", manifest)
    attempts = run/"attempts"; attempts.mkdir(exist_ok=True)
    attempt_path = attempts/f"attempt_{len(list(attempts.glob('attempt_*.json')))+1:03d}.json"
    attempt = {"status": "RUNNING", "started_at": _now(), "pid": os.getpid(), "resume": bool(resume_run_id)}
    write_json(attempt_path, attempt)
    checkpoints = run/"checkpoints"; checkpoints.mkdir(exist_ok=True)
    tables = {name: [] for name in OUTPUT_TABLES}
    candidate_definitions = []
    try:
        manifest["progress"].update(stage="LOADING_CONTEXT", last_updated_at=_now()); write_json(run/"manifest.json", manifest)
        prices, context, spy_close, sessions = _load_context(snapshot, definition)
        specs = _feature_specs(); tables["feature_specifications.csv"].extend(specs)
        common = [x["feature"] for x in specs]
        for selector, entry in selected:
            raw, source = _read_atom(entry, atom_root); events = _event_rows(raw, entry.get("kind"))
            events = events[events.date.between(pd.Timestamp(definition["start_date"]), pd.Timestamp(definition["end_date"]))].copy()
            semantic = _semantic_kind(entry)
            events["atom_value"] = events["value"].astype(str) if semantic == "DERIVED_STATE_CATEGORICAL" else pd.to_numeric(events["value"], errors="coerce")
            base_count = len(events)
            merged = events.merge(context, on=["ticker", "date"], how="left", validate="many_to_one")
            core_features = definition.get("core_feature_profiles", {}).get(entry["id"], [])
            mapping_status = "MAPPED" if core_features else "COMMON_FEATURES_ONLY"
            features = list(dict.fromkeys((["atom_value"] if semantic.startswith("DERIVED_STATE") else []) + core_features + common))
            features = [f for f in features if f in merged.columns]
            for horizon in horizons:
                key = f"{sha256(selector.encode()).hexdigest()[:12]}_h{horizon}"
                checkpoint = checkpoints/f"{key}.json"
                if checkpoint.exists() and json.loads(checkpoint.read_text(encoding="utf-8")).get("status") == "COMPLETED":
                    # Resume merges durable per-unit JSON rows rather than silently recomputing.
                    payload = json.loads((checkpoints/f"{key}.rows.json").read_text(encoding="utf-8"))
                    for name, rows in payload["tables"].items(): tables[name].extend(rows)
                    candidate_definitions.extend(payload["candidate_definitions"]); continue
                manifest["progress"].update(stage="ANALYZING", current_unit=f"{selector}@{horizon}", last_updated_at=_now())
                write_json(run/"manifest.json", manifest); print(f"[{manifest['progress']['completed_units']+1}/{manifest['progress']['expected_units']}] {selector} h={horizon}", flush=True)
                unit = {name: [] for name in OUTPUT_TABLES}; unit_defs = []
                try:
                    out = _outcomes(merged, prices, spy_close, sessions, horizon)
                    evaluable = out.raw_return.notna(); population = out[evaluable].copy()
                    minimum = max(int(definition["minimum_candidate_count"]), math.ceil(int(evaluable.sum())*float(definition["minimum_candidate_fraction"])))
                    miss = population[features].isna().any(axis=1) if features else pd.Series(False, index=population.index)
                    met = _metrics(population.raw_return)
                    summary = {"atom": selector, "atom_id": entry["id"], "family": entry["family"], "semantic_type": semantic,
                               "feature_profile_status": mapping_status, "horizon_sessions": horizon, "source_occurrence_count": base_count,
                               "evaluable_count": int(evaluable.sum()), "feature_missing_any_count": int(miss.sum()),
                               "end_of_period_missing_count": int(out.target_date.isna().sum()),
                               "price_missing_count": int(out.target_date.notna().sum()-evaluable.sum()),
                               "spy_missing_count": int(population.spy_excess_return.isna().sum()), "minimum_candidate_count": minimum,
                               "unique_dates": int(population.date.nunique()), "unique_tickers": int(population.ticker.nunique()),
                               "unique_years": int(population.date.dt.year.nunique()), "mean_mae": _number(population.mae.mean()),
                               "mean_mfe": _number(population.mfe.mean()), "mean_spy_excess_return": _number(population.spy_excess_return.mean()),
                               "mean_universe_excess_return": _number(population.universe_excess_return.mean()),
                               "mean_universe_comparison_count": _number(population.universe_comparison_count.mean()),
                               "mean_universe_missing_rate": _number(population.universe_missing_rate.mean()),
                               "mean_after_top5pct_success_removal": _trimmed(population.raw_return, .05),
                               "mean_after_top10pct_success_removal": _trimmed(population.raw_return, .10), **met}
                    # Boolean state starts and run length are descriptive, not event de-duplication.
                    if semantic == "BOOLEAN_STATE":
                        ordered = merged.sort_values(["ticker", "date"])
                        starts = ordered.value.fillna(False).astype(bool) & ~ordered.groupby("ticker").value.shift(1).fillna(False).astype(bool)
                        summary["boolean_state_start_count"] = int(starts.sum())
                        active = ordered.value.fillna(False).astype(bool)
                        run_group = (~active | active.ne(active.groupby(ordered.ticker).shift())).groupby(ordered.ticker).cumsum()
                        durations = active[active].groupby([ordered.loc[active, "ticker"], run_group[active]]).size()
                        summary["boolean_mean_active_duration_sessions"] = _number(durations.mean()) if len(durations) else None
                    unit["summary.csv"].append(summary)
                    unit["data_quality.csv"].extend([
                        {"atom": selector, "horizon_sessions": horizon, "issue": "END_OF_PERIOD", "count": int(out.target_date.isna().sum())},
                        {"atom": selector, "horizon_sessions": horizon, "issue": "PRICE_MISSING", "count": int(out.target_date.notna().sum()-evaluable.sum())},
                        {"atom": selector, "horizon_sessions": horizon, "issue": "SPY_MISSING", "count": int(population.spy_excess_return.isna().sum())},
                        {"atom": selector, "horizon_sessions": horizon, "issue": "FEATURE_MISSING_ANY", "count": int(miss.sum())},
                    ])
                    for regime, group in population.groupby("market_regime", dropna=False):
                        unit["regime_metrics.csv"].append({"atom": selector, "horizon_sessions": horizon, "regime": str(regime), "count": len(group), **_metrics(group.raw_return)})
                    for year, group in population.groupby(population.date.dt.year):
                        unit["time_metrics.csv"].append({"atom": selector, "horizon_sessions": horizon, "year": int(year), "count": len(group), **_metrics(group.raw_return)})
                    tc = population.ticker.value_counts(); dc = population.date.value_counts(); yc = population.date.dt.year.value_counts()
                    for kind, counts in (("ticker", tc), ("date", dc), ("year", yc)):
                        unit["concentration.csv"].append({"atom": selector, "horizon_sessions": horizon, "dimension": kind,
                            "top1_share": _number(counts.head(1).sum()/len(population)) if len(population) else None,
                            "top5_share": _number(counts.head(5).sum()/len(population)) if len(population) else None,
                            "hhi": _number(((counts/len(population))**2).sum()) if len(population) else None})
                    ex = population.nlargest(10, "raw_return").assign(example_side="TOP")
                    ex = pd.concat([ex, population.nsmallest(10, "raw_return").assign(example_side="BOTTOM")])
                    for _, row in ex.iterrows(): unit["top_bottom_examples.csv"].append({"atom": selector, "horizon_sessions": horizon,
                        "side": row.example_side, "ticker": row.ticker, "date": row.date.date().isoformat(), "target_date": row.target_date.date().isoformat(),
                        "raw_return": row.raw_return, "mae": row.mae, "mfe": row.mfe})
                    for feature in features:
                        vals = population[feature]
                        if pd.api.types.is_numeric_dtype(vals):
                            edges = sorted(set(vals.dropna().quantile([0,.1,.25,.5,.75,.9,1]).tolist()))
                            bins = pd.cut(vals, edges, include_lowest=True, duplicates="drop") if len(edges)>1 else pd.Series("ALL", index=vals.index)
                        else: bins = vals.astype("string").fillna("<UNKNOWN>")
                        for level, group in population.groupby(bins, observed=True, dropna=False):
                            unit["feature_bins.csv"].append({"atom": selector, "horizon_sessions": horizon, "feature": feature,
                                "bin": str(level), "count": len(group), **_metrics(group.raw_return)})
                    folds, fold_rows = _date_folds(population, horizon)
                    for row in fold_rows: unit["fold_assignments.csv"].append({"atom": selector, "horizon_sessions": horizon, **row})
                    diag, imp = _models(population, features, horizon, int(definition["seed"]), int(definition["model_max_rows"]))
                    for row in diag: unit["model_diagnostics.csv"].append({"atom": selector, "horizon_sessions": horizon, **row})
                    for row in imp: unit["feature_importance.csv"].append({"atom": selector, "horizon_sessions": horizon, **row})
                    ranked = pd.DataFrame(imp).groupby("feature").importance.mean().sort_values(ascending=False).head(5).index.tolist() if imp else []
                    fallback = []
                    if not ranked:
                        bin_frame = pd.DataFrame(unit["feature_bins.csv"])
                        if len(bin_frame):
                            bin_frame["lift"] = bin_frame.mean_return - population.raw_return.mean()
                            fallback = bin_frame.groupby("feature").lift.max().sort_values(ascending=False).head(5).index.tolist()
                    search_features = list(dict.fromkeys(ranked + fallback + core_features + (["atom_value"] if semantic.startswith("DERIVED_STATE") else [])))
                    search_features = [f for f in search_features if f in population]
                    audit, winner, selection_status = _rule_search(population, search_features, semantic, minimum, int(definition["maximum_rules_per_unit"]))
                    for row in audit: unit["rule_search_audit.csv"].append({"atom": selector, "horizon_sessions": horizon,
                        **{k: (json.dumps(v, ensure_ascii=False, sort_keys=True) if k == "predicates" else v) for k,v in row.items()}})
                    selected_count = winner["count"] if winner else 0
                    candidate_row = {"atom": selector, "horizon_sessions": horizon, "selection_status": selection_status,
                                     "rule_id": winner["rule_id"] if winner else None, "predicate": json.dumps(winner["predicates"], ensure_ascii=False, sort_keys=True) if winner else None,
                                     "original_count": int(evaluable.sum()), "candidate_count": selected_count, "minimum_candidate_count": minimum,
                                     "signal_reduction_rate": _number(1-selected_count/evaluable.sum()) if evaluable.sum() else None,
                                     "baseline_mean_return": _number(population.raw_return.mean()), "candidate_mean_return": winner["mean_return"] if winner else None,
                                     "improvement": winner["improvement"] if winner else None, "status": "POSTHOC_CANDIDATE" if selection_status == "SELECTED" else selection_status,
                                     "feature_source": "MODEL_IMPORTANCE" if ranked else "UNIVARIATE_FALLBACK"}
                    unit["candidate_rules.csv"].append(candidate_row)
                    if winner:
                        mask = np.ones(len(population), bool)
                        for pred in winner["predicates"]: mask &= _predicate_mask(population, pred).to_numpy()
                        chosen = population[mask]
                        bootstrap_cfg = definition.get("bootstrap", {"calendar_block_sessions": 20, "resamples": 500})
                        bootstrap = _paired_block_bootstrap(population, pd.Series(mask, index=population.index), sessions,
                            block=int(bootstrap_cfg["calendar_block_sessions"]),
                            resamples=int(bootstrap_cfg["resamples"]), seed=int(definition["seed"])+horizon)
                        candidate_row["paired_bootstrap"] = json.dumps(bootstrap, ensure_ascii=False, sort_keys=True)
                        warnings = []
                        if chosen.raw_return.quantile(.1) < population.raw_return.quantile(.1): warnings.append("P10_WORSE")
                        if _metrics(chosen.raw_return)["cvar10_return"] < _metrics(population.raw_return)["cvar10_return"]: warnings.append("CVAR10_WORSE")
                        if chosen.mae.mean() < population.mae.mean(): warnings.append("MAE_WORSE")
                        if (chosen.ticker.value_counts(normalize=True).head(5).sum() > population.ticker.value_counts(normalize=True).head(5).sum()): warnings.append("TICKER_CONCENTRATION_WORSE")
                        candidate_row["risk_warnings"] = json.dumps(warnings, ensure_ascii=False)
                        for row in _sensitivity_rows(population, winner, minimum):
                            unit["candidate_stability.csv"].append({"atom": selector, "horizon_sessions": horizon,
                                "rule_id": winner["rule_id"], **row})
                        for year in sorted(population.date.dt.year.unique()):
                            b = population[population.date.dt.year.ne(year)].raw_return.mean(); c = chosen[chosen.date.dt.year.ne(year)].raw_return.mean()
                            unit["candidate_stability.csv"].append({"atom": selector, "horizon_sessions": horizon, "rule_id": winner["rule_id"],
                                "test": "LEAVE_ONE_YEAR_OUT", "excluded": int(year), "count": int(chosen.date.dt.year.ne(year).sum()), "improvement": _number(c-b)})
                        for ticker in chosen.ticker.value_counts().head(5).index:
                            b = population[population.ticker.ne(ticker)].raw_return.mean(); c = chosen[chosen.ticker.ne(ticker)].raw_return.mean()
                            unit["candidate_stability.csv"].append({"atom": selector, "horizon_sessions": horizon, "rule_id": winner["rule_id"],
                                "test": "LEAVE_TOP_TICKER_OUT", "excluded": ticker, "count": int(chosen.ticker.ne(ticker).sum()), "improvement": _number(c-b)})
                        unit_defs.append({"atom": selector, "horizon_sessions": horizon, "status": "POSTHOC_CANDIDATE" if selection_status == "SELECTED" else selection_status,
                            "predicate": winner["predicates"], "population": "original evaluable atom occurrences at signal-day close",
                            "original_count": int(evaluable.sum()), "candidate_count": selected_count, "improvement": winner["improvement"],
                            "risk_change": {"p10": _number(chosen.raw_return.quantile(.1)-population.raw_return.quantile(.1)),
                                            "cvar10": _number(_metrics(chosen.raw_return)["cvar10_return"]-_metrics(population.raw_return)["cvar10_return"]),
                                            "mae": _number(chosen.mae.mean()-population.mae.mean())},
                            "evidence_features": search_features, "warning": "POSTHOC_INTERNAL_DIAGNOSTIC_NOT_OOS"})
                    unit["candidate_rules.csv"][-1] = candidate_row
                    payload = {"tables": unit, "candidate_definitions": unit_defs}
                    write_json(checkpoints/f"{key}.rows.json", payload); write_json(checkpoint, {"status": "COMPLETED", "finished_at": _now(), "rows_sha256": file_hash(checkpoints/f"{key}.rows.json")})
                    for name, rows in unit.items(): tables[name].extend(rows)
                    candidate_definitions.extend(unit_defs)
                    manifest["progress"]["success"] += 1
                except Exception as exc:
                    manifest["progress"]["errors"] += 1
                    write_json(checkpoint, {"status": "ERROR", "finished_at": _now(), "error": f"{type(exc).__name__}: {exc}", "traceback": traceback.format_exc()})
                    raise
                finally:
                    manifest["progress"]["completed_units"] += 1; manifest["progress"]["last_updated_at"] = _now(); write_json(run/"manifest.json", manifest)
        for name, rows in tables.items(): _write_csv(run/name, rows)
        write_json(run/"candidate_definitions.json", {"contract": CONTRACT, "candidates": candidate_definitions})
        summary_df, candidates_df = pd.DataFrame(tables["summary.csv"]), pd.DataFrame(tables["candidate_rules.csv"])
        _report(run, manifest, summary_df, candidates_df)
        manifest["status"] = "COMPLETED"; manifest["finished_at"] = _now(); manifest["progress"].update(stage="COMPLETED", current_unit=None, last_updated_at=_now())
        manifest["runtime"] = {"elapsed_seconds": time.perf_counter()-started, "peak_memory_note": "measure process externally; pandas tables are processed one atom at a time"}
        manifest["output_hashes"] = {name: file_hash(run/name) for name in REQUIRED_FILES if name != "manifest.json"}
        write_json(run/"manifest.json", manifest)
        attempt.update(status="COMPLETED", finished_at=_now()); write_json(attempt_path, attempt)
    except BaseException as exc:
        manifest["status"] = "FAILED"; manifest["finished_at"] = _now(); manifest["error"] = f"{type(exc).__name__}: {exc}"
        manifest["progress"].update(stage="FAILED", last_updated_at=_now()); write_json(run/"manifest.json", manifest)
        attempt.update(status="FAILED", finished_at=_now(), error=f"{type(exc).__name__}: {exc}"); write_json(attempt_path, attempt)
        raise
    finally:
        lock.unlink(missing_ok=True); rebuild_registry(output_root)
    return run
