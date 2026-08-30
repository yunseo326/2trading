"""전체 전략을 2016~2026으로 확장하고 최대 5/10종목 및 무작위 선택을 검증한다."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import pandas as pd

from analyze_feature_combinations import atom_mask
from portfolio_backtest import PortfolioPolicy, simulate_portfolio

ROOT = Path(__file__).parent
RESULTS = ROOT / "results"
PERIODS = {
    "2016-2020": (pd.Timestamp("2016-01-01"), pd.Timestamp("2020-12-31")),
    "2021-2023": (pd.Timestamp("2021-01-01"), pd.Timestamp("2023-12-31")),
    "2024-2026": (pd.Timestamp("2024-01-01"), pd.Timestamp("2026-12-31")),
}


def clean(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for c in ["event_date", "entry_date", "exit_date"]:
        out[c] = pd.to_datetime(out[c])
    if "dev_pct" not in out:
        out["dev_pct"] = 0.0
    return out.dropna(subset=["entry_date", "exit_date", "return_pct"])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--random-only", action="store_true")
    args = parser.parse_args()
    below_all = clean(pd.read_csv(RESULTS / "channel_backtest_below.csv"))
    above_all = clean(pd.read_csv(RESULTS / "channel_riskmgd_backtest_above.csv"))
    below = below_all[(below_all.channel == "rmse") & (below_all.mult == 2.0)].copy()
    above = above_all[(above_all.channel == "rmse") & (above_all.mult == 2.0)].copy()
    datasets: dict[str, tuple[str, pd.DataFrame]] = {
        "baseline_below": ("RMSE×2.0 below 기준선", below),
        "baseline_above": ("RMSE×2.0 above 기준선", above),
    }

    features = pd.read_parquet(RESULTS / "features_1d.parquet")
    analysis = pd.read_csv(RESULTS / "feature_combinations_oos.csv")
    metadata = json.loads((RESULTS / "feature_combinations_metadata.json").read_text(encoding="utf-8"))
    for side, base in [("below", below), ("above", above)]:
        atoms = {a["name"]: a for a in metadata[side]["atoms"]}
        cols = sorted({a["col"] for a in atoms.values()})
        merged = base.merge(features[["ticker", "bar_idx", *cols]],
                            on=["ticker", "bar_idx"], how="left", validate="many_to_one")
        for idx, row in analysis[analysis.side == side].iterrows():
            mask = pd.Series(True, index=merged.index)
            for name in [x.strip() for x in row.combination.split("+")]:
                mask &= atom_mask(merged, atoms[name])
            datasets[f"combo_{idx:02d}_{side}"] = (f"{side} {row.combination}", merged.loc[mask, base.columns])

    # 접촉/패턴 조합의 장기판.
    touch = below_all[(below_all.channel == "rmse") & (below_all.mult == 1.5)
                      & (below_all.dev_pct <= 10)].copy()
    pcols = ["ticker", "bar_idx", "fib_pct", "near_double_bottom"]
    tm = touch.merge(features[pcols], on=["ticker", "bar_idx"], how="left", validate="many_to_one")
    pullback = tm.fib_pct.between(38.2, 61.8, inclusive="both")
    db = tm.near_double_bottom.fillna(False)
    datasets["touch_below"] = ("RMSE×1.5 하단 접촉 대리", touch)
    datasets["touch_pullback"] = ("하단 접촉+눌림목", tm.loc[pullback, touch.columns])
    datasets["touch_double_bottom"] = ("하단 접촉+더블바텀", tm.loc[db, touch.columns])
    datasets["touch_pullback_double"] = ("하단 접촉+눌림목+더블바텀", tm.loc[pullback & db, touch.columns])

    # Top5 단독 및 채널 AND 장기판.
    flags = pd.read_parquet(RESULTS / "top5_signal_flags.parquet")
    flags["event_date"] = pd.to_datetime(flags.event_date)
    for code in ["A1", "S8", "S13", "S17", "S3"]:
        solo = clean(pd.read_csv(RESULTS / f"top5_{code.lower()}_standalone_trades.csv"))
        datasets[f"top5_{code}_solo"] = (f"Top5 {code} 단독", solo)
        base = below if code == "S17" else above
        m = base.merge(flags[["ticker", "event_date", code]], on=["ticker", "event_date"], how="left")
        datasets[f"channel_and_{code}"] = (f"RMSE {'below' if code == 'S17' else 'above'} AND {code}",
                                            m.loc[m[code].fillna(False), base.columns])

    if args.random_only:
        policies = pd.read_csv(RESULTS / "extended_validation_policy_summary.csv")
    else:
        policy_rows, period_rows = [], []
        for dataset_idx, (key, (label, trades)) in enumerate(datasets.items(), 1):
            for cap, pct in [(5, 0.20), (10, 0.10)]:
                for priority in ["fifo", "signal_strength"]:
                    policy = PortfolioPolicy(f"cap{cap}_{priority}", cap, pct, priority)
                    _, result = simulate_portfolio(trades, policy, unique_ticker=True)
                    policy_rows.append({"strategy": key, "label": label, "cap": cap,
                                        "priority": priority, "n_trades": len(trades), **result})
                for period, (lo, hi) in PERIODS.items():
                    sub = trades[(trades.entry_date >= lo) & (trades.entry_date <= hi)]
                    policy = PortfolioPolicy(f"cap{cap}_fifo", cap, pct, "fifo")
                    _, result = simulate_portfolio(sub, policy, unique_ticker=True)
                    period_rows.append({"strategy": key, "label": label, "cap": cap,
                                        "period": period, "n_trades": len(sub), **result})
            if dataset_idx % 10 == 0 or dataset_idx == len(datasets):
                print(f"deterministic {dataset_idx}/{len(datasets)}", flush=True)

        policies = pd.DataFrame(policy_rows)
        policies.to_csv(RESULTS / "extended_validation_policy_summary.csv", index=False)
        pd.DataFrame(period_rows).to_csv(RESULTS / "extended_validation_period_summary.csv", index=False)

    # 무작위 반복은 대표 3개에 10회씩: below 기준선 + 장기 최고 조합 + NR7.
    best_combo_key = (policies[policies.strategy.str.startswith("combo_")]
                      .sort_values("cagr_pct", ascending=False).iloc[0].strategy)
    random_keys = ["baseline_below", best_combo_key, "top5_S13_solo"]
    random_rows = []
    for key in random_keys:
        label, original = datasets[key]
        for cap, pct in [(5, 0.20), (10, 0.10)]:
            for seed in range(10):
                rng = np.random.default_rng(seed)
                trades = original.copy()
                trades["selection_score"] = rng.random(len(trades))
                policy = PortfolioPolicy(f"cap{cap}_random", cap, pct, "score_asc")
                _, result = simulate_portfolio(trades, policy, unique_ticker=True)
                random_rows.append({"strategy": key, "label": label, "cap": cap,
                                    "seed": seed, **result})
            print(f"random {label} cap{cap}", flush=True)
    random = pd.DataFrame(random_rows)
    random.to_csv(RESULTS / "extended_validation_random_runs.csv", index=False)
    random_summary = (random.groupby(["strategy", "label", "cap"])
                      .agg(cagr_median=("cagr_pct", "median"),
                           cagr_p05=("cagr_pct", lambda x: x.quantile(.05)),
                           cagr_p95=("cagr_pct", lambda x: x.quantile(.95)),
                           mdd_median=("max_dd_pct", "median"),
                           final_median=("final_capital", "median"))
                      .reset_index())
    random_summary.to_csv(RESULTS / "extended_validation_random_summary.csv", index=False)
    print("strategies", len(datasets), "policies", len(policies), "random runs", len(random))
    print(policies.sort_values("cagr_pct", ascending=False).head(20)
          [["label", "cap", "priority", "n_accepted", "cagr_pct", "max_dd_pct"]].to_string(index=False))
    print("\nrandom")
    print(random_summary.to_string(index=False))


if __name__ == "__main__":
    main()
