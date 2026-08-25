"""
plot_log_channel.py
=====================
ML Regression Trend(RANSAC, RMSE*width_mult 채널)를 로그 스케일로 시각화.

두 개의 이미지를 만듭니다:
1. full_context : 전체 다운로드 데이터(x축)를 다 보여주되, 회귀선/채널은
   실제 계산에 쓰인 최근 구간에만 그려짐 → "전체 맥락 속 위치"를 보는 용도
2. calc_window_only : 계산에 쓰인 구간만 잘라서 확대 → "회귀선/채널 자체"를 보는 용도

y축은 로그 스케일로 표시합니다 (matplotlib의 set_yscale('log')).
config.py, ml_regression_trend.py는 건드리지 않고 이 파일에서만 별도로 그립니다.
"""

from __future__ import annotations

from dataclasses import replace

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import matplotlib.font_manager as fm
import numpy as np

# 한글 폰트 설정 (Noto Sans CJK)
for font_path in ["/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc",
                   "/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc"]:
    try:
        fm.fontManager.addfont(font_path)
    except Exception:
        pass
plt.rcParams["font.family"] = "Noto Sans CJK JP"
plt.rcParams["axes.unicode_minus"] = False

from config import ML_REGRESSION_CONFIG, DATA_CONFIG
from data_fetch import fetch_price_data
from strategy.ml_regression_trend import fit_ransac_trend


# ── 이 스크립트 전용 설정 ──
TICKER = "AAPL"
CALC_INTERVAL = "1mo"
CALC_PERIOD = "7y"     # RANSAC 계산에 실제로 쓸 기간 (5~10년 사이 권장)
FULL_PERIOD = "max"    # "전체 맥락" 그래프에서 배경으로 보여줄 전체 기간


def compute(ticker: str, calc_period: str, calc_interval: str) -> tuple:
    """전체 데이터와 계산 결과를 함께 반환."""
    calc_cfg = replace(DATA_CONFIG, ticker=ticker, interval=calc_interval, period=calc_period)
    full_cfg = replace(DATA_CONFIG, ticker=ticker, interval=calc_interval, period=FULL_PERIOD)

    df_calc = fetch_price_data(calc_cfg)
    df_full = fetch_price_data(full_cfg)

    ml_cfg = replace(ML_REGRESSION_CONFIG, use_full_range=True)  # 받아온 기간 전체를 계산에 사용
    result = fit_ransac_trend(df_calc, ml_cfg)

    return df_full, df_calc, result, ml_cfg


def plot_calc_window_only(df_calc, result, ml_cfg, path: str):
    """계산 기간만 잘라서 로그 스케일로 표시."""
    fig, ax = plt.subplots(figsize=(12, 6))

    dates = result["dates"]
    prices = df_calc[ml_cfg.source_col].values

    ax.plot(dates, prices, color="#333333", linewidth=1.2, label="실제 가격 (Close)")

    line_x = [dates[0], dates[-1]]
    line_y = [result["line_start_price"], result["line_end_price"]]
    ax.plot(line_x, line_y, color="#2157f3", linewidth=2, label="RANSAC 추세선 (로그 회귀)")

    channel_upper = [result["channel_upper_start"], result["channel_upper_end"]]
    channel_lower = [result["channel_lower_start"], result["channel_lower_end"]]
    ax.fill_between(line_x, channel_lower, channel_upper, color="gray", alpha=0.25,
                     label=f"채널 (RMSE × {ml_cfg.width_mult})")

    # inlier / outlier 점 표시
    inlier_mask = result["inlier_mask"]
    ax.scatter(np.array(dates)[inlier_mask], prices[inlier_mask],
               color="#2157f3", s=18, zorder=5, label=f"Inliers ({result['n_inliers']}개)")
    ax.scatter(np.array(dates)[~inlier_mask], prices[~inlier_mask],
               color="#ff1100", s=18, zorder=5, label=f"Outliers ({result['n_outliers']}개)")

    ax.set_yscale("log")
    ax.set_title(f"{TICKER} — 계산 기간만 (log scale)\n"
                 f"{dates[0].date()} ~ {dates[-1].date()} ({CALC_INTERVAL}, {len(dates)}개)")
    ax.set_ylabel("가격 (log scale)")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.legend(loc="upper left", fontsize=9)
    ax.grid(True, which="both", alpha=0.3)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


def plot_full_context(df_full, result, ml_cfg, path: str):
    """전체 다운로드 기간을 배경으로 보여주고, 회귀선/채널은 계산 구간에만 표시."""
    fig, ax = plt.subplots(figsize=(14, 6))

    full_dates = df_full.index
    full_prices = df_full[ml_cfg.source_col].values
    ax.plot(full_dates, full_prices, color="#999999", linewidth=1.0, label=f"전체 가격 ({full_dates[0].date()}~)")

    calc_dates = result["dates"]
    calc_prices = df_full.loc[calc_dates[0]:calc_dates[-1], ml_cfg.source_col].values
    ax.plot(calc_dates, calc_prices, color="#333333", linewidth=1.4, label="계산 구간 실제 가격")

    line_x = [calc_dates[0], calc_dates[-1]]
    line_y = [result["line_start_price"], result["line_end_price"]]
    ax.plot(line_x, line_y, color="#2157f3", linewidth=2.2, label="RANSAC 추세선 (로그 회귀)")

    channel_upper = [result["channel_upper_start"], result["channel_upper_end"]]
    channel_lower = [result["channel_lower_start"], result["channel_lower_end"]]
    ax.fill_between(line_x, channel_lower, channel_upper, color="gray", alpha=0.3,
                     label=f"채널 (RMSE × {ml_cfg.width_mult})")

    # 계산 구간 경계 표시
    ax.axvline(calc_dates[0], color="#2157f3", linestyle="--", alpha=0.4, linewidth=1)

    ax.set_yscale("log")
    ax.set_title(f"{TICKER} — 전체 데이터 포함 (log scale)\n"
                 f"전체: {full_dates[0].date()} ~ {full_dates[-1].date()} | "
                 f"계산 구간(파란 점선 이후): {calc_dates[0].date()} ~ {calc_dates[-1].date()}")
    ax.set_ylabel("가격 (log scale)")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y"))
    ax.legend(loc="upper left", fontsize=9)
    ax.grid(True, which="both", alpha=0.3)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    df_full, df_calc, result, ml_cfg = compute(TICKER, CALC_PERIOD, CALC_INTERVAL)

    print(f"티커: {TICKER} | interval: {CALC_INTERVAL} | 계산 기간: {CALC_PERIOD}")
    print(f"전체 데이터: {df_full.index[0].date()} ~ {df_full.index[-1].date()} (총 {len(df_full)}개)")
    print(f"계산 구간:   {result['dates'][0].date()} ~ {result['dates'][-1].date()} (총 {len(result['dates'])}개)")
    print(f"RMSE(로그): {result['rmse']:.4f} | width_mult: {ml_cfg.width_mult}")
    print(f"Inliers: {result['n_inliers']} | Outliers: {result['n_outliers']}")

    plot_calc_window_only(df_calc, result, ml_cfg, "/home/claude/trend_tools/log_channel_calc_window.png")
    plot_full_context(df_full, result, ml_cfg, "/home/claude/trend_tools/log_channel_full_context.png")
    print("\n이미지 저장 완료.")
