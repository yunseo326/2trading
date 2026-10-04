"""Replay priority atom features and legacy price-based external strategies.

The output has two layers:

* ``atom_features.parquet``: one causal row per ticker/session.  Continuous
  values and categorical states are kept wide so later intersections do not
  duplicate millions of state rows.
* ``signals.parquet``: sparse event/composite signals in the same key format as
  the first atom replay.

Legacy external rules are executed from their preserved source file and its
SHA-256 is frozen in the manifest.  This avoids silently reinterpreting those
rules while the project is migrating them into the new storage contract.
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

from .primitives.config import TrendlinesConfig
from .primitives.channel import build_series_from_ohlcv
from .primitives.fundamentals import days_since_earnings
from .primitives.patterns import (
    double_pattern_features,
    fibonacci_features,
    realtime_pivots,
    rmse_support_reentry_events,
    support_resistance_features,
)
from .primitives.technical import compute_ichimoku_raw, compute_rsi, ichimoku_features
from .primitives.research import confirmed_trend_retouch
from .primitives.trendlines import build_trendlines_realtime
from .atoms import _normalise_prices, _wilder_atr
from .replay import _hash_file, _load_price
from .vendor.external_price_strategies import strategies as internal_strategies
from .external_components import compile_external_definitions
from .external_atomic import component_atom, single_component_frames


ROOT = Path(__file__).resolve().parents[2]
VENDORED_SOURCE = Path(__file__).resolve().parent / "vendor" / "external_price_strategies"
CHANNEL_MULTS = (1.5, 2.0)

SINGLE_EXTERNAL = (
    "A1_volatility_breakout", "A2_timeseries_momentum", "C1_mean_reversion",
    "C2_support_resistance", "S1_gap_and_go", "S2_vcp_breakout", "S3_darvas_box",
    "S4_rsi2_reversion", "S5_high_tight_flag", "S6_new_high_momentum",
    "S7_ttm_squeeze", "S8_lw_volatility_breakout", "S9_ema_pullback_continuation",
    "S10_turtle_soup_reversal", "S11_golden_cross", "S12_episodic_pivot",
    "S13_nr7_breakout", "S14_adx_trend_breakout", "S15_week52_low_reversal",
    "S16_turn_of_month", "S17_fibonacci_retracement_bounce", "S18_pre_holiday_effect",
    "S19_double_bottom_breakout", "S20_inverse_head_and_shoulders",
    "S21_rsi2_sma200_connors_exit", "S22_rsi_adx_ibs",
    "S25_macd_rsi_sma200", "S26_rsi14_sma200_dip",
)

PANEL_EXTERNAL = (
    "A3_cross_sectional_momentum", "C3_low_volatility",
    "S23_momentum_12_1", "S24_week52_high_proximity",
)

COMPONENTS = {
    "A1_volatility_breakout": "donchian_high_20",
    "A2_timeseries_momentum": "roc_90 & close_above_sma_50 & rising_edge",
    "A3_cross_sectional_momentum": "cross_sectional_return_90_rank_top5_every20",
    "C1_mean_reversion": "rsi_14_below_30_cross",
    "C2_support_resistance": "prior_low_20_within_1pct & bullish_bar",
    "C3_low_volatility": "cross_sectional_realized_vol_20_bottom5_every20",
    "S1_gap_and_go": "gap_up_4pct & rvol20_2x & close_position_75pct",
    "S2_vcp_breakout": "sma50_gt_sma150 & atr_pct_contraction20 & pivot10_break & rvol20_1_5x",
    "S3_darvas_box": "donchian_high_20",
    "S4_rsi2_reversion": "rsi_2_below_5 & close_above_sma_200 & rising_edge",
    "S5_high_tight_flag": "pole20_30pct & flag10_pullback_le25pct & flag_high_break",
    "S6_new_high_momentum": "prior_high_252_break & rvol20_1_5x",
    "S7_ttm_squeeze": "bb20_inside_kc20_release & positive_rising_momentum",
    "S8_lw_volatility_breakout": "close_gt_open_plus_half_prior_range",
    "S9_ema_pullback_continuation": "roc63_prior_ge30pct & ema10_gt20_gt50 & ema20_touch_bounce",
    "S10_turtle_soup_reversal": "prior_low20_undercut_and_reclaim",
    "S11_golden_cross": "sma50_cross_above_sma200",
    "S12_episodic_pivot": "prior_roc60_abs_le15pct & gap10pct & rvol20_2_5x",
    "S13_nr7_breakout": "prior_nr7 & prior_high_break",
    "S14_adx_trend_breakout": "plus_di_cross_minus_di & adx14_gt25",
    "S15_week52_low_reversal": "range252_bottom10pct & rsi14_below30_cross",
    "S16_turn_of_month": "calendar_day_equals_month_end_minus4",
    "S17_fibonacci_retracement_bounce": "fib50_38_2_to61_8 & bullish_reclaim61_8",
    "S18_pre_holiday_effect": "session_before_preholiday_session",
    "S19_double_bottom_breakout": "causal_double_bottom_neckline_break",
    "S20_inverse_head_and_shoulders": "causal_inverse_head_shoulders_neckline_break",
    "S21_rsi2_sma200_connors_exit": "rsi2_below5 & close_above_sma200 & rising_edge",
    "S22_rsi_adx_ibs": "rsi2_below10 & adx14_below20 & ibs_below0_2 & rising_edge",
    "S23_momentum_12_1": "monthly_cross_sectional_12_1_return_top25pct",
    "S24_week52_high_proximity": "monthly_close_5_to10pct_below_high252",
    "S25_macd_rsi_sma200": "macd_cross_up & rsi14_50_to70 & close_above_sma200",
    "S26_rsi14_sma200_dip": "rsi14_below30 & close_above_sma200 & rising_edge",
}


def _lower(frame: pd.DataFrame) -> pd.DataFrame:
    return frame.rename(columns={"Open": "open", "High": "high", "Low": "low",
                                 "Close": "close", "Volume": "volume"})


def _feature_frame(ticker: str, raw: pd.DataFrame, earnings: list[str]) -> pd.DataFrame:
    frame = _normalise_prices(raw)
    out = pd.DataFrame({"ticker": ticker, "date": frame.index, "close": frame.Close, "high": frame.High})
    out["rsi_14"] = compute_rsi(frame, 14, "Close").to_numpy()
    out["rsi_bucket"] = pd.cut(out["rsi_14"], [-np.inf, 30, 50, 70, np.inf],
                               labels=["LT30", "30_50", "50_70", "GE70"]).astype("string")
    ichi = ichimoku_features(frame, compute_ichimoku_raw(frame), (-50.0, 150.0))
    out["cloud_state"] = ichi["price_vs_cloud"].to_numpy()
    out["tenkan_kijun_state"] = ichi["tenkan_kijun_state"].to_numpy()
    out["month"] = frame.index.month.astype("int8")
    out["quarter"] = frame.index.quarter.astype("int8")
    out["day_of_week"] = frame.index.dayofweek.astype("int8")
    piv = realtime_pivots(frame, 14)
    sr = support_resistance_features(frame, piv, 120)
    fib = fibonacci_features(frame, 120)
    dbl = double_pattern_features(frame, piv, 1.5, 3.0, 10)
    for name in ("support_level", "resistance_level", "dist_to_support_pct", "dist_to_resistance_pct"):
        out[name] = sr[name].to_numpy()
    out["fib_pct_120"] = fib["fib_pct"].to_numpy()
    out["fib_zone_120"] = pd.Series(fib["fib_zone"], dtype="string").to_numpy()
    out["fib_pullback_38_2_61_8"] = out["fib_pct_120"].between(38.2, 61.8)
    out["near_double_bottom"] = dbl["near_double_bottom"].to_numpy(bool)
    out["near_double_top"] = dbl["near_double_top"].to_numpy(bool)
    out["days_since_earnings"] = days_since_earnings(frame.index, earnings)

    # Keep a stable schema for newly listed/short-history symbols.  A missing
    # 250-session channel makes only the channel atoms unavailable; it must not
    # suppress unrelated technical, pattern, trendline, or external signals.
    for family in ("rmse", "atr"):
        for mult in CHANNEL_MULTS:
            key = str(mult).replace(".", "_")
            out[f"channel_{family}_{key}_state"] = "unavailable"
            out[f"channel_{family}_{key}_lower"] = np.nan
            out[f"channel_{family}_{key}_upper"] = np.nan
    series = build_series_from_ohlcv(ticker, frame, "1d", fit_mode="rolling", window=250, refit_every=21)
    if series is not None:
        log_close = np.log(series.close)
        dev = log_close - series.trend_log
        for family, width in (("rmse", series.rmse), ("atr", series.atr)):
            for mult in CHANNEL_MULTS:
                valid = np.isfinite(width) & (width > 0) & np.isfinite(dev)
                state = np.full(len(frame), "unavailable", dtype=object)
                state[valid] = "inside"
                state[valid & (dev < -mult * width)] = "below"
                state[valid & (dev > mult * width)] = "above"
                key = str(mult).replace(".", "_")
                out[f"channel_{family}_{key}_state"] = state
                out[f"channel_{family}_{key}_lower"] = np.exp(series.trend_log - mult * width)
                out[f"channel_{family}_{key}_upper"] = np.exp(series.trend_log + mult * width)
    for wait in (5, 20):
        atom = f"rmse2_support_reentry_{wait}d"
        reclaim = rmse_support_reentry_events(
            frame["Close"], frame["Low"], out["channel_rmse_2_0_state"],
            out["support_level"], wait,
        )
        out[atom] = reclaim["signal"].to_numpy(bool)
        out[f"{atom}_anchor_support"] = reclaim["anchor_support"].to_numpy(float)
        out[f"{atom}_wait_sessions"] = reclaim["wait_sessions"].to_numpy(float)
        out[f"{atom}_distance_pct"] = reclaim["distance_pct"].to_numpy(float)
    cfg = TrendlinesConfig(length=14, mult=1.0, calc_method="atr", backpaint=False)
    trend = build_trendlines_realtime(frame, cfg)
    out["trendbreak_up"] = trend["break_up"].to_numpy(bool)
    out["trendbreak_down"] = trend["break_down"].to_numpy(bool)
    for robust in (False, True):
        retouch = confirmed_trend_retouch(frame, right=5, robust=robust, max_points=5, min_r2=0.6)
        out[f"multiple_low_retouch_{'robust' if robust else 'ols'}"] = retouch["entry_signal"].to_numpy(bool)
    return out.reset_index(drop=True)


def _sparse_priority_signals(features: pd.DataFrame, available: dict[str, str]) -> pd.DataFrame:
    rows: list[dict] = []
    ticker = str(features.ticker.iat[0])
    dates = pd.to_datetime(features.date)
    event_columns = ["trendbreak_up", "trendbreak_down", "multiple_low_retouch_ols", "multiple_low_retouch_robust",
                     "rmse2_support_reentry_5d", "rmse2_support_reentry_20d"]
    for column in event_columns:
        if column not in features:
            continue
        for pos in np.flatnonzero(features[column].fillna(False).to_numpy(bool)):
            day = dates.iloc[pos].date().isoformat()
            is_reentry = column.startswith("rmse2_support_reentry_")
            wait = int(column.removeprefix("rmse2_support_reentry_").removesuffix("d")) if is_reentry else None
            reference = float(features[f"{column}_anchor_support"].iat[pos]) if is_reentry else np.nan
            distance = float(features[f"{column}_distance_pct"].iat[pos]) if is_reentry else np.nan
            rows.append({"ticker": ticker, "date": day, "available_at": available.get(day),
                         "signal_id": f"{column}:{ticker}:{day}", "atom": column,
                         "signal_kind": "EVENT",
                         "direction": "LONG_MEAN_REVERSION" if is_reentry else
                                      ("LONG" if column != "trendbreak_down" else "SHORT_OR_REVERSE"),
                         "score": -distance if is_reentry else 1.0,
                         "close": float(features.close.iat[pos]),
                         "reference_value": reference, "distance_pct": distance,
                         "version": "rmse2_support_reentry_v1" if is_reentry else "priority_atoms_v1",
                         "parameters_json": json.dumps({"rmse_mult": 2.0, "pivot_length": 14,
                                                        "support_max_age": 120,
                                                        "max_wait_sessions": wait,
                                                        "support_anchor": "frozen_on_rmse_break"}, sort_keys=True)
                                            if is_reentry else "{}",
                         "component_atoms": "channel_rmse_2_0_below_break & causal_pivot_support_reclaim"
                                            if is_reentry else column})
    for family in ("rmse", "atr"):
        for mult in CHANNEL_MULTS:
            key = str(mult).replace(".", "_")
            state_col = f"channel_{family}_{key}_state"
            state = features[state_col].astype(str)
            previous = state.shift(1, fill_value="unavailable")
            for side in ("below", "above"):
                atom = f"channel_{family}_{key}_{side}_break"
                mask = state.eq(side) & previous.eq("inside")
                edge = features[f"channel_{family}_{key}_{'lower' if side == 'below' else 'upper'}"]
                for pos in np.flatnonzero(mask.to_numpy()):
                    day = dates.iloc[pos].date().isoformat(); close = float(features.close.iat[pos]); ref = float(edge.iat[pos])
                    rows.append({"ticker": ticker, "date": day, "available_at": available.get(day),
                                 "signal_id": f"{atom}:{ticker}:{day}", "atom": atom,
                                 "signal_kind": "EVENT", "direction": "LONG_MEAN_REVERSION" if side == "below" else "LONG_CONTINUATION",
                                 "score": abs(close / ref - 1), "close": close, "reference_value": ref,
                                 "distance_pct": (close / ref - 1) * 100, "version": "priority_atoms_v1",
                                 "parameters_json": json.dumps({"family": family, "mult": mult, "window": 250, "refit_every": 21}, sort_keys=True),
                                 "component_atoms": state_col})
                    # The historical S13P "touch" dataset was the RMSE x1.5
                    # lower transition with no more than a 10% overshoot beyond
                    # the band edge.  Keep it as its own event atom; Fibonacci
                    # pullback and double-bottom remain independent state atoms
                    # in atom_features.parquet and can be intersected later.
                    overshoot_pct = (ref / close - 1.0) * 100.0 if side == "below" else np.nan
                    if family == "rmse" and mult == 1.5 and side == "below" and overshoot_pct <= 10.0:
                        touch_atom = "rmse_1_5_below_touch"
                        rows.append({"ticker": ticker, "date": day, "available_at": available.get(day),
                                     "signal_id": f"{touch_atom}:{ticker}:{day}", "atom": touch_atom,
                                     "signal_kind": "EVENT", "direction": "LONG_MEAN_REVERSION",
                                     "score": overshoot_pct, "close": close, "reference_value": ref,
                                     "distance_pct": -overshoot_pct, "version": "priority_atoms_v1",
                                     "parameters_json": json.dumps({"family": "rmse", "mult": 1.5,
                                                                     "max_overshoot_pct": 10.0,
                                                                     "window": 250, "refit_every": 21}, sort_keys=True),
                                     "component_atoms": "channel_rmse_1_5_below_break"})
            for prior in ("below", "above"):
                atom = f"channel_{family}_{key}_{prior}_return_inside"
                mask = state.eq("inside") & previous.eq(prior)
                for pos in np.flatnonzero(mask.to_numpy()):
                    day = dates.iloc[pos].date().isoformat()
                    rows.append({"ticker": ticker, "date": day, "available_at": available.get(day),
                                 "signal_id": f"{atom}:{ticker}:{day}", "atom": atom,
                                 "signal_kind": "EXIT_EVENT", "direction": "RETURN_INSIDE", "score": 1.0,
                                 "close": float(features.close.iat[pos]), "reference_value": np.nan, "distance_pct": np.nan,
                                 "version": "priority_atoms_v1", "parameters_json": "{}", "component_atoms": state_col})
    return pd.DataFrame(rows)


def _external_signals(ticker: str, raw: pd.DataFrame, available: dict[str, str]) -> pd.DataFrame:
    frame = _lower(_normalise_prices(raw))
    component_frames = single_component_frames(frame)
    rows = []
    for name in SINGLE_EXTERNAL:
        entry = component_frames[name].all(axis=1)
        for pos in np.flatnonzero(entry.to_numpy()):
            day = frame.index[pos].date().isoformat()
            rows.append({"ticker": ticker, "date": day, "available_at": available.get(day),
                         "signal_id": f"external__{name}:{ticker}:{day}", "atom": f"external__{name}",
                         "signal_kind": "COMPOSITE_ENTRY", "direction": "LONG", "score": 1.0,
                         "close": float(frame.close.iloc[pos]), "reference_value": np.nan, "distance_pct": np.nan,
                         "version": "preserved_external_default_v1", "parameters_json": "{}",
                         "component_atoms": COMPONENTS[name]})
    return pd.DataFrame(rows)


def _process(payload):
    snapshot, ticker, earnings, available = payload
    try:
        raw = _load_price(Path(snapshot), ticker)
        features = _feature_frame(ticker, raw, earnings)
        normalised = _lower(_normalise_prices(raw))
        component_frames = single_component_frames(normalised)
        component_features = pd.DataFrame({"ticker": ticker, "date": normalised.index})
        parity_rows = []
        for strategy_name, component_frame in component_frames.items():
            rebuilt = component_frame.all(axis=1)
            oracle = internal_strategies.SINGLE_NAME[strategy_name](normalised)["entry"].eq(1)
            mismatch = rebuilt.ne(oracle)
            parity_rows.append({"ticker": ticker, "strategy": strategy_name,
                                "component_count": int(component_frame.shape[1]),
                                "oracle_signals": int(oracle.sum()),
                                "rebuilt_signals": int(rebuilt.sum()),
                                "mismatch_rows": int(mismatch.sum()),
                                "exact_match": bool(not mismatch.any())})
            for label in component_frame:
                component_features[component_atom(strategy_name, label)] = component_frame[label].to_numpy(bool)
        signals = pd.concat([_sparse_priority_signals(features, available),
                             _external_signals(ticker, raw, available)], ignore_index=True)
        return ticker, features, signals, component_features, parity_rows, None
    except Exception as exc:
        return ticker, None, None, None, None, f"{type(exc).__name__}: {exc}"


def _panel_signals(features: pd.DataFrame, available: dict[str, str]) -> pd.DataFrame:
    close = features.pivot(index="date", columns="ticker", values="close").sort_index()
    high = features.pivot(index="date", columns="ticker", values="high").sort_index()
    dates = pd.DatetimeIndex(close.index)
    picks: list[tuple[str, pd.Timestamp, str, float]] = []
    ret90 = close.pct_change(90)
    vol20 = np.log(close / close.shift(1)).rolling(20).std(ddof=0)
    for name, values, rebalance_dates, n, largest in (
        ("A3_cross_sectional_momentum", ret90, dates[90::20], 5, True),
        ("C3_low_volatility", vol20, dates[20::20], 5, False),
    ):
        for d in rebalance_dates:
            valid = values.loc[d].dropna()
            selected = valid.nlargest(n) if largest else valid.nsmallest(n)
            picks += [(name, d, str(t), float(v)) for t, v in selected.items()]
    monthly = pd.Series(dates, index=dates).groupby(dates.to_period("M")).first()
    formation = close.shift(21) / close.shift(252) - 1
    proximity = close / high.rolling(252).max() - 1
    for d in monthly:
        row = formation.loc[d].dropna()
        if len(row):
            selected = row.nlargest(max(1, int(np.ceil(len(row) * 0.25))))
            picks += [("S23_momentum_12_1", d, str(t), float(v)) for t, v in selected.items()]
        band = proximity.loc[d].dropna(); band = band[(band <= -0.05) & (band >= -0.10)]
        picks += [("S24_week52_high_proximity", d, str(t), float(v)) for t, v in band.items()]
    rows = []
    for name, date, ticker, score in picks:
        day = pd.Timestamp(date).date().isoformat(); atom = f"external__{name}"
        rows.append({"ticker": ticker, "date": day, "available_at": available.get(day),
                     "signal_id": f"{atom}:{ticker}:{day}", "atom": atom,
                     "signal_kind": "COMPOSITE_ENTRY", "direction": "LONG", "score": score,
                     "close": float(close.at[date, ticker]), "reference_value": np.nan, "distance_pct": np.nan,
                     "version": "preserved_external_default_v1", "parameters_json": "{}",
                     "component_atoms": COMPONENTS[name]})
    return pd.DataFrame(rows)


def replay(snapshot: Path, output_root: Path, start: str, end: str, workers: int) -> Path:
    snapshot = snapshot.resolve(); output_root = output_root.resolve()
    manifest_source = json.loads((snapshot / "manifest.json").read_text(encoding="utf-8"))
    universe = list(manifest_source["universe_symbols"])
    sessions = pd.read_csv(snapshot / "sessions.csv")
    available = dict(zip(sessions.date.astype(str), sessions.close_at.astype(str)))
    earnings_path = ROOT / "cache" / "earnings" / "earnings_2026-09-06.json"
    earnings = json.loads(earnings_path.read_text(encoding="utf-8")) if earnings_path.exists() else {}
    definition = {"experiment_id": "priority_atoms_and_external_price_strategies", "start_date": start,
                  "end_date": end, "universe_as_of_date": manifest_source.get("universe_as_of_date"),
                  "snapshot_manifest_sha256": _hash_file(snapshot / "manifest.json"),
                  "expanded_replay_sha256": _hash_file(Path(__file__)),
                  "vendored_strategies_sha256": _hash_file(VENDORED_SOURCE / "strategies.py"),
                  "vendored_indicators_sha256": _hash_file(VENDORED_SOURCE / "indicators.py"),
                  "external_atomic_sha256": _hash_file(Path(__file__).parent / "external_atomic.py"),
                  "primitive_hashes": {p.name: _hash_file(p) for p in sorted((Path(__file__).parent / "primitives").glob("*.py"))},
                  "external_runtime_dependency": None,
                  "earnings_cache_sha256": _hash_file(earnings_path) if earnings_path.exists() else None,
                  "single_external": list(SINGLE_EXTERNAL), "panel_external": list(PANEL_EXTERNAL),
                  "feature_contract": "WIDE_CAUSAL_ATOM_FEATURES_V1"}
    digest = hashlib.sha256(json.dumps(definition, sort_keys=True).encode()).hexdigest()
    run_id = f"{datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S')}_{digest[:12]}"
    destination = output_root / run_id; destination.mkdir(parents=True, exist_ok=False)
    exceptions = []
    source_exceptions = snapshot / manifest_source.get("exceptions_file", "exceptions.csv")
    if source_exceptions.exists():
        for row in pd.read_csv(source_exceptions).to_dict("records"):
            exceptions.append({"ticker": row.get("ticker"), "category": "SOURCE_DATA_EXCEPTION", "details": row.get("details")})
    payloads = [(str(snapshot), t, earnings.get(t, []), available) for t in universe]
    feature_parts, signal_parts, component_parts, component_parity = [], [], [], []
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for ticker, feats, sigs, components, parity, error in pool.map(_process, payloads, chunksize=1):
            if error: exceptions.append({"ticker": ticker, "category": "GENERATION_EXCEPTION", "details": error})
            else:
                feature_parts.append(feats); signal_parts.append(sigs); component_parts.append(components)
                component_parity.extend(parity)
    features = pd.concat(feature_parts, ignore_index=True)
    external_features = pd.concat(component_parts, ignore_index=True)
    panel = _panel_signals(features, available)
    # The four panel strategies each have one strategy-scoped selection atom.
    panel_components = panel.copy()
    panel_components["atom"] = [component_atom(str(atom).removeprefix("external__"), COMPONENTS[str(atom).removeprefix("external__")])
                                for atom in panel_components.atom]
    panel_components["signal_id"] = [f"{atom}:{ticker}:{day}" for atom, ticker, day in
                                     zip(panel_components.atom, panel_components.ticker, panel_components.date)]
    panel_components["signal_kind"] = "ATOMIC_PANEL_SELECTION"
    panel_components["version"] = "external_components_v1"
    panel_components["component_atoms"] = panel_components.atom
    signals = pd.concat(signal_parts + [panel], ignore_index=True)
    features["date"] = pd.to_datetime(features.date).dt.strftime("%Y-%m-%d")
    features = features[features.date.between(start, end)].sort_values(["ticker", "date"])
    external_features["date"] = pd.to_datetime(external_features.date).dt.strftime("%Y-%m-%d")
    external_features = external_features[external_features.date.between(start, end)].sort_values(["ticker", "date"])
    panel_components = panel_components[panel_components.date.between(start, end)]
    signals = pd.concat([signals, panel_components], ignore_index=True)
    signals = signals[signals.date.between(start, end)].sort_values(["date", "ticker", "atom", "signal_id"])
    if features.duplicated(["ticker", "date"]).any(): raise ValueError("duplicate feature keys")
    if signals.signal_id.duplicated().any(): raise ValueError("duplicate signal ids")
    parity_frame = pd.DataFrame(component_parity)
    if not parity_frame.exact_match.all():
        raise ValueError("external atomic recomposition parity failed")
    features.to_parquet(destination / "atom_features.parquet", index=False)
    external_features.to_parquet(destination / "external_atom_features.parquet", index=False)
    signals.to_parquet(destination / "signals.parquet", index=False)
    signals.groupby(["signal_kind", "atom"], as_index=False).agg(signal_count=("signal_id", "size"),
        ticker_count=("ticker", "nunique"), first_date=("date", "min"), last_date=("date", "max")).to_csv(destination / "summary.csv", index=False)
    pd.DataFrame(exceptions, columns=["ticker", "category", "details"]).to_csv(destination / "exceptions.csv", index=False)
    parity_frame.to_csv(destination / "external_component_parity.csv", index=False)
    pd.DataFrame([{"strategy": n, "atom": f"external__{n}", "component_atoms": COMPONENTS[n],
                   "status": "REPLAYED_CURRENT_UNIVERSE"} for n in SINGLE_EXTERNAL + PANEL_EXTERNAL]).to_csv(
                       destination / "external_strategy_expressions.csv", index=False)
    structured = compile_external_definitions(COMPONENTS)
    (destination / "external_strategy_definitions.json").write_text(
        json.dumps(structured, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    definition.update({"run_id": run_id, "definition_hash": digest, "created_at": datetime.now(timezone.utc).isoformat(),
                       "requested_tickers": len(universe), "feature_rows": len(features), "feature_columns": len(features.columns),
                       "external_component_rows": len(external_features),
                       "external_component_columns": len(external_features.columns) - 2,
                       "external_component_parity_rows": len(parity_frame),
                       "signal_rows": len(signals), "signal_atoms": int(signals.atom.nunique()), "exception_rows": len(exceptions)})
    (destination / "manifest.json").write_text(json.dumps(definition, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return destination


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--snapshot", type=Path, required=True)
    parser.add_argument("--output-root", type=Path, default=ROOT / "experiments" / "signal_atoms")
    parser.add_argument("--start", default="2015-01-01"); parser.add_argument("--end", default="2025-12-31")
    parser.add_argument("--workers", type=int, default=8)
    args = parser.parse_args(); print(replay(args.snapshot, args.output_root, args.start, args.end, args.workers))


if __name__ == "__main__": main()
