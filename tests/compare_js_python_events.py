"""
compare_js_python_events.py
===========================
JS 원본(`artifact/sp500_screener.html`)과 Python 포팅본(`events/channel.py`)의
이탈 이벤트를 1:1로 대조한다.

두 층을 따로 본다.

  1층 (스캐너)  JSON에 이미 들어 있는 slope/intercept/rmse를 양쪽에 똑같이 먹여
                이벤트 검출·분류 로직만 비교한다. 여기가 어긋나면 포팅 버그다.
  2층 (적합)    Python이 parquet에서 직접 RANSAC을 다시 돌린 결과가 JSON의
                slope/intercept/rmse와 얼마나 맞는지 본다. RANSAC은 난수를 쓰고
                JS는 별도 구현이라 완전 일치는 기대하지 않는다.

실행:
    node tests/dump_js_events.js window results/js_events_window.json
    python tests/compare_js_python_events.py
"""

from __future__ import annotations

import json
import sys
from collections import defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from events.channel import (  # noqa: E402
    FULL_ATR_LENGTH,
    ChannelSeries,
    log_true_range,
    scan_channel_events,
    window_average_atr,
)

ROOT = Path(__file__).resolve().parent.parent
CHART_JSON = ROOT / "results" / "sp500_chart_data_full.json"
JS_EVENTS = ROOT / "results" / "js_events_window.json"

HORIZON = 12
EXT_PCT = 10.0
FWD_BARS = (1, 3, 6, 12)

# 부동소수 비교 허용오차. JS는 float64, Python도 float64지만 연산 순서가 달라
# 마지막 자리에서 갈릴 수 있다.
ATOL = 1e-6
RTOL = 1e-9


def build_series_from_chart_json(ticker: str, d: dict) -> ChannelSeries | None:
    """JS의 buildSeriesForTicker(ticker, "window")와 동일한 시계열을 만든다."""
    close = np.asarray(d["c"], dtype=float)
    n = len(close)
    trend_log = d["slope"] * np.arange(n, dtype=float) + d["intercept"]

    tr = log_true_range(
        np.asarray(d["h"], dtype=float),
        np.asarray(d["l"], dtype=float),
        close,
    )
    atr_value = window_average_atr(tr, FULL_ATR_LENGTH)

    return ChannelSeries(
        ticker=ticker,
        dates=pd.to_datetime(d["dates"]),
        close=close,
        trend_log=trend_log,
        rmse=np.full(n, d["rmse"]),
        atr=np.full(n, atr_value),
        timeframe="1mo",
        fit_mode="static",
    )


def key_of(e: dict, date_str: str) -> tuple:
    return (e["ticker"], e["channel"], round(float(e["mult"]), 1), e["side"], date_str)


def main() -> int:
    if not JS_EVENTS.is_file():
        print(f"JS 이벤트 덤프가 없습니다: {JS_EVENTS}\n"
              f"먼저 `cd tests && node dump_js_events.js window "
              f"../results/js_events_window.json` 를 실행하세요.")
        return 2

    chart = json.loads(CHART_JSON.read_text())
    js_events = json.loads(JS_EVENTS.read_text())
    print(f"JS 이벤트 {len(js_events):,}건, 종목 {len(chart)}개 로드")

    # ── Python 쪽 이벤트 생성 ──
    py_events = []
    for ticker, d in chart.items():
        s = build_series_from_chart_json(ticker, d)
        if s is None:
            continue
        py_events.extend(scan_channel_events(s, HORIZON, EXT_PCT, FWD_BARS))
    print(f"Python 이벤트 {len(py_events):,}건")

    # ── 1층: 키 집합 비교 ──
    js_by_key = {key_of(e, e["date"]): e for e in js_events}
    py_by_key = {
        key_of(e, e["date"].strftime("%Y-%m")): e for e in py_events
    }

    only_js = set(js_by_key) - set(py_by_key)
    only_py = set(py_by_key) - set(js_by_key)
    common = set(js_by_key) & set(py_by_key)

    print(f"\n[키 대조] 공통 {len(common):,} / JS에만 {len(only_js):,} / Python에만 {len(only_py):,}")
    for k in list(only_js)[:5]:
        print("  JS에만:", k)
    for k in list(only_py)[:5]:
        print("  PY에만:", k)

    # ── 값 비교 ──
    numeric_pairs = [
        ("close", "close"),
        ("trendPrice", "trend_price"),
        ("bandEdge", "band_edge"),
        ("devPct", "dev_pct"),
        ("mfePct", "mfe_pct"),
        ("maePct", "mae_pct"),
        ("fwd1", "fwd_ret_1"),
        ("fwd3", "fwd_ret_3"),
        ("fwd6", "fwd_ret_6"),
        ("fwd12", "fwd_ret_12"),
    ]
    max_diff = defaultdict(float)
    mismatch_count = defaultdict(int)
    outcome_mismatch = 0
    reversion_mismatch = 0

    for k in common:
        a, b = js_by_key[k], py_by_key[k]
        if a["outcome"] != b["outcome"]:
            outcome_mismatch += 1
        ja = a["monthsToReversion"]
        pb = b["bars_to_reversion"]
        if (ja is None) != (pb is None) or (ja is not None and ja != pb):
            reversion_mismatch += 1
        for jk, pk in numeric_pairs:
            jv, pv = a[jk], b[pk]
            if jv is None and (pv is None or (isinstance(pv, float) and np.isnan(pv))):
                continue
            if jv is None or pv is None or (isinstance(pv, float) and np.isnan(pv)):
                mismatch_count[jk] += 1
                continue
            d = abs(float(jv) - float(pv))
            max_diff[jk] = max(max_diff[jk], d)
            if d > ATOL + RTOL * abs(float(jv)):
                mismatch_count[jk] += 1

    print(f"\n[분류 대조] outcome 불일치 {outcome_mismatch:,}건, "
          f"복귀바수 불일치 {reversion_mismatch:,}건")
    print("\n[수치 대조] 필드별 최대 절대오차 / 허용오차 초과 건수")
    for jk, _ in numeric_pairs:
        print(f"  {jk:<12} max_diff={max_diff[jk]:.3e}  초과={mismatch_count[jk]:,}")

    ok = (
        not only_js
        and not only_py
        and outcome_mismatch == 0
        and reversion_mismatch == 0
        and all(v == 0 for v in mismatch_count.values())
    )
    print("\n" + ("✅ 완전 일치 — 포팅 정확" if ok else "❌ 불일치 있음"))
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
