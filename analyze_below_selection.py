"""RMSE×2.0 below 후보가 슬롯을 다툴 때 선택 우선순위를 비교한다."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from backtest_channel_events import get_price_history
from portfolio_backtest import POLICIES, PortfolioPolicy, load_trades, simulate_portfolio

ROOT = Path(__file__).parent
RESULTS = ROOT / "results"
N_RANDOM = 200
SEED = 20260829
BASE_POLICY = POLICIES[0]  # 종목당 5%, 최대 20종목


def enrich_trades() -> pd.DataFrame:
    trades = load_trades(RESULTS / "combo_baseline_backtest_below.csv")
    features = pd.read_parquet(RESULTS / "features_1d.parquet")
    feature_cols = [
        "ticker", "bar_idx", "rsi_14", "days_since_earnings", "dist_to_support_pct"
    ]
    trades = pd.merge(
        trades, features[feature_cols], on=["ticker", "bar_idx"],
        how="left", validate="many_to_one",
    )
    events = pd.read_parquet(RESULTS / "events_combo_baseline_rmse2_above.parquet")
    meta = events[events["side"] == "below"][["ticker", "bar_idx", "sector"]]
    trades = pd.merge(trades, meta, on=["ticker", "bar_idx"], how="left", validate="many_to_one")

    vol_parts = []
    for ticker, group in trades.groupby("ticker", sort=False):
        prices = get_price_history(ticker)
        if prices is None:
            values = pd.Series(np.nan, index=group.index)
        else:
            vol = prices["Close"].pct_change().rolling(20, min_periods=20).std() * np.sqrt(252) * 100
            lookup = pd.Series(vol.to_numpy(), index=pd.to_datetime(prices.index).normalize())
            event_dates = pd.to_datetime(group["event_date"]).dt.normalize()
            values = pd.Series(lookup.reindex(event_dates).to_numpy(), index=group.index)
        vol_parts.append(values)
    trades["volatility_20d_pct"] = pd.concat(vol_parts).sort_index()
    return trades


def run_one(trades: pd.DataFrame, name: str, score: pd.Series | None, priority: str) -> dict:
    work = trades.copy()
    if score is not None:
        work["selection_score"] = score.to_numpy()
    policy = replace(BASE_POLICY, name=name, priority=priority)
    _, summary = simulate_portfolio(work, policy, unique_ticker=True)
    return {"method": name, **summary}


def main() -> None:
    trades = enrich_trades()
    deterministic = [
        ("알파벳순(기존 FIFO 표기)", None, "fifo"),
        ("이탈폭 작은 순", trades["dev_pct"].abs(), "score_asc"),
        ("이탈폭 큰 순", trades["dev_pct"].abs(), "score_desc"),
        ("RSI 낮은 순", trades["rsi_14"], "score_asc"),
        ("실적발표에서 먼 순", trades["days_since_earnings"], "score_desc"),
        ("실적발표 21~60일 우선", (trades["days_since_earnings"] - 40).abs(), "score_asc"),
        ("지지선 가까운 순", trades["dist_to_support_pct"].abs(), "score_asc"),
        ("낮은 변동성 순", trades["volatility_20d_pct"], "score_asc"),
        ("섹터 균등 선택", None, "sector_round_robin"),
    ]
    rows = [run_one(trades, *spec) for spec in deterministic]

    rng = np.random.default_rng(SEED)
    random_rows = []
    for run in range(N_RANDOM):
        score = pd.Series(rng.random(len(trades)), index=trades.index)
        result = run_one(trades, f"무작위_{run:03d}", score, "score_asc")
        result["run"] = run
        random_rows.append(result)
    random_df = pd.DataFrame(random_rows)
    random_df.to_csv(RESULTS / "below_selection_random_runs.csv", index=False)

    random_summary = {
        "method": f"무작위 선택({N_RANDOM}회 중앙값)",
        **{col: random_df[col].median() for col in random_df.select_dtypes(include="number").columns},
        "cagr_p05": random_df["cagr_pct"].quantile(.05),
        "cagr_p95": random_df["cagr_pct"].quantile(.95),
        "mdd_p05": random_df["max_dd_pct"].quantile(.05),
        "mdd_p95": random_df["max_dd_pct"].quantile(.95),
    }
    result = pd.concat([pd.DataFrame(rows), pd.DataFrame([random_summary])], ignore_index=True)
    result["cagr_p05"] = result["cagr_p05"].where(result["method"].str.startswith("무작위"))
    result["cagr_p95"] = result["cagr_p95"].where(result["method"].str.startswith("무작위"))
    result.to_csv(RESULTS / "below_selection_summary.csv", index=False)

    diagnostics = pd.DataFrame({
        "feature": ["rsi_14", "days_since_earnings", "dist_to_support_pct", "volatility_20d_pct", "sector"],
        "missing_pct": [trades[c].isna().mean() * 100 for c in ["rsi_14", "days_since_earnings", "dist_to_support_pct", "volatility_20d_pct", "sector"]],
    })
    diagnostics.to_csv(RESULTS / "below_selection_diagnostics.csv", index=False)
    print(result[["method", "final_capital", "cagr_pct", "max_dd_pct", "n_accepted", "n_rejected_duplicate", "cagr_p05", "cagr_p95"]].sort_values("cagr_pct", ascending=False).to_string(index=False))
    print("\n결측률:\n", diagnostics.to_string(index=False))


if __name__ == "__main__":
    main()
