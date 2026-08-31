"""
build_features.py
==================
이벤트가 발생한 시점의 "그때까지만 알 수 있었던" 선행지표를 계산한다.

만들어지는 것
    results/features_1d.parquet    종목×봉 단위 RSI/일목균형표/캘린더/
                                    수평S·R/피보나치/더블바텀·탑/실적발표근접도/
                                    (참고용) 시가총액 피처

`events_1d.parquet`와 정확히 같은 `(ticker, interval, period)` 캐시 키로
`fetch_price_data_cached()`를 호출해야 `bar_idx`가 정렬된다 — 그래서 `period`는
`build_events.py`의 `TF_SETTINGS`를 그대로 가져와 쓴다(독립적으로 값을 정의하면
캐시가 어긋날 수 있음).

RSI/일목균형표/패턴 계열은 표준 trailing rolling/ewm/피벗-shift라 종목 전체
시계열에 대해 벡터 연산 한 번이면 되고, 503종목×~2500봉 규모에서 병목이
아니다. 실제 네트워크가 걸리는 부분은 (1) 가격 캐시 미스, (2) 실적발표일
조회, (3) 시가총액 조회 — 이 세 곳만 `--rest-every`/`--rest-seconds`류
옵션으로 페이싱한다.

시가총액 주의: `market_cap.py`는 **현재** 시가총액만 준다(과거 시점별 시가총액
API가 없음). 그래서 이 피처는 "그 이벤트 시점에 실제로 그 규모였다"가 아니라
"현재 기준 몇 위 규모 종목인가"라는 근사 코호트 라벨이다 — 리포트에도 이 한계를
명시할 것.

실행:
    python build_features.py --timeframe 1d                # 전체
    python build_features.py --timeframe 1d --limit 20      # 소규모 확인
    python build_features.py --timeframe 1d --earnings-rest-every 250 --earnings-rest-seconds 420
"""

from __future__ import annotations

import argparse
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace
from pathlib import Path

# Windows 콘솔 기본 코드페이지(cp949)는 em-dash(—) 같은 문자를 인코딩 못 해서
# 출력이 파일로 리다이렉트될 때 UnicodeEncodeError로 크래시한다. UTF-8을 강제.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import pandas as pd

from build_events import TF_SETTINGS
from config import (
    DATA_CONFIG,
    DOUBLE_PATTERN_CONFIG,
    EARNINGS_CONFIG,
    FIBONACCI_CONFIG,
    ICHIMOKU_CONFIG,
    RSI_CONFIG,
    SR_CONFIG,
)
from data_fetch import fetch_price_data_cached
from features.calendar import add_calendar_features
from features.fundamentals import days_since_earnings, load_earnings_dates
from features.patterns import (
    double_pattern_features,
    fibonacci_features,
    realtime_pivots,
    support_resistance_features,
)
from features.technical import compute_ichimoku_raw, compute_rsi, ichimoku_features
from market_cap import load_market_caps
from universe import load_sp500_universe

RESULTS_DIR = Path(__file__).parent / "results"
CACHE_MAX_AGE_HOURS = 24 * 365  # build_events.py와 동일 — 캐시 키를 강제로 재사용


def build_one(args: tuple) -> tuple[str, pd.DataFrame | None, str | None]:
    """종목 하나의 피처 시계열을 만든다. ProcessPoolExecutor에 넘기려고 최상위 함수로 둠."""
    ticker, timeframe, earnings_dates, mcap, period = args

    try:
        data_cfg = replace(DATA_CONFIG, ticker=ticker, interval=timeframe, period=period)
        df = fetch_price_data_cached(data_cfg, max_age_hours=CACHE_MAX_AGE_HOURS)
    except Exception as e:
        return ticker, None, f"data_fetch: {type(e).__name__}: {e}"

    try:
        rsi = compute_rsi(df, RSI_CONFIG.period, RSI_CONFIG.source_col)
        ichi_raw = compute_ichimoku_raw(df, ICHIMOKU_CONFIG.tenkan, ICHIMOKU_CONFIG.kijun,
                                         ICHIMOKU_CONFIG.senkou_b)
        ichi_feat = ichimoku_features(df, ichi_raw, ICHIMOKU_CONFIG.cloud_pos_clip)
        cal = add_calendar_features(df)

        piv = realtime_pivots(df, SR_CONFIG.length)
        sr = support_resistance_features(df, piv, SR_CONFIG.lookback)
        fib = fibonacci_features(df, FIBONACCI_CONFIG.lookback)
        dbl = double_pattern_features(
            df, piv, DOUBLE_PATTERN_CONFIG.tolerance_pct,
            DOUBLE_PATTERN_CONFIG.min_rebound_pct, DOUBLE_PATTERN_CONFIG.confirm_window,
        )
        days_since_er = days_since_earnings(df.index, earnings_dates)

        out = pd.DataFrame({
            "ticker": ticker,
            "bar_idx": range(len(df)),
            "date": df.index,
            f"rsi_{RSI_CONFIG.period}": rsi.to_numpy(),
            "days_since_earnings": days_since_er,
            "mcap_current": mcap,
        })
        out = pd.concat(
            [out.reset_index(drop=True), ichi_feat.reset_index(drop=True),
             cal.reset_index(drop=True), sr.reset_index(drop=True),
             fib.reset_index(drop=True), dbl.reset_index(drop=True)],
            axis=1,
        )
    except Exception as e:
        return ticker, None, f"features: {type(e).__name__}: {e}"

    return ticker, out, None


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--timeframe", default="1d", choices=list(TF_SETTINGS))
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--workers", type=int, default=3,
                   help="병렬 워커 수. build_events.py와 동일한 보수적 기본값을 유지.")
    p.add_argument("--rest-every", type=int, default=0,
                   help="가격 캐시가 미스일 때만 의미 있음 — N종목마다 쉰다 (0=안 쉼)")
    p.add_argument("--rest-seconds", type=float, default=20.0)
    p.add_argument("--earnings-rest-every", type=int, default=0,
                   help="실적발표일 조회 N종목마다 쉰다 (0=안 쉼)")
    p.add_argument("--earnings-rest-seconds", type=float, default=420.0)
    p.add_argument("--mcap-rest-every", type=int, default=0,
                   help="시가총액 조회 N종목마다 쉰다 (0=안 쉼)")
    p.add_argument("--mcap-rest-seconds", type=float, default=420.0)
    p.add_argument("--price-period", default=None,
                   help="가격 캐시 기간 키를 덮어씀(장기 비교는 max)")
    p.add_argument("--out-suffix", default="",
                   help="기존 피처를 보존할 결과 접미사")
    p.add_argument("--skip-mcap", action="store_true",
                   help="시가총액을 쓰지 않는 실험에서 외부 조회를 생략")
    args = p.parse_args()

    uni = load_sp500_universe(prefer_cache=True)
    tickers = uni["ticker"].tolist()
    if args.limit:
        tickers = tickers[: args.limit]

    print(f"{len(tickers)}종목 × {args.timeframe} 피처(RSI/일목/캘린더/S·R/피보나치/"
          f"더블패턴/실적발표/시가총액) 계산")

    print("\n[1/3] 실적발표일 조회")
    earnings_map = load_earnings_dates(
        tickers, max_age_days=EARNINGS_CONFIG.max_age_days,
        rest_every=args.earnings_rest_every, rest_seconds=args.earnings_rest_seconds,
    )

    print("\n[2/3] 시가총액 조회 (참고용, 현재 시점 기준)")
    mcap_map = ({t: None for t in tickers} if args.skip_mcap else load_market_caps(
        tickers, rest_every=args.mcap_rest_every, rest_seconds=args.mcap_rest_seconds,
    ))

    print("\n[3/3] 종목별 피처 계산")
    t0 = time.time()
    all_frames: list[pd.DataFrame] = []
    failures: list[tuple[str, str]] = []
    period = args.price_period or TF_SETTINGS[args.timeframe]["period"]
    payload = [
        (t, args.timeframe, earnings_map.get(t, []), mcap_map.get(t), period)
        for t in tickers
    ]

    chunk = args.rest_every if args.rest_every > 0 else len(payload)
    done = 0

    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        for start in range(0, len(payload), chunk):
            batch = payload[start : start + chunk]
            futures = [ex.submit(build_one, a) for a in batch]

            for fut in as_completed(futures):
                ticker, frame, err = fut.result()
                if frame is not None:
                    all_frames.append(frame)
                if err:
                    failures.append((ticker, err))
                done += 1
                if done % 50 == 0 or done == len(tickers):
                    el = time.time() - t0
                    eta = (len(tickers) - done) / (done / el) if done else 0
                    print(f"  [{done}/{len(tickers)}] 경과 {el/60:.1f}분  "
                          f"ETA {eta/60:.1f}분", flush=True)

            if args.rest_every > 0 and start + chunk < len(payload):
                print(f"  … {args.rest_seconds:.0f}초 휴식", flush=True)
                time.sleep(args.rest_seconds)

    if not all_frames:
        print("피처가 하나도 없습니다. 설정을 확인하세요.")
        return

    df = pd.concat(all_frames, ignore_index=True)
    df = df.sort_values(["ticker", "bar_idx"]).reset_index(drop=True)

    RESULTS_DIR.mkdir(exist_ok=True)
    suffix = f"_{args.out_suffix}" if args.out_suffix else ""
    out = RESULTS_DIR / f"features_{args.timeframe}{suffix}.parquet"
    df.to_parquet(out, index=False)

    print(f"\n완료 ({(time.time()-t0)/60:.1f}분): {len(df):,}행 → {out}")
    print(f"실패 {len(failures)}건")
    for t, reason in failures[:10]:
        print(f"  {t}: {reason}")

    rsi_col = f"rsi_{RSI_CONFIG.period}"
    print(f"\n[NaN율] {rsi_col}: {df[rsi_col].isna().mean()*100:.2f}%  "
          f"cloud_top: {df['cloud_top'].isna().mean()*100:.2f}%  "
          f"days_since_earnings: {df['days_since_earnings'].isna().mean()*100:.2f}%  "
          f"mcap_current: {df['mcap_current'].isna().mean()*100:.2f}%  "
          f"support_level: {df['support_level'].isna().mean()*100:.2f}%  "
          f"fib_pct: {df['fib_pct'].isna().mean()*100:.2f}%")
    print(f"더블바텀 신호: {df['near_double_bottom'].mean()*100:.2f}%  "
          f"더블탑 신호: {df['near_double_top'].mean()*100:.2f}%")


if __name__ == "__main__":
    main()
