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

# yfinance stores cookie/timezone data in SQLite. Its default per-user cache can
# be unwritable when this project is launched from a desktop cmd file, so keep
# that cache in the writable project directory instead.
YFINANCE_CACHE_DIR = Path(os.environ.get(
    "TREND_TOOLS_YFINANCE_CACHE_DIR", Path(__file__).parent / "cache" / "yfinance"
))
YFINANCE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
yf.set_tz_cache_location(str(YFINANCE_CACHE_DIR))


def _clean_columns(df: pd.DataFrame) -> pd.DataFrame:
    """yfinance가 MultiIndex 컬럼을 반환하는 경우 정리."""
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df


def _drop_incomplete_price_rows(df: pd.DataFrame) -> pd.DataFrame:
    """빈 당일 플레이스홀더처럼 OHLC가 완성되지 않은 행을 제거한다."""
    df = _clean_columns(df).copy()
    required = [column for column in ("Open", "High", "Low", "Close") if column in df.columns]
    if "Close" not in required:
        return df.iloc[0:0]
    return df.dropna(subset=required)


def completed_daily_rows(df: pd.DataFrame, now=None) -> pd.DataFrame:
    """Exclude an unfinished New York session, even if all OHLC fields are non-null.

    The 16:15 cutoff is conservative on early-close days as well. Daily scheduled
    runs after the regular close can never mistake an intraday quote for a close.
    """
    df=_drop_incomplete_price_rows(df)
    now=pd.Timestamp.now(tz='America/New_York') if now is None else pd.Timestamp(now).tz_convert('America/New_York')
    today=pd.Timestamp(now.date())
    dates=pd.to_datetime(df.index).tz_localize(None).normalize()
    return df[dates<today] if (now.hour,now.minute)<(16,15) else df[dates<=today]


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
    df = completed_daily_rows(df) if data_cfg.interval == '1d' else _drop_incomplete_price_rows(df)
    if df.empty:
        raise ValueError(f"'{data_cfg.ticker}'의 완성된 가격 봉이 없습니다.")
    return df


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


def latest_market_date(
    reference_ticker: str = "SPY",
    fallback_tickers: tuple[str, ...] = ("QQQ", "DIA"),
    attempts: int = 3,
    retry_delay_seconds: float = 1.0,
) -> pd.Timestamp:
    """대표 ETF를 재시도하고 대체 ETF까지 확인해 미국 시장 최신일을 구한다."""
    errors = []
    dates = []
    for ticker in dict.fromkeys((reference_ticker, *fallback_tickers)):
        for attempt in range(1, max(1, attempts) + 1):
            try:
                df = yf.download(
                    ticker,
                    period="10d",
                    interval="1d",
                    auto_adjust=True,
                    progress=False,
                )
                df = completed_daily_rows(df)
                if not df.empty:
                    dates.append(pd.Timestamp(df.index.max()).tz_localize(None).normalize())
                    break
                errors.append(f"{ticker} attempt {attempt}: no complete OHLC rows")
            except Exception as exc:
                errors.append(f"{ticker} attempt {attempt}: {type(exc).__name__}: {exc}")
            if attempt < max(1, attempts):
                time.sleep(max(0.0, retry_delay_seconds) * attempt)
    if dates:
        return max(dates)
    raise ValueError("시장 최신일 확인 실패: " + "; ".join(errors))


def cached_price_date(data_cfg: DataConfig) -> pd.Timestamp | None:
    """캐시가 있으면 마지막 저장 날짜를, 없거나 비어 있으면 None을 반환한다."""
    path = _cache_path(data_cfg.ticker, data_cfg.interval, data_cfg.period)
    if not path.exists():
        return None
    cached = pd.read_parquet(path, columns=["Close"]).dropna(subset=["Close"])
    if data_cfg.interval == '1d': cached=completed_daily_rows(cached)
    if cached.empty:
        return None
    return pd.Timestamp(cached.index.max()).tz_localize(None).normalize()


def _fetch_daily_increment(
    data_cfg: DataConfig, cached: pd.DataFrame, overlap_bars: int = 5,
) -> pd.DataFrame:
    """최근 몇 거래일을 겹쳐 받아 수정값을 교체하고 새 일봉을 병합한다."""
    cached = completed_daily_rows(cached)
    if cached.empty:
        return fetch_price_data(data_cfg)

    overlap_bars = max(1, int(overlap_bars))
    start_pos = max(0, len(cached) - overlap_bars)
    last_date = pd.Timestamp(cached.index[start_pos]).date().isoformat()
    fresh = yf.download(
        data_cfg.ticker,
        start=last_date,
        interval=data_cfg.interval,
        auto_adjust=True,
        progress=False,
    )
    if fresh.empty:
        raise ValueError(
            f"'{data_cfg.ticker}' 증분 데이터를 가져오지 못했습니다 "
            f"(start={last_date}, interval={data_cfg.interval})."
        )

    fresh = completed_daily_rows(fresh)
    if fresh.empty:
        raise ValueError(
            f"'{data_cfg.ticker}' 증분 응답에 완성된 OHLC 봉이 없습니다 "
            f"(start={last_date}, interval={data_cfg.interval})."
        )
    cached.index = pd.to_datetime(cached.index).tz_localize(None)
    fresh.index = pd.to_datetime(fresh.index).tz_localize(None)
    return pd.concat([cached, fresh]).sort_index().loc[
        lambda frame: ~frame.index.duplicated(keep="last")
    ]


def fetch_price_data_cached(
    data_cfg: DataConfig,
    max_age_hours: float = 20,
    force_refresh: bool = False,
) -> pd.DataFrame:
    """
    fetch_price_data()를 감싸는 로컬 parquet 캐시 래퍼.
    캐시 키는 ticker+interval+period 조합이며, 같은 조합은 max_age_hours
    이내 재요청 시 네트워크 호출 없이 캐시를 그대로 반환합니다.

    일봉 캐시가 이미 있으면 만료 시 전체 기간을 다시 받지 않고 마지막 저장
    거래일부터 현재까지 요청한 뒤 중복 날짜를 최신 값으로 교체합니다.
    force_refresh=True일 때만 전체 기간을 새로 받습니다.

    fetch_price_data()가 던지는 ValueError(빈 데이터 등)는 그대로 전파됩니다.
    """
    path = _cache_path(data_cfg.ticker, data_cfg.interval, data_cfg.period)

    if not force_refresh and path.exists():
        age_hours = (time.time() - path.stat().st_mtime) / 3600
        if age_hours < max_age_hours:
            return pd.read_parquet(path)

    if path.exists() and data_cfg.interval == "1d" and not force_refresh:
        df = _fetch_daily_increment(data_cfg, pd.read_parquet(path))
    else:
        df = fetch_price_data(data_cfg)
    PRICE_CACHE_DIR.mkdir(parents=True, exist_ok=True)
    df.to_parquet(path)
    return df
