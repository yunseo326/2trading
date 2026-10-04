"""Restore low-cost historical selected ledgers from persisted candidate trades.

No signal or exit rule is changed.  Each replay uses the historically recorded
best policy in results/portfolio_backtest_summary.csv and the existing daily
mark-to-market portfolio engine.
"""
from __future__ import annotations

from pathlib import Path
import math
import pandas as pd

from portfolio_backtest import POLICIES, load_trades, simulate_portfolio

ROOT = Path(__file__).resolve().parent
R = ROOT / "results"
STAMP = "2026-09-13"

RUNS = (
    ("RANSAC/ATR Channel Below Mean Reversion", "S05", "v1", "channel", "below", "A_equal20_fifo"),
    ("RANSAC/ATR Channel Above Continuation", "S06", "v1", "channel", "above", "B_equal20_strength"),
    ("Bollinger Below Mean Reversion", "S07", "v1", "bollinger", "below", "B_equal20_strength"),
    ("Bollinger Above Continuation", "S08", "v1", "bollinger", "above", "C_uncapped_2pct"),
    ("Below Mean Reversion + ATR Fixed Stop", "S09", "v2", "channel_riskmgd", "below", "C_uncapped_2pct"),
    ("Above Continuation + ATR Target", "S10", "v2", "channel_riskmgd", "above", "B_equal20_strength"),
)


def metric_row(name: str, code: str, version: str, policy: str, g: pd.DataFrame) -> dict:
    start, end = g.entry_date.min(), g.exit_date.max()
    years = (end - start).days / 365.25
    returns = g.trade_return
    positive_sum = returns.clip(lower=0).sum()
    n_top = max(1, math.ceil(len(g) * 0.05))
    return {
        "strategy_name": name,
        "strategy_code": code,
        "version": f"{version} | {policy}",
        "canonical_version": f"{version} | {policy}",
        "market": "US",
        "trade_count": len(g),
        "start_date": start.date().isoformat(),
        "end_date": end.date().isoformat(),
        "years_span": years,
        "trades_per_year": len(g) / years if years > 0 else float("nan"),
        "mean_trade_return": returns.mean(),
        "median_trade_return": returns.median(),
        "mean_holding_day_return": g.holding_day_return.mean(),
        "median_holding_day_return": g.holding_day_return.median(),
        "top_5pct_count": n_top,
        "top_5pct_contribution": (
            returns.nlargest(n_top).sum() / returns.sum() if returns.sum() else float("nan")
        ),
        "top_5pct_contribution_positive_denominator": (
            returns.nlargest(n_top).clip(lower=0).sum() / positive_sum if positive_sum else float("nan")
        ),
        "source_file": "results/portfolio_backtest_summary.csv + persisted candidate ledger",
        "source_note": "Historical exit-only selection policy replayed on the persisted candidate snapshot; no signal/exit rule changes; costs/slippage 0% as originally recorded.",
    }


def main() -> None:
    summary = pd.read_csv(R / "portfolio_backtest_summary.csv")
    policies = {p.name: p for p in POLICIES}
    details: list[pd.DataFrame] = []
    metrics: list[dict] = []

    for name, code, version, prefix, side, policy_name in RUNS:
        candidates = load_trades(R / f"{prefix}_backtest_{side}.csv")
        candidates["_source_row_id"] = range(len(candidates))
        sink: list[dict] = []
        _equity, replay = simulate_portfolio(
            candidates, policies[policy_name], mark_to_market=False, accepted_sink=sink
        )
        expected_row = summary[
            summary.strategy.eq(prefix) & summary.side.eq(side) & summary.policy.eq(policy_name)
        ]
        if len(expected_row) != 1:
            raise RuntimeError(f"Missing unique historical summary row: {prefix}/{side}/{policy_name}")
        expected = int(expected_row.iloc[0].n_accepted)
        if replay["n_accepted"] != len(sink):
            raise RuntimeError(f"Selection sink failed {code}: replay={replay['n_accepted']} sink={len(sink)}")

        d = pd.DataFrame(sink)
        d["strategy_name"] = name
        d["strategy_code"] = code
        d["trade_instance_id"] = [f"{code}-{i:06d}" for i in range(1, len(d) + 1)]
        d["version"] = f"{version} | {policy_name}"
        d["market"] = "US"
        d["signal_date"] = pd.to_datetime(d.event_date).dt.normalize()
        d["entry_date"] = pd.to_datetime(d.entry_date).dt.normalize()
        d["exit_date"] = pd.to_datetime(d.exit_date).dt.normalize()
        d["entry_price"] = pd.to_numeric(d.selected_entry_price)
        d["exit_price"] = pd.to_numeric(d.selected_exit_price)
        d["trade_return"] = d.exit_price / d.entry_price - 1.0
        # Candidate ledger's holding_bars is the original per-ticker trading-session
        # distance between entry and exit, so reuse it instead of reinterpreting dates.
        d["holding_days"] = pd.to_numeric(d.holding_bars, errors="raise").astype(int)
        positive_holding = d.holding_days > 0
        d["holding_day_return"] = float("nan")
        d.loc[positive_holding, "holding_day_return"] = (
            (1.0 + d.loc[positive_holding, "trade_return"])
            ** (1.0 / d.loc[positive_holding, "holding_days"]) - 1.0
        )
        d["source_project"] = "2trading"
        d["source_file"] = f"results/{prefix}_backtest_{side}.csv"
        d["selection_note"] = "Historically recorded best policy replayed on the persisted candidate snapshot."
        d["historical_summary_accepted"] = expected
        d["replay_accepted"] = len(d)
        keep = [
            "strategy_name", "strategy_code", "version", "trade_instance_id", "market", "ticker",
            "signal_date", "entry_date", "entry_price", "exit_date", "exit_price",
            "trade_return", "holding_days", "holding_day_return", "exit_reason",
            "portfolio_policy", "selected_position_size", "source_project",
            "source_file", "selection_note",
            "historical_summary_accepted", "replay_accepted",
        ]
        d = d[keep]
        details.append(d)
        metrics.append(metric_row(name, code, version, policy_name, d))
        print(code, len(d), policy_name, "historical_summary", expected)

    detail = pd.concat(details, ignore_index=True)
    metric = pd.DataFrame(metrics)
    detail.to_csv(R / f"restored_current_selected_trade_records_{STAMP}.csv", index=False, encoding="utf-8-sig")
    metric.to_csv(R / f"restored_current_selected_trade_metrics_{STAMP}.csv", index=False, encoding="utf-8-sig")
    print({"trades": len(detail), "strategies": len(metric)})


if __name__ == "__main__":
    main()
