"""Shared-capital S8/S3 overlap policies with daily MTM and causal signals."""
from __future__ import annotations

import argparse
from pathlib import Path
import sys

ROOT = Path(__file__).parent
LOCAL_RUNTIME = str(ROOT / ".runtime_pkgs")
if LOCAL_RUNTIME not in sys.path:
    sys.path.append(LOCAL_RUNTIME)

import numpy as np
import pandas as pd

from backtest_atr_rotation import (
    RESULTS, RotationPolicy, build_calendar, build_price_access, load_prices,
    prepare_candidates, simulate_rotation,
)
from s8_reverse_design import ensure_local_runtime

START = pd.Timestamp("2016-01-01")
END = pd.Timestamp("2026-08-31")
ONE_WAY_COST = 0.001
POLICY = RotationPolicy("no_rotation", "baseline")


def prepare_variants(source: pd.DataFrame) -> dict[str, tuple[pd.DataFrame, str | None, bool]]:
    d = source[source.code.isin(["S8", "S3"])].copy()
    d = prepare_candidates(d, START, END)
    d = d.drop_duplicates(["code", "ticker", "entry_date"], keep="first")
    counts = d.groupby(["ticker", "entry_date"]).code.nunique()
    dual_keys = set(counts[counts.eq(2)].index)
    d["dual_signal"] = [(t, day) in dual_keys for t, day in zip(d.ticker, d.entry_date)]
    d["position_key"] = d.code.astype(str) + "|" + d.ticker.astype(str)

    # One position variants keep the S8 path for an exact same-day dual signal.
    one = (d.assign(_code_order=d.code.map({"S8": 0, "S3": 1}).fillna(9))
             .sort_values(["entry_date", "ticker", "_code_order"], kind="mergesort")
             .drop_duplicates(["ticker", "entry_date"], keep="first")
             .drop(columns="_code_order"))
    one["priority_score"] = one.atr_pct
    dual_priority = one.copy()
    dual_priority["priority_score"] = dual_priority.atr_pct + dual_priority.dual_signal.astype(float) * 1000
    filler = one[~(one.code.eq("S3") & one.dual_signal)].copy()
    filler["priority_score"] = filler.atr_pct + filler.code.eq("S8").astype(float) * 1000

    s8 = d[d.code.eq("S8")].copy(); s8["priority_score"] = s8.atr_pct
    s3 = d[d.code.eq("S3")].copy(); s3["priority_score"] = s3.atr_pct
    double = d.copy(); double["priority_score"] = double.atr_pct
    return {
        "s8_only": (s8, None, False),
        "s3_only": (s3, None, False),
        "same_day_dual_double_20pct": (double, None, True),
        "two_strategy_sleeves_overlap_anytime": (double, "position_key", False),
        "overlap_single_atr": (one, None, False),
        "overlap_single_dual_priority": (dual_priority, None, False),
        "s8_primary_s3_filler": (filler, None, False),
    }


def monthly_tail(nav: pd.DataFrame) -> tuple[float, float]:
    x = nav.set_index("date").daily_return_pct.fillna(0).div(100).add(1)
    monthly = x.resample("ME").prod().sub(1).mul(100)
    return float(monthly.min()), float(monthly.quantile(.05))


def annual_returns(nav: pd.DataFrame, method: str) -> pd.DataFrame:
    rows = []
    for year, g in nav.groupby(nav.date.dt.year):
        ret = (np.prod(1 + g.daily_return_pct.fillna(0).to_numpy(float) / 100) - 1) * 100
        rows.append({"method": method, "year": int(year), "return_pct": ret})
    return pd.DataFrame(rows)


def run() -> tuple[pd.DataFrame, pd.DataFrame]:
    ensure_local_runtime()
    source = pd.read_parquet(RESULTS / "best5_candidates_enriched.parquet")
    variants = prepare_variants(source)
    all_tickers = sorted(set().union(*(set(x[0].ticker) for x in variants.values())))
    prices = load_prices(all_tickers)
    access = build_price_access(prices)
    all_candidates = pd.concat([x[0] for x in variants.values()], ignore_index=True)
    calendar = build_calendar(all_candidates, prices)

    summaries, annual = [], []
    for method, (candidates, position_key_col, allow_same_day_dual) in variants.items():
        nav, ledger, result = simulate_rotation(
            candidates, prices, POLICY, strategy=method, period="2016_2026_continuous",
            max_positions=10, position_pct=.10, one_way_cost=ONE_WAY_COST,
            price_access=access, calendar_days=calendar, candidate_total=len(candidates),
            candidate_score_col="priority_score", position_key_col=position_key_col,
            allow_same_day_dual=allow_same_day_dual,
        )
        worst_month, p05_month = monthly_tail(nav)
        entries = ledger[ledger.action.eq("entry")]
        summaries.append({
            "method": method, **result,
            "dual_entries": int(entries.dual_signal.fillna(False).sum()),
            "s8_entries": int(entries.source_strategy.eq("S8").sum()),
            "s3_entries": int(entries.source_strategy.eq("S3").sum()),
            "worst_month_pct": worst_month, "month_p05_pct": p05_month,
        })
        annual.append(annual_returns(nav, method))
        print(method, result["cagr_pct"], result["max_dd_pct"], flush=True)

    summary = pd.DataFrame(summaries)
    annual_frame = pd.concat(annual, ignore_index=True)
    summary.to_csv(RESULTS / "s8_s3_overlap_portfolio_summary.csv", index=False, encoding="utf-8-sig")
    annual_frame.to_csv(RESULTS / "s8_s3_overlap_portfolio_annual.csv", index=False, encoding="utf-8-sig")
    return summary, annual_frame


def run_cost_sensitivity() -> pd.DataFrame:
    """Stress the baseline and the two double-position interpretations."""
    ensure_local_runtime()
    source = pd.read_parquet(RESULTS / "best5_candidates_enriched.parquet")
    variants = prepare_variants(source)
    selected = {
        name: variants[name]
        for name in [
            "s8_only",
            "same_day_dual_double_20pct",
            "two_strategy_sleeves_overlap_anytime",
        ]
    }
    all_tickers = sorted(set().union(*(set(x[0].ticker) for x in selected.values())))
    prices = load_prices(all_tickers)
    access = build_price_access(prices)
    all_candidates = pd.concat([x[0] for x in selected.values()], ignore_index=True)
    calendar = build_calendar(all_candidates, prices)

    rows = []
    for cost in [0.0, 0.001, 0.002]:
        for method, (candidates, position_key_col, allow_same_day_dual) in selected.items():
            nav, ledger, result = simulate_rotation(
                candidates, prices, POLICY, strategy=method,
                period="2016_2026_continuous", max_positions=10, position_pct=.10,
                one_way_cost=cost, price_access=access, calendar_days=calendar,
                candidate_total=len(candidates), candidate_score_col="priority_score",
                position_key_col=position_key_col, allow_same_day_dual=allow_same_day_dual,
            )
            worst_month, p05_month = monthly_tail(nav)
            entries = ledger[ledger.action.eq("entry")]
            rows.append({
                "method": method,
                "one_way_cost_pct": cost * 100,
                "n_entries": int(result["n_entries"]),
                "dual_entries": int(entries.dual_signal.fillna(False).sum()),
                "cagr_pct": result["cagr_pct"],
                "max_dd_pct": result["max_dd_pct"],
                "calmar": result["cagr_pct"] / abs(result["max_dd_pct"]),
                "worst_month_pct": worst_month,
                "month_p05_pct": p05_month,
                "total_cost": result["total_cost"],
            })
            print("cost", cost, method, result["cagr_pct"], result["max_dd_pct"], flush=True)

    frame = pd.DataFrame(rows)
    frame.to_csv(
        RESULTS / "s8_s3_overlap_cost_sensitivity.csv",
        index=False,
        encoding="utf-8-sig",
    )
    return frame


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--cost-sensitivity-only", action="store_true")
    args = parser.parse_args()
    if args.cost_sensitivity_only:
        print(run_cost_sensitivity().to_string(index=False))
    else:
        summary, _ = run()
        cols = ["method", "n_entries", "dual_entries", "s8_entries", "s3_entries",
                "cagr_pct", "max_dd_pct", "worst_month_pct", "month_p05_pct", "total_cost"]
        print(summary[cols].to_string(index=False))
