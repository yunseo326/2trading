"""Re-run historically defined external-project strategies without inventing rules.

Reads the imported ``C:/Users/SAMSUNG/trading`` project and writes only to this
workspace.  The configuration mirrors that project's ``run_s1_s20_batch.py``:
one canonical configuration, fixed historical snapshot universe, RR=3.0, and
the strategy module's original ATR stop defaults.
"""
from __future__ import annotations

import os
import sys
import traceback
import types
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = Path(r"C:\Users\SAMSUNG\trading")
OUT = ROOT / "results"
OUT.mkdir(exist_ok=True)
STAMP = "2026-09-13"

os.chdir(SOURCE)
sys.path.insert(0, str(SOURCE))
sys.path.insert(1, str(ROOT / ".runtime_pkgs"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

# FinanceDataReader is only a cache-miss backend here.  Keep the rerun offline:
# cached parquet reads work normally, while any missing symbol becomes an
# explicit exception instead of silently downloading or changing the universe.
if "FinanceDataReader" not in sys.modules:
    fdr_stub = types.ModuleType("FinanceDataReader")
    def _offline_only(*args, **kwargs):
        raise RuntimeError("offline rerun: FinanceDataReader cache miss")
    fdr_stub.DataReader = _offline_only
    fdr_stub.StockListing = _offline_only
    sys.modules["FinanceDataReader"] = fdr_stub
import data as dt  # noqa: E402
import engine as eng  # noqa: E402
import strategies as strat  # noqa: E402
import tournament as tour  # noqa: E402
import walkforward as wf  # noqa: E402


SINGLE_NAME_REMAINING = [
    "S1_gap_and_go", "S2_vcp_breakout", "S5_high_tight_flag",
    "S6_new_high_momentum", "S7_ttm_squeeze",
    "S9_ema_pullback_continuation", "S11_golden_cross",
    "S12_episodic_pivot", "C1_mean_reversion", "C2_support_resistance",
    "S15_week52_low_reversal", "S19_double_bottom_breakout",
    "S20_inverse_head_and_shoulders",
]
CROSS_SECTIONAL_NAMES = ["A3_cross_sectional_momentum", "C3_low_volatility"]
EXTRA_SINGLE_NAME = [
    "A2_timeseries_momentum", "S4_rsi2_reversion", "S10_turtle_soup_reversal",
    "S16_turn_of_month", "S18_pre_holiday_effect",
]
MARKETS = ["US", "KR"]
SCREEN_END = "2024-12-30"
RR = 3.0
MIN_ENTRY = {"US": pd.Timestamp("2010-01-01"), "KR": pd.Timestamp("2018-01-01")}


def get_universe(market: str) -> dict[str, pd.DataFrame]:
    cfg = wf.FOLD_CONFIG[market]
    if market == "US":
        suffix = f"_{cfg['candidate_start']}_{wf.END}.parquet"
        symbols = sorted(
            p.name[len("US_"):-len(suffix)]
            for p in (SOURCE / "data_cache").glob(f"US_*{suffix}")
        )
    else:
        # The imported copy contains no KR price cache.  Do not download a
        # new/current universe, because that would change the historical test.
        symbols = []
    if not symbols:
        raise RuntimeError(f"historical {market} cached universe unavailable")
    candidate_data = dt.fetch_universe(
        symbols, cfg["candidate_start"], wf.END, use_cache=True
    )
    original_fetch = dt.fetch_ohlcv
    def cached_benchmark_fetch(symbol, start, end, use_cache=True):
        if market == "US" and symbol == dt.BENCHMARK["US"]:
            path = SOURCE / "data_cache" / "US_US500_2006-09-01_2026-08-26.parquet"
            frame = pd.read_parquet(path)
            return frame.loc[pd.Timestamp(start):pd.Timestamp(end)]
        return original_fetch(symbol, start, end, use_cache=use_cache)
    dt.fetch_ohlcv = cached_benchmark_fetch
    try:
        ranked = dt.screen_surge_universe(
            None, market, start=cfg["candidate_start"], end=SCREEN_END,
            lookback=tour.SCREEN_LOOKBACK, top_n=tour.TOP_N[market],
            min_avg_dollar_vol=tour.MIN_DOLLAR_VOL[market], universe=candidate_data,
        )
    finally:
        dt.fetch_ohlcv = original_fetch
    return {s: candidate_data[s] for s in ranked.index}


def session_fields(universe: dict[str, pd.DataFrame], symbol: str,
                   entry_date, exit_date) -> tuple[object, object]:
    df = universe.get(symbol)
    if df is None:
        return pd.NaT, np.nan
    idx = pd.DatetimeIndex(df.index)
    entry = pd.Timestamp(entry_date)
    exit_ = pd.Timestamp(exit_date)
    ep = idx.get_indexer([entry])[0]
    xp = idx.get_indexer([exit_])[0]
    signal_date = idx[ep - 1] if ep > 0 else pd.NaT
    holding_days = float(xp - ep) if ep >= 0 and xp >= ep else np.nan
    return signal_date, holding_days


def trade_rows(strategy: str, market: str, universe: dict[str, pd.DataFrame], trades):
    version = (
        "canonical v1 | fixed snapshot screen=2024-12-30 | RR=3.0 | "
        "ATR stop defaults | shared-capital portfolio"
    )
    rows = []
    for t in trades:
        ticker = str(t.symbol)
        signal_date, holding_days = session_fields(
            universe, ticker, t.entry_date, t.exit_date
        )
        entry_price = float(t.entry_price)
        exit_price = float(t.exit_price)
        trade_return = exit_price / entry_price - 1.0
        hdr = ((1.0 + trade_return) ** (1.0 / holding_days) - 1.0
               if pd.notna(holding_days) and holding_days > 0 and trade_return > -1
               else np.nan)
        rows.append({
            "strategy_name": strategy,
            "version": version,
            "market": market,
            "ticker": ticker,
            "signal_date": signal_date,
            "entry_date": pd.Timestamp(t.entry_date),
            "entry_price": entry_price,
            "exit_date": pd.Timestamp(t.exit_date),
            "exit_price": exit_price,
            "holding_days": holding_days,
            "trade_return": trade_return,
            "holding_day_return": hdr,
            "exit_reason": getattr(t, "exit_reason", "scheduled_rebalance"),
            "shares": float(t.shares),
            "pnl_dollars": float(t.pnl),
            "source_project": "imported_trading_project",
            "execution_basis": "historical canonical rerun",
        })
    return rows


def summarize(group: pd.DataFrame) -> dict:
    n = len(group)
    first = group["signal_date"].min()
    last = group["exit_date"].max()
    years = (last - first).days / 365.25 if pd.notna(first) and pd.notna(last) else np.nan
    top_n = max(1, int(np.ceil(n * 0.05))) if n else 0
    total = group["trade_return"].sum()
    top_sum = group.nlargest(top_n, "trade_return")["trade_return"].sum() if n else np.nan
    return {
        "trades": n,
        "first_signal_date": first,
        "last_exit_date": last,
        "years": years,
        "trades_per_year": n / years if years and years > 0 else np.nan,
        "mean_trade_return": group["trade_return"].mean(),
        "median_trade_return": group["trade_return"].median(),
        "mean_holding_day_return": group["holding_day_return"].mean(),
        "median_holding_day_return": group["holding_day_return"].median(),
        "top_5pct_trade_count": top_n,
        "top_5pct_contribution": top_sum / total if pd.notna(total) and abs(total) > 1e-15 else np.nan,
        "sum_trade_return": total,
    }


def main() -> None:
    detail_path = OUT / f"rerun_missing_external_trade_records_{STAMP}.csv"
    cross_only = "--cross-only" in sys.argv
    extra_only = "--extra-only" in sys.argv
    if (cross_only or extra_only) and detail_path.exists():
        prior = pd.read_csv(detail_path, encoding="utf-8-sig")
        replacing = CROSS_SECTIONAL_NAMES if cross_only else EXTRA_SINGLE_NAME
        prior = prior[~prior["strategy_name"].isin(replacing)]
        all_rows: list[dict] = prior.to_dict("records")
    else:
        all_rows = []
    exceptions: list[dict] = []
    for market in MARKETS:
        try:
            universe = get_universe(market)
        except Exception as exc:
            exceptions.append({"strategy_name": "ALL", "market": market,
                               "stage": "universe", "error": repr(exc)})
            continue
        print(f"{market}: {len(universe)} symbols", flush=True)
        names = EXTRA_SINGLE_NAME if extra_only else ([] if cross_only else SINGLE_NAME_REMAINING)
        for name in names:
            try:
                fn = strat.SINGLE_NAME[name]
                signals = {s: fn(df) for s, df in universe.items()}
                trades, _ = eng.backtest_portfolio(
                    universe, signals, market=market, rr=RR, dynamic_slippage=True
                )
                trades = [t for t in trades if t.entry_date >= MIN_ENTRY[market]]
                all_rows.extend(trade_rows(name, market, universe, trades))
                print(f"{name}/{market}: {len(trades)}", flush=True)
            except Exception as exc:
                exceptions.append({"strategy_name": name, "market": market,
                                   "stage": "backtest", "error": repr(exc),
                                   "traceback": traceback.format_exc(limit=2)})
        for name in ([] if extra_only else CROSS_SECTIONAL_NAMES):
            try:
                panel = dt.close_panel(universe)
                weights = strat.CROSS_SECTIONAL[name](panel)
                _, trades = eng.backtest_cross_sectional(universe, weights, market=market)
                trades = [t for t in trades if t.exit_date >= MIN_ENTRY[market]]
                all_rows.extend(trade_rows(name, market, universe, trades))
                print(f"{name}/{market}: {len(trades)}", flush=True)
            except Exception as exc:
                exceptions.append({"strategy_name": name, "market": market,
                                   "stage": "backtest", "error": repr(exc),
                                   "traceback": traceback.format_exc(limit=2)})

    detail = pd.DataFrame(all_rows)
    for col in ["signal_date", "entry_date", "exit_date"]:
        if col in detail:
            detail[col] = pd.to_datetime(detail[col], errors="coerce")
    detail.to_csv(detail_path, index=False, encoding="utf-8-sig")
    metrics_rows = []
    if not detail.empty:
        for keys, group in detail.groupby(["strategy_name", "version", "market"], sort=True):
            metrics_rows.append(dict(zip(["strategy_name", "version", "market"], keys),
                                     **summarize(group)))
    pd.DataFrame(metrics_rows).to_csv(
        OUT / f"rerun_missing_external_trade_metrics_{STAMP}.csv",
        index=False, encoding="utf-8-sig"
    )
    pd.DataFrame(exceptions).to_csv(
        OUT / f"rerun_missing_external_exceptions_{STAMP}.csv",
        index=False, encoding="utf-8-sig"
    )
    print(f"DONE: {len(detail)} trades, {len(metrics_rows)} strategy-market rows, "
          f"{len(exceptions)} exceptions", flush=True)


if __name__ == "__main__":
    main()
