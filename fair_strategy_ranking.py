"""78개 전략을 FIFO와 자연 신호강도, 5/10종목 네 조건으로 공정 비교한다."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from analyze_feature_combinations import atom_mask
from portfolio_backtest import PortfolioPolicy, simulate_portfolio


ROOT = Path(__file__).parent
R = ROOT / "results"
START, END = pd.Timestamp("2010-01-01"), pd.Timestamp("2026-08-10")


def clean(d: pd.DataFrame) -> pd.DataFrame:
    for c in ("event_date", "entry_date", "exit_date"):
        d[c] = pd.to_datetime(d[c])
    if "dev_pct" not in d: d["dev_pct"] = 0.0
    return d[(d.entry_date >= START) & (d.entry_date <= END)].dropna(subset=["return_pct"])


def datasets() -> dict[str, tuple[str, pd.DataFrame]]:
    below_all = clean(pd.read_csv(R / "long_channel_2010_2026_backtest_below.csv"))
    above_all = clean(pd.read_csv(R / "long_channel_riskmgd_2010_2026_backtest_above.csv"))
    below = below_all[(below_all.channel == "rmse") & (below_all.mult == 2.0)].copy()
    above = above_all[(above_all.channel == "rmse") & (above_all.mult == 2.0)].copy()
    out = {"baseline_below": ("RMSE×2.0 below 기준선", below),
           "baseline_above": ("RMSE×2.0 above 기준선", above)}
    feat = pd.read_parquet(R / "features_1d_long_2010_2026.parquet")
    analysis = pd.read_csv(R / "feature_combinations_oos.csv")
    meta = json.loads((R / "feature_combinations_metadata.json").read_text(encoding="utf-8"))
    for side, base in (("below", below), ("above", above)):
        atoms = {a["name"]: a for a in meta[side]["atoms"]}
        cols = sorted({a["col"] for a in atoms.values()})
        merged = base.merge(feat[["ticker", "bar_idx", *cols]], on=["ticker", "bar_idx"],
                            how="left", validate="many_to_one")
        for idx, row in analysis[analysis.side == side].iterrows():
            mask = pd.Series(True, index=merged.index)
            for name in (x.strip() for x in row.combination.split("+")):
                mask &= atom_mask(merged, atoms[name])
            out[f"combo_{idx:02d}_{side}"] = (f"{side} {row.combination}", merged.loc[mask, base.columns])
    touch = below_all[(below_all.channel == "rmse") & (below_all.mult == 1.5) & (below_all.dev_pct <= 10)].copy()
    tm = touch.merge(feat[["ticker", "bar_idx", "fib_pct", "near_double_bottom"]],
                     on=["ticker", "bar_idx"], how="left", validate="many_to_one")
    pb = tm.fib_pct.between(38.2, 61.8); db = tm.near_double_bottom.fillna(False)
    out.update({"touch_below": ("RMSE×1.5 하단 접촉 대리", touch),
                "touch_pullback": ("하단 접촉+눌림목", tm.loc[pb, touch.columns]),
                "touch_double_bottom": ("하단 접촉+더블바텀", tm.loc[db, touch.columns]),
                "touch_pullback_double": ("하단 접촉+눌림목+더블바텀", tm.loc[pb & db, touch.columns])})
    scores = pd.read_parquet(R / "top5_natural_strength_scores.parquet")
    scores["event_date"] = pd.to_datetime(scores.event_date)
    for code in ("A1", "S8", "S13", "S17", "S3"):
        solo = clean(pd.read_parquet(R / f"top5_{code.lower()}_2010_2026_trades.parquet"))
        sc = scores[scores.code == code][["ticker", "event_date", "selection_score"]]
        solo = solo.merge(sc, on=["ticker", "event_date"], how="left")
        out[f"top5_{code}_solo"] = (f"Top5 {code} 단독", solo)
        flags = solo[["ticker", "event_date"]].drop_duplicates().assign(flag=True)
        base = below if code == "S17" else above
        m = base.merge(flags, on=["ticker", "event_date"], how="left")
        out[f"channel_and_{code}"] = (f"RMSE {'below' if code=='S17' else 'above'} AND {code}",
                                      m.loc[m.flag.fillna(False), base.columns])
    return out


def main() -> None:
    ds = datasets(); rows = []
    for n, (key, (label, trades)) in enumerate(ds.items(), 1):
        trades = trades.copy()
        if "selection_score" not in trades:
            trades["selection_score"] = trades.dev_pct.abs()
        trades["selection_score"] = trades.selection_score.fillna(trades.dev_pct.abs())
        for cap, pct in ((5, .20), (10, .10)):
            for priority in ("fifo", "score_desc"):
                pol = PortfolioPolicy(f"cap{cap}_{priority}", cap, pct, priority)
                _, result = simulate_portfolio(trades, pol, unique_ticker=True)
                rows.append({"strategy": key, "label": label, "cap": cap,
                             "priority": "fifo" if priority == "fifo" else "natural_strength",
                             "n_trades": len(trades), **result})
        if n % 10 == 0 or n == len(ds): print(f"fair {n}/{len(ds)}", flush=True)
    detail = pd.DataFrame(rows)
    detail["variant"] = detail.cap.astype(str) + "_" + detail.priority
    detail["rank_in_variant"] = detail.groupby("variant").cagr_pct.rank(ascending=False, method="min")
    consensus = (detail.groupby(["strategy", "label"], as_index=False)
                 .agg(avg_rank=("rank_in_variant", "mean"), worst_rank=("rank_in_variant", "max"),
                      median_cagr_pct=("cagr_pct", "median"), min_cagr_pct=("cagr_pct", "min"),
                      max_cagr_pct=("cagr_pct", "max"), worst_mdd_pct=("max_dd_pct", "min")))
    consensus = consensus.sort_values(["avg_rank", "worst_rank", "median_cagr_pct"], ascending=[True, True, False])
    consensus.insert(0, "consensus_rank", range(1, len(consensus)+1))
    detail.to_csv(R / "fair_strategy_policy_results.csv", index=False)
    consensus.to_csv(R / "fair_strategy_consensus_ranking.csv", index=False)
    print(consensus.head(15).to_string(index=False))


if __name__ == "__main__": main()
