"""
data_fetch.py
==============
yfinance로 가격 데이터를 가져오는 공통 함수 모음.
ml_regression_trend.py, trendlines_with_breaks.py 양쪽에서 공유해서 사용합니다.
"""

from __future__ import annotations

import time
import os
from pathlib import Path

import pandas as pd
import yfinance as yf

from config import DataConfig, TIMEFRAME_PERIOD_MAP

PRICE_CACHE_DIR = Path(os.environ.get(
    "TREND_TOOLS_PRICE_CACHE_DIR", Path(__file__).parent / "cache" / "prices"
))


def _clean_columns(df: pd.DataFrame) -> pd.DataFrame:
    """yfinance가 MultiIndex 컬럼을 반환하는 경우 정리."""
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df


def fetch_price_data(data_cfg: DataConfig) -> pd.DataFrame:
    """단일 타임프레임 데이터를 가져옵니다 (기존 방식과 동일)."""
    df = yf.download(
        data_cfg.ticker,
        period=data_cfg.period,
        interval=data_cfg.interval,
        auto_adjust=True,
        progress=False,
    )
    if df.empty:
        raise ValueError(
            f"'{data_cfg.ticker}'에 대한 데이터를 가져오지 못했습니다 "
            f"(period={data_cfg.period}, interval={data_cfg.interval})."
        )
    return _clean_columns(df)


def fetch_multi_timeframe_data(
    ticker: str,
    intervals: list[str],
    period_map: dict[str, str] | None = None,
) -> dict[str, pd.DataFrame]:
    """
    일봉/주봉/월봉 등 여러 interval을 한 번에 가져옵니다.

    Parameters
    ----------
    ticker : 종목 티커
    intervals : 예) ["1d", "1wk", "1mo"]
    period_map : interval별로 사용할 period. 지정 안 하면 config.py의
                 TIMEFRAME_PERIOD_MAP을 사용합니다.

    Returns
    -------
    {"1d": DataFrame, "1wk": DataFrame, "1mo": DataFrame} 형태의 딕셔너리.
    특정 interval에서 데이터를 못 가져오면 그 interval은 결과에서 제외되고
    경고 메시지가 출력됩니다 (전체가 실패하는 대신 부분 실패를 허용).
    """
    if period_map is None:
        period_map = TIMEFRAME_PERIOD_MAP

    result: dict[str, pd.DataFrame] = {}
    for interval in intervals:
        period = period_map.get(interval)
        if period is None:
            print(f"[경고] interval='{interval}'에 대한 period 매핑이 없어 건너뜁니다. "
                  f"config.py의 TIMEFRAME_PERIOD_MAP에 추가하세요.")
            continue

        try:
            df = yf.download(
                ticker,
                period=period,
                interval=interval,
                auto_adjust=True,
                progress=False,
            )
            if df.empty:
                print(f"[경고] interval='{interval}' (period='{period}') 데이터가 비어있어 건너뜁니다.")
                continue
            result[interval] = _clean_columns(df)
        except Exception as e:
            print(f"[경고] interval='{interval}' 데이터 수집 실패: {e}")
            continue

    if not result:
        raise ValueError(f"'{ticker}'에 대해 어떤 interval에서도 데이터를 가져오지 못했습니다.")

    return result


def _cache_path(ticker: str, interval: str, period: str) -> Path:
    safe_ticker = ticker.replace("/", "_")
    return PRICE_CACHE_DIR / f"{safe_ticker}_{interval}_{period}.parquet"


def fetch_price_data_cached(
    data_cfg: DataConfig,
    max_age_hours: float = 20,
    force_refresh: bool = False,
) -> pd.DataFrame:
    """
    fetch_price_data()를 감싸는 로컬 parquet 캐시 래퍼.
    캐시 키는 ticker+interval+period 조합이며, 같은 조합은 max_age_hours
    이내 재요청 시 네트워크 호출 없이 캐시를 그대로 반환합니다.

    fetch_price_data()가 던지는 ValueError(빈 데이터 등)는 그대로 전파됩니다.
    """
    path = _cache_path(data_cfg.ticker, data_cfg.interval, data_cfg.period)

    if not force_refresh and path.exists():
        age_hours = (time.time() - path.stat().st_mtime) / 3600
        if age_hours < max_age_hours:
            return pd.read_parquet(path)

    df = fetch_price_data(data_cfg)
    PRICE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path)
    return df
