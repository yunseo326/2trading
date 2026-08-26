"""
build_features.py
==================
이벤트가 발생한 시점의 "그때까지만 알 수 있었던" 선행지표를 계산한다.

만들어지는 것
    results/features_1d.parquet    종목×봉 단위 RSI/일목균형표/캘린더 피처

`events_1d.parquet`와 정확히 같은 `(ticker, interval, period)` 캐시 키로
`fetch_price_data_cached()`를 호출해야 `bar_idx`가 정렬된다 — 그래서 `period`는
`build_events.py`의 `TF_SETTINGS`를 그대로 가져와 쓴다(독립적으로 값을 정의하면
캐시가 어긋날 수 있음).

RSI/일목균형표는 표준 trailing rolling/ewm이라 종목 전체 시계열에 대해 벡터
연산 한 번이면 되고(부분 구간만 잘라 계산해도 이득이 없음), 503종목×~2500봉
규모에서 병목이 되지 않는다. 실제 시간이 걸리는 부분은 네트워크 수집(캐시 미스)
쪽이라 `--rest-every`/`--rest-seconds`로 페이싱한다.

실행:
    python build_features.py --timeframe 1d                # 전체
    python build_features.py --timeframe 1d --limit 20      # 소규모 확인
    python build_features.py --timeframe 1d --rest-every 150 --rest-seconds 420
"""

from __future__ import annotations

import argparse
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace
from pathlib import Path

import pandas as pd

from build_events import TF_SETTINGS
from config import DATA_CONFIG, ICHIMOKU_CONFIG, RSI_CONFIG
from data_fetch import fetch_price_data_cached
from features.calendar import add_calendar_features
from features.technical import compute_ichimoku_raw, compute_rsi, ichimoku_features
from universe import load_sp500_universe

RESULTS_DIR = Path(__file__).parent / "results"
CACHE_MAX_AGE_HOURS = 24 * 365  # build_events.py와 동일 — 캐시 키를 강제로 재사용


def build_one(args: tuple) -> tuple[str, pd.DataFrame | None, str | None]:
    """종목 하나의 피처 시계열을 만든다. ProcessPoolExecutor에 넘기려고 최상위 함수로 둠."""
    ticker, timeframe = args
    period = TF_SETTINGS[timeframe]["period"]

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

        out = pd.DataFrame({
            "ticker": ticker,
            "bar_idx": range(len(df)),
            "date": df.index,
            f"rsi_{RSI_CONFIG.period}": rsi.to_numpy(),
        })
        out = pd.concat(
            [out.reset_index(drop=True), ichi_feat.reset_index(drop=True),
             cal.reset_index(drop=True)],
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
                   help="N종목 처리할 때마다 쉰다 (0이면 쉬지 않음)")
    p.add_argument("--rest-seconds", type=float, default=20.0,
                   help="--rest-every에 걸렸을 때 쉬는 시간(초)")
    args = p.parse_args()

    uni = load_sp500_universe(prefer_cache=True)
    tickers = uni["ticker"].tolist()
    if args.limit:
        tickers = tickers[: args.limit]

    print(f"{len(tickers)}종목 × {args.timeframe} 피처(RSI/일목/캘린더) 계산")

    t0 = time.time()
    all_frames: list[pd.DataFrame] = []
    failures: list[tuple[str, str]] = []
    payload = [(t, args.timeframe) for t in tickers]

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
    out = RESULTS_DIR / f"features_{args.timeframe}.parquet"
    df.to_parquet(out, index=False)

    print(f"\n완료 ({(time.time()-t0)/60:.1f}분): {len(df):,}행 → {out}")
    print(f"실패 {len(failures)}건")
    for t, reason in failures[:10]:
        print(f"  {t}: {reason}")

    rsi_col = f"rsi_{RSI_CONFIG.period}"
    print(f"\n[NaN율] {rsi_col}: {df[rsi_col].isna().mean()*100:.2f}%  "
          f"cloud_top: {df['cloud_top'].isna().mean()*100:.2f}%")


if __name__ == "__main__":
    main()
