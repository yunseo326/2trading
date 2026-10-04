from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Any
from bisect import bisect_left, bisect_right

import numpy as np
import pandas as pd

from .interfaces import PriceBar, SecurityMetadata


def _normalize_frame(frame: pd.DataFrame) -> pd.DataFrame:
    data = frame.copy()
    if isinstance(data.columns, pd.MultiIndex):
        data.columns = data.columns.get_level_values(0)
    data.index = pd.to_datetime(data.index).tz_localize(None).normalize()
    data = data[~data.index.duplicated(keep="last")].sort_index()
    rename = {c: str(c).lower() for c in data.columns}
    data = data.rename(columns=rename)
    required = {"open", "high", "low", "close"}
    for side in required:
        if side not in data and f"split_adj_{side}" in data:
            data[side] = data[f"split_adj_{side}"]
    if not required.issubset(data.columns):
        raise ValueError(f"price frame missing columns: {sorted(required - set(data.columns))}")
    # Synthetic/provider frames may explicitly supply both price families. Legacy
    # cache only has adjusted OHLC; it is copied into both fields and warned on.
    for side in ("open", "high", "low", "close"):
        if f"raw_{side}" not in data:
            data[f"raw_{side}"] = data[side]
        if f"split_adj_{side}" not in data:
            data[f"split_adj_{side}"] = data[side]
    if "split_factor" not in data:
        data["split_factor"] = 1.0
    if "split_event" not in data:
        data["split_event"] = False
    return data


class InMemoryDataProvider:
    name = "in_memory"

    def __init__(
        self,
        frames: dict[str, pd.DataFrame],
        session_dates: list[date] | None = None,
    metadata: dict[str, SecurityMetadata] | None = None,
        calendar_source: str | None = None,
    ) -> None:
        self.price_contract_verified = all(
            {f"{p}_{s}" for p in ("raw", "split_adj") for s in ("open", "high", "low", "close")}
            .issubset({str(c).lower() for c in frame.columns}) for frame in frames.values())
        self.calendar_source = calendar_source if session_dates is not None else None
        self.frames = {ticker: _normalize_frame(frame) for ticker, frame in frames.items()}
        all_dates = sorted({ts.date() for frame in self.frames.values() for ts in frame.index})
        self._sessions = session_dates if session_dates is not None else all_dates
        self._metadata = metadata or {}
        self.warnings: list[dict[str, Any]] = []

    def sessions(self, start: date, end: date) -> list[date]:
        return [d for d in self._sessions if start <= d <= end]

    def prepare_history_counts(self):
        """Prefix counts avoid rechecking the full OHLC history on every ticker-day."""
        columns = [f"{prefix}_{side}" for prefix in ("raw", "split_adj") for side in ("open", "high", "low", "close")]
        self._valid_history_dates = {}
        for ticker, frame in self.frames.items():
            values = frame[columns].to_numpy(dtype=float)
            valid = np.isfinite(values).all(axis=1) & (values > 0).all(axis=1)
            self._valid_history_dates[ticker] = frame.index[valid].date.tolist()

    def valid_history_count(self, ticker, through, since=None):
        dates = self._valid_history_dates.get(ticker, [])
        return max(0, bisect_right(dates, through) - bisect_left(dates, since or date.min))

    def history(self, ticker: str, through: date) -> pd.DataFrame:
        frame = self.frames.get(ticker)
        if frame is None:
            return pd.DataFrame()
        return frame.loc[frame.index <= pd.Timestamp(through)]

    def bar(self, ticker: str, on_date: date, max_attempts: int = 3) -> PriceBar | None:
        frame = self.frames.get(ticker)
        stamp = pd.Timestamp(on_date)
        if frame is None or stamp not in frame.index:
            return None
        row = frame.loc[stamp]
        return PriceBar(**{field: row[field] for field in PriceBar.__dataclass_fields__})

    def metadata(self, ticker: str) -> SecurityMetadata:
        if ticker in self._metadata:
            return self._metadata[ticker]
        frame = self.frames.get(ticker)
        first = frame.index.min().date() if frame is not None and not frame.empty else None
        return SecurityMetadata(ticker, first, listing_date_source="INFERRED")


class CachedParquetDataProvider(InMemoryDataProvider):
    """Offline adapter for the existing yfinance parquet cache.

    The legacy cache was built with auto_adjust=True. It is sufficient for a
    pipeline pilot, but cannot prove the Core Spec's raw-vs-split-only contract.
    The limitation is emitted as a corporate-action warning.
    """

    name = "yfinance_cached_parquet_legacy_adjusted"

    def __init__(self, cache_dir: Path, tickers: list[str], period: str = "20y") -> None:
        frames: dict[str, pd.DataFrame] = {}
        missing: list[str] = []
        for ticker in tickers:
            path = cache_dir / f"{ticker}_1d_{period}.parquet"
            if not path.is_file():
                missing.append(ticker)
                continue
            try:
                frames[ticker] = pd.read_parquet(path)
            except Exception:
                missing.append(ticker)
        benchmark_path = cache_dir / f"SPY_1d_{period}.parquet"
        if "SPY" not in frames and benchmark_path.is_file():
            frames["SPY"] = pd.read_parquet(benchmark_path)
        super().__init__(frames)
        self.warnings.extend([
            {
                "category": "corporate_action_warning",
                "ticker": None,
                "date": None,
                "reason": "LEGACY_AUTO_ADJUSTED_CACHE",
                "detail": "Cached OHLC may include dividend adjustment; raw and split-only prices are unavailable.",
            },
            {
                "category": "corporate_action_warning",
                "ticker": None,
                "date": None,
                "reason": "LISTING_DATE_INFERRED",
                "detail": "Provider metadata is unavailable; first cached valid date is used as inferred listing date.",
            },
        ])
        for ticker in missing:
            self.warnings.append({
                "category": "DATA_MISSING", "ticker": ticker, "date": None,
                "reason": "CACHE_FILE_MISSING", "detail": f"No {period} cache file",
            })
