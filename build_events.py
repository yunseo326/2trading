"""
build_events.py
===============
이탈 이벤트 테이블을 만든다. 이후 모든 분석(선행 지표, 전략 결합)이 이 위에서 돈다.

만들어지는 것
    results/events_1d.parquet    일봉 채널 이탈(롤링 적합) + trendline break
    results/events_1mo.parquet   월봉 채널 이탈(롤링 / static 둘 다)

일봉이 본선이고 월봉은 장기 관점 병행용이다. static 모드는 **룩어헤드가 있어서**
예측 분석에 쓰면 안 되고, 기존 아티팩트와의 연속성 확인용으로만 같이 저장한다
(`fit_mode` 컬럼으로 구분).

실행:
    python build_events.py --timeframe 1d              # 전체
    python build_events.py --timeframe 1d --limit 20   # 소규모 확인
    python build_events.py --timeframe 1mo
"""

from __future__ import annotations

import argparse
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace
from pathlib import Path

import pandas as pd

from config import DATA_CONFIG, ML_REGRESSION_CONFIG
from data_fetch import fetch_price_data_cached
from events.channel import build_series_from_ohlcv, scan_channel_events
from events.labels import EVENT_COLUMNS
from events.trendline import scan_trendline_events
from universe import load_sp500_universe

RESULTS_DIR = Path(__file__).parent / "results"
CACHE_MAX_AGE_HOURS = 24 * 365

# 타임프레임별 설정. 롤링 창과 재적합 주기는 "그 타임프레임에서 추세 하나를
# 담을 만한 길이"로 잡았다 — 일봉 250봉 ≈ 1년, 월봉 60봉 = 5년.
TF_SETTINGS = {
    "1d": {
        "period": "10y",
        "window": 250,
        "refit_every": 21,      # 약 1개월마다 재적합
        "horizon": 60,          # 결과 관찰 60거래일 ≈ 3개월
        "fwd_bars": (5, 10, 20, 60),
        "ext_pct": 10.0,
        "with_trendline": True,
    },
    "1mo": {
        "period": "20y",
        "window": 60,
        "refit_every": 3,       # 분기마다 재적합
        "horizon": 12,          # 12개월 — 아티팩트 기본값과 동일
        "fwd_bars": (1, 3, 6, 12),
        "ext_pct": 10.0,
        "with_trendline": False,  # 월봉 피벗은 표본이 너무 적다
    },
}


def build_one(args: tuple) -> tuple[str, list[dict], str | None]:
    """종목 하나의 이벤트를 만든다. ProcessPoolExecutor에 넘기려고 최상위 함수로 둠."""
    ticker, timeframe, fit_modes = args
    cfg = TF_SETTINGS[timeframe]
    rows: list[dict] = []

    try:
        data_cfg = replace(DATA_CONFIG, ticker=ticker,
                           interval=timeframe, period=cfg["period"])
        df = fetch_price_data_cached(data_cfg, max_age_hours=CACHE_MAX_AGE_HOURS)
    except Exception as e:
        return ticker, [], f"data_fetch: {type(e).__name__}: {e}"

    for mode in fit_modes:
        try:
            s = build_series_from_ohlcv(
                ticker, df, timeframe, fit_mode=mode,
                ml_cfg=ML_REGRESSION_CONFIG,
                window=cfg["window"], refit_every=cfg["refit_every"],
            )
            if s is None:
                continue
            rows.extend(scan_channel_events(
                s, cfg["horizon"], cfg["ext_pct"], cfg["fwd_bars"]
            ))
        except Exception as e:
            return ticker, rows, f"channel[{mode}]: {type(e).__name__}: {e}"

    if cfg["with_trendline"]:
        try:
            rows.extend(scan_trendline_events(
                ticker, df, timeframe,
                cfg["horizon"], cfg["ext_pct"], cfg["fwd_bars"],
            ))
        except Exception as e:
            return ticker, rows, f"trendline: {type(e).__name__}: {e}"

    return ticker, rows, None


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--timeframe", default="1d", choices=list(TF_SETTINGS))
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--workers", type=int, default=8)
    p.add_argument("--fit-modes", default="rolling,static",
                   help="쉼표 구분. 기본은 둘 다 (static은 룩어헤드 있음, 비교용)")
    args = p.parse_args()

    fit_modes = tuple(m.strip() for m in args.fit_modes.split(",") if m.strip())
    cfg = TF_SETTINGS[args.timeframe]

    uni = load_sp500_universe(prefer_cache=True)
    meta = uni.set_index("ticker")[["name", "sector"]].to_dict("index")
    tickers = uni["ticker"].tolist()
    if args.limit:
        tickers = tickers[: args.limit]

    print(f"{len(tickers)}종목 × {args.timeframe} "
          f"(창 {cfg['window']}봉 / {cfg['refit_every']}봉마다 재적합 / "
          f"관찰 {cfg['horizon']}봉), 적합모드={fit_modes}")

    t0 = time.time()
    all_rows: list[dict] = []
    failures: list[tuple[str, str]] = []
    payload = [(t, args.timeframe, fit_modes) for t in tickers]

    with ProcessPoolExecutor(max_workers=args.workers) as ex:
        futures = {ex.submit(build_one, a): a[0] for a in payload}
        for i, fut in enumerate(as_completed(futures), 1):
            ticker, rows, err = fut.result()
            all_rows.extend(rows)
            if err:
                failures.append((ticker, err))
            if i % 50 == 0 or i == len(tickers):
                el = time.time() - t0
                eta = (len(tickers) - i) / (i / el) if i else 0
                print(f"  [{i}/{len(tickers)}] 이벤트 {len(all_rows):,}건  "
                      f"경과 {el/60:.1f}분  ETA {eta/60:.1f}분", flush=True)

    if not all_rows:
        print("이벤트가 하나도 없습니다. 설정을 확인하세요.")
        return

    df = pd.DataFrame(all_rows)
    df["name"] = df["ticker"].map(lambda t: meta.get(t, {}).get("name", ""))
    df["sector"] = df["ticker"].map(lambda t: meta.get(t, {}).get("sector", ""))
    fwd_cols = [f"fwd_ret_{h}" for h in cfg["fwd_bars"]]
    df = df[EVENT_COLUMNS + fwd_cols + ["name", "sector"]]
    df = df.sort_values(["ticker", "date", "channel", "mult"]).reset_index(drop=True)

    RESULTS_DIR.mkdir(exist_ok=True)
    out = RESULTS_DIR / f"events_{args.timeframe}.parquet"
    df.to_parquet(out, index=False)

    print(f"\n완료 ({(time.time()-t0)/60:.1f}분): {len(df):,}건 → {out}")
    print(f"실패 {len(failures)}건")
    for t, reason in failures[:10]:
        print(f"  {t}: {reason}")

    print("\n[적합모드 × 결과 분포]")
    print(pd.crosstab(df["fit_mode"], df["outcome"], normalize="index")
            .mul(100).round(1).to_string())
    print("\n[소스별 건수]")
    print(df.groupby(["source", "fit_mode"]).size().to_string())


if __name__ == "__main__":
    main()
