"""전체 78개 전략을 2010-01-01~2026-08-10 동일 조건으로 집계한다."""

from __future__ import annotations

import json
from pathlib import Path

import pandas as pd

from analyze_feature_combinations import atom_mask
from backtest_top5_channel_combinations import LABELS
from portfolio_backtest import PortfolioPolicy, simulate_portfolio


ROOT = Path(__file__).parent
RESULTS = ROOT / "results"
START = pd.Timestamp("2010-01-01")
END = pd.Timestamp("2026-08-10")


def clean(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    for col in ("event_date", "entry_date", "exit_date"):
        out[col] = pd.to_datetime(out[col])
    if "dev_pct" not in out:
        out["dev_pct"] = 0.0
    return out[(out.entry_date >= START) & (out.entry_date <= END)].dropna(
        subset=["entry_date", "exit_date", "return_pct"]
    )


def main() -> None:
    below_all = clean(pd.read_csv(RESULTS / "long_channel_2010_2026_backtest_below.csv"))
    above_all = clean(pd.read_csv(RESULTS / "long_channel_riskmgd_2010_2026_backtest_above.csv"))
    below = below_all[(below_all.channel == "rmse") & (below_all.mult == 2.0)].copy()
    above = above_all[(above_all.channel == "rmse") & (above_all.mult == 2.0)].copy()
    datasets: dict[str, tuple[str, pd.DataFrame]] = {
        "baseline_below": ("RMSE×2.0 below 기준선", below),
        "baseline_above": ("RMSE×2.0 above 기준선", above),
    }

    features = pd.read_parquet(RESULTS / "features_1d_long_2010_2026.parquet")
    analysis = pd.read_csv(RESULTS / "feature_combinations_oos.csv")
    metadata = json.loads((RESULTS / "feature_combinations_metadata.json").read_text(encoding="utf-8"))
    for side, base in (("below", below), ("above", above)):
        atoms = {a["name"]: a for a in metadata[side]["atoms"]}
        cols = sorted({a["col"] for a in atoms.values()})
        merged = base.merge(features[["ticker", "bar_idx", *cols]],
                            on=["ticker", "bar_idx"], how="left", validate="many_to_one")
        for idx, row in analysis[analysis.side == side].iterrows():
            mask = pd.Series(True, index=merged.index)
            for name in (x.strip() for x in row.combination.split("+")):
                mask &= atom_mask(merged, atoms[name])
            datasets[f"combo_{idx:02d}_{side}"] = (
                f"{side} {row.combination}", merged.loc[mask, base.columns]
            )

    touch = below_all[(below_all.channel == "rmse") & (below_all.mult == 1.5)
                      & (below_all.dev_pct <= 10)].copy()
    tm = touch.merge(features[["ticker", "bar_idx", "fib_pct", "near_double_bottom"]],
                     on=["ticker", "bar_idx"], how="left", validate="many_to_one")
    pullback = tm.fib_pct.between(38.2, 61.8, inclusive="both")
    double_bottom = tm.near_double_bottom.fillna(False)
    datasets.update({
        "touch_below": ("RMSE×1.5 하단 접촉 대리", touch),
        "touch_pullback": ("하단 접촉+눌림목", tm.loc[pullback, touch.columns]),
        "touch_double_bottom": ("하단 접촉+더블바텀", tm.loc[double_bottom, touch.columns]),
        "touch_pullback_double": ("하단 접촉+눌림목+더블바텀",
                                  tm.loc[pullback & double_bottom, touch.columns]),
    })

    for code, label in LABELS.items():
        solo = clean(pd.read_parquet(RESULTS / f"top5_{code.lower()}_2010_2026_trades.parquet"))
        datasets[f"top5_{code}_solo"] = (f"Top5 {code} 단독", solo)
        flags = solo[["ticker", "event_date"]].drop_duplicates().assign(flag=True)
        base = below if code == "S17" else above
        merged = base.merge(flags, on=["ticker", "event_date"], how="left")
        datasets[f"channel_and_{code}"] = (
            f"RMSE {'below' if code == 'S17' else 'above'} AND {code}",
            merged.loc[merged.flag.fillna(False), base.columns],
        )

    rows = []
    for number, (key, (label, trades)) in enumerate(datasets.items(), 1):
        for cap, pct in ((5, 0.20), (10, 0.10)):
            policy = PortfolioPolicy(f"cap{cap}_fifo", cap, pct, "fifo")
            _, result = simulate_portfolio(trades, policy, unique_ticker=True)
            rows.append({"strategy": key, "label": label, "start": str(START.date()),
                         "end": str(END.date()), "cap": cap, "position_pct": pct,
                         "priority": "fifo", "costs": 0.0, "n_trades": len(trades), **result})
        if number % 10 == 0 or number == len(datasets):
            print(f"portfolio {number}/{len(datasets)}", flush=True)

    out = pd.DataFrame(rows)
    out.to_csv(RESULTS / "all_strategies_2010_2026_equal_fifo.csv", index=False)
    best = (out.sort_values("cagr_pct", ascending=False)
            .groupby(["strategy", "label"], as_index=False).first()
            .sort_values("cagr_pct", ascending=False))
    best.to_csv(RESULTS / "all_strategies_2010_2026_best.csv", index=False)
    print(f"strategies={len(datasets)} rows={len(out)}")
    print(best[["label", "cap", "n_accepted", "cagr_pct", "max_dd_pct"]].head(25).to_string(index=False))


if __name__ == "__main__":
    main()
