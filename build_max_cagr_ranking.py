"""각 전략의 네 조건 중 최대 CAGR 결과로 78개 순위를 만든다."""

from pathlib import Path
import pandas as pd

ROOT = Path(__file__).parent
R = ROOT / "results"

def main() -> None:
    d = pd.read_csv(R / "fair_strategy_policy_results.csv")
    c = pd.read_csv(R / "fair_strategy_consensus_ranking.csv")
    best = (d.sort_values(["cagr_pct", "max_dd_pct"], ascending=[False, False])
            .groupby(["strategy", "label"], as_index=False).first())
    best = best.merge(c[["strategy", "avg_rank", "worst_rank", "median_cagr_pct",
                         "min_cagr_pct", "worst_mdd_pct"]], on="strategy", how="left")
    best = best.sort_values(["cagr_pct", "max_dd_pct"], ascending=[False, False]).reset_index(drop=True)
    best.insert(0, "max_cagr_rank", range(1, len(best)+1))
    best.to_csv(R / "max_cagr_strategy_ranking.csv", index=False)
    print(best[["max_cagr_rank","label","cap","priority","cagr_pct","max_dd_pct"]].head(10).to_string(index=False))

if __name__ == "__main__": main()
