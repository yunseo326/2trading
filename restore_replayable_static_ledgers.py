"""Restore selected trade ledgers from already-persisted candidate paths.

This script does not create signals or exits.  It replays the historical best
selection policy recorded in each strategy's saved summary.
"""
from __future__ import annotations

import math
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LOCAL_RUNTIME = str(ROOT / ".runtime_pkgs")
if LOCAL_RUNTIME not in sys.path:
    sys.path.append(LOCAL_RUNTIME)

import numpy as np
import pandas as pd

from portfolio_backtest import POLICIES, simulate_portfolio

R = ROOT / "results"
STAMP = "2026-09-13"
POLICY = {p.name: p for p in POLICIES}


def metric_row(name: str, code: str, version: str, g: pd.DataFrame, note: str) -> dict:
    returns = g.trade_return
    start, end = g.entry_date.min(), g.exit_date.max()
    years = (end - start).days / 365.25
    n_top = max(1, math.ceil(len(g) * .05))
    positive = returns.clip(lower=0).sum()
    return {
        "strategy_name": name, "strategy_code": code, "version": version,
        "canonical_version": version, "market": "US", "trade_count": len(g),
        "start_date": start.date().isoformat(), "end_date": end.date().isoformat(),
        "years_span": years, "trades_per_year": len(g) / years if years > 0 else np.nan,
        "mean_trade_return": returns.mean(), "median_trade_return": returns.median(),
        "mean_holding_day_return": g.holding_day_return.mean(),
        "median_holding_day_return": g.holding_day_return.median(),
        "top_5pct_count": n_top,
        "top_5pct_contribution": returns.nlargest(n_top).sum() / returns.sum() if returns.sum() else np.nan,
        "top_5pct_contribution_positive_denominator": (
            returns.nlargest(n_top).clip(lower=0).sum() / positive if positive else np.nan
        ),
        "source_file": note,
        "source_note": "Persisted candidate paths replayed with the historically recorded best selection policy; no new signal or exit rule.",
    }


def selected_detail(
    candidates: pd.DataFrame, name: str, code: str, version: str,
    policy_name: str, source_file: str, unique_ticker: bool,
) -> tuple[pd.DataFrame, dict]:
    d = candidates.copy()
    for col in ["event_date", "entry_date", "exit_date"]:
        d[col] = pd.to_datetime(d[col], errors="coerce").dt.tz_localize(None).dt.normalize()
    d = d.dropna(subset=["ticker", "entry_date", "exit_date", "entry_price", "exit_price", "return_pct"])
    sink: list[dict] = []
    _, replay = simulate_portfolio(
        d, POLICY[policy_name], unique_ticker=unique_ticker,
        mark_to_market=False, accepted_sink=sink,
    )
    out = pd.DataFrame(sink)
    if len(out) != replay["n_accepted"]:
        raise RuntimeError(f"accepted sink mismatch: {code}/{version}")
    out.insert(0, "strategy_name", name)
    out.insert(1, "strategy_code", code)
    out.insert(2, "version", version)
    out.insert(3, "trade_instance_id", [f"{code}-{abs(hash(version)) % 100000:05d}-{i:06d}" for i in range(1, len(out)+1)])
    out["market"] = "US"
    out["signal_date"] = out.event_date
    out["entry_price"] = pd.to_numeric(out.selected_entry_price)
    out["exit_price"] = pd.to_numeric(out.selected_exit_price)
    out["trade_return"] = out.exit_price / out.entry_price - 1
    if "holding_bars" in out:
        out["holding_days"] = pd.to_numeric(out.holding_bars, errors="coerce")
    else:
        out["holding_days"] = np.nan
    valid = out.holding_days > 0
    out["holding_day_return"] = np.nan
    out.loc[valid, "holding_day_return"] = (
        (1 + out.loc[valid, "trade_return"]) ** (1 / out.loc[valid, "holding_days"]) - 1
    )
    out["source_project"] = "2trading"
    out["source_file"] = source_file
    out["selection_note"] = "Historical best policy replay on persisted candidates."
    keep = [
        "strategy_name", "strategy_code", "version", "trade_instance_id", "market", "ticker",
        "signal_date", "entry_date", "entry_price", "exit_date", "exit_price",
        "trade_return", "holding_days", "holding_day_return", "exit_reason",
        "portfolio_policy", "selected_position_size", "source_project", "source_file", "selection_note",
    ]
    return out[keep], replay


def best_policy(summary: pd.DataFrame, **filters: str) -> tuple[str, int]:
    q = summary.copy()
    for col, value in filters.items():
        q = q[q[col].astype(str).eq(str(value))]
    q = q[pd.to_numeric(q.cagr_pct, errors="coerce").notna()].copy()
    if q.empty:
        raise RuntimeError(f"No historical policy summary for {filters}")
    row = q.loc[pd.to_numeric(q.cagr_pct).idxmax()]
    return str(row.policy), int(row.n_accepted)


def add_run(details: list[pd.DataFrame], metrics: list[dict], candidates: pd.DataFrame,
            name: str, code: str, version: str, policy: str, source: str,
            expected: int, unique: bool) -> None:
    out, replay = selected_detail(candidates, name, code, version, policy, source, unique)
    out["historical_summary_accepted"] = expected
    out["replay_accepted"] = len(out)
    details.append(out)
    metrics.append(metric_row(name, code, version, out, source))
    print(code, version, len(out), "historical", expected, flush=True)


def main() -> None:
    details: list[pd.DataFrame] = []
    metrics: list[dict] = []

    # S11 v1/v2: persisted channel+Bollinger candidate paths.
    ps = pd.read_csv(R / "portfolio_backtest_summary.csv")
    for prefix, v in [("channel_bollinger_and", "v1"), ("channel_bollinger_and_riskmgd", "v2")]:
        for side in ["below", "above"]:
            policy, expected = best_policy(ps, strategy=prefix, side=side)
            source = f"results/{prefix}_backtest_{side}.csv"
            add_run(details, metrics, pd.read_csv(ROOT / source), "Channel AND Bollinger", "S11",
                    f"S11 {v} {side} | {policy}", policy, source, expected, False)

    # S12: four historically executed leading-indicator combinations.
    cs = pd.read_csv(R / "combination_backtest_fair_summary.csv")
    combo_labels = {
        "combo1_season_earnings": "seasonality+earnings_distance",
        "combo2_tenkan_earnings": "tenkan_cross+earnings_distance",
        "combo3_cloud_sr": "cloud_position+horizontal_sr",
        "combo4_sr_earnings": "horizontal_sr+earnings_distance",
    }
    for prefix, label in combo_labels.items():
        policy, expected = best_policy(cs, strategy=prefix, side="above")
        source = f"results/{prefix}_backtest_above.csv"
        add_run(details, metrics, pd.read_csv(ROOT / source), "RMSE×2 + leading indicators", "S12",
                f"S12 {label} | {policy}", policy, source, expected, True)

    # S13: six persisted touch/pullback/double-pattern candidate subsets.
    touch = pd.read_csv(R / "channel_touch_pattern_trades.csv")
    ts = pd.read_csv(R / "channel_touch_pattern_portfolio_summary.csv")
    definitions = {
        "below_touch": ("below", pd.Series(True, index=touch.index)),
        "below_pullback": ("below", touch.pullback_382_618.fillna(False)),
        "below_double_bottom": ("below", touch.near_double_bottom.fillna(False)),
        "below_pullback_double_bottom": ("below", touch.pullback_382_618.fillna(False) & touch.near_double_bottom.fillna(False)),
        "above_existing": ("above", pd.Series(True, index=touch.index)),
        "above_double_top": ("above", touch.near_double_top.fillna(False)),
    }
    for slug, (side, mask) in definitions.items():
        policy, expected = best_policy(ts, strategy=slug)
        candidates = touch[(touch.side == side) & mask].copy()
        source = "results/channel_touch_pattern_trades.csv"
        add_run(details, metrics, candidates, "RMSE Touch / Pullback / Double Pattern", "S13P",
                f"S13P {slug} | {policy}", policy, source, expected, True)

    # S19: saved Top5 flags joined to the persisted RMSE channel paths.
    flags = pd.read_parquet(R / "top5_signal_flags.parquet")
    flags["event_date"] = pd.to_datetime(flags.event_date)
    above = pd.read_csv(R / "combo_baseline_backtest_above.csv", parse_dates=["event_date"])
    below = pd.read_csv(R / "combo_baseline_backtest_below.csv", parse_dates=["event_date"])
    above = above.merge(flags, on=["ticker", "event_date"], how="left")
    below = below.merge(flags, on=["ticker", "event_date"], how="left")
    top5_sets = {
        "channel_above_and_A1": above[above.A1.fillna(False)],
        "channel_above_and_S8": above[above.S8.fillna(False)],
        "channel_above_and_S13": above[above.S13.fillna(False)],
        "channel_above_and_S3": above[above.S3.fillna(False)],
        "channel_below_and_S17": below[below.S17.fillna(False)],
        "channel_above_and_top4_any": above[above[["A1", "S8", "S13", "S3"]].fillna(False).any(axis=1)],
    }
    top_summary = pd.read_csv(R / "top5_channel_combinations_best_summary.csv")
    for slug, candidates in top5_sets.items():
        row = top_summary[top_summary.strategy.eq(slug)].iloc[0]
        policy, expected = str(row.policy), int(row.n_accepted)
        source = "results/top5_signal_flags.parquet + combo_baseline_backtest_{side}.csv"
        add_run(details, metrics, candidates, "Top5 × Channel AND/OR", "S19C",
                f"S19C {slug} | {policy}", policy, source, expected, True)

    detail = pd.concat(details, ignore_index=True)
    metric = pd.DataFrame(metrics)
    detail.to_csv(R / f"restored_replayable_static_trade_records_{STAMP}.csv", index=False, encoding="utf-8-sig")
    metric.to_csv(R / f"restored_replayable_static_trade_metrics_{STAMP}.csv", index=False, encoding="utf-8-sig")
    print({"versions": len(metric), "trades": len(detail)}, flush=True)


if __name__ == "__main__":
    main()
