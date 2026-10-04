"""현재 운용 규칙(ATR% 우선)으로 S8·S3를 daily MTM 재생한다."""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from portfolio_backtest import PortfolioPolicy, simulate_portfolio


ROOT = Path(__file__).parent
RESULTS = ROOT / "results"
CANDIDATES = RESULTS / "best5_candidates_enriched.parquet"
SUMMARY = RESULTS / "best5_s8_s3_daily_mtm_summary.csv"


def run() -> pd.DataFrame:
    candidates = pd.read_parquet(CANDIDATES)
    rows: list[dict] = []
    policy = PortfolioPolicy("atr_pct_cap10", max_positions=10, position_pct=0.10,
                             priority="score_desc")
    periods = {
        "full_2010_2026": (pd.Timestamp("2010-01-01"), pd.Timestamp("2026-08-31")),
        "aligned_2017_2026": (pd.Timestamp("2017-08-30"), pd.Timestamp("2026-08-31")),
    }
    for code in ("S8", "S3"):
        trades = candidates[candidates.code == code].copy()
        trades["selection_score"] = trades.groupby("entry_date")["atr_pct"].rank(
            pct=True, ascending=True
        )
        for period, (start, end) in periods.items():
            sample = trades[(trades.entry_date >= start) & (trades.entry_date <= end)].copy()
            equity, result = simulate_portfolio(sample, policy, unique_ticker=True)
            equity.to_csv(
                RESULTS / f"portfolio_{code.lower()}_atr_daily_mtm_{period}.csv", index=False
            )
            rows.append({"strategy": code, "period": period, "ranking": "ATR% desc", **result})
            print(
                f"{code} {period}: CAGR {result['cagr_pct']:.2f}% | "
                f"MDD {result['max_dd_pct']:.2f}% | "
                f"accepted {result['n_accepted']}/{result['n_candidates']}"
            )
    summary = pd.DataFrame(rows)
    summary.to_csv(SUMMARY, index=False, encoding="utf-8-sig")
    print(f"wrote {SUMMARY}")
    return summary


if __name__ == "__main__":
    run()
