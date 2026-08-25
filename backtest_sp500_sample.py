"""
backtest_sp500_sample.py
===========================
backtest.py를 SP500 무작위 표본(기본 20종목)에 대해, 손절 배수 여러 개(기본 1.0/2.0)로
한 번에 돌려서 요약 테이블로 모으는 스크립트. backtest.py의 함수를 그대로 재사용하고,
정추세/역추세 두 방향 모두 계산합니다 (기존 backtest.py와 동일한 컨벤션).

종목 목록은 results/sp500_ml_regression_monthly_2026-08-23.csv(이미 스크리닝 성공한
500종목)에서 무작위로 뽑습니다 — 재현 가능하도록 시드 고정.
"""

from __future__ import annotations

import random
from dataclasses import replace
from datetime import date
from pathlib import Path

import pandas as pd

from config import TRENDLINES_CONFIG, DATA_CONFIG
from data_fetch import fetch_price_data_cached
from strategy.trendlines_with_breaks import build_trendlines_realtime, compute_atr
from backtest import (
    simulate_long_only, compute_performance, annualize,
    DIRECTIONS, BACKTEST_DATA_CONFIG, ATR_LENGTH, RESULTS_DIR,
)

N_SAMPLE = 20
STOP_MULTS = [1.0, 2.0]
SEED = 42
UNIVERSE_CSV = Path(__file__).parent / "results" / "sp500_ml_regression_monthly_2026-08-23.csv"


def pick_random_tickers(n: int, seed: int = SEED) -> list[str]:
    tickers = pd.read_csv(UNIVERSE_CSV)["ticker"].tolist()
    rng = random.Random(seed)
    return sorted(rng.sample(tickers, n))


def run_sweep(tickers: list[str], stop_mults: list[float]) -> pd.DataFrame:
    rows = []
    for i, ticker in enumerate(tickers, 1):
        print(f"[{i}/{len(tickers)}] {ticker} ...")
        try:
            cfg = replace(BACKTEST_DATA_CONFIG, ticker=ticker)
            df = fetch_price_data_cached(cfg)
            result = build_trendlines_realtime(df, TRENDLINES_CONFIG)
            atr = compute_atr(df, ATR_LENGTH)

            bh_equity = float(df["Close"].iloc[-1] / df["Close"].iloc[0])
            bh_cagr = annualize(bh_equity, df.index[0], df.index[-1])

            for direction, d in DIRECTIONS.items():
                for stop_mult in stop_mults:
                    trades = simulate_long_only(
                        result, atr, d["entry_col"], d["exit_col"], atr_stop_mult=stop_mult
                    )
                    perf = compute_performance(trades, df.index[0], df.index[-1])
                    rows.append({
                        "ticker": ticker,
                        "direction": direction,
                        "stop_mult": stop_mult,
                        **perf,
                        "bh_equity": bh_equity,
                        "bh_cagr_pct": bh_cagr,
                        "beat_bh": perf["equity"] > bh_equity,
                    })
        except (ValueError, RuntimeError) as e:
            print(f"[경고] {ticker} 건너뜀: {e}")
    return pd.DataFrame(rows)


def print_summary(df: pd.DataFrame) -> None:
    print("\n" + "=" * 70)
    print(f"방향 x 손절배수별 집계 (종목 {df['ticker'].nunique()}개 평균)")
    print("=" * 70)
    agg = df.groupby(["direction", "stop_mult"]).agg(
        평균배수=("equity", "mean"),
        평균CAGR=("cagr_pct", "mean"),
        평균승률=("win_rate", "mean"),
        평균거래수=("n_total", "mean"),
        BH보다나은종목수=("beat_bh", "sum"),
        종목수=("ticker", "count"),
    ).round(2)
    print(agg.to_string())


if __name__ == "__main__":
    tickers = pick_random_tickers(N_SAMPLE)
    print(f"무작위 {N_SAMPLE}종목 (seed={SEED}): {tickers}")

    df = run_sweep(tickers, STOP_MULTS)

    stamp = date.today().isoformat()
    out_path = RESULTS_DIR / f"backtest_sp500_sample_{stamp}.csv"
    df.to_csv(out_path, index=False)
    print(f"\n전체 결과 저장: {out_path} ({len(df)}행)")

    print_summary(df)
