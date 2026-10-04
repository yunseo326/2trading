"""Fill price/signal fields for already-selected imported trade journals.

No selection is changed. Entry fills are rebuilt from the same cached open and
dynamic-slippage formula. Exit fills are algebraically recovered from each
persisted selected trade return and the original US sell fee.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
SOURCE = Path(r"C:\Users\SAMSUNG\trading")
OUT = ROOT / "results"
STAMP = "2026-09-13"
sys.path.insert(0, str(ROOT / ".runtime_pkgs"))

import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
BASE_SLIP = 0.0005
REF_ADV = 50_000_000.0
MAX_MULT = 10.0
SELL_TAX = 0.0000278


def price_path(symbol: str) -> Path:
    paths = list((SOURCE / "data_cache").glob(f"US_{symbol}_*.parquet"))
    if not paths:
        raise FileNotFoundError(f"cached price unavailable: {symbol}")
    return max(paths, key=lambda p: p.name.split("_")[-1])


_CACHE: dict[str, pd.DataFrame] = {}


def prices(symbol: str) -> pd.DataFrame:
    if symbol not in _CACHE:
        _CACHE[symbol] = pd.read_parquet(price_path(symbol)).sort_index()
    return _CACHE[symbol]


def entry_and_signal(symbol: str, entry_date) -> tuple[float, object, float]:
    df = prices(symbol)
    date = pd.Timestamp(entry_date)
    loc = df.index.get_indexer([date])[0]
    if loc < 0:
        raise KeyError(f"{symbol} missing entry date {date.date()}")
    adv = (df["close"] * df["volume"]).rolling(20).mean().shift(1).iloc[loc]
    mult = MAX_MULT if not np.isfinite(adv) or adv <= 0 else min(max((REF_ADV / adv) ** 0.5, 1.0), MAX_MULT)
    fill = float(df["open"].iloc[loc]) * (1.0 + BASE_SLIP * mult)
    signal = df.index[loc - 1] if loc > 0 else pd.NaT
    return fill, signal, float(loc)


def holding_sessions(symbol: str, entry_date, exit_date) -> float:
    idx = prices(symbol).index
    ep = idx.get_indexer([pd.Timestamp(entry_date)])[0]
    xp = idx.get_indexer([pd.Timestamp(exit_date)])[0]
    return float(xp - ep) if ep >= 0 and xp >= ep else np.nan


def row(strategy, version, symbol, entry_date, exit_date, selected_return,
        reason, source_family):
    entry, signal, _ = entry_and_signal(symbol, entry_date)
    # US commission is zero. selected_return is net of the sell-side SEC fee.
    exit_price = entry * (1.0 + float(selected_return)) / (1.0 - SELL_TAX)
    ret = exit_price / entry - 1.0
    hold = holding_sessions(symbol, entry_date, exit_date)
    hdr = (1.0 + ret) ** (1.0 / hold) - 1.0 if hold > 0 and ret > -1 else np.nan
    return {
        "strategy_name": strategy, "version": version, "market": "US",
        "ticker": symbol, "signal_date": signal, "entry_date": pd.Timestamp(entry_date),
        "entry_price": entry, "exit_date": pd.Timestamp(exit_date),
        "exit_price": exit_price, "holding_days": hold, "trade_return": ret,
        "holding_day_return": hdr, "exit_reason": reason, "shares": np.nan,
        "pnl_dollars": np.nan, "source_project": "imported_trading_project",
        "execution_basis": source_family,
    }


def summary(g: pd.DataFrame) -> dict:
    n = len(g); first = g.signal_date.min(); last = g.exit_date.max()
    years = (last - first).days / 365.25
    top_n = max(1, int(np.ceil(n * .05)))
    total = g.trade_return.sum(); top = g.nlargest(top_n, "trade_return").trade_return.sum()
    return {
        "trades": n, "first_signal_date": first, "last_exit_date": last,
        "years": years, "trades_per_year": n / years if years > 0 else np.nan,
        "mean_trade_return": g.trade_return.mean(),
        "median_trade_return": g.trade_return.median(),
        "mean_holding_day_return": g.holding_day_return.mean(),
        "median_holding_day_return": g.holding_day_return.median(),
        "top_5pct_trade_count": top_n,
        "top_5pct_contribution": top / total if abs(total) > 1e-15 else np.nan,
        "sum_trade_return": total,
    }


def main():
    rows, errors = [], []
    honest = pd.read_csv(SOURCE / "honest_walkforward_trades.csv")
    for r in honest.itertuples(index=False):
        try:
            rows.append(row(r.strategy,
                "v1 honest point-in-time | historical winning capacity/rotation",
                r.symbol, r.entry_date, r.exit_date, r.pnl_pct, r.exit_reason,
                "selected honest point-in-time ledger; price fields reconstructed"))
        except Exception as exc:
            errors.append({"strategy": r.strategy, "ticker": r.symbol,
                           "entry_date": r.entry_date, "error": repr(exc)})

    payload = json.loads((SOURCE / "artifact_build" / "capacity_journal_best.json").read_text(encoding="utf-8"))
    full_names = {
        "S21": "S21_rsi2_sma200_connors_exit",
        "S22": "S22_rsi_adx_ibs",
        "S23": "S23_momentum_12_1",
        "S24": "S24_week52_high_proximity",
    }
    cols = payload["columns"]
    for code, records in payload["journal"].items():
        cfg = payload["best_config"][code]
        version = f"v1 capacity final | capacity={cfg['capacity']} | rotation={cfg['rotation']} | sizing={cfg['sizing_mode']}"
        for values in records:
            rec = dict(zip(cols, values))
            try:
                rows.append(row(full_names[code], version, rec["symbol"],
                                rec["entry_date"], rec["exit_date"], rec["pnl_pct"],
                                rec["exit_reason"],
                                "selected capacity ledger; price fields reconstructed"))
            except Exception as exc:
                errors.append({"strategy": full_names[code], "ticker": rec["symbol"],
                               "entry_date": rec["entry_date"], "error": repr(exc)})

    detail = pd.DataFrame(rows)
    pd.DataFrame(errors).to_csv(
        OUT / f"reconstructed_imported_selected_exceptions_{STAMP}.csv",
        index=False, encoding="utf-8-sig")
    if detail.empty:
        raise RuntimeError(f"No trade could be reconstructed; {len(errors)} errors saved")
    detail.to_csv(OUT / f"reconstructed_imported_selected_trade_records_{STAMP}.csv",
                  index=False, encoding="utf-8-sig")
    metrics = []
    for keys, g in detail.groupby(["strategy_name", "version", "market"], sort=True):
        metrics.append(dict(zip(["strategy_name", "version", "market"], keys), **summary(g)))
    pd.DataFrame(metrics).to_csv(
        OUT / f"reconstructed_imported_selected_trade_metrics_{STAMP}.csv",
        index=False, encoding="utf-8-sig")
    pd.DataFrame(errors).to_csv(
        OUT / f"reconstructed_imported_selected_exceptions_{STAMP}.csv",
        index=False, encoding="utf-8-sig")
    print(f"DONE {len(detail)} trades, {len(metrics)} versions, {len(errors)} errors")


if __name__ == "__main__":
    main()
