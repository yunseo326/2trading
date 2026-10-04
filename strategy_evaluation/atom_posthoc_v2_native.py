"""Causal native values recomputed with the preserved external indicator code."""
from __future__ import annotations

import numpy as np
import pandas as pd

from src.trading_signals.external_atomic import component_atom, single_component_frames
from src.trading_signals.vendor.external_price_strategies import indicators as ind


EXTERNAL_FEATURES_BY_STRATEGY = {
    "A1_volatility_breakout": ("donchian20_distance",),
    "S3_darvas_box": ("prior_high20_distance",),
    "A2_timeseries_momentum": ("roc90", "sma50_distance"),
    "C1_mean_reversion": ("rsi14",),
    "C2_support_resistance": ("prior_low20_distance", "intraday_return"),
    "S1_gap_and_go": ("gap", "rvol20", "close_position"),
    "S2_vcp_breakout": ("sma50_distance", "sma150_distance", "atr14_pct", "atr14_pct_change20", "prior_high10_distance", "volume_multiple20_prior"),
    "S4_rsi2_reversion": ("rsi2", "sma200_distance"),
    "S5_high_tight_flag": ("roc20", "pullback10_from_high30", "prior_high10_distance"),
    "S6_new_high_momentum": ("prior_high252_distance", "rvol20"),
    "S7_ttm_squeeze": ("bb_kc_upper_gap", "bb_kc_lower_gap", "momentum20", "momentum20_change"),
    "S8_lw_volatility_breakout": ("prior_range_break_margin", "atr14_pct"),
    "S9_ema_pullback_continuation": ("roc63_prior", "ema10_distance", "ema20_distance", "ema50_distance"),
    "S10_turtle_soup_reversal": ("prior_low20_distance", "low_vs_prior_low20"),
    "S11_golden_cross": ("sma50_minus_sma200",),
    "S12_episodic_pivot": ("roc60_prior", "gap", "rvol20"),
    "S13_nr7_breakout": ("range_vs_min7", "prior_high1_distance", "atr14_pct"),
    "S14_adx_trend_breakout": ("adx14", "plus_di14", "minus_di14", "dmi_spread14"),
    "S15_week52_low_reversal": ("range252_position", "rsi14"),
    "S16_turn_of_month": ("days_to_month_end",),
    "S17_fibonacci_retracement_bounce": ("fib_range_position50", "fib618_distance", "intraday_return"),
    "S18_pre_holiday_effect": ("next_calendar_gap_days",),
    "S19_double_bottom_breakout": ("prior_high20_distance", "atr14_pct", "range252_position"),
    "S20_inverse_head_and_shoulders": ("prior_high20_distance", "atr14_pct", "range252_position"),
    "S21_rsi2_sma200_connors_exit": ("rsi2", "sma200_distance"),
    "S22_rsi_adx_ibs": ("rsi2", "adx14", "plus_di14", "minus_di14", "ibs"),
    "S25_macd_rsi_sma200": ("macd", "macd_signal", "macd_hist", "rsi14", "sma200_distance"),
    "S26_rsi14_sma200_dip": ("rsi14", "sma200_distance"),
}


def _safe_ratio(numerator: pd.Series, denominator: pd.Series) -> pd.Series:
    return numerator / denominator.replace(0, np.nan)


def external_native_panel(price_history: pd.DataFrame, requested_atoms: set[str] | None = None) -> pd.DataFrame:
    """Return same-day continuous inputs and exact recomposed booleans for all strategies."""
    parts = []
    requested_atoms = requested_atoms or {component_atom(strategy, "")[:-1] for strategy in EXTERNAL_FEATURES_BY_STRATEGY}
    requested_strategies = {atom.split("__", 2)[1] for atom in requested_atoms}
    raw_columns = sorted({column for strategy in requested_strategies for column in EXTERNAL_FEATURES_BY_STRATEGY[strategy]})
    rename = {"split_adj_open": "open", "split_adj_high": "high", "split_adj_low": "low", "split_adj_close": "close"}
    for ticker, source in price_history.groupby("ticker", sort=False):
        frame = source.rename(columns=rename).set_index("date")[["open", "high", "low", "close", "volume"]].astype(float)
        close, high, low, opened, volume = (frame[c] for c in ("close", "high", "low", "open", "volume"))
        prev_close = close.shift(1)
        atr14 = ind.atr_pct(frame, 14)
        dmi = ind.adx(frame, 14)
        macd = ind.macd(frame, 12, 26, 9)
        bb = ind.bollinger_bands(frame, 20, 2.0)
        kc = ind.keltner_channels(frame, 20, 1.5, 14)
        sma50, sma150, sma200 = (close.rolling(n).mean() for n in (50, 150, 200))
        ema10, ema20, ema50 = (close.ewm(span=n, adjust=False).mean() for n in (10, 20, 50))
        prior_low20 = low.rolling(20).min().shift(1)
        prior_high10 = high.rolling(10).max().shift(1)
        prior_high20 = high.rolling(20).max().shift(1)
        prior_high252 = high.rolling(252).max().shift(1)
        hi252, lo252 = high.rolling(252).max(), low.rolling(252).min()
        swing_hi, swing_lo = high.rolling(50).max(), low.rolling(50).min()
        swing_range = swing_hi - swing_lo
        momentum20 = close - close.rolling(20).mean()
        recent_peak = high.rolling(30).max()
        bar_range = high - low
        raw = pd.DataFrame({
            "ticker": str(ticker), "date": frame.index,
            "donchian20_distance": _safe_ratio(close, ind.donchian_channels(frame, 20)["upper"]) - 1,
            "prior_high10_distance": _safe_ratio(close, prior_high10) - 1,
            "prior_high20_distance": _safe_ratio(close, prior_high20) - 1,
            "prior_high252_distance": _safe_ratio(close, prior_high252) - 1,
            "prior_low20_distance": _safe_ratio(close, prior_low20) - 1,
            "low_vs_prior_low20": _safe_ratio(low, prior_low20) - 1,
            "prior_high1_distance": _safe_ratio(close, high.shift(1)) - 1,
            "roc20": ind.roc(frame, 20), "roc60_prior": ind.roc(frame, 60).shift(1),
            "roc63_prior": ind.roc(frame, 63).shift(1), "roc90": ind.roc(frame, 90),
            "rsi2": ind.rsi(frame, 2), "rsi14": ind.rsi(frame, 14),
            "adx14": dmi["adx"], "plus_di14": dmi["plus_di"], "minus_di14": dmi["minus_di"],
            "dmi_spread14": dmi["plus_di"] - dmi["minus_di"], "ibs": ind.ibs(frame),
            "rvol20": ind.rvol(frame, 20), "volume_multiple20_prior": _safe_ratio(volume, volume.rolling(20).mean().shift(1)),
            "gap": _safe_ratio(opened - prev_close, prev_close), "intraday_return": _safe_ratio(close, opened) - 1,
            "close_position": _safe_ratio(close - low, high - low), "atr14_pct": atr14,
            "atr14_pct_change20": atr14 - atr14.shift(20),
            "sma50_distance": _safe_ratio(close, sma50) - 1, "sma150_distance": _safe_ratio(close, sma150) - 1,
            "sma200_distance": _safe_ratio(close, sma200) - 1, "sma50_minus_sma200": _safe_ratio(sma50, sma200) - 1,
            "ema10_distance": _safe_ratio(close, ema10) - 1, "ema20_distance": _safe_ratio(close, ema20) - 1,
            "ema50_distance": _safe_ratio(close, ema50) - 1,
            "pullback10_from_high30": _safe_ratio(recent_peak - low.rolling(10).min(), recent_peak).shift(1),
            "bb_kc_upper_gap": _safe_ratio(kc["upper"] - bb["upper"], close),
            "bb_kc_lower_gap": _safe_ratio(bb["lower"] - kc["lower"], close),
            "momentum20": _safe_ratio(momentum20, close), "momentum20_change": _safe_ratio(momentum20 - momentum20.shift(1), close),
            "prior_range_break_margin": _safe_ratio(close - (opened + .5 * (high - low).shift(1)), close),
            "range_vs_min7": _safe_ratio(bar_range, bar_range.rolling(7).min()),
            "range252_position": _safe_ratio(close - lo252, hi252 - lo252),
            "days_to_month_end": frame.index.days_in_month - frame.index.day,
            "fib_range_position50": _safe_ratio(close - swing_lo, swing_range),
            "fib618_distance": _safe_ratio(close, swing_hi - .618 * swing_range) - 1,
            "next_calendar_gap_days": pd.Series(frame.index, index=frame.index).shift(-1).sub(pd.Series(frame.index, index=frame.index)).dt.days,
            "macd": macd["macd"], "macd_signal": macd["signal"], "macd_hist": macd["hist"],
        })
        for strategy, components in single_component_frames(frame).items():
            for label in components:
                atom = component_atom(strategy, label)
                if atom in requested_atoms:
                    raw[atom] = components[label].to_numpy(bool)
        parts.append(raw[["ticker", "date", *raw_columns, *sorted(requested_atoms)]].reset_index(drop=True))
    return pd.concat(parts, ignore_index=True)
