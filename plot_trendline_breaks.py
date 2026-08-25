"""
plot_trendline_breaks.py
==========================
trendlines_with_breaks 전략의 break_up/break_down 신호를 실제 종목 차트 위에
표시해서 육안으로 확인하는 스크립트. plot_log_channel.py와 동일한 스타일.

config.py, strategy/trendlines_with_breaks.py는 건드리지 않고 이 파일에서만
별도로 그립니다.
"""

from __future__ import annotations

from dataclasses import replace

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.dates as mdates
import matplotlib.font_manager as fm

plt.rcParams["axes.unicode_minus"] = False

from config import TRENDLINES_CONFIG, DATA_CONFIG, TIMEFRAME_PERIOD_MAP
from data_fetch import fetch_price_data_cached
from strategy.trendlines_with_breaks import build_trendlines


TICKERS = ["AAPL", "NVDA"]
INTERVAL = "1d"
PERIOD = TIMEFRAME_PERIOD_MAP[INTERVAL]  # "2y"


def plot_ticker(ticker: str, path: str):
    data_cfg = replace(DATA_CONFIG, ticker=ticker, interval=INTERVAL, period=PERIOD)
    df = fetch_price_data_cached(data_cfg)
    result = build_trendlines(df, TRENDLINES_CONFIG)

    n_up = int(result["break_up"].sum())
    n_down = int(result["break_down"].sum())
    print(f"{ticker}: break_up {n_up}회 / break_down {n_down}회 "
          f"(구간 {df.index[0].date()} ~ {df.index[-1].date()}, {len(df)}봉)")

    fig, ax = plt.subplots(figsize=(14, 7))

    ax.plot(result.index, result["Close"], color="#333333", linewidth=1.1, label="Close")
    ax.plot(result.index, result["upper"], color="#e34948", linewidth=1.3,
             linestyle="--", label="Upper trendline (backpaint)")
    ax.plot(result.index, result["lower"], color="#1baf7a", linewidth=1.3,
             linestyle="--", label="Lower trendline (backpaint)")

    ups = result[result["break_up"]]
    downs = result[result["break_down"]]
    ax.scatter(ups.index, ups["Close"], marker="^", color="#1baf7a", s=110,
               zorder=5, edgecolors="black", linewidths=0.6,
               label=f"break_up ({len(ups)})")
    ax.scatter(downs.index, downs["Close"], marker="v", color="#e34948", s=110,
               zorder=5, edgecolors="black", linewidths=0.6,
               label=f"break_down ({len(downs)})")

    ax.set_title(f"{ticker} — Trendlines with Breaks (daily, {PERIOD})\n"
                 f"length={TRENDLINES_CONFIG.length}, mult={TRENDLINES_CONFIG.mult}, "
                 f"calc_method={TRENDLINES_CONFIG.calc_method}")
    ax.set_ylabel("Price")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.legend(loc="upper left", fontsize=9)
    ax.grid(True, alpha=0.3)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)


if __name__ == "__main__":
    for ticker in TICKERS:
        out_path = f"/tmp/claude-1000/-home-yunseo326-2trading/fe9679c4-a785-4f55-9e22-a7a3b7d58c08/scratchpad/trendline_breaks_{ticker}.png"
        plot_ticker(ticker, out_path)
