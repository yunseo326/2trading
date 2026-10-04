"""Summarize existing selected ledgers; this does not generate new trades."""
from __future__ import annotations

import pandas as pd


TRADES = "results/expanded_actual_trade_records_2026-09-13.csv"


def observed_max(group: pd.DataFrame) -> int:
    rows = group.reset_index(drop=True).copy()
    rows["entry_date"] = pd.to_datetime(rows.entry_date)
    rows["exit_date"] = pd.to_datetime(rows.exit_date)
    active: set[int] = set()
    maximum = 0
    dates = sorted(set(rows.entry_date) | set(rows.exit_date))
    for date in dates:
        # Positions held from an earlier date exit before new entries.
        for trade_id in rows.index[(rows.exit_date == date) & (rows.entry_date < date)]:
            active.discard(int(trade_id))
        # Same-day trades enter at the open and can exit later that session.
        for trade_id in rows.index[rows.entry_date == date]:
            active.add(trade_id)
            maximum = max(maximum, len(active))
        for trade_id in rows.index[(rows.exit_date == date) & (rows.entry_date == date)]:
            active.discard(int(trade_id))
    return maximum


def main() -> None:
    trades = pd.read_csv(TRADES, low_memory=False)
    specs = [
        ("RMSE2", "Best5 max-CAGR v2 | fifo | cap5 | gross",
         trades.strategy_code.eq("RMSE2") & trades.version.eq("Best5 max-CAGR v2 | fifo | cap5 | gross"), 5, .20),
        ("RMSE Touch/Pullback/Double Pattern", "S13P below_touch | B_equal20_strength",
         trades.strategy_name.eq("RMSE Touch / Pullback / Double Pattern")
         & trades.version.eq("S13P below_touch | B_equal20_strength"), 20, .05),
        ("TKFIB", "Best5 max-CAGR v2 | fifo | cap5 | gross",
         trades.strategy_code.eq("TKFIB") & trades.version.eq("Best5 max-CAGR v2 | fifo | cap5 | gross"), 5, .20),
        ("S3", "Best5 max-CAGR v2 | natural_strength | cap10 | gross",
         trades.strategy_code.eq("S3")
         & trades.version.eq("Best5 max-CAGR v2 | natural_strength | cap10 | gross"), 10, .10),
        ("S8", "Best5 max-CAGR v2 | natural_strength | cap10 | gross",
         trades.strategy_code.eq("S8")
         & trades.version.eq("Best5 max-CAGR v2 | natural_strength | cap10 | gross"), 10, .10),
        ("C3", "canonical v1 | bottom5 equal weight | rebalance 20 sessions",
         trades.strategy_name.eq("C3_low_volatility"), 5, .20),
    ]
    rows = []
    for name, version, mask, cap, position_pct in specs:
        group = trades[mask].copy()
        holding = pd.to_numeric(group.holding_days, errors="coerce").dropna()
        start = pd.to_datetime(group.signal_date, errors="coerce").min()
        end = pd.to_datetime(group.exit_date).max()
        years = (end - start).days / 365.25
        trades_per_year = len(group) / years
        average_positions = trades_per_year * holding.mean() / 252.0
        rows.append({
            "strategy": name,
            "version": version,
            "position_cap": cap,
            "position_pct": position_pct,
            "trades": len(group),
            "trades_per_year": trades_per_year,
            "holding_mean": holding.mean(),
            "holding_median": holding.median(),
            "holding_p25": holding.quantile(.25),
            "holding_p75": holding.quantile(.75),
            "holding_p90": holding.quantile(.90),
            "holding_max": holding.max(),
            "average_positions_estimate": average_positions,
            "observed_max_positions": observed_max(group),
            "average_capital_use_estimate": min(1.0, average_positions * position_pct),
            "first_signal": start.date().isoformat(),
            "last_exit": end.date().isoformat(),
        })
    print(pd.DataFrame(rows).to_csv(index=False))


if __name__ == "__main__":
    main()
