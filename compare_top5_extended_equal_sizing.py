"""2010~2026 Top5 거래 원장을 기존 5/10종목 균등배분으로 집계한다."""

from pathlib import Path

import pandas as pd

from backtest_top5_channel_combinations import LABELS
from portfolio_backtest import PortfolioPolicy, simulate_portfolio


ROOT = Path(__file__).parent
RESULTS = ROOT / "results"
POLICIES = (
    PortfolioPolicy("equal_5_fifo", 5, 0.20, "fifo"),
    PortfolioPolicy("equal_5_strength", 5, 0.20, "signal_strength"),
    PortfolioPolicy("equal_10_fifo", 10, 0.10, "fifo"),
    PortfolioPolicy("equal_10_strength", 10, 0.10, "signal_strength"),
)


def main() -> None:
    rows = []
    for strategy, label in LABELS.items():
        trades = pd.read_parquet(RESULTS / f"top5_{strategy.lower()}_2010_2026_trades.parquet")
        for policy in POLICIES:
            _, metrics = simulate_portfolio(trades, policy, unique_ticker=True)
            rows.append({
                "strategy": strategy,
                "label": label,
                "start": "2010-01-01",
                "end": "2026-08-10",
                "allocation": "equal_weight",
                "cap": policy.max_positions,
                "position_pct": policy.position_pct,
                "priority": policy.priority,
                "costs": 0.0,
                **metrics,
            })
    out = pd.DataFrame(rows)
    out.to_csv(RESULTS / "top5_extended_equal_sizing_comparison.csv", index=False)
    print(out.sort_values("cagr_pct", ascending=False).to_string(index=False))


if __name__ == "__main__":
    main()
