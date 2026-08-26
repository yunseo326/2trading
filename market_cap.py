"""
market_cap.py
===============
종목별 시가총액을 yfinance에서 가져와 날짜별로 캐싱합니다.
universe.py와 동일한 패턴(날짜별 스냅샷 캐시)을 씁니다.
"""

from __future__ import annotations

import json
from datetime import date
from pathlib import Path

import yfinance as yf

CACHE_DIR = Path(__file__).parent / "cache" / "market_cap"


def fetch_market_caps(
    tickers: list[str], rest_every: int = 0, rest_seconds: float = 20.0,
) -> dict[str, float]:
    """종목별 시가총액을 조회합니다. 실패한 종목은 건너뛰고 계속 진행합니다.
    `rest_every`로 N종목마다 쉬게 할 수 있습니다(0이면 안 쉼)."""
    out: dict[str, float] = {}
    for i, ticker in enumerate(tickers, 1):
        try:
            mcap = yf.Ticker(ticker).fast_info.market_cap
            if mcap:
                out[ticker] = float(mcap)
        except Exception as e:
            print(f"[경고] {ticker} 시가총액 조회 실패: {e}")
        if i % 50 == 0:
            print(f"  시가총액 조회 {i}/{len(tickers)} ...")
        if rest_every and i % rest_every == 0 and i < len(tickers):
            import time
            print(f"  … {rest_seconds:.0f}초 휴식")
            time.sleep(rest_seconds)
    return out


def _cache_path_for(day: str) -> Path:
    return CACHE_DIR / f"mcap_{day}.json"


def _latest_cache_snapshot() -> Path | None:
    if not CACHE_DIR.exists():
        return None
    candidates = sorted(CACHE_DIR.glob("mcap_*.json"))
    return candidates[-1] if candidates else None


def load_market_caps(
    tickers: list[str], max_age_days: int = 1,
    rest_every: int = 0, rest_seconds: float = 20.0,
) -> dict[str, float]:
    """
    가장 최근 캐시 스냅샷이 max_age_days 이내이고 요청한 티커를 모두 포함하면 재사용,
    아니면 새로 조회해서 오늘 날짜로 캐싱합니다.
    """
    latest = _latest_cache_snapshot()
    if latest is not None:
        cached_day = date.fromisoformat(latest.stem.replace("mcap_", ""))
        age_days = (date.today() - cached_day).days
        if age_days <= max_age_days:
            cached = json.loads(latest.read_text())
            if set(tickers).issubset(cached.keys()):
                return cached

    result = fetch_market_caps(tickers, rest_every=rest_every, rest_seconds=rest_seconds)
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    path = _cache_path_for(date.today().isoformat())
    path.write_text(json.dumps(result))
    return result


if __name__ == "__main__":
    sample = ["AAPL", "MSFT", "SNDK", "ACGL", "CSGP"]
    caps = load_market_caps(sample)
    for t in sample:
        v = caps.get(t)
        print(f"{t}: {v/1e9:.1f}B" if v else f"{t}: 조회 실패")
