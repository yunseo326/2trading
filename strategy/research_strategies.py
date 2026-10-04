"""Causal building blocks for the residual, PCA, trend-retouch and momentum research.

Every feature at row ``t`` is computable after the close of ``t``.  Estimators
that need fitting are trained on rows ending at ``t-1``; trade helpers then fill
at the next available open.  The functions are intentionally independent of
the S&P 500 loader so they can be tested with small synthetic panels.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Iterable

import numpy as np
import pandas as pd

from events.channel import build_series_from_ohlcv
from strategy.trendlines_with_breaks import compute_atr


SECTOR_ETFS = {
    "Communication Services": "XLC",
    "Consumer Discretionary": "XLY",
    "Consumer Staples": "XLP",
    "Energy": "XLE",
    "Financials": "XLF",
    "Health Care": "XLV",
    "Industrials": "XLI",
    "Information Technology": "XLK",
    "Materials": "XLB",
    "Real Estate": "XLRE",
    "Utilities": "XLU",
}


def normalize_ohlcv(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    if isinstance(out.columns, pd.MultiIndex):
        out.columns = out.columns.get_level_values(0)
    out = out.rename(columns=lambda c: str(c).title())
    missing = [c for c in ("Open", "High", "Low", "Close") if c not in out]
    if missing:
        raise ValueError(f"OHLC columns missing: {missing}")
    out.index = pd.to_datetime(out.index).tz_localize(None).normalize()
    out = out[~out.index.duplicated(keep="last")].sort_index()
    for col in ("Open", "High", "Low", "Close"):
        out[col] = pd.to_numeric(out[col], errors="coerce")
    return out


def close_matrix(prices: dict[str, pd.DataFrame], calendar: pd.DatetimeIndex) -> pd.DataFrame:
    return pd.DataFrame(
        {ticker: normalize_ohlcv(frame)["Close"].reindex(calendar) for ticker, frame in prices.items()},
        index=calendar,
    )


def log_returns(closes: pd.DataFrame) -> pd.DataFrame:
    return np.log(closes).diff().replace([np.inf, -np.inf], np.nan)


def causal_factor_residuals(
    stock_returns: pd.DataFrame,
    market_returns: pd.Series,
    sector_returns: pd.DataFrame,
    ticker_to_sector: dict[str, str],
    window: int,
) -> pd.DataFrame:
    """OLS residual at t using coefficients fitted only on [t-window, t-1]."""
    if window < 3:
        raise ValueError("window must be at least 3")
    idx = stock_returns.index
    market = market_returns.reindex(idx).to_numpy(float)
    out = pd.DataFrame(np.nan, index=idx, columns=stock_returns.columns)
    for ticker in stock_returns.columns:
        sector = ticker_to_sector.get(str(ticker))
        if sector not in sector_returns:
            continue
        y = stock_returns[ticker].to_numpy(float)
        sec = sector_returns[sector].reindex(idx).to_numpy(float)
        values = np.full(len(idx), np.nan)
        for t in range(window, len(idx)):
            yt = y[t - window:t]
            xm = market[t - window:t]
            xs = sec[t - window:t]
            if not (np.isfinite(yt).all() and np.isfinite(xm).all() and np.isfinite(xs).all()
                    and np.isfinite([y[t], market[t], sec[t]]).all()):
                continue
            design = np.column_stack((np.ones(window), xm, xs))
            beta, *_ = np.linalg.lstsq(design, yt, rcond=None)
            values[t] = y[t] - np.dot(np.array([1.0, market[t], sec[t]]), beta)
        out[ticker] = values
    return out


def cumulative_residual_level(residuals: pd.DataFrame) -> pd.DataFrame:
    """Convert residual log returns to a synthetic log-price level without filling gaps."""
    out = pd.DataFrame(index=residuals.index, columns=residuals.columns, dtype=float)
    for col in residuals:
        s = residuals[col]
        first = s.first_valid_index()
        if first is None:
            continue
        valid = s.loc[first:]
        out.loc[first:, col] = valid.fillna(0.0).cumsum()
        out.loc[valid.index[valid.isna()], col] = np.nan
    return out


def causal_pca_residuals(
    returns: pd.DataFrame,
    window: int,
    n_components: int,
    refit_every: int = 21,
    min_universe: int = 100,
) -> tuple[pd.DataFrame, list[dict]]:
    """Correlation-PCA residuals with past-only, fixed-grid rolling fits.

    Missing current returns are omitted when factor scores are estimated.  This
    avoids imputing a tradable security's current return while retaining the
    past-only loadings for the rest of the cross-section.
    """
    if n_components < 1 or n_components >= window:
        raise ValueError("invalid n_components")
    values = returns.to_numpy(float)
    result = np.full_like(values, np.nan)
    exceptions: list[dict] = []
    n = len(returns)
    for anchor in range(window, n, refit_every):
        train = values[anchor - window:anchor]
        eligible = np.isfinite(train).all(axis=0)
        cols = np.flatnonzero(eligible)
        if len(cols) < min_universe:
            exceptions.append({
                "date": returns.index[anchor], "category": "PCA_UNIVERSE_TOO_SMALL",
                "detail": f"eligible={len(cols)} minimum={min_universe}",
            })
            continue
        sample = train[:, cols]
        mean = sample.mean(axis=0)
        scale = sample.std(axis=0, ddof=0)
        stable = np.isfinite(scale) & (scale > 1e-12)
        cols = cols[stable]
        if len(cols) < min_universe:
            exceptions.append({
                "date": returns.index[anchor], "category": "PCA_UNIVERSE_TOO_SMALL",
                "detail": f"nonconstant={len(cols)} minimum={min_universe}",
            })
            continue
        sample = train[:, cols]
        mean = sample.mean(axis=0)
        scale = sample.std(axis=0, ddof=0)
        z = (sample - mean) / scale
        _, _, vt = np.linalg.svd(z, full_matrices=False)
        components = vt[: min(n_components, len(cols))]
        end = min(anchor + refit_every, n)
        for t in range(anchor, end):
            current = values[t, cols]
            available = np.isfinite(current)
            if available.sum() < max(min_universe, n_components + 1):
                continue
            zcur = (current[available] - mean[available]) / scale[available]
            load = components[:, available].T
            scores, *_ = np.linalg.lstsq(load, zcur, rcond=None)
            reconstructed = scores @ components[:, available]
            resid = (zcur - reconstructed) * scale[available]
            result[t, cols[available]] = resid
    return pd.DataFrame(result, index=returns.index, columns=returns.columns), exceptions


def rolling_zscore(level: pd.DataFrame | pd.Series, window: int = 60):
    mean = level.rolling(window, min_periods=window).mean()
    std = level.rolling(window, min_periods=window).std(ddof=0).replace(0, np.nan)
    return (level - mean) / std


def rolling_rmse_lower_state(
    level: pd.Series,
    window: int = 250,
    refit_every: int = 21,
    mult: float = 2.0,
) -> pd.DataFrame:
    """Apply the repository's rolling RANSAC channel to a residual log level."""
    valid = level.dropna()
    out = pd.DataFrame({
        "trend": np.nan, "rmse": np.nan,
        "below": pd.Series(False, index=level.index, dtype=bool),
        "inside": pd.Series(False, index=level.index, dtype=bool),
    }, index=level.index)
    if len(valid) < window:
        return out
    synthetic_close = np.exp(valid - valid.iloc[0] + 4.0)
    synthetic_open = synthetic_close.shift(1).fillna(synthetic_close.iloc[0])
    synthetic = pd.DataFrame({
        "Open": synthetic_open,
        "High": np.maximum(synthetic_open, synthetic_close),
        "Low": np.minimum(synthetic_open, synthetic_close),
        "Close": synthetic_close,
        "Volume": 1.0,
    }, index=valid.index)
    series = build_series_from_ohlcv(
        "RESIDUAL", synthetic, "1d", fit_mode="rolling",
        window=window, refit_every=refit_every,
    )
    if series is None:
        return out
    trend = pd.Series(series.trend_log - 4.0 + valid.iloc[0], index=valid.index)
    rmse = pd.Series(series.rmse, index=valid.index)
    below = valid < trend - mult * rmse
    inside = valid >= trend - mult * rmse
    out.loc[valid.index, "trend"] = trend
    out.loc[valid.index, "rmse"] = rmse
    out.loc[valid.index, "below"] = below.astype(bool)
    out.loc[valid.index, "inside"] = inside.astype(bool)
    return out


@dataclass(frozen=True)
class TradeRule:
    strategy: str
    version: str
    max_hold: int
    score_sign: float = 1.0


def _next_index(index: pd.DatetimeIndex, pos: int) -> int | None:
    return pos + 1 if pos + 1 < len(index) else None


def event_trades(
    ticker: str,
    price: pd.DataFrame,
    signal: pd.Series,
    exit_signal: pd.Series | None,
    score: pd.Series,
    rule: TradeRule,
    start: pd.Timestamp,
    end: pd.Timestamp,
) -> tuple[list[dict], list[dict]]:
    """Create independent next-open lots for transition-style signals."""
    frame = normalize_ohlcv(price)
    idx = frame.index
    sig = signal.reindex(idx, fill_value=False).astype(bool)
    ex = (exit_signal.reindex(idx, fill_value=False).astype(bool)
          if exit_signal is not None else pd.Series(False, index=idx))
    scores = score.reindex(idx)
    trades, exceptions = [], []
    for pos in np.flatnonzero(sig.to_numpy() & (idx >= start) & (idx <= end)):
        entry_pos = _next_index(idx, int(pos))
        if entry_pos is None or idx[entry_pos] > end or not np.isfinite(frame.Open.iloc[entry_pos]):
            exceptions.append({"ticker": ticker, "date": idx[pos], "category": "NO_NEXT_OPEN"})
            continue
        last_signal_pos = min(int(pos) + rule.max_hold, len(idx) - 1)
        exits = np.flatnonzero(ex.to_numpy()[int(pos) + 1:last_signal_pos + 1])
        if len(exits):
            decision_pos = int(pos) + 1 + int(exits[0])
            exit_pos = _next_index(idx, decision_pos)
            reason = "signal_exit"
        else:
            decision_pos = last_signal_pos
            exit_pos = _next_index(idx, decision_pos)
            reason = f"max_hold_{rule.max_hold}"
        if exit_pos is None or idx[exit_pos] > end or not np.isfinite(frame.Open.iloc[exit_pos]):
            exceptions.append({"ticker": ticker, "date": idx[pos], "category": "OPEN_AT_DATA_END"})
            continue
        entry_price = float(frame.Open.iloc[entry_pos])
        exit_price = float(frame.Open.iloc[exit_pos])
        trades.append({
            "strategy": rule.strategy, "version": rule.version,
            "ticker": ticker, "signal_date": idx[pos], "event_date": idx[pos],
            "entry_date": idx[entry_pos], "entry_price": entry_price,
            "exit_date": idx[exit_pos], "exit_price": exit_price,
            "exit_reason": reason, "exit_timing": "open",
            "score": float(scores.iloc[pos]) * rule.score_sign,
            "selection_score": float(scores.iloc[pos]) * rule.score_sign,
            "return_pct": (exit_price / entry_price - 1.0) * 100.0,
        })
    return trades, exceptions


def confirmed_trend_retouch(
    price: pd.DataFrame,
    right: int,
    robust: bool,
    max_points: int = 5,
    min_r2: float = 0.6,
) -> pd.DataFrame:
    """Multiple confirmed swing lows fitted to a rising support line."""
    frame = normalize_ohlcv(price)
    n = len(frame)
    lows = frame.Low.to_numpy(float)
    window = 2 * right + 1
    rolling_min = pd.Series(lows).rolling(window, center=True, min_periods=window).min().to_numpy()
    pivots = np.flatnonzero(np.isfinite(rolling_min) & np.isclose(lows, rolling_min))
    confirmations: dict[int, list[int]] = {}
    for pivot in pivots:
        confirmation = int(pivot) + right
        if confirmation < n:
            confirmations.setdefault(confirmation, []).append(int(pivot))
    atr = compute_atr(frame, 14).to_numpy(float)
    trend = np.full(n, np.nan)
    r2_values = np.full(n, np.nan)
    known: list[int] = []
    fit: tuple[float, float, float] | None = None
    for t in range(n):
        known.extend(confirmations.get(t, []))
        points = known[-max_points:]
        if t in confirmations:
            fit = None
            if len(points) >= 3 and np.all(np.diff(lows[points[-3:]]) > 0):
                x = np.asarray(points, dtype=float)
                y = lows[points]
                slope, intercept = np.polyfit(x, y, 1)
                fitted = slope * x + intercept
                resid = y - fitted
                if robust:
                    median = float(np.median(resid))
                    mad = float(np.median(np.abs(resid - median)))
                    if mad > 0:
                        keep = np.abs(resid - median) <= 3.0 * mad
                        x, y = x[keep], y[keep]
                        if len(x) >= 3:
                            slope, intercept = np.polyfit(x, y, 1)
                if len(x) >= 3 and slope > 0:
                    fitted = slope * x + intercept
                    denom = float(np.sum((y - y.mean()) ** 2))
                    r2 = 1.0 - float(np.sum((y - fitted) ** 2)) / denom if denom > 0 else 1.0
                    if r2 >= min_r2:
                        fit = (float(slope), float(intercept), float(r2))
        if fit is not None:
            trend[t] = fit[0] * t + fit[1]
            r2_values[t] = fit[2]
    distance = np.full(n, np.nan)
    np.divide(frame.Close.to_numpy(float) - trend, atr, out=distance,
              where=np.isfinite(atr) & (atr > 0))
    zone = np.isfinite(distance) & (distance >= 0.0) & (distance <= 0.5)
    prior_above = np.r_[False, distance[:-1] > 0.5]
    signal = zone & prior_above
    return pd.DataFrame({
        "trend": trend, "r2": r2_values, "distance_atr": distance,
        "entry_signal": signal,
        "exit_signal": np.isfinite(trend) & (frame.Close.to_numpy(float) < trend),
    }, index=frame.index)


def month_end_signal_dates(index: Iterable[pd.Timestamp]) -> pd.DatetimeIndex:
    idx = pd.DatetimeIndex(index).sort_values().unique()
    series = pd.Series(idx, index=idx)
    return pd.DatetimeIndex(series.groupby(idx.to_period("M")).last().to_numpy())
