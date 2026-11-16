"""
universe.py
============
SP500 종목 리스트(티커/종목명/섹터)를 Wikipedia에서 가져오는 함수 모음.

기본 동작: 매 실행마다 Wikipedia를 새로 스크래핑 시도 -> 성공하면 오늘 날짜로
cache/universe/에 스냅샷 저장 -> 실패하면(네트워크 오류 등) 가장 최근 캐시로
폴백하고 경고를 출력합니다.
"""

from __future__ import annotations

import json
from datetime import date
from io import StringIO
from pathlib import Path

import pandas as pd
import requests

WIKI_URL = "https://en.wikipedia.org/wiki/List_of_S%26P_500_companies"
CACHE_DIR = Path(__file__).parent / "cache" / "universe"
DAILY_PRICE_QUALITY = Path(__file__).parent / "results" / "daily_price_quality.json"
# Wikipedia는 User-Agent 없는 요청(예: urllib 기본값)을 403으로 거부합니다.
_REQUEST_HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; trend-tools/1.0)"}


def _yf_symbol(raw_symbol: str) -> str:
    """Wikipedia 표기 티커를 yfinance가 인식하는 형태로 변환. 예: 'BRK.B' -> 'BRK-B'"""
    return raw_symbol.strip().replace(".", "-")


def fetch_sp500_wikipedia() -> pd.DataFrame:
    """
    Wikipedia의 'List of S&P 500 companies' 페이지를 스크래핑합니다.

    Returns
    -------
    DataFrame with columns: ticker, ticker_wiki, name, sector, sub_industry,
    date_added, scrape_date.

    Raises
    ------
    RuntimeError : 페이지를 가져오지 못했거나 예상한 컬럼이 없을 때
                    (호출부에서 캐시 폴백 여부를 판단하도록 예외를 그대로 던짐).
    """
    try:
        resp = requests.get(WIKI_URL, headers=_REQUEST_HEADERS, timeout=15)
        resp.raise_for_status()
        tables = pd.read_html(StringIO(resp.text))
    except Exception as e:
        raise RuntimeError(f"Wikipedia SP500 페이지를 가져오지 못했습니다: {e}") from e

    raw = tables[0]
    required_cols = {"Symbol", "Security", "GICS Sector", "GICS Sub-Industry", "Date added"}
    if not required_cols.issubset(raw.columns):
        raise RuntimeError(
            f"Wikipedia 테이블 구조가 예상과 다릅니다. 컬럼: {list(raw.columns)}"
        )

    df = pd.DataFrame({
        "ticker": raw["Symbol"].map(_yf_symbol),
        "ticker_wiki": raw["Symbol"].astype(str).str.strip(),
        "name": raw["Security"].astype(str).str.strip(),
        "sector": raw["GICS Sector"].astype(str).str.strip(),
        "sub_industry": raw["GICS Sub-Industry"].astype(str).str.strip(),
        "date_added": raw["Date added"].astype(str).str.strip(),
    })
    df["scrape_date"] = date.today().isoformat()
    return df


def _cache_path_for(day: str) -> Path:
    return CACHE_DIR / f"sp500_{day}.csv"


def _latest_cache_snapshot(cache_dir: Path = CACHE_DIR) -> Path | None:
    if not cache_dir.exists():
        return None
    candidates = sorted(cache_dir.glob("sp500_*.csv"))
    return candidates[-1] if candidates else None


def save_universe_snapshot(df: pd.DataFrame, cache_dir: Path = CACHE_DIR) -> Path:
    cache_dir.mkdir(parents=True, exist_ok=True)
    path = cache_dir / f"sp500_{date.today().isoformat()}.csv"
    df.to_csv(path, index=False)
    return path


def load_sp500_universe(prefer_cache: bool = False, max_age_days: int = 1) -> pd.DataFrame:
    """
    SP500 유니버스를 로드합니다.

    prefer_cache=False (기본) : 항상 먼저 Wikipedia를 새로 스크래핑합니다.
        성공하면 오늘자 캐시를 갱신하고 그 결과를 반환합니다.
        스크래핑이 실패하면(네트워크 오류 등) 가장 최근 캐시 스냅샷으로
        폴백하고 경고 메시지를 출력합니다. 폴백할 캐시조차 없으면 예외를 던집니다.

    prefer_cache=True : max_age_days 이내의 캐시가 있으면 네트워크 호출 없이
        바로 그 캐시를 사용합니다 (반복 실행되는 개발/테스트용).
    """
    if prefer_cache:
        latest = _latest_cache_snapshot()
        if latest is not None:
            cached_day = date.fromisoformat(latest.stem.replace("sp500_", ""))
            age_days = (date.today() - cached_day).days
            if age_days <= max_age_days:
                return pd.read_csv(latest)

    try:
        df = fetch_sp500_wikipedia()
        save_universe_snapshot(df)
        return df
    except RuntimeError as e:
        latest = _latest_cache_snapshot()
        if latest is None:
            raise RuntimeError(
                f"{e} (폴백할 캐시 스냅샷도 없습니다. cache/universe/ 확인 필요)"
            ) from e
        print(f"[경고] {e} -> 최근 캐시({latest.name})로 폴백합니다.")
        return pd.read_csv(latest)


def load_daily_usable_universe(
    prefer_cache: bool = True,
    quality_path: Path = DAILY_PRICE_QUALITY,
) -> tuple[pd.DataFrame, dict | None]:
    """일일 가격 품질 보고서에서 누락·지연 티커를 제외한 유니버스를 반환한다."""
    universe = load_sp500_universe(prefer_cache=prefer_cache)
    if not quality_path.is_file():
        return universe, None
    try:
        quality = json.loads(quality_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"가격 품질 보고서를 읽을 수 없습니다: {quality_path}: {exc}") from exc
    excluded = {str(item.get("ticker")) for item in quality.get("issues", [])}
    usable = universe[~universe["ticker"].astype(str).isin(excluded)].copy()
    if usable.empty:
        raise RuntimeError("가격이 완성된 일일 유니버스가 없습니다.")
    return usable, quality


if __name__ == "__main__":
    df = load_sp500_universe()
    dot_rows = df[df["ticker_wiki"].str.contains(r"\.", regex=True)]

    print(f"총 종목 수: {len(df)}")
    print(f"섹터 수: {df['sector'].nunique()}")
    print(f"\n티커에 '.'이 포함된 원본 표기 (yfinance용 변환 확인):")
    for _, row in dot_rows.iterrows():
        print(f"  {row['ticker_wiki']} -> {row['ticker']}")

    print(f"\n샘플 5개:")
    print(df.head(5).to_string(index=False))
