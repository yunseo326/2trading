"""
build_bollinger_events.py
==========================
`build_events.py`의 RANSAC 채널 대신 볼린저 밴드(20일 이동평균 ± 1.5/2.0 표준편차)로
이탈 이벤트를 만든다. RANSAC 채널과 같은 스키마(`events/labels.py::EVENT_COLUMNS`)로
저장하므로 `backtest_channel_events.py --source bollinger`로 그대로 백테스트할 수 있다.

RANSAC 채널(창 250봉/재적합 21봉)과 달리 볼린저는 매 봉마다 직전 20봉 평균/표준편차를
그대로 쓰는 단순 이동창이라 재적합 grid나 다중 프로세스가 필요 없다 — 500종목을
단일 프로세스로 순회해도 충분히 빠르다(캐시 워밍 상태에서 네트워크 호출 없음).

결과: results/events_bollinger_1d.parquet

실행:
    python build_bollinger_events.py                # 전체
    python build_bollinger_events.py --limit 20      # 소규모 확인
"""

from __future__ import annotations

import argparse
import sys
import time
from dataclasses import replace
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import pandas as pd

from config import DATA_CONFIG
from data_fetch import fetch_price_data_cached
from events.bollinger import DEFAULT_MULTS, DEFAULT_PERIOD, build_bollinger_series, scan_bollinger_events
from events.labels import EVENT_COLUMNS
from universe import load_sp500_universe

RESULTS_DIR = Path(__file__).parent / "results"
CACHE_MAX_AGE_HOURS = 24 * 365

# build_events.py TF_SETTINGS["1d"]와 동일하게 맞춰서 RANSAC 채널 이벤트와
# horizon/fwd_bars 기준이 일치하게 한다 (같은 잣대로 비교하기 위함).
PERIOD = "10y"
HORIZON = 60
FWD_BARS = (5, 10, 20, 60)
EXT_PCT = 10.0


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--band-period", type=int, default=DEFAULT_PERIOD)
    args = p.parse_args()

    uni = load_sp500_universe(prefer_cache=True)
    meta = uni.set_index("ticker")[["name", "sector"]].to_dict("index")
    tickers = uni["ticker"].tolist()
    if args.limit:
        tickers = tickers[: args.limit]

    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / "events_bollinger_1d.parquet"

    print(f"{len(tickers)}종목 × 1d (볼린저 {args.band_period}일 / 배수 {DEFAULT_MULTS} / "
          f"가격기간 {PERIOD} / 관찰 {HORIZON}봉)")

    t0 = time.time()
    all_rows: list[dict] = []
    failures: list[tuple[str, str]] = []

    for done, ticker in enumerate(tickers, start=1):
        try:
            data_cfg = replace(DATA_CONFIG, ticker=ticker, interval="1d", period=PERIOD)
            df = fetch_price_data_cached(data_cfg, max_age_hours=CACHE_MAX_AGE_HOURS)
            s = build_bollinger_series(ticker, df, "1d", period=args.band_period)
            if s is not None:
                all_rows.extend(
                    scan_bollinger_events(s, HORIZON, EXT_PCT, FWD_BARS, mults=DEFAULT_MULTS)
                )
        except Exception as e:
            failures.append((ticker, f"{type(e).__name__}: {e}"))

        if done % 50 == 0 or done == len(tickers):
            el = time.time() - t0
            print(f"  [{done}/{len(tickers)}] 이벤트 {len(all_rows):,}건  경과 {el:.1f}초", flush=True)

    if not all_rows:
        print("이벤트가 하나도 없습니다. 설정을 확인하세요.")
        return

    df = pd.DataFrame(all_rows)
    df["name"] = df["ticker"].map(lambda t: meta.get(t, {}).get("name", ""))
    df["sector"] = df["ticker"].map(lambda t: meta.get(t, {}).get("sector", ""))
    fwd_cols = [f"fwd_ret_{h}" for h in FWD_BARS]
    df = df[EVENT_COLUMNS + fwd_cols + ["name", "sector"]]
    df = df.sort_values(["ticker", "date", "mult"]).reset_index(drop=True)

    df.to_parquet(out, index=False)

    print(f"\n완료 ({time.time()-t0:.1f}초): {len(df):,}건 → {out}")
    print(f"실패 {len(failures)}건")
    for t, reason in failures[:10]:
        print(f"  {t}: {reason}")

    print("\n[방향 x 결과 분포]")
    print(pd.crosstab(df["side"], df["outcome"], normalize="index").mul(100).round(1).to_string())


if __name__ == "__main__":
    main()
