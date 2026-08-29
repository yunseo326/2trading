"""
screen_current_signals.py
==========================
"지금(오늘) 기준으로 어떤 종목이 RANSAC 채널을 벗어나 있는가"를 스크린한다.

`events/channel.py`의 롤링 채널(창 250봉/1개월마다 재적합, `build_events.py`의
1d 기본 설정과 동일)을 SP500 500종목에 대해 새로 적합시키고, **가장 마지막
바(오늘 또는 최근 거래일)**의 이탈 상태만 본다. `events_1d.parquet`에 이미 있는
과거 이벤트 테이블을 재사용하지 않는 이유: 그 테이블은 마지막 빌드 시점 기준이라
며칠 지나면 "지금"과 어긋난다 — 이 스크립트는 매번 최신 가격으로 다시 계산한다.

below/above 둘 다 포함한다(오늘 백테스트 결론: below=순수채널이 최선, above=
채널+익절(ATR×3.0)이 최선 — above 신호는 익절 규칙 병행 전제로 봐야 함).

상장폐지/데이터 부족/RANSAC 적합 실패 종목은 예외로 건너뛰고 실패 목록에만 남긴다
(claude.md 2-2번 지침과 동일).

결과: results/screen_current_<날짜>.csv
"""

from __future__ import annotations

import sys
from dataclasses import replace
from datetime import date
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

import numpy as np
import pandas as pd

from config import DATA_CONFIG, ML_REGRESSION_CONFIG
from data_fetch import fetch_price_data_cached
from events.channel import EVENT_CONFIGS, build_series_from_ohlcv
from universe import load_sp500_universe

RESULTS_DIR = Path(__file__).parent / "results"
PRICE_PERIOD = "10y"
WINDOW = 250
REFIT_EVERY = 21


def screen_one(ticker: str) -> list[dict]:
    data_cfg = replace(DATA_CONFIG, ticker=ticker, interval="1d", period=PRICE_PERIOD)
    df = fetch_price_data_cached(data_cfg)  # 기본 max_age_hours=20 -> 오래된 캐시는 새로 받음
    s = build_series_from_ohlcv(
        ticker, df, "1d", fit_mode="rolling",
        ml_cfg=ML_REGRESSION_CONFIG, window=WINDOW, refit_every=REFIT_EVERY,
    )
    if s is None:
        return []

    i = s.n - 1  # 가장 마지막 바 (오늘/최근 거래일)
    log_close = float(np.log(s.close[i]))
    rows: list[dict] = []

    for cfg in EVENT_CONFIGS:
        base = s.rmse[i] if cfg.channel == "rmse" else s.atr[i]
        if np.isnan(base) or base <= 0:
            continue
        half = base * cfg.mult
        dev = log_close - s.trend_log[i]
        if np.isnan(dev):
            continue

        if dev > half:
            side = "above"
        elif dev < -half:
            side = "below"
        else:
            continue

        trend_price = float(np.exp(s.trend_log[i]))
        band_edge = float(np.exp(s.trend_log[i] + (1 if side == "above" else -1) * half))
        dev_pct = (float(s.close[i]) / band_edge - 1.0) * 100.0 * (1 if side == "above" else -1)

        rows.append({
            "ticker": ticker,
            "side": side,
            "channel": cfg.channel,
            "mult": cfg.mult,
            "close": round(float(s.close[i]), 2),
            "trend_price": round(trend_price, 2),
            "band_edge": round(band_edge, 2),
            "dev_pct": round(dev_pct, 2),
            "as_of_date": s.dates[i].date().isoformat(),
        })

    return rows


def main() -> None:
    uni = load_sp500_universe(prefer_cache=True)
    meta = uni.set_index("ticker")[["name", "sector"]].to_dict("index")
    tickers = uni["ticker"].tolist()

    rows: list[dict] = []
    failures: list[tuple[str, str]] = []

    for i, ticker in enumerate(tickers, 1):
        try:
            rows.extend(screen_one(ticker))
        except Exception as e:
            failures.append((ticker, f"{type(e).__name__}: {e}"))
        if i % 50 == 0 or i == len(tickers):
            print(f"  [{i}/{len(tickers)}] 신호 {len(rows)}건, 실패 {len(failures)}건", flush=True)

    if not rows:
        print("현재 채널을 벗어난 종목이 하나도 없습니다.")
        return

    df = pd.DataFrame(rows)
    df["name"] = df["ticker"].map(lambda t: meta.get(t, {}).get("name", ""))
    df["sector"] = df["ticker"].map(lambda t: meta.get(t, {}).get("sector", ""))

    # 종목당 (channel, side) 조합에서 가장 강한 신호(mult가 큰 쪽)만 남긴다 —
    # mult=2.0이 뚫렸으면 1.5도 당연히 뚫린 상태라 중복이다.
    df["_strength_rank"] = df["mult"]
    strongest = (
        df.sort_values("_strength_rank", ascending=False)
        .drop_duplicates(subset=["ticker", "side", "channel"], keep="first")
        .drop(columns="_strength_rank")
    )

    RESULTS_DIR.mkdir(exist_ok=True)
    stamp = date.today().isoformat()
    out = RESULTS_DIR / f"screen_current_{stamp}.csv"
    strongest = strongest.sort_values(["side", "dev_pct"], ascending=[True, False])
    strongest.to_csv(out, index=False)

    print(f"\n완료: 신호(중복제거 전) {len(df)}건 -> 최강신호만 {len(strongest)}건, "
          f"{strongest['ticker'].nunique()}종목 -> {out}")
    print(f"실패 {len(failures)}건 (상장폐지/데이터부족/적합실패 등, claude.md 2-2 지침대로 예외 처리)")
    for t, reason in failures[:10]:
        print(f"  {t}: {reason}")

    print("\n[side x channel 별 종목 수]")
    print(strongest.groupby(["side", "channel"])["ticker"].nunique().to_string())

    failures_df = pd.DataFrame(failures, columns=["ticker", "reason"])
    failures_df.to_csv(RESULTS_DIR / f"screen_current_{stamp}_exceptions.csv", index=False)


if __name__ == "__main__":
    main()
