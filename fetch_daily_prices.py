"""
fetch_daily_prices.py
=====================
SP500 전 종목 일봉 데이터를 캐시에 채워 넣는다. 이탈 이벤트를 일봉 기준으로
만들려면 필요한데, 지금 캐시에는 월봉만 있고 일봉은 22종목뿐이다.

네트워크 바운드라 이벤트 생성(`build_events.py`)과 분리해 뒀다. 한 번 받아두면
`cache/prices/<티커>_1d_10y.parquet`에 남아 이후 실행은 전부 캐시 히트다.

실행:
    python fetch_daily_prices.py                 # 전체 (기본 10년)
    python fetch_daily_prices.py --limit 10      # 소규모 확인
    python fetch_daily_prices.py --period 5y
"""

from __future__ import annotations

import argparse
import time
from dataclasses import replace

from config import DATA_CONFIG
from data_fetch import fetch_price_data_cached
from universe import load_sp500_universe

# 캐시는 mtime으로 신선도를 판단한다. 히스토리 데이터를 매번 다시 받을 이유가
# 없으므로 사실상 무한대로 둔다. 최신 봉이 필요해지면 그때 낮춰서 다시 돌리면 된다.
CACHE_MAX_AGE_HOURS = 24 * 365


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--period", default="10y", help="yfinance period (기본 10y)")
    p.add_argument("--interval", default="1d")
    p.add_argument("--limit", type=int, default=None, help="앞에서 N종목만")
    p.add_argument("--max-age-hours", type=float, default=CACHE_MAX_AGE_HOURS)
    args = p.parse_args()

    uni = load_sp500_universe(prefer_cache=True)
    tickers = uni["ticker"].tolist()
    if args.limit:
        tickers = tickers[: args.limit]

    print(f"{len(tickers)}종목 × {args.interval}/{args.period} 수집 시작")
    t0 = time.time()
    ok, failed = 0, []

    for i, ticker in enumerate(tickers, 1):
        cfg = replace(DATA_CONFIG, ticker=ticker,
                      interval=args.interval, period=args.period)
        try:
            df = fetch_price_data_cached(cfg, max_age_hours=args.max_age_hours)
            ok += 1
            if i % 25 == 0 or i == len(tickers):
                el = time.time() - t0
                rate = i / el
                eta = (len(tickers) - i) / rate if rate else 0
                print(f"  [{i}/{len(tickers)}] {ticker} {len(df)}봉  "
                      f"경과 {el/60:.1f}분  ETA {eta/60:.1f}분", flush=True)
        except Exception as e:  # 상장폐지/신규상장 등은 예외로 남기고 계속
            failed.append((ticker, f"{type(e).__name__}: {e}"))

    print(f"\n완료: 성공 {ok} / 실패 {len(failed)} (총 {(time.time()-t0)/60:.1f}분)")
    for t, reason in failed[:20]:
        print(f"  실패 {t}: {reason}")
    if len(failed) > 20:
        print(f"  ... 외 {len(failed)-20}건")


if __name__ == "__main__":
    main()
