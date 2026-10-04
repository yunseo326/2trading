"""Independent signal atoms reconstructed from the legacy strategy catalog.

This module intentionally stops at the signal boundary.  Entry timing, exits,
position sizing, ranking and portfolio limits belong to later experiments.
Every emitted row is known after the close of ``date`` and can therefore be
joined with another atom on ``(ticker, date)`` without re-running a strategy.
"""

from __future__ import annotations

import json
from collections.abc import Iterable

import numpy as np
import pandas as pd

from .primitives.bollinger import build_bollinger_series
from .primitives.channel import build_series_from_ohlcv


DEFAULT_ATOMS = (
    "rmse2_lower_break",
    "bollinger_lower_break",
    "bollinger_upper_break",
    "s8_volatility_breakout",
    "s13_nr7_breakout",
    "donchian20_breakout",
)

SIGNAL_COLUMNS = [
    "ticker", "date", "available_at", "signal_id", "atom", "direction",
    "score", "close", "reference_value", "distance_pct", "version",
    "parameters_json",
]

ATOM_PARAMETERS = {
    "rmse2_lower_break": {"window": 250, "refit_every": 21, "mult": 2.0, "space": "log"},
    "bollinger_lower_break": {"period": 20, "mult": 2.0, "space": "log"},
    "bollinger_upper_break": {"period": 20, "mult": 2.0, "space": "log"},
    "s8_volatility_breakout": {"k": 0.5, "atr_period": 14},
    "s13_nr7_breakout": {"range_window": 7, "break_reference": "prior_high"},
    "donchian20_breakout": {"lookback": 20, "break_reference": "prior_high"},
}

ATOM_VERSIONS = {
    "rmse2_lower_break": "legacy_rmse2_entry_v3_atom_v1",
    "bollinger_lower_break": "legacy_bollinger20_v1_atom_v1",
    "bollinger_upper_break": "legacy_bollinger20_v1_atom_v1",
    "s8_volatility_breakout": "legacy_s8_entry_atom_v1",
    "s13_nr7_breakout": "legacy_s13_entry_atom_v1",
    "donchian20_breakout": "legacy_a1_s3_shared_entry_atom_v1",
}


def _normalise_prices(frame: pd.DataFrame) -> pd.DataFrame:
    aliases = {
        "split_adj_open": "Open", "split_adj_high": "High",
        "split_adj_low": "Low", "split_adj_close": "Close", "volume": "Volume",
    }
    out = frame.rename(columns=aliases).copy()
    required = {"date", "Open", "High", "Low", "Close"}
    missing = sorted(required - set(out.columns))
    if missing:
        raise ValueError(f"price columns missing: {missing}")
    out["date"] = pd.to_datetime(out["date"], errors="raise").dt.tz_localize(None).dt.normalize()
    if out["date"].duplicated().any():
        raise ValueError("duplicate dates")
    out = out.sort_values("date").set_index("date")
    for column in ("Open", "High", "Low", "Close", "Volume"):
        if column in out:
            out[column] = pd.to_numeric(out[column], errors="coerce")
    invalid = (~np.isfinite(out[["Open", "High", "Low", "Close"]])).any(axis=1)
    invalid |= (out[["Open", "High", "Low", "Close"]] <= 0).any(axis=1)
    if invalid.any():
        raise ValueError(f"invalid OHLC rows={int(invalid.sum())}")
    return out


def _transition(condition: pd.Series) -> pd.Series:
    state = condition.fillna(False).astype(bool)
    return state & ~state.shift(1, fill_value=False)


def _wilder_atr(frame: pd.DataFrame, period: int = 14) -> pd.Series:
    previous = frame["Close"].shift(1)
    tr = pd.concat([
        frame["High"] - frame["Low"],
        (frame["High"] - previous).abs(),
        (frame["Low"] - previous).abs(),
    ], axis=1).max(axis=1)
    return tr.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()


def _rows(
    ticker: str,
    frame: pd.DataFrame,
    atom: str,
    mask: pd.Series | np.ndarray,
    score: pd.Series | np.ndarray,
    reference: pd.Series | np.ndarray,
    direction: str,
    available_at: pd.Series,
) -> list[dict]:
    mask_array = np.asarray(mask, dtype=bool)
    positions = np.flatnonzero(mask_array)
    scores = np.asarray(score, dtype=float)
    references = np.asarray(reference, dtype=float)
    close = frame["Close"].to_numpy(float)
    params = json.dumps(ATOM_PARAMETERS[atom], sort_keys=True, separators=(",", ":"))
    output = []
    for pos in positions:
        day = frame.index[pos].date().isoformat()
        ref = float(references[pos])
        price = float(close[pos])
        output.append({
            "ticker": ticker,
            "date": day,
            "available_at": str(available_at.reindex(frame.index).iloc[pos]),
            "signal_id": f"{atom}:{ticker}:{day}",
            "atom": atom,
            "direction": direction,
            "score": float(scores[pos]),
            "close": price,
            "reference_value": ref,
            "distance_pct": (price / ref - 1.0) * 100.0 if np.isfinite(ref) and ref > 0 else np.nan,
            "version": ATOM_VERSIONS[atom],
            "parameters_json": params,
        })
    return output


def _rmse_atom(ticker: str, frame: pd.DataFrame, available_at: pd.Series) -> list[dict]:
    series = build_series_from_ohlcv(
        ticker, frame, "1d", fit_mode="rolling", window=250, refit_every=21,
    )
    if series is None:
        return []
    edge = np.exp(series.trend_log - 2.0 * series.rmse)
    valid = np.isfinite(edge) & (edge > 0)
    below = valid & (frame["Close"].to_numpy(float) < edge)
    event = _transition(pd.Series(below, index=frame.index))
    score = np.where(valid, np.maximum(edge / frame["Close"].to_numpy(float) - 1.0, 0.0), np.nan)
    return _rows(ticker, frame, "rmse2_lower_break", event, score, edge, "LONG_MEAN_REVERSION", available_at)


def _bollinger_atoms(ticker: str, frame: pd.DataFrame, atoms: set[str], available_at: pd.Series) -> list[dict]:
    series = build_bollinger_series(ticker, frame, "1d", period=20)
    if series is None:
        return []
    half = 2.0 * series.std_log
    lower = np.exp(series.sma_log - half)
    upper = np.exp(series.sma_log + half)
    close = frame["Close"].to_numpy(float)
    output: list[dict] = []
    if "bollinger_lower_break" in atoms:
        state = np.isfinite(lower) & (close < lower)
        score = np.where(np.isfinite(lower), np.maximum(lower / close - 1.0, 0.0), np.nan)
        output += _rows(ticker, frame, "bollinger_lower_break", _transition(pd.Series(state, index=frame.index)),
                        score, lower, "LONG_MEAN_REVERSION", available_at)
    if "bollinger_upper_break" in atoms:
        state = np.isfinite(upper) & (close > upper)
        score = np.where(np.isfinite(upper), np.maximum(close / upper - 1.0, 0.0), np.nan)
        output += _rows(ticker, frame, "bollinger_upper_break", _transition(pd.Series(state, index=frame.index)),
                        score, upper, "LONG_CONTINUATION", available_at)
    return output


def collect_signal_atoms(
    ticker: str,
    prices: pd.DataFrame,
    available_at: pd.Series,
    atoms: Iterable[str] = DEFAULT_ATOMS,
) -> pd.DataFrame:
    """Collect selected atoms for one ticker using split-only adjusted OHLC."""
    selected = set(atoms)
    unknown = sorted(selected - set(DEFAULT_ATOMS))
    if unknown:
        raise ValueError(f"unknown atoms: {unknown}")
    frame = _normalise_prices(prices)
    output: list[dict] = []

    if "rmse2_lower_break" in selected:
        output += _rmse_atom(ticker, frame, available_at)
    if selected & {"bollinger_lower_break", "bollinger_upper_break"}:
        output += _bollinger_atoms(ticker, frame, selected, available_at)

    close = frame["Close"]
    if "s8_volatility_breakout" in selected:
        atr = _wilder_atr(frame, 14)
        threshold = frame["Open"] + 0.5 * (frame["High"].shift(1) - frame["Low"].shift(1))
        mask = close.gt(threshold) & atr.notna()
        score = atr / close
        output += _rows(ticker, frame, "s8_volatility_breakout", mask, score, threshold,
                        "LONG_CONTINUATION", available_at)

    if "s13_nr7_breakout" in selected:
        daily_range = frame["High"] - frame["Low"]
        prior_range = daily_range.shift(1)
        prior_is_nr7 = prior_range.eq(daily_range.shift(1).rolling(7, min_periods=7).min())
        threshold = frame["High"].shift(1)
        mask = prior_is_nr7 & close.gt(threshold) & _wilder_atr(frame, 14).notna()
        score = close / threshold - 1.0
        output += _rows(ticker, frame, "s13_nr7_breakout", mask, score, threshold,
                        "LONG_CONTINUATION", available_at)

    if "donchian20_breakout" in selected:
        threshold = frame["High"].shift(1).rolling(20, min_periods=20).max()
        mask = close.gt(threshold) & _wilder_atr(frame, 14).notna()
        score = _wilder_atr(frame, 14) / close
        output += _rows(ticker, frame, "donchian20_breakout", mask, score, threshold,
                        "LONG_CONTINUATION", available_at)

    result = pd.DataFrame(output, columns=SIGNAL_COLUMNS)
    if not result.empty:
        result = result.sort_values(["date", "atom", "signal_id"]).reset_index(drop=True)
    return result
