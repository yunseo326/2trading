"""Convert the persisted S8 continuous-exit event ledger to completed trades."""
from __future__ import annotations

import math
import sys
from collections import defaultdict, deque
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.append(str(ROOT / ".runtime_pkgs"))
import numpy as np
import pandas as pd

R = ROOT / "results"
STAMP = "2026-09-13"
METHOD = "prior_year_selected_exit"


def main() -> None:
    events = pd.read_csv(R / "s8_exit_continuous_trade_ledger.csv", parse_dates=["date"])
    events = events[events.method.eq(METHOD)].sort_values("date", kind="mergesort")
    open_entries: dict[str, deque] = defaultdict(deque)
    rows = []
    for event in events.itertuples(index=False):
        ticker = str(event.ticker)
        if event.action == "entry":
            open_entries[ticker].append(event)
        elif event.action == "exit":
            if not open_entries[ticker]:
                raise RuntimeError(f"Exit without entry: {ticker} {event.date}")
            entry = open_entries[ticker].popleft()
            rows.append({
                "ticker": ticker, "entry_date": entry.date, "entry_price": float(entry.price),
                "exit_date": event.date, "exit_price": float(event.price),
                "exit_reason": event.reason, "holding_days": int(event.holding_bars),
                "target_r": entry.target_r, "horizon": entry.horizon,
            })
    detail = pd.DataFrame(rows)
    candidates = pd.read_parquet(R / "best5_candidates_enriched.parquet")
    candidates = candidates[candidates.code.eq("S8")][["ticker", "event_date", "entry_date"]].copy()
    candidates["entry_date"] = pd.to_datetime(candidates.entry_date)
    candidates = candidates.sort_values("event_date").drop_duplicates(["ticker", "entry_date"], keep="first")
    detail = detail.merge(candidates, on=["ticker", "entry_date"], how="left", validate="many_to_one")
    if detail.event_date.isna().any():
        raise RuntimeError(f"Missing signal dates: {detail.event_date.isna().sum()}")
    detail.insert(0, "strategy_name", "S8 continuous exit walk-forward")
    detail.insert(1, "strategy_code", "S25C")
    detail.insert(2, "version", "S25C v1 prior-year-selected exit")
    detail.insert(3, "trade_instance_id", [f"S25C-{i:06d}" for i in range(1, len(detail)+1)])
    detail["market"] = "US"
    detail["signal_date"] = detail.event_date
    detail["trade_return"] = detail.exit_price / detail.entry_price - 1
    valid = detail.holding_days > 0
    detail["holding_day_return"] = np.nan
    detail.loc[valid, "holding_day_return"] = (
        (1 + detail.loc[valid, "trade_return"]) ** (1 / detail.loc[valid, "holding_days"]) - 1
    )
    detail["portfolio_policy"] = "10 slots × 10%; prior-year exit selection; no rotation"
    detail["source_project"] = "2trading"
    detail["source_file"] = "results/s8_exit_continuous_trade_ledger.csv"
    detail["selection_note"] = "Completed entries/exits from the existing continuous walk-forward engine."
    detail = detail[[
        "strategy_name", "strategy_code", "version", "trade_instance_id", "market", "ticker",
        "signal_date", "entry_date", "entry_price", "exit_date", "exit_price", "trade_return",
        "holding_days", "holding_day_return", "exit_reason", "portfolio_policy", "target_r", "horizon",
        "source_project", "source_file", "selection_note",
    ]]
    returns = detail.trade_return
    n_top = max(1, math.ceil(len(detail) * .05))
    years = (detail.exit_date.max() - detail.entry_date.min()).days / 365.25
    positive = returns.clip(lower=0).sum()
    metric = pd.DataFrame([{
        "strategy_name": "S8 continuous exit walk-forward", "strategy_code": "S25C",
        "version": "S25C v1 prior-year-selected exit", "canonical_version": "S25C v1 prior-year-selected exit",
        "market": "US", "trade_count": len(detail), "start_date": detail.entry_date.min().date().isoformat(),
        "end_date": detail.exit_date.max().date().isoformat(), "years_span": years,
        "trades_per_year": len(detail) / years, "mean_trade_return": returns.mean(),
        "median_trade_return": returns.median(), "mean_holding_day_return": detail.holding_day_return.mean(),
        "median_holding_day_return": detail.holding_day_return.median(), "top_5pct_count": n_top,
        "top_5pct_contribution": returns.nlargest(n_top).sum() / returns.sum() if returns.sum() else np.nan,
        "top_5pct_contribution_positive_denominator": returns.nlargest(n_top).clip(lower=0).sum() / positive if positive else np.nan,
        "source_file": "results/s8_exit_continuous_trade_ledger.csv",
        "source_note": "Existing causal continuous walk-forward engine; completed trades only; no new rule.",
    }])
    detail.to_csv(R / f"restored_s8_continuous_trade_records_{STAMP}.csv", index=False, encoding="utf-8-sig")
    metric.to_csv(R / f"restored_s8_continuous_trade_metrics_{STAMP}.csv", index=False, encoding="utf-8-sig")
    print({"completed_trades": len(detail), "unclosed_entries": sum(len(v) for v in open_entries.values())})


if __name__ == "__main__":
    main()
