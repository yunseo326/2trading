"""
features/fundamentals.py
=========================
실적발표 근접도 — 가장 최근 실적발표일로부터 며칠 지났는지.

`universe.py`/`market_cap.py`와 같은 날짜별 캐시 스냅샷 패턴(Pattern B)을 따른다.
실적발표일은 분기 단위로만 바뀌므로 가격 캐시보다 훨씬 긴 유효기간(기본 7일)을 쓴다.

**미래 실적발표일은 절대 보지 않는다** — `days_since_earnings()`는 그 봉 날짜
"이전"의 가장 최근 실적발표일만 찾는다. 다음 실적발표 예정일까지의 거리는
(예정일은 사전 공지되긴 하지만 데이터 정합성이 불확실해) 이번 범위에 넣지 않았다.
"""

from __future__ import annotations

import json
import os
from datetime import date
from pathlib import Path

import numpy as np
import pandas as pd
import yfinance as yf

CACHE_DIR = Path(__file__).parent.parent / "cache" / "earnings"


def _cache_path_for(day: str) -> Path:
    return CACHE_DIR / f"earnings_{day}.json"


def _latest_cache_snapshot() -> Path | None:
    if not CACHE_DIR.is_dir():
        return None
    files = sorted(CACHE_DIR.glob("earnings_*.json"))
    return files[-1] if files else None


def fetch_earnings_dates(ticker: str, limit: int = 40) -> list[str]:
    """과거 실적발표일 목록(ISO 날짜 문자열)을 가져온다. 실패/데이터 없음이면 빈 리스트."""
    try:
        df = yf.Ticker(ticker).get_earnings_dates(limit=limit)
    except Exception:
        return []
    if df is None or df.empty:
        return []
    return sorted({d.date().isoformat() for d in df.index})


def load_earnings_dates(
    tickers: list[str], max_age_days: int = 7,
    rest_every: int = 0, rest_seconds: float = 20.0,
) -> dict[str, list[str]]:
    """캐시가 신선하고(`max_age_days` 이내) 요청 티커를 전부 포함하면 그대로 쓴다.
    아니면 전체를 새로 받아 새 스냅샷으로 저장한다 (`rest_every`로 페이싱 가능)."""
    snap = _latest_cache_snapshot()
    previous_cache: dict[str, list[str]] | None = None
    reuse_partial = False
    if snap is not None:
        day = snap.stem.replace("earnings_", "")
        age_days = (date.today() - date.fromisoformat(day)).days
        cached = json.loads(snap.read_text(encoding="utf-8"))
        previous_cache = cached
        if age_days <= max_age_days and set(tickers).issubset(cached.keys()):
            print(f"[earnings] 캐시 사용 ({snap.name}, {age_days}일 전)")
            return cached
        reuse_partial = age_days <= max_age_days

    result: dict[str, list[str]] = {t:previous_cache[t] for t in tickers if t in previous_cache} if reuse_partial else {}
    for i, t in enumerate(tickers):
        if t in result:
            continue
        result[t] = fetch_earnings_dates(t)
        if (i + 1) % 50 == 0 or (i + 1) == len(tickers):
            print(f"  [실적발표일] {i+1}/{len(tickers)}")
        if rest_every and (i + 1) % rest_every == 0 and (i + 1) < len(tickers):
            import time
            print(f"  … {rest_seconds:.0f}초 휴식")
            time.sleep(rest_seconds)

    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    valid_count = sum(bool(result.get(t)) for t in tickers)
    previous_valid = sum(bool(previous_cache.get(t)) for t in tickers) if previous_cache else 0
    minimum_valid = max(len(tickers) // 2, int(previous_valid * 0.8))
    if valid_count < minimum_valid:
        raise RuntimeError(
            f"earnings snapshot rejected: valid={valid_count}/{len(tickers)}, "
            f"previous_valid={previous_valid}, required={minimum_valid}"
        )
    target = _cache_path_for(date.today().isoformat())
    tmp = target.with_name(target.name + ".tmp")
    tmp.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    os.replace(tmp, target)
    return result


def days_since_earnings(dates_index, earnings_dates: list[str]) -> np.ndarray:
    """각 봉 날짜 기준 '그날 또는 그 이전' 가장 최근 실적발표일로부터 지난 일수.
    이력이 아직 없으면 NaN. `searchsorted`로 봉마다 이분탐색 — 벡터화."""
    n = len(dates_index)
    if not earnings_dates:
        return np.full(n, np.nan)

    edates = pd.to_datetime(sorted(earnings_dates))
    if getattr(edates, "tz", None) is not None:
        edates = edates.tz_localize(None)
    bar_dates = pd.to_datetime(dates_index)
    if getattr(bar_dates, "tz", None) is not None:
        bar_dates = bar_dates.tz_localize(None)

    pos = np.searchsorted(edates.values, bar_dates.values, side="right") - 1
    out = np.full(n, np.nan)
    valid = pos >= 0
    out[valid] = (bar_dates.values[valid] - edates.values[pos[valid]]) / np.timedelta64(1, "D")
    return out
