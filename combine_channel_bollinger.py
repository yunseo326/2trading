"""
combine_channel_bollinger.py
=============================
Phase 4: RANSAC 채널 이탈 이벤트에 볼린저 밴드(20일) 결합 필터를 적용한다.

결합 방식: **AND 필터**. RANSAC 채널 이벤트가 발생한 바로 그 날짜에, 같은 종목의
가격이 20일 볼린저 밴드(같은 mult, 로그공간)도 같은 방향으로 벗어나 있어야
"확정(confirmed)"으로 채택한다. 볼린저 쪽은 그 날짜에 새로 밴드를 뚫은 순간(전이)일
필요는 없다 — 이미 벗어나 있는 상태(연속 이탈 포함)면 확인된 것으로 본다.
`events/bollinger.py::scan_bollinger_events`가 전이 순간만 잡는 것과는 다른
용도(신호 vs 필터)라서 여기서는 상태값(outside 여부)만 매 이벤트 날짜에 재계산한다.

결과: RANSAC 채널 이벤트(140,254건)의 부분집합, 같은 스키마(+ 진단용
`bollinger_dev_pct` 컬럼 추가)로 저장하므로 `backtest_channel_events.py
--source channel_bollinger_and`로 그대로 백테스트 가능.

실행:
    python combine_channel_bollinger.py
"""

from __future__ import annotations

import sys
from dataclasses import replace
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import numpy as np
import pandas as pd

from config import DATA_CONFIG
from data_fetch import fetch_price_data_cached
from events.bollinger import DEFAULT_PERIOD, build_bollinger_series

RESULTS_DIR = Path(__file__).parent / "results"
CHANNEL_EVENTS_PATH = RESULTS_DIR / "events_1d.parquet"
OUT_PATH = RESULTS_DIR / "events_channel_bollinger_and_1d.parquet"
CACHE_MAX_AGE_HOURS = 24 * 365
PRICE_PERIOD = "10y"  # build_events.py TF_SETTINGS["1d"]와 동일 (채널 이벤트가 이 기간 기준으로 만들어짐)


def load_channel_events() -> pd.DataFrame:
    df = pd.read_parquet(CHANNEL_EVENTS_PATH)
    df = df[(df["fit_mode"] == "rolling") & (df["source"] == "channel")].copy()
    df["date"] = pd.to_datetime(df["date"])
    return df.reset_index(drop=True)


def main() -> None:
    events = load_channel_events()
    n = len(events)
    print(f"RANSAC 채널 이벤트(rolling): {n:,}건, {events['ticker'].nunique()}종목")

    confirmed = np.zeros(n, dtype=bool)
    bollinger_dev_pct = np.full(n, np.nan)
    failures: list[tuple[str, str]] = []

    for ticker, grp in events.groupby("ticker", sort=False):
        try:
            data_cfg = replace(DATA_CONFIG, ticker=ticker, interval="1d", period=PRICE_PERIOD)
            df = fetch_price_data_cached(data_cfg, max_age_hours=CACHE_MAX_AGE_HOURS)
            s = build_bollinger_series(ticker, df, "1d", period=DEFAULT_PERIOD)
        except Exception as e:
            failures.append((ticker, f"{type(e).__name__}: {e}"))
            continue
        if s is None:
            failures.append((ticker, "bollinger_series_none"))
            continue

        rows = grp.index.to_numpy()
        pos = s.dates.get_indexer(grp["date"])
        valid = pos != -1
        safe_pos = np.where(valid, pos, 0)

        log_close = np.log(s.close[safe_pos])
        sma = s.sma_log[safe_pos]
        std = s.std_log[safe_pos]
        mult = grp["mult"].to_numpy(dtype=float)
        side_sign = np.where(grp["side"].to_numpy() == "above", 1.0, -1.0)

        half = std * mult
        dev = log_close - sma
        ok = valid & ~np.isnan(half) & ~np.isnan(dev) & (half > 0)

        this_confirmed = ok & (
            ((side_sign == 1.0) & (dev > half)) | ((side_sign == -1.0) & (dev < -half))
        )

        band_edge_log = sma + side_sign * half
        dev_pct = np.where(ok, (np.exp(log_close - band_edge_log) - 1.0) * 100.0 * side_sign, np.nan)

        confirmed[rows] = this_confirmed
        bollinger_dev_pct[rows] = dev_pct

    events["bollinger_dev_pct"] = bollinger_dev_pct
    combined = events[confirmed].copy()
    combined["source"] = "channel_bollinger_and"

    RESULTS_DIR.mkdir(exist_ok=True)
    combined.to_parquet(OUT_PATH, index=False)

    print(f"\n결합 확정(AND) 이벤트: {len(combined):,}건 / 전체 {n:,}건 "
          f"({len(combined)/n*100:.1f}% 채택) → {OUT_PATH}")
    print(f"실패 {len(failures)}건")
    for t, reason in failures[:10]:
        print(f"  {t}: {reason}")

    if len(combined):
        print("\n[방향 x mult별 채택 건수]")
        print(combined.groupby(["side", "channel", "mult"]).size().to_string())
        print(f"\n(참고) 원본 대비 채택률 - side별")
        print((events.assign(confirmed=confirmed).groupby("side")["confirmed"].mean() * 100).round(1))


if __name__ == "__main__":
    main()
