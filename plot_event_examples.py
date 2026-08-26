"""
plot_event_examples.py
========================
리포트에 넣을 실제 이벤트 사례 차트를 만든다.

`events_1d.parquet`에서 뽑은 (ticker, date) 몇 개에 대해, 그 시점까지의 정보로
계산한 롤링 채널(build_events.py와 동일한 window=250/refit_every=21)을 그 이벤트
주변 구간에 그려서 "실제로 어떤 그림이었는지" 보여준다.

실행:
    python plot_event_examples.py
"""

from __future__ import annotations

import base64
from dataclasses import replace
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.dates as mdates
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

plt.rcParams["font.family"] = "Malgun Gothic"
plt.rcParams["axes.unicode_minus"] = False

from build_events import TF_SETTINGS
from config import DATA_CONFIG, ML_REGRESSION_CONFIG
from data_fetch import fetch_price_data_cached
from events.channel import build_series_from_ohlcv

OUT_DIR = Path(__file__).parent / "results" / "event_examples"
CHANNEL, MULT = "rmse", 2.0

EXAMPLES = [
    {"ticker": "TSLA", "date": "2019-10-11", "side": "above", "outcome": "continuation",
     "fwd_ret_60": 98.53, "label": "① TSLA 2019-10-11 — 상단 돌파 후 지속"},
    {"ticker": "TSLA", "date": "2024-12-11", "side": "above", "outcome": "reversion",
     "fwd_ret_60": -41.59, "label": "② TSLA 2024-12-11 — 상단 돌파처럼 보였지만 반전"},
    {"ticker": "NVDA", "date": "2020-03-16", "side": "below", "outcome": "reversion",
     "fwd_ret_60": 90.86, "label": "③ NVDA 2020-03-16 — 하단 이탈 후 강한 반등"},
    {"ticker": "NVDA", "date": "2018-10-10", "side": "below", "outcome": "continuation",
     "fwd_ret_60": -43.03, "label": "④ NVDA 2018-10-10 — 하단 이탈 후 지속 하락"},
]

WINDOW_BEFORE = 180
WINDOW_AFTER = 90
HORIZON = 60


def plot_one(ex: dict, path: Path) -> None:
    cfg = TF_SETTINGS["1d"]
    data_cfg = replace(DATA_CONFIG, ticker=ex["ticker"], interval="1d", period=cfg["period"])
    df = fetch_price_data_cached(data_cfg, max_age_hours=24 * 365)

    s = build_series_from_ohlcv(
        ex["ticker"], df, "1d", fit_mode="rolling", ml_cfg=ML_REGRESSION_CONFIG,
        window=cfg["window"], refit_every=cfg["refit_every"],
    )
    event_date = pd.Timestamp(ex["date"])
    bar_idx = int(np.argmin(np.abs((s.dates - event_date).values)))

    lo = max(0, bar_idx - WINDOW_BEFORE)
    hi = min(s.n, bar_idx + WINDOW_AFTER)

    dates = s.dates[lo:hi]
    close = s.close[lo:hi]
    trend = np.exp(s.trend_log[lo:hi])
    half = s.rmse[lo:hi] * MULT if CHANNEL == "rmse" else s.atr[lo:hi] * MULT
    upper = np.exp(s.trend_log[lo:hi] + half)
    lower = np.exp(s.trend_log[lo:hi] - half)

    fig, ax = plt.subplots(figsize=(9, 4.6))
    ax.plot(dates, close, color="#333333", linewidth=1.2, label="종가")
    ax.plot(dates, trend, color="#1f6feb", linewidth=1.3, label="롤링 채널 중심선")
    ax.fill_between(dates, lower, upper, color="#1f6feb", alpha=0.15,
                     label=f"채널 (RMSE×{MULT})")

    ev_x = s.dates[bar_idx]
    ev_y = s.close[bar_idx]
    ax.scatter([ev_x], [ev_y], color="#c22b2b", s=55, zorder=5, label="이벤트 발생")

    fwd_end = min(s.n - 1, bar_idx + HORIZON)
    ax.axvspan(ev_x, s.dates[fwd_end], color="#f0a202", alpha=0.12,
               label="전방 60거래일 관찰구간")

    ax.set_yscale("log")
    ax.set_title(f"{ex['label']}\nfwd_ret_60 = {ex['fwd_ret_60']:+.1f}%  "
                 f"(outcome: {ex['outcome']})")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%Y-%m"))
    ax.legend(loc="upper left", fontsize=8)
    ax.grid(True, which="both", alpha=0.25)
    fig.autofmt_xdate()
    fig.tight_layout()
    fig.savefig(path, dpi=130)
    plt.close(fig)
    print(f"  saved {path}")


def to_data_uri(path: Path) -> str:
    b64 = base64.b64encode(path.read_bytes()).decode("ascii")
    return f"data:image/png;base64,{b64}"


if __name__ == "__main__":
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for ex in EXAMPLES:
        out_path = OUT_DIR / f"{ex['ticker']}_{ex['date']}.png"
        plot_one(ex, out_path)
    print("\n완료.")
