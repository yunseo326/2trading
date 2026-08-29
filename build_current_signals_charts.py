"""
build_current_signals_charts.py
=================================
`screen_current_signals.py`가 만든 CSV에 등장하는 종목들에 대해, 차트용 축소
시계열(JSON)을 만든다. 리포트 페이지가 행을 클릭했을 때 지연 로딩(fetch)으로
가져다 쓴다 — 메인 HTML에 다 박아넣으면 파일이 너무 커지는 걸 피하려는 목적.

캐시된 가격(`cache/prices/`)과 방금 계산한 롤링 채널 계수를 재사용하므로
네트워크 호출이 없다. 각 종목당 최근 N봉만 잘라서 저장한다(전체 10년치는
필요 없음 — 채널 창 250봉 + 최근 문맥 정도면 충분).

결과: <public_repo>/data/current_signals/<ticker>.json (1개당 ticker)
      dates, close, trend, rmse, atr 5개 배열(로그공간 trend/rmse/atr는
      프론트에서 mult별 밴드를 즉석 계산하게 그대로 둔다)

실행:
    python build_current_signals_charts.py
"""

from __future__ import annotations

import json
import sys
from dataclasses import replace
from pathlib import Path

sys.stdout.reconfigure(encoding="utf-8", errors="replace")

import numpy as np
import pandas as pd

from config import DATA_CONFIG, ML_REGRESSION_CONFIG
from data_fetch import fetch_price_data_cached
from events.channel import build_series_from_ohlcv

RESULTS_DIR = Path(__file__).parent / "results"
PUBLIC_REPO = Path.home() / "breakout-report"
OUT_DIR = PUBLIC_REPO / "data" / "current_signals"
PRICE_PERIOD = "10y"
WINDOW = 250
REFIT_EVERY = 21
LOOKBACK_BARS = 400  # 채널 창(250봉) + 최근 문맥 여유


def latest_csv() -> Path:
    candidates = sorted(RESULTS_DIR.glob("screen_current_*.csv"))
    candidates = [c for c in candidates if not c.stem.endswith("_exceptions")]
    if not candidates:
        raise SystemExit("results/screen_current_*.csv가 없습니다. screen_current_signals.py를 먼저 실행하세요.")
    return candidates[-1]


def export_one(ticker: str) -> bool:
    data_cfg = replace(DATA_CONFIG, ticker=ticker, interval="1d", period=PRICE_PERIOD)
    df = fetch_price_data_cached(data_cfg)  # 캐시 재사용 (screen_current_signals.py가 이미 새로 받아둠)
    s = build_series_from_ohlcv(
        ticker, df, "1d", fit_mode="rolling",
        ml_cfg=ML_REGRESSION_CONFIG, window=WINDOW, refit_every=REFIT_EVERY,
    )
    if s is None:
        return False

    tail = slice(max(0, s.n - LOOKBACK_BARS), s.n)
    payload = {
        "ticker": ticker,
        "dates": [d.date().isoformat() for d in s.dates[tail]],
        "close": [round(float(x), 4) for x in s.close[tail]],
        "trend_log": [round(float(x), 6) if not np.isnan(x) else None for x in s.trend_log[tail]],
        "rmse": [round(float(x), 6) if not np.isnan(x) else None for x in s.rmse[tail]],
        "atr": [round(float(x), 6) if not np.isnan(x) else None for x in s.atr[tail]],
    }
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUT_DIR / f"{ticker}.json").write_text(
        json.dumps(payload, separators=(",", ":")), encoding="utf-8"
    )
    return True


def main() -> None:
    csv_path = latest_csv()
    tickers = sorted(pd.read_csv(csv_path)["ticker"].unique().tolist())
    print(f"차트 데이터 생성 대상: {len(tickers)}종목 (소스: {csv_path.name})")

    ok, fail = 0, []
    for i, t in enumerate(tickers, 1):
        try:
            if export_one(t):
                ok += 1
            else:
                fail.append((t, "series_none"))
        except Exception as e:
            fail.append((t, f"{type(e).__name__}: {e}"))
        if i % 100 == 0 or i == len(tickers):
            print(f"  [{i}/{len(tickers)}] 성공 {ok}, 실패 {len(fail)}")

    print(f"\n완료: {ok}개 저장 → {OUT_DIR}")
    if fail:
        print(f"실패 {len(fail)}건:")
        for t, reason in fail[:10]:
            print(f"  {t}: {reason}")

    total_kb = sum(f.stat().st_size for f in OUT_DIR.glob("*.json")) / 1024
    print(f"총 용량: {total_kb:.0f}KB")


if __name__ == "__main__":
    main()
