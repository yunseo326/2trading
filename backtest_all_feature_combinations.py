"""적격 2·3지표 조합 62개 전부를 실제 포트폴리오 규칙으로 백테스트한다."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from analyze_feature_combinations import atom_mask
from portfolio_backtest import POLICIES, simulate_portfolio

ROOT = Path(__file__).parent
RESULTS = ROOT / "results"


def verdict(row: pd.Series) -> str:
    if bool(row.get("oos_robust", False)):
        return "통과"
    if pd.notna(row.get("uplift_ci_low")):
        return "미통과"
    return "탐색(기존 실제 백테스트 미실시)"


def main() -> None:
    analysis = pd.read_csv(RESULTS / "feature_combinations_oos.csv")
    metadata = json.loads((RESULTS / "feature_combinations_metadata.json").read_text(encoding="utf-8"))
    features = pd.read_parquet(RESULTS / "features_1d.parquet")

    side_frames = {}
    for side in ("below", "above"):
        trades = pd.read_csv(RESULTS / f"combo_baseline_backtest_{side}.csv",
                             parse_dates=["event_date", "entry_date", "exit_date"])
        required = sorted({a["col"] for a in metadata[side]["atoms"]})
        feat = features[["ticker", "bar_idx", *required]].copy()
        merged = trades.merge(feat, on=["ticker", "bar_idx"], how="left", validate="many_to_one")
        side_frames[side] = merged

    policy_rows: list[dict] = []
    for _, combo in analysis.iterrows():
        side = combo["side"]
        frame = side_frames[side]
        atoms = {a["name"]: a for a in metadata[side]["atoms"]}
        mask = pd.Series(True, index=frame.index)
        for name in [x.strip() for x in combo["combination"].split("+")]:
            mask &= atom_mask(frame, atoms[name])
        selected = frame.loc[mask].copy()

        trade_stats = {
            "n_trades": len(selected),
            "trade_win_rate_pct": (selected["return_pct"] > 0).mean() * 100 if len(selected) else float("nan"),
            "trade_avg_return_pct": selected["return_pct"].mean() if len(selected) else float("nan"),
        }
        for policy in POLICIES:
            _, summary = simulate_portfolio(selected, policy, unique_ticker=True)
            policy_rows.append({
                "side": side,
                "size": int(combo["size"]),
                "combination": combo["combination"],
                "prior_verdict": verdict(combo),
                "policy": policy.name,
                **trade_stats,
                **summary,
            })

    policies = pd.DataFrame(policy_rows)
    policies.to_csv(RESULTS / "all_feature_combinations_portfolio_summary.csv", index=False)
    best = (policies.sort_values("cagr_pct", ascending=False)
            .groupby(["side", "size", "combination", "prior_verdict"], as_index=False).first()
            .sort_values("cagr_pct", ascending=False))
    best.to_csv(RESULTS / "all_feature_combinations_best_summary.csv", index=False)
    assert len(best) == len(analysis) == 62
    print(best[["side", "combination", "prior_verdict", "n_trades", "policy",
                "cagr_pct", "max_dd_pct", "final_capital"]].to_string(index=False))


if __name__ == "__main__":
    main()
