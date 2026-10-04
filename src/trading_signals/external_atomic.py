"""Independent entry predicates for the 28 preserved single-name strategies.

Component atom IDs are strategy-scoped because stateful predicates such as a
rising edge do not have one global meaning.  Recombining every column in a
strategy frame with logical AND must exactly reproduce the preserved entry.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from .vendor.external_price_strategies import indicators as ind
from .vendor.external_price_strategies import strategies as preserved
from .primitives import pattern_events


def component_atom(strategy: str, component: str) -> str:
    return f"external_component__{strategy}__{component}"


def _frame(index, **components) -> pd.DataFrame:
    return pd.DataFrame({name: pd.Series(value, index=index).fillna(False).astype(bool)
                         for name, value in components.items()}, index=index)


def _edge(condition: pd.Series) -> pd.Series:
    return condition & ~condition.shift(1, fill_value=False)


def single_component_frames(df: pd.DataFrame) -> dict[str, pd.DataFrame]:
    """Calculate default-parameter entry components without legacy imports."""
    close, high, low, opened, volume = (df[c] for c in ("close", "high", "low", "open", "volume"))
    out: dict[str, pd.DataFrame] = {}

    dc20 = ind.donchian_channels(df, 20)["upper"]
    donchian20 = (close > dc20) & dc20.notna()
    out["A1_volatility_breakout"] = _frame(df.index, donchian_high_20=donchian20)
    out["S3_darvas_box"] = _frame(df.index, donchian_high_20=close > high.rolling(20).max().shift(1))

    momentum90 = ind.momentum(df, 90) > 0
    above_sma50 = close > close.rolling(50).mean()
    a2_cond = momentum90 & above_sma50
    out["A2_timeseries_momentum"] = _frame(
        df.index, roc_90=momentum90, close_above_sma_50=above_sma50,
        rising_edge=_edge(a2_cond))

    rsi14 = ind.rsi(df, 14)
    c1 = (rsi14 < 30) & ~(rsi14.shift(1) < 30)
    out["C1_mean_reversion"] = _frame(df.index, rsi_14_below_30_cross=c1)

    prior_low20 = low.rolling(20).min().shift(1)
    near_support = (close <= prior_low20 * 1.01) & (close >= prior_low20)
    bullish = close > opened
    out["C2_support_resistance"] = _frame(
        df.index, prior_low_20_within_1pct=near_support, bullish_bar=bullish)

    prev_close = close.shift(1)
    gap = (opened - prev_close) / prev_close
    rvol20 = ind.rvol(df, 20)
    close_position = (close - low) / (high - low).replace(0, np.nan)
    out["S1_gap_and_go"] = _frame(
        df.index, gap_up_4pct=gap >= .04, rvol20_2x=rvol20 >= 2,
        close_position_75pct=close_position >= .75)

    sma50, sma150 = close.rolling(50).mean(), close.rolling(150).mean()
    atr_pct = ind.atr_pct(df, 14)
    pivot10 = high.rolling(10).max().shift(1)
    avg_vol20 = volume.rolling(20).mean().shift(1)
    out["S2_vcp_breakout"] = _frame(
        df.index, sma50_gt_sma150=(close > sma150) & (sma50 > sma150),
        atr_pct_contraction20=atr_pct < atr_pct.shift(20),
        pivot10_break=close > pivot10, rvol20_1_5x=volume >= 1.5 * avg_vol20)

    rsi2 = ind.rsi(df, 2)
    sma200 = close.rolling(200).mean()
    rsi2_below5 = rsi2 < 5
    above_sma200 = close > sma200
    s4_cond = rsi2_below5 & above_sma200
    out["S4_rsi2_reversion"] = _frame(
        df.index, rsi_2_below_5=rsi2_below5, close_above_sma_200=above_sma200,
        rising_edge=_edge(s4_cond))

    pole = close.pct_change(20).rolling(30).max().shift(1) >= .30
    recent_peak = high.rolling(30).max()
    pullback = (recent_peak - low.rolling(10).min()) / recent_peak
    flag_break = close > high.rolling(10).max().shift(1)
    out["S5_high_tight_flag"] = _frame(
        df.index, pole20_30pct=pole, flag10_pullback_le25pct=pullback.shift(1) <= .25,
        flag_high_break=flag_break)

    out["S6_new_high_momentum"] = _frame(
        df.index, prior_high_252_break=close > high.rolling(252).max().shift(1),
        rvol20_1_5x=rvol20 >= 1.5)

    bb = ind.bollinger_bands(df, 20, 2.0)
    kc = ind.keltner_channels(df, 20, 1.5, 14)
    squeeze = (bb["upper"] < kc["upper"]) & (bb["lower"] > kc["lower"])
    release = squeeze.shift(1, fill_value=False) & ~squeeze
    mom = close - close.rolling(20).mean()
    out["S7_ttm_squeeze"] = _frame(
        df.index, bb20_inside_kc20_release=release,
        positive_rising_momentum=(mom > 0) & (mom > mom.shift(1)))

    atr14_valid = ind.atr(df, 14).notna()
    out["S8_lw_volatility_breakout"] = _frame(
        df.index, close_gt_open_plus_half_prior_range=(close > opened + .5 * (high - low).shift(1)) & atr14_valid)

    ema10 = close.ewm(span=10, adjust=False).mean()
    ema20 = close.ewm(span=20, adjust=False).mean()
    ema50 = close.ewm(span=50, adjust=False).mean()
    out["S9_ema_pullback_continuation"] = _frame(
        df.index, roc63_prior_ge30pct=close.pct_change(63).shift(1) >= .30,
        ema10_gt20_gt50=(ema10 > ema20) & (ema20 > ema50),
        ema20_touch_bounce=(low <= ema20) & (close > ema20) & (close > close.shift(1)))

    prior_low = low.rolling(20).min().shift(1)
    out["S10_turtle_soup_reversal"] = _frame(
        df.index, prior_low20_undercut_and_reclaim=(low < prior_low) & (close > prior_low))

    golden = close.rolling(50).mean() > close.rolling(200).mean()
    out["S11_golden_cross"] = _frame(df.index, sma50_cross_above_sma200=_edge(golden))

    dormant = close.pct_change(60).shift(1).abs() <= .15
    out["S12_episodic_pivot"] = _frame(
        df.index, prior_roc60_abs_le15pct=dormant, gap10pct=gap >= .10,
        rvol20_2_5x=rvol20 >= 2.5)

    bar_range = high - low
    prior_nr7 = (bar_range <= bar_range.rolling(7).min()).shift(1, fill_value=False)
    out["S13_nr7_breakout"] = _frame(
        df.index, prior_nr7=prior_nr7,
        prior_high_break=(close > high.shift(1)) & atr14_valid)

    dmi14 = ind.adx(df, 14)
    dmi_cond = (dmi14["plus_di"] > dmi14["minus_di"]) & (dmi14["adx"] > 25)
    out["S14_adx_trend_breakout"] = _frame(
        df.index, plus_di_cross_minus_di=_edge(dmi_cond), adx14_gt25=dmi14["adx"] > 25)

    hi252, lo252 = high.rolling(252).max(), low.rolling(252).min()
    bottom10 = (close - lo252) / (hi252 - lo252).replace(0, np.nan) <= .10
    s15_cond = bottom10 & (rsi14 < 30)
    out["S15_week52_low_reversal"] = _frame(
        df.index, range252_bottom10pct=bottom10, rsi14_below30_cross=_edge(s15_cond))

    turn = pd.Series(df.index.day == (df.index.days_in_month - 4), index=df.index)
    out["S16_turn_of_month"] = _frame(df.index, calendar_day_equals_month_end_minus4=turn)

    swing_hi, swing_lo = high.rolling(50).max(), low.rolling(50).min()
    swing_range = (swing_hi - swing_lo).replace(0, np.nan)
    level618, level382 = swing_hi - .618 * swing_range, swing_hi - .382 * swing_range
    zone = (low <= level382) & (low >= level618)
    out["S17_fibonacci_retracement_bounce"] = _frame(
        df.index, fib50_38_2_to61_8=zone,
        bullish_reclaim61_8=(close > opened) & (close > level618))

    idx = pd.Series(df.index, index=df.index)
    gaps = (idx.shift(-1) - idx).dt.days
    expected = np.where(df.index.dayofweek == 4, 3, 1)
    preholiday = (gaps > expected).fillna(False).shift(-1, fill_value=False)
    out["S18_pre_holiday_effect"] = _frame(df.index, session_before_preholiday_session=preholiday)

    for strategy, component in (
        ("S19_double_bottom_breakout", "causal_double_bottom_neckline_break"),
        ("S20_inverse_head_and_shoulders", "causal_inverse_head_shoulders_neckline_break"),
    ):
        pattern_fn = (pattern_events.double_bottom_breakout if strategy.startswith("S19")
                      else pattern_events.inverse_head_and_shoulders_breakout)
        entry = pattern_fn(df)
        out[strategy] = _frame(df.index, **{component: entry})

    s21_cond = rsi2_below5 & above_sma200
    out["S21_rsi2_sma200_connors_exit"] = _frame(
        df.index, rsi2_below5=rsi2_below5, close_above_sma200=above_sma200,
        rising_edge=_edge(s21_cond))

    ibs = ind.ibs(df)
    s22_cond = (rsi2 < 10) & (dmi14["adx"] < 20) & (ibs < .2)
    out["S22_rsi_adx_ibs"] = _frame(
        df.index, rsi2_below10=rsi2 < 10, adx14_below20=dmi14["adx"] < 20,
        ibs_below0_2=ibs < .2, rising_edge=_edge(s22_cond))

    macd = ind.macd(df, 12, 26, 9)
    macd_cross = (macd["macd"] > macd["signal"]) & ~(macd["macd"].shift(1) > macd["signal"].shift(1))
    out["S25_macd_rsi_sma200"] = _frame(
        df.index, macd_cross_up=macd_cross, rsi14_50_to70=rsi14.between(50, 70),
        close_above_sma200=above_sma200)

    s26_cond = (rsi14 < 30) & above_sma200
    out["S26_rsi14_sma200_dip"] = _frame(
        df.index, rsi14_below30=rsi14 < 30, close_above_sma200=above_sma200,
        rising_edge=_edge(s26_cond))
    return out


def recomposed_entries(df: pd.DataFrame) -> dict[str, pd.Series]:
    return {strategy: components.all(axis=1) for strategy, components in single_component_frames(df).items()}


def single_name_parity(df: pd.DataFrame) -> pd.DataFrame:
    rows = []
    components = single_component_frames(df)
    for strategy, frame in components.items():
        rebuilt = frame.all(axis=1)
        oracle = preserved.SINGLE_NAME[strategy](df)["entry"].eq(1)
        mismatch = rebuilt.ne(oracle)
        rows.append({
            "strategy": strategy,
            "component_count": int(frame.shape[1]),
            "oracle_signals": int(oracle.sum()),
            "rebuilt_signals": int(rebuilt.sum()),
            "mismatch_rows": int(mismatch.sum()),
            "exact_match": bool(not mismatch.any()),
        })
    return pd.DataFrame(rows)
