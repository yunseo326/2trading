"""
screen_sp500_monthly.py
=========================
SP500 전 종목에 대해 ml_regression_trend(RANSAC, RMSE 기반 채널)를
월봉 7년 기준으로 적용하고, 결과를 요약 테이블로 만듭니다.

claude.md 2번 항목: "이 인디케이터가 SP500에 실제로 어떻게 동작하는지" 확인하기
위한 탐색용 스크리닝입니다. 아직 최종 매수/매도 조건은 아니며, 결과는
results/ 아래 CSV/JSON으로 저장되고 이후 Artifact로 시각화됩니다.

종목별 실패(상장폐지, 데이터 부족, RANSAC inlier 부족 등)는 전체 루프를
중단시키지 않고 예외로 기록만 합니다.
"""

from __future__ import annotations

from dataclasses import replace
from datetime import date
from pathlib import Path

import pandas as pd

from config import ML_REGRESSION_CONFIG, DATA_CONFIG
from data_fetch import fetch_price_data_cached
from strategy.ml_regression_trend import fit_ransac_trend
from universe import load_sp500_universe

YEARS = 7
SCREEN_DATA_CONFIG = replace(DATA_CONFIG, interval="1mo", period=f"{YEARS}y")
SCREEN_ML_CONFIG = replace(ML_REGRESSION_CONFIG, use_full_range=True)
RESULTS_DIR = Path(__file__).parent / "results"


def screen_one_ticker(ticker: str, ml_cfg=SCREEN_ML_CONFIG) -> dict:
    data_cfg = replace(SCREEN_DATA_CONFIG, ticker=ticker)
    df = fetch_price_data_cached(data_cfg)          # ValueError -> 데이터 없음/상장폐지 등
    result = fit_ransac_trend(df, ml_cfg)            # RuntimeError -> inlier 부족

    current_price = float(df[ml_cfg.source_col].iloc[-1])
    line_end = result["line_end_price"]
    upper = result["channel_upper_end"]
    lower = result["channel_lower_end"]

    if current_price > upper:
        position = "above"
    elif current_price < lower:
        position = "below"
    else:
        position = "inside"

    pct_from_trend = (current_price - line_end) / line_end * 100.0

    if result["slope"] > 0:
        slope_direction = "up"
    elif result["slope"] < 0:
        slope_direction = "down"
    else:
        slope_direction = "flat"

    return {
        "ticker": ticker,
        "current_price": round(current_price, 2),
        "slope": result["slope"],
        "slope_direction": slope_direction,
        "trend_line_price": round(line_end, 2),
        "channel_upper": round(upper, 2),
        "channel_lower": round(lower, 2),
        "position_vs_channel": position,
        "pct_distance_from_trend": round(pct_from_trend, 2),
        "n_bars": len(result["dates"]),
        "n_outliers": result["n_outliers"],
        "n_inliers": result["n_inliers"],
        "last_bar_is_outlier": bool(not result["inlier_mask"][-1]),
        "data_start": result["dates"][0].date().isoformat(),
        "data_end": result["dates"][-1].date().isoformat(),
    }


def run_screen(tickers: list[str] | None = None) -> tuple[pd.DataFrame, pd.DataFrame]:
    """전 종목을 순회하며 스크리닝합니다. 개별 실패는 절대 전체를 중단시키지 않습니다."""
    universe_df = load_sp500_universe()
    if tickers is None:
        tickers = universe_df["ticker"].tolist()

    rows: list[dict] = []
    exceptions: list[dict] = []

    for i, ticker in enumerate(tickers, 1):
        print(f"[{i}/{len(tickers)}] {ticker} ...")
        try:
            rows.append(screen_one_ticker(ticker))
        except ValueError as e:
            exceptions.append({"ticker": ticker, "reason": "data_fetch_error", "detail": str(e)})
        except RuntimeError as e:
            exceptions.append({"ticker": ticker, "reason": "insufficient_inliers", "detail": str(e)})
        except Exception as e:
            exceptions.append({
                "ticker": ticker,
                "reason": "unexpected_error",
                "detail": f"{type(e).__name__}: {e}",
            })

    results_df = pd.DataFrame(rows)
    if not results_df.empty:
        results_df = results_df.merge(
            universe_df[["ticker", "name", "sector"]], on="ticker", how="left"
        )
    exceptions_df = pd.DataFrame(exceptions)
    return results_df, exceptions_df


if __name__ == "__main__":
    results_df, exceptions_df = run_screen()

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = date.today().isoformat()

    results_path_csv = RESULTS_DIR / f"sp500_ml_regression_monthly_{stamp}.csv"
    results_path_json = RESULTS_DIR / f"sp500_ml_regression_monthly_{stamp}.json"
    exceptions_path = RESULTS_DIR / f"sp500_ml_regression_monthly_{stamp}_exceptions.csv"

    results_df.to_csv(results_path_csv, index=False)
    results_df.to_json(results_path_json, orient="records")
    exceptions_df.to_csv(exceptions_path, index=False)

    print(f"\n완료: 정상={len(results_df)}개, 예외={len(exceptions_df)}개")
    print(f"결과 저장: {results_path_csv}")
    print(f"결과 저장: {results_path_json}")
    print(f"예외 저장: {exceptions_path}")
