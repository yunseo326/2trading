"""Compare panel atom `(ticker, date)` keys with the legacy candidate ledger."""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd


ROOT = Path(__file__).resolve().parents[2]
LEGACY_MAP = {
    ("Sector Residual RMSE2", "OLS60"): "sector_ols60_rmse2_lower_break",
    ("Sector Residual RMSE2", "OLS120"): "sector_ols120_rmse2_lower_break",
    ("Sector-factor Residual Mean Reversion", "OLS60"): "sector_ols60_z60_below_neg2",
    ("Sector-factor Residual Mean Reversion", "OLS120"): "sector_ols120_z60_below_neg2",
    ("Sector Residual Reversal Ranking", "5D"): "sector_reversal_bottom10_5d",
    ("Sector Residual Reversal Ranking", "20D"): "sector_reversal_bottom10_20d",
    ("Sector Residual Reversal Ranking", "Blend5D20D"): "sector_reversal_bottom10_blend5d20d",
    ("PCA Residual RMSE2", "PCA60_K3"): "pca60_k3_rmse2_lower_break",
    ("PCA Residual RMSE2", "PCA120_K3"): "pca120_k3_rmse2_lower_break",
    ("PCA Residual RMSE2", "PCA60_K5"): "pca60_k5_rmse2_lower_break",
    ("PCA Residual Mean Reversion", "PCA60_K3"): "pca60_k3_z60_below_neg2",
    ("PCA Residual Mean Reversion", "PCA120_K3"): "pca120_k3_z60_below_neg2",
    ("PCA Residual Mean Reversion", "PCA60_K5"): "pca60_k5_z60_below_neg2",
    ("Residual Momentum", "RESMOM21"): "sector_residual_momentum_top10_21d",
    ("Residual Momentum", "RESMOM63"): "sector_residual_momentum_top10_63d",
    ("Residual Momentum", "RESMOM126"): "sector_residual_momentum_top10_126d",
    ("12-1 Sector-neutral Momentum", "12-1"): "sector_neutral_momentum_top10_12_1",
    ("12-1 Sector-neutral Momentum", "9-1"): "sector_neutral_momentum_top10_9_1",
    ("12-1 Sector-neutral Momentum", "12-2"): "sector_neutral_momentum_top10_12_2",
}


def compare(run: Path, legacy: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    new = pd.read_parquet(run / "signals.parquet", columns=["atom", "ticker", "date"])
    old = pd.read_csv(legacy, usecols=["strategy", "version", "ticker", "signal_date"])
    old["date"] = pd.to_datetime(old.signal_date).dt.strftime("%Y-%m-%d")
    universe = set(new.ticker.astype(str))
    rows, differences = [], []
    for (strategy, version), atom in LEGACY_MAP.items():
        left = old[(old.strategy == strategy) & (old.version == version)
                   & old.ticker.astype(str).isin(universe)].copy()
        right = new[new.atom.eq(atom)].copy()
        if left.empty or right.empty:
            start = end = None
        else:
            start = max(left.date.min(), right.date.min())
            end = min(left.date.max(), right.date.max())
            left = left[left.date.between(start, end)]
            right = right[right.date.between(start, end)]
        old_keys = set(zip(left.ticker.astype(str), left.date))
        new_keys = set(zip(right.ticker.astype(str), right.date))
        overlap = old_keys & new_keys; union = old_keys | new_keys
        rows.append({
            "strategy": strategy, "version": version, "atom": atom,
            "legacy_keys": len(old_keys), "new_keys": len(new_keys),
            "overlap_keys": len(overlap),
            "legacy_recall_pct": len(overlap) / len(old_keys) * 100 if old_keys else None,
            "new_precision_pct": len(overlap) / len(new_keys) * 100 if new_keys else None,
            "jaccard_pct": len(overlap) / len(union) * 100 if union else None,
            "comparison_start": start, "comparison_end": end,
        })
        differences.extend({"strategy": strategy, "version": version, "atom": atom,
                            "ticker": ticker, "date": date, "side": "LEGACY_ONLY"}
                           for ticker, date in sorted(old_keys - new_keys))
        differences.extend({"strategy": strategy, "version": version, "atom": atom,
                            "ticker": ticker, "date": date, "side": "NEW_ONLY"}
                           for ticker, date in sorted(new_keys - old_keys))
    return pd.DataFrame(rows), pd.DataFrame(differences)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("run", type=Path)
    parser.add_argument("--legacy", type=Path,
                        default=ROOT / "results" / "new_strategy_backtest_2026-09-13_candidates.csv")
    args = parser.parse_args()
    summary, differences = compare(args.run, args.legacy)
    summary.to_csv(args.run / "panel_signal_parity.csv", index=False)
    differences.to_csv(args.run / "panel_signal_parity_exceptions.csv", index=False)
    print(summary.to_string(index=False))


if __name__ == "__main__":
    main()
