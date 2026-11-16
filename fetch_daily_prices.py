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
import json
import os
import time
from datetime import datetime
from dataclasses import replace
from pathlib import Path

from config import DATA_CONFIG
from data_fetch import cached_price_date, fetch_price_data_cached, latest_market_date
from universe import load_sp500_universe

# 캐시는 mtime으로 신선도를 판단한다. 히스토리 데이터를 매번 다시 받을 이유가
# 없으므로 사실상 무한대로 둔다. 최신 봉이 필요해지면 그때 낮춰서 다시 돌리면 된다.
CACHE_MAX_AGE_HOURS = 24 * 365
QUALITY_REPORT = Path(__file__).parent / "results" / "daily_price_quality.json"


def write_quality_report(market_date, universe_count: int, failed: list[dict]) -> None:
    payload = {
        "checked_at": datetime.now().astimezone().isoformat(),
        "expected_market_date": market_date.date().isoformat() if market_date is not None else None,
        "universe_count": universe_count,
        "complete_count": universe_count - len(failed),
        "issues": failed,
    }
    QUALITY_REPORT.parent.mkdir(parents=True, exist_ok=True)
    temporary = QUALITY_REPORT.with_name(QUALITY_REPORT.name + ".tmp")
    temporary.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(temporary, QUALITY_REPORT)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--period", default="10y", help="yfinance period (기본 10y)")
    p.add_argument("--interval", default="1d")
    p.add_argument("--limit", type=int, default=None, help="앞에서 N종목만")
    p.add_argument("--max-age-hours", type=float, default=CACHE_MAX_AGE_HOURS)
    p.add_argument("--retries", type=int, default=2, help="종목별 실패 후 추가 재시도 횟수")
    args = p.parse_args()

    uni = load_sp500_universe(prefer_cache=True)
    tickers = uni["ticker"].tolist()
    if args.limit:
        tickers = tickers[: args.limit]

    market_date = latest_market_date() if args.interval == "1d" else None
    if market_date is not None:
        print(f"미국 시장 최신 거래일: {market_date.date()}")
    print(f"{len(tickers)}종목 × {args.interval}/{args.period} 수집 시작")
    t0 = time.time()
    ok, skipped, failed = 0, 0, []

    for i, ticker in enumerate(tickers, 1):
        cfg = replace(DATA_CONFIG, ticker=ticker,
                      interval=args.interval, period=args.period)
        try:
            local_date = cached_price_date(cfg) if market_date is not None else None
            if local_date is not None and local_date >= market_date:
                skipped += 1
                if i % 25 == 0 or i == len(tickers):
                    print(
                        f"  [{i}/{len(tickers)}] 캐시 최신 - 다운로드 생략 "
                        f"{skipped}종목",
                        flush=True,
                    )
                continue
            last_error = None
            for attempt in range(args.retries + 1):
                try:
                    df = fetch_price_data_cached(cfg, max_age_hours=args.max_age_hours)
                    break
                except Exception as exc:
                    last_error = exc
                    if attempt >= args.retries:
                        raise
                    delay = attempt + 1
                    print(
                        f"  [재시도 {attempt + 1}/{args.retries}] {ticker}: "
                        f"{type(exc).__name__}: {exc}",
                        flush=True,
                    )
                    time.sleep(delay)
            ok += 1
            if i % 25 == 0 or i == len(tickers):
                el = time.time() - t0
                rate = i / el
                eta = (len(tickers) - i) / rate if rate else 0
                print(f"  [{i}/{len(tickers)}] {ticker} {len(df)}봉  "
                      f"경과 {el/60:.1f}분  ETA {eta/60:.1f}분", flush=True)
        except Exception as e:  # 상장폐지/신규상장 등은 예외로 남기고 계속
            try:
                latest = cached_price_date(cfg)
            except Exception:
                latest = None
            failed.append({
                "ticker": ticker,
                "reason": "download_failed",
                "latest_date": latest.date().isoformat() if latest is not None else None,
                "detail": f"{type(e).__name__}: {e}",
            })

    print(
        f"\n완료: 다운로드 {ok} / 캐시 최신 {skipped} / 실패 {len(failed)} "
        f"(총 {(time.time()-t0)/60:.1f}분)"
    )
    for item in failed[:20]:
        print(f"  실패 {item['ticker']}: {item['detail']}")
    if len(failed) > 20:
        print(f"  ... 외 {len(failed)-20}건")

    write_quality_report(market_date, len(tickers), failed)

    # 티커 변경/상장폐지 같은 소수 예외는 허용하지만, 공통 장애로 대부분의
    # 다운로드가 실패하면 원클릭 실행기가 성공으로 오인하지 않게 한다.
    if not (ok or skipped) or len(failed) / len(tickers) > 0.05:
        raise SystemExit(
            f"가격 수집 실패율이 너무 높습니다: 성공 {ok}, 실패 {len(failed)}"
        )


if __name__ == "__main__":
    main()
