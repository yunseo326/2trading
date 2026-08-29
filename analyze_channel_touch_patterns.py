"""채널 경계 접촉 대리 신호와 눌림목·더블패턴 조합을 동일 조건 백테스트한다."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from backtest_channel_events import run_side
from portfolio_backtest import POLICIES, simulate_portfolio

ROOT = Path(__file__).parent
RESULTS = ROOT / "results"
SPLIT_DATE = pd.Timestamp("2023-01-01")


def _trade_stats(df: pd.DataFrame) -> dict:
    return {
        "n_trades": len(df),
        "win_rate_pct": (df["return_pct"] > 0).mean() * 100 if len(df) else float("nan"),
        "avg_return_pct": df["return_pct"].mean() if len(df) else float("nan"),
        "median_return_pct": df["return_pct"].median() if len(df) else float("nan"),
    }


def main() -> None:
    events = pd.read_parquet(RESULTS / "events_1d.parquet")
    base = events[
        (events["source"] == "channel")
        & (events["fit_mode"] == "rolling")
        & (events["channel"] == "rmse")
        & (events["date"] >= SPLIT_DATE)
    ].copy()

    # 하단은 더 안쪽 RMSE×1.5 경계를 처음 종가 통과한 시점을 "접촉 대리"로 사용하고,
    # 경계 아래 초과 이탈폭이 10%를 넘는 급락은 제외한다. 상단은 기존 RMSE×2.0 유지.
    below = base[(base["side"] == "below") & (base["mult"] == 1.5) & (base["dev_pct"] <= 10)].copy()
    above = base[(base["side"] == "above") & (base["mult"] == 2.0)].copy()
    baseline_events = pd.concat([below, above], ignore_index=True)

    features = pd.read_parquet(RESULTS / "features_1d.parquet")
    feature_cols = [
        "ticker", "bar_idx", "fib_pct", "near_double_bottom", "near_double_top",
        "dist_to_support_pct", "dist_to_resistance_pct",
    ]
    merged = baseline_events.merge(
        features[feature_cols], on=["ticker", "bar_idx"], how="left", validate="many_to_one"
    )
    merged["pullback_382_618"] = merged["fib_pct"].between(38.2, 61.8, inclusive="both")

    below_trades, below_skipped = run_side(baseline_events, "below")
    above_trades, above_skipped = run_side(baseline_events, "above", above_tp_mult=3.0)
    trades = pd.concat([below_trades, above_trades], ignore_index=True)
    trades = trades.merge(
        merged[[
            "ticker", "date", "pullback_382_618", "near_double_bottom", "near_double_top",
            "dist_to_support_pct", "dist_to_resistance_pct",
        ]].rename(columns={"date": "event_date"}),
        on=["ticker", "event_date"], how="left", validate="many_to_one",
    )

    definitions = [
        ("below_touch", "하단 접촉 대리", "below", pd.Series(True, index=trades.index)),
        ("below_pullback", "하단 접촉 + 눌림목", "below", trades["pullback_382_618"].fillna(False)),
        ("below_double_bottom", "하단 접촉 + 더블바텀", "below", trades["near_double_bottom"].fillna(False)),
        ("below_pullback_double_bottom", "하단 접촉 + 눌림목 + 더블바텀", "below",
         trades["pullback_382_618"].fillna(False) & trades["near_double_bottom"].fillna(False)),
        ("above_existing", "상단 기존 돌파", "above", pd.Series(True, index=trades.index)),
        ("above_double_top", "상단 기존 돌파 + 더블탑", "above", trades["near_double_top"].fillna(False)),
    ]

    strategy_rows: list[dict] = []
    portfolio_rows: list[dict] = []
    for slug, label, side, extra_mask in definitions:
        selected = trades[(trades["side"] == side) & extra_mask].copy()
        strategy_rows.append({"strategy": slug, "label": label, "side": side, **_trade_stats(selected)})
        for policy in POLICIES:
            _, summary = simulate_portfolio(selected, policy, unique_ticker=True)
            portfolio_rows.append({"strategy": slug, "label": label, "side": side,
                                   "policy": policy.name, **summary})

    pd.DataFrame(strategy_rows).to_csv(RESULTS / "channel_touch_pattern_trade_summary.csv", index=False)
    pd.DataFrame(portfolio_rows).to_csv(RESULTS / "channel_touch_pattern_portfolio_summary.csv", index=False)
    trades.to_csv(RESULTS / "channel_touch_pattern_trades.csv", index=False)
    pd.concat([below_skipped.assign(side="below"), above_skipped.assign(side="above")],
              ignore_index=True).to_csv(RESULTS / "channel_touch_pattern_skipped.csv", index=False)
    print(pd.DataFrame(strategy_rows).to_string(index=False))
    best = (pd.DataFrame(portfolio_rows).sort_values("cagr_pct", ascending=False)
            .groupby("strategy", as_index=False).first())
    print("\nBest policy per strategy")
    print(best[["label", "policy", "n_accepted", "cagr_pct", "max_dd_pct", "final_capital"]]
          .sort_values("cagr_pct", ascending=False).to_string(index=False))


if __name__ == "__main__":
    main()
