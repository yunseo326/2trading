"""
build_chart_data.py
=====================
스크리닝된 종목들의 원본 OHLC + RANSAC 회귀 결과(slope, intercept, rmse)를
JSON으로 저장합니다. 채널(RMSE/ATR) 경계값은 저장하지 않고, Artifact 안에서
슬라이더 값에 따라 브라우저 JS가 실시간으로 계산합니다.

screen_sp500_monthly.py와 동일한 DataConfig/MLRegressionConfig를 그대로
import해서 사용합니다 (재정의하면 캐시 키가 어긋나 불필요한 재다운로드가 발생함).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pandas as pd

from data_fetch import fetch_price_data_cached
from strategy.ml_regression_trend import fit_ransac_trend
from screen_sp500_monthly import SCREEN_DATA_CONFIG, SCREEN_ML_CONFIG
from market_cap import load_market_caps

from dataclasses import replace

RESULTS_DIR = Path(__file__).parent / "results"
RESULTS_CSV = RESULTS_DIR / "sp500_ml_regression_monthly_2026-08-23.csv"


def _fetch_full_history(ticker: str) -> tuple[list[str], list[float]] | None:
    """전체 히스토리(월봉 Close만) — 차트 배경용 부가 데이터. 실패해도 무시하고 None 반환."""
    try:
        full_cfg = replace(SCREEN_DATA_CONFIG, ticker=ticker, period="max")
        df_full = fetch_price_data_cached(full_cfg)
    except Exception as e:
        print(f"[경고] {ticker} 전체 히스토리 조회 실패, 배경 데이터 생략: {e}")
        return None
    dates = [d.strftime("%Y-%m") for d in df_full.index]
    closes = [round(float(v), 2) for v in df_full["Close"].tolist()]
    return dates, closes


def build_one(ticker: str) -> dict:
    data_cfg = replace(SCREEN_DATA_CONFIG, ticker=ticker)
    df = fetch_price_data_cached(data_cfg)
    result = fit_ransac_trend(df, SCREEN_ML_CONFIG)

    dates = [d.strftime("%Y-%m") for d in result["dates"]]
    payload = {
        "dates": dates,
        "o": [round(float(v), 2) for v in df["Open"].tolist()],
        "h": [round(float(v), 2) for v in df["High"].tolist()],
        "l": [round(float(v), 2) for v in df["Low"].tolist()],
        "c": [round(float(v), 2) for v in df["Close"].tolist()],
        "slope": result["slope"],
        "intercept": result["intercept"],
        "rmse": result["rmse"],
    }

    full = _fetch_full_history(ticker)
    if full is not None:
        payload["full_dates"], payload["full_c"] = full

    return payload


def build_chart_data(tickers: list[str]) -> dict[str, dict]:
    print("시가총액 조회 중...")
    mcaps = load_market_caps(tickers)

    out: dict[str, dict] = {}
    for i, ticker in enumerate(tickers, 1):
        print(f"[{i}/{len(tickers)}] {ticker} ...")
        try:
            payload = build_one(ticker)
            if ticker in mcaps:
                payload["mcap"] = mcaps[ticker]
            out[ticker] = payload
        except (ValueError, RuntimeError) as e:
            print(f"[경고] {ticker} 건너뜀: {e}")
    return out


if __name__ == "__main__":
    # 사용법: python build_chart_data.py [output_suffix] [ticker1 ticker2 ...]
    # 인자 없으면 results CSV의 전체 종목을 사용.
    args = sys.argv[1:]
    if args and not args[0].isupper():
        suffix, tickers_arg = args[0], args[1:]
    else:
        suffix, tickers_arg = "full", args

    if tickers_arg:
        tickers = tickers_arg
    else:
        tickers = pd.read_csv(RESULTS_CSV)["ticker"].tolist()

    chart_data = build_chart_data(tickers)

    out_path = RESULTS_DIR / f"sp500_chart_data_{suffix}.json"
    out_path.write_text(json.dumps(chart_data, separators=(",", ":")))

    size_kb = out_path.stat().st_size / 1024
    print(f"\n완료: {len(chart_data)}/{len(tickers)}개 종목, 크기 {size_kb:.1f}KB")
    print(f"저장: {out_path}")
