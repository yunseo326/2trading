"""Measure whether S3 adds independent value to the existing S8 sleeve.

This is deliberately a diagnosis, not a parameter search.  It measures raw
signal overlap, daily/annual return dependence, joint losses, and a transparent
50/50 daily-rebalanced S8+S3 sleeve using the existing no-rotation daily MTM
outputs.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from s8_reverse_design import ensure_local_runtime

ROOT = Path(__file__).parent
RESULTS = ROOT / "results"
STARTING_CAPITAL = 100_000.0
START = pd.Timestamp("2016-01-01")
END = pd.Timestamp("2026-08-31")


def curve_metrics(returns: pd.Series, dates: pd.Series) -> dict:
    r = pd.to_numeric(returns, errors="coerce").fillna(0).to_numpy(float) / 100
    nav = STARTING_CAPITAL * np.cumprod(1 + r)
    peak = np.maximum.accumulate(np.r_[STARTING_CAPITAL, nav])[1:]
    years = max((pd.Timestamp(dates.iloc[-1]) - pd.Timestamp(dates.iloc[0])).days / 365.25, 1 / 252)
    cagr = ((nav[-1] / STARTING_CAPITAL) ** (1 / years) - 1) * 100
    mdd = float(np.min(nav / peak - 1) * 100)
    return {
        "final_capital": float(nav[-1]), "cagr_pct": float(cagr),
        "max_dd_pct": mdd, "calmar": float(cagr / abs(mdd)) if mdd else np.nan,
    }


def load_daily(path: Path, label: str) -> pd.DataFrame:
    d = pd.read_csv(path, usecols=["date", "daily_return_pct"], parse_dates=["date"])
    d = d[d.date.between(START, END)].drop_duplicates("date", keep="last")
    return d.rename(columns={"daily_return_pct": label})


def run() -> tuple[pd.DataFrame, pd.DataFrame]:
    ensure_local_runtime()
    raw = pd.read_parquet(RESULTS / "best5_candidates_enriched.parquet",
                          columns=["code", "ticker", "entry_date"])
    raw = raw[raw.code.isin(["S8", "S3"]) & ~raw.ticker.astype(str).eq("MNST")].copy()
    raw["entry_date"] = pd.to_datetime(raw.entry_date).dt.tz_localize(None).dt.normalize()
    raw = raw[raw.entry_date.between(START, END)].drop_duplicates(["code", "ticker", "entry_date"])
    s8_keys = set(map(tuple, raw.loc[raw.code.eq("S8"), ["ticker", "entry_date"]].to_numpy()))
    s3_keys = set(map(tuple, raw.loc[raw.code.eq("S3"), ["ticker", "entry_date"]].to_numpy()))
    overlap = s8_keys & s3_keys
    union = s8_keys | s3_keys

    s8 = load_daily(RESULTS / "portfolio_s8_atr_daily_mtm_full_2010_2026.csv", "s8_return_pct")
    s3 = load_daily(RESULTS / "portfolio_s3_atr_daily_mtm_full_2010_2026.csv", "s3_return_pct")
    d = s8.merge(s3, on="date", how="inner").sort_values("date")
    d["s8_s3_50_50_return_pct"] = (d.s8_return_pct + d.s3_return_pct) / 2

    rows = []
    for method, col in (("S8", "s8_return_pct"), ("S3", "s3_return_pct"),
                        ("S8_S3_daily_rebalanced_50_50", "s8_s3_50_50_return_pct")):
        rows.append({"section": "portfolio", "metric": method,
                     "value": np.nan, **curve_metrics(d[col], d.date)})

    corr = float(d.s8_return_pct.corr(d.s3_return_pct))
    both_negative = float(((d.s8_return_pct < 0) & (d.s3_return_pct < 0)).mean() * 100)
    either_negative = (d.s8_return_pct < 0) | (d.s3_return_pct < 0)
    conditional_joint = float((((d.s8_return_pct < 0) & (d.s3_return_pct < 0)).sum()
                               / max(int(either_negative.sum()), 1)) * 100)
    diagnostics = pd.DataFrame([
        {"section": "signal_overlap", "metric": "s8_unique_ticker_days", "value": len(s8_keys)},
        {"section": "signal_overlap", "metric": "s3_unique_ticker_days", "value": len(s3_keys)},
        {"section": "signal_overlap", "metric": "shared_ticker_days", "value": len(overlap)},
        {"section": "signal_overlap", "metric": "s3_signals_also_s8_pct",
         "value": 100 * len(overlap) / max(len(s3_keys), 1)},
        {"section": "signal_overlap", "metric": "jaccard_pct",
         "value": 100 * len(overlap) / max(len(union), 1)},
        {"section": "dependence", "metric": "daily_return_correlation", "value": corr},
        {"section": "dependence", "metric": "both_negative_days_pct", "value": both_negative},
        {"section": "dependence", "metric": "joint_loss_given_either_loss_pct", "value": conditional_joint},
    ])

    annual_rows = []
    for year, g in d.groupby(d.date.dt.year):
        item = {"year": int(year)}
        for col in ("s8_return_pct", "s3_return_pct", "s8_s3_50_50_return_pct"):
            item[col.replace("_return_pct", "_annual_return_pct")] = (
                np.prod(1 + g[col].fillna(0).to_numpy(float) / 100) - 1
            ) * 100
        annual_rows.append(item)
    annual = pd.DataFrame(annual_rows)
    diagnostics = pd.concat([diagnostics, pd.DataFrame(rows)], ignore_index=True, sort=False)
    diagnostics.to_csv(RESULTS / "s3_diversification_summary.csv", index=False, encoding="utf-8-sig")
    annual.to_csv(RESULTS / "s3_diversification_annual.csv", index=False, encoding="utf-8-sig")
    return diagnostics, annual


if __name__ == "__main__":
    summary, annual = run()
    print(summary.to_string(index=False))
    print(annual.to_string(index=False))
