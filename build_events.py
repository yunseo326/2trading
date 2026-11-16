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
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor, as_completed
from dataclasses import replace
from pathlib import Path

# Windows 콘솔 기본 코드페이지(cp949)는 em-dash(—) 같은 문자를 인코딩 못 해서
# 출력이 파일로 리다이렉트될 때 UnicodeEncodeError로 크래시한다. UTF-8을 강제.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import json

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
        # 이미 받아둔 `*_1mo_max.parquet`(최대 776개월)를 그대로 쓴다.
        # 20y로 두면 캐시가 없어 503종목을 다시 받아야 하는데, max 쪽이
        # 히스토리도 더 길고 네트워크 호출도 0이다.
        "period": "max",
        "window": 60,
        "refit_every": 3,       # 분기마다 재적합
        "horizon": 12,          # 12개월 — 아티팩트 기본값과 동일
        "fwd_bars": (1, 3, 6, 12),
        "ext_pct": 10.0,
        "with_trendline": False,  # 월봉 피벗은 표본이 너무 적다
    },
}


# ─────────────────────────────────────────────────────────────
# 체크포인트 — 그리드 실험처럼 조합 하나가 몇 시간씩 걸릴 때, 중간에 프로세스가
# (절전/재시작 등 외부 요인으로) 죽어도 처리한 종목을 잃지 않게 한다.
# 원래는 마지막에 딱 한 번만 파일을 썼는데, 실전에서 조합 하나가 끝나기 전에
# 몇 번이나 죽는 걸 보고 추가함 — 죽으면 그 조합을 처음부터 다시 돌아야 해서
# 사실상 영영 못 끝날 수 있었다.
# ─────────────────────────────────────────────────────────────
def _checkpoint_paths(out: Path) -> tuple[Path, Path]:
    return (
        out.with_name(out.stem + ".ckpt_rows.parquet"),
        out.with_name(out.stem + ".ckpt_meta.json"),
    )


def _load_checkpoint(out: Path) -> tuple[list[dict], list[tuple[str, str]], set[str]]:
    rows_path, meta_path = _checkpoint_paths(out)
    if not meta_path.exists():
        return [], [], set()
    all_rows = pd.read_parquet(rows_path).to_dict("records") if rows_path.exists() else []
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    failures = [tuple(x) for x in meta.get("failures", [])]
    done_tickers = set(meta.get("done_tickers", []))
    return all_rows, failures, done_tickers


def _save_checkpoint(
    out: Path, all_rows: list[dict], failures: list[tuple[str, str]], done_tickers: set[str],
) -> None:
    rows_path, meta_path = _checkpoint_paths(out)
    if all_rows:
        pd.DataFrame(all_rows).to_parquet(rows_path, index=False)
    elif rows_path.exists():
        rows_path.unlink()
    meta_path.write_text(
        json.dumps({"failures": list(failures), "done_tickers": sorted(done_tickers)},
                   ensure_ascii=False),
        encoding="utf-8",
    )


def _clear_checkpoint(out: Path) -> None:
    rows_path, meta_path = _checkpoint_paths(out)
    rows_path.unlink(missing_ok=True)
    meta_path.unlink(missing_ok=True)


def build_one(args: tuple) -> tuple[str, list[dict], pd.Timestamp | None, str | None]:
    """종목 하나의 이벤트를 만든다. ProcessPoolExecutor에 넘기려고 최상위 함수로 둠."""
    ticker, timeframe, fit_modes, overrides, incremental_from, overlap_bars = args
    cfg = dict(TF_SETTINGS[timeframe])
    cfg.update(overrides)
    rows: list[dict] = []

    try:
        data_cfg = replace(DATA_CONFIG, ticker=ticker,
                           interval=timeframe, period=cfg["period"])
        df = fetch_price_data_cached(data_cfg, max_age_hours=CACHE_MAX_AGE_HOURS)
    except Exception as e:
        return ticker, [], None, f"data_fetch: {type(e).__name__}: {e}"

    refresh_idx = 0
    cutoff_date: pd.Timestamp | None = None
    if incremental_from is not None:
        normalized = pd.DatetimeIndex(df.index).tz_localize(None).normalize()
        prior = normalized.get_indexer([pd.Timestamp(incremental_from)], method="pad")[0]
        if prior < 0:
            refresh_idx = 0  # 기준일 뒤에 상장된 신규 종목은 해당 종목만 전체 계산
        else:
            refresh_idx = max(1, int(prior) - int(overlap_bars) + 1)
        cutoff_date = pd.Timestamp(normalized[refresh_idx])

    for mode in fit_modes:
        try:
            s = build_series_from_ohlcv(
                ticker, df, timeframe, fit_mode=mode,
                ml_cfg=ML_REGRESSION_CONFIG,
                window=cfg["window"], refit_every=cfg["refit_every"],
                start_idx=max(0, refresh_idx - 1) if incremental_from is not None else None,
            )
            if s is None:
                continue
            rows.extend(scan_channel_events(
                s, cfg["horizon"], cfg["ext_pct"], cfg["fwd_bars"],
                start_idx=refresh_idx if incremental_from is not None else None,
            ))
        except Exception as e:
            return ticker, rows, cutoff_date, f"channel[{mode}]: {type(e).__name__}: {e}"

    if cfg["with_trendline"]:
        try:
            rows.extend(scan_trendline_events(
                ticker, df, timeframe,
                cfg["horizon"], cfg["ext_pct"], cfg["fwd_bars"],
            ))
            if cutoff_date is not None:
                rows = [r for r in rows if pd.Timestamp(r["date"]) >= cutoff_date]
        except Exception as e:
            return ticker, rows, cutoff_date, f"trendline: {type(e).__name__}: {e}"

    return ticker, rows, cutoff_date, None


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--timeframe", default="1d", choices=list(TF_SETTINGS))
    p.add_argument("--limit", type=int, default=None)
    p.add_argument("--workers", type=int, default=3,
                   help="병렬 워커 수. 이 WSL 환경은 RAM이 3.8GB뿐이고 워커 하나가 "
                        "pandas+sklearn 적재로 최대 ~225MB를 쓴다(실측). 8워커로 돌렸다가 "
                        "메모리 고갈로 WSL이 20분새 6번 재부팅된 적이 있다 "
                        "(커널이 panic=-1이라 패닉 시 무한 재부팅됨). 기본을 3으로 낮춰서 "
                        "워커만으로 최대 ~700MB, OS·다른 프로세스 몫을 남겨둔다.")
    p.add_argument("--rest-every", type=int, default=0,
                   help="N종목 처리할 때마다 쉰다 (0이면 쉬지 않음)")
    p.add_argument("--rest-seconds", type=float, default=20.0,
                   help="--rest-every에 걸렸을 때 쉬는 시간(초)")
    p.add_argument("--fit-modes", default="rolling,static",
                   help="쉼표 구분. 기본은 둘 다 (static은 룩어헤드 있음, 비교용)")
    p.add_argument("--window-years", type=float, default=None,
                   help="롤링 채널 창 길이(년). 지정하면 TF_SETTINGS 기본 window를 덮어씀 "
                        "(250봉/년 환산, 창×재적합주기 강건성 실험용)")
    p.add_argument("--refit-months", type=float, default=None,
                   help="재적합 주기(개월). 지정하면 TF_SETTINGS 기본 refit_every를 덮어씀 "
                        "(21봉/개월 환산)")
    p.add_argument("--price-period", default=None,
                   help="가격 데이터 조회 기간(yfinance period). 지정하면 TF_SETTINGS 기본을 "
                        "덮어씀 — 창이 길면(예: 7년) 그만큼 더 긴 기간이 필요")
    p.add_argument("--out-suffix", default="",
                   help="결과 파일명에 붙일 접미사 (예: 'w750_r63' → events_1d_w750_r63.parquet). "
                        "그리드 실험처럼 기본 events_1d.parquet을 덮어쓰면 안 될 때 지정")
    p.add_argument("--skip-trendline", action="store_true",
                   help="추세선 이벤트는 window/refit_every와 무관하게 항상 같은 결과라 "
                        "그리드 실험에서 중복 계산을 피하려면 켠다")
    p.add_argument("--incremental-from", default=None,
                   help="기존 결과를 보존하고 이 마지막 성공 거래일 주변만 갱신 (YYYY-MM-DD)")
    p.add_argument("--overlap-bars", type=int, default=61,
                   help="증분 모드에서 다시 계산할 기존 거래 봉 수 (기본 61)")
    args = p.parse_args()

    fit_modes = tuple(m.strip() for m in args.fit_modes.split(",") if m.strip())
    cfg = dict(TF_SETTINGS[args.timeframe])

    overrides: dict = {}
    if args.window_years is not None:
        overrides["window"] = round(args.window_years * 250)
    if args.refit_months is not None:
        overrides["refit_every"] = round(args.refit_months * 21)
    if args.price_period is not None:
        overrides["period"] = args.price_period
    if args.skip_trendline:
        overrides["with_trendline"] = False
    cfg.update(overrides)

    uni = load_sp500_universe(prefer_cache=True)
    meta = uni.set_index("ticker")[["name", "sector"]].to_dict("index")
    tickers = uni["ticker"].tolist()
    if args.limit:
        tickers = tickers[: args.limit]

    RESULTS_DIR.mkdir(exist_ok=True)
    suffix = f"_{args.out_suffix}" if args.out_suffix else ""
    out = RESULTS_DIR / f"events_{args.timeframe}{suffix}.parquet"

    incremental_from = pd.Timestamp(args.incremental_from).normalize() if args.incremental_from else None
    existing = None
    if incremental_from is not None:
        if not out.exists():
            raise SystemExit(f"Incremental output does not exist: {out}")
        existing = pd.read_parquet(out)
        all_rows, failures, done_tickers = [], [], set()
    else:
        all_rows, failures, done_tickers = _load_checkpoint(out)
    remaining = [t for t in tickers if t not in done_tickers]
    if done_tickers:
        print(f"[체크포인트] 이전 실행에서 {len(done_tickers)}종목 처리됨 — "
              f"{len(remaining)}종목부터 이어감")

    print(f"{len(tickers)}종목 × {args.timeframe} "
          f"(창 {cfg['window']}봉 / {cfg['refit_every']}봉마다 재적합 / "
          f"가격기간 {cfg['period']} / 관찰 {cfg['horizon']}봉), 적합모드={fit_modes}")

    if not remaining:
        print("모든 종목이 이미 체크포인트에 처리돼 있습니다 — 바로 결과 파일을 씁니다.")

    t0 = time.time()
    done = len(done_tickers)
    payload = [
        (t, args.timeframe, fit_modes, overrides, incremental_from, args.overlap_bars)
        for t in remaining
    ]
    refresh_cutoffs: dict[str, pd.Timestamp] = {}

    # 휴식을 실제로 효과 있게 하려면 작업을 한 번에 다 제출하면 안 된다.
    # 전부 제출해두고 소비 루프만 재우면 워커는 계속 큐를 비우며 돌아간다.
    # 배치 단위로 제출 → 그 배치가 끝날 때까지 대기 → 쉬는 동안 큐가 비어
    # CPU가 실제로 논다.
    chunk = args.rest_every if args.rest_every > 0 else max(len(payload), 1)

    if payload:
        with ProcessPoolExecutor(max_workers=args.workers) as ex:
            for start in range(0, len(payload), chunk):
                batch = payload[start : start + chunk]
                futures = [ex.submit(build_one, a) for a in batch]

                for fut in as_completed(futures):
                    ticker, rows, cutoff_date, err = fut.result()
                    all_rows.extend(rows)
                    if cutoff_date is not None:
                        refresh_cutoffs[ticker] = cutoff_date
                    done_tickers.add(ticker)
                    if err:
                        failures.append((ticker, err))
                    done += 1
                    if done % 50 == 0 or done == len(tickers):
                        el = time.time() - t0
                        eta = (len(tickers) - done) / (done / el) if done else 0
                        print(f"  [{done}/{len(tickers)}] 이벤트 {len(all_rows):,}건  "
                              f"경과 {el/60:.1f}분  ETA {eta/60:.1f}분", flush=True)
                        if incremental_from is None:
                            _save_checkpoint(out, all_rows, failures, done_tickers)

                if args.rest_every > 0 and start + chunk < len(payload):
                    if incremental_from is None:
                        _save_checkpoint(out, all_rows, failures, done_tickers)
                    print(f"  … {args.rest_seconds:.0f}초 휴식", flush=True)
                    time.sleep(args.rest_seconds)

    if not all_rows and existing is None:
        print("이벤트가 하나도 없습니다. 설정을 확인하세요.")
        return

    if failures and incremental_from is not None:
        preview = "; ".join(f"{t}: {reason}" for t, reason in failures[:5])
        raise SystemExit(f"Incremental event build failed; existing output preserved. {preview}")

    fresh_df = pd.DataFrame(all_rows)
    if existing is not None:
        keep = pd.Series(True, index=existing.index)
        existing_dates = pd.to_datetime(existing["date"]).dt.tz_localize(None)
        for ticker, cutoff in refresh_cutoffs.items():
            keep &= ~((existing["ticker"] == ticker) & (existing_dates >= cutoff))
        df = pd.concat([existing.loc[keep], fresh_df], ignore_index=True)
    else:
        df = fresh_df
    df["name"] = df["ticker"].map(lambda t: meta.get(t, {}).get("name", ""))
    df["sector"] = df["ticker"].map(lambda t: meta.get(t, {}).get("sector", ""))
    fwd_cols = [f"fwd_ret_{h}" for h in cfg["fwd_bars"]]
    df = df[EVENT_COLUMNS + fwd_cols + ["name", "sector"]]
    df = df.sort_values(["ticker", "date", "channel", "mult"]).reset_index(drop=True)
    event_key = ["ticker", "date", "timeframe", "source", "channel", "mult", "fit_mode", "side"]
    if df.duplicated(event_key).any():
        raise SystemExit("Event merge produced duplicate stable event keys")

    tmp_out = out.with_name(out.name + ".tmp")
    df.to_parquet(tmp_out, index=False)
    os.replace(tmp_out, out)
    if incremental_from is None:
        _clear_checkpoint(out)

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
