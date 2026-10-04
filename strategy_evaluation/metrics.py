"""Single source of metric definitions. Fractions, not percent points."""
from __future__ import annotations

import numpy as np
import pandas as pd

METRICS_VERSION = "core-v6-output-2"
TOP_5PCT_DEFINITION = "TOP_5PCT_POSITIVE_PROFIT_SHARE_V1"


def trade_metrics(trades: pd.DataFrame, start, end) -> dict:
    n = len(trades)
    years = (pd.Timestamp(end) - pd.Timestamp(start)).days / 365.25
    out = dict(trade_count=n, start_date=str(start), end_date=str(end),
               trades_per_year=n / years if years > 0 else 0.0,
               short_backtest_warning=pd.Timestamp(end) < pd.Timestamp(start) + pd.DateOffset(years=1),
               top_5pct_contribution=None,
               top_5pct_definition=TOP_5PCT_DEFINITION,
               metrics_version=METRICS_VERSION)
    metric_columns = ["trade_return", "holding_day_return", "holding_days"]
    metric_columns += [c for c in ("gross_trade_return", "transaction_cost_return") if c in trades.columns]
    for col in metric_columns:
        values = trades[col] if n else pd.Series(dtype=float)
        out[f"mean_{col}"] = float(values.mean()) if n else None
        out[f"median_{col}"] = float(values.median()) if n else None
    for q in (25, 75, 90):
        out[f"holding_days_p{q}"] = float(trades.holding_days.quantile(q / 100)) if n else None
    out["max_holding_days"] = int(trades.holding_days.max()) if n else None
    r = trades.trade_return if n else pd.Series(dtype=float)
    out["win_rate"] = float((r > 0).mean()) if n else None
    out["average_win"] = float(r[r > 0].mean()) if (r > 0).any() else None
    out["average_loss"] = float(r[r < 0].mean()) if (r < 0).any() else None
    # Fixed notional means positive return share equals positive dollar-profit share.
    profitable = r[r > 0].sort_values(ascending=False)
    if len(profitable):
        top_count = max(1, int(np.ceil(len(profitable) * 0.05)))
        out["top_5pct_contribution"] = float(profitable.iloc[:top_count].sum() / profitable.sum())
    return out


def scorecard(positions, daily, rejected, data_errors, start, end) -> dict:
    closed = positions[positions.status.eq("COMPLETED")]
    out = trade_metrics(closed, start, end)
    for source, label in (("open_positions_count", "concurrent_positions"), ("used_capital", "used_capital")):
        out[f"average_{label}"] = float(daily[source].mean()) if len(daily) else 0.0
        out[f"peak_{label}"] = float(daily[source].max()) if len(daily) else 0.0
    out["peak_same_ticker_positions"] = int(daily.peak_same_ticker_positions.max()) if len(daily) else 0
    out["peak_ticker_concentration"] = float(daily.peak_ticker_concentration.max()) if len(daily) else 0.0
    out["rejected_entry_candidate_events"] = len(rejected)
    missing = data_errors[data_errors.exception_type.eq("DATA_MISSING")]
    out["data_missing_events"] = len(missing)
    out["data_missing_tickers"] = missing.ticker.nunique()
    out["open_positions_at_end"] = int(positions.status.eq("OPEN_AT_END").sum())
    out["screening_only"] = True
    return out


def diagnostics(positions, start, end):
    closed = positions[positions.status.eq("COMPLETED")]
    regimes = [dict(entry_regime=r, **trade_metrics(closed[closed.entry_regime.eq(r)], start, end))
               for r in ("BULL", "BEAR", "SIDEWAYS", "UNKNOWN")]
    years = []
    for year in range(start.year, end.year + 1):
        group = closed[pd.to_datetime(closed.exit_date).dt.year.eq(year)]
        lo, hi = max(start, pd.Timestamp(year, 1, 1).date()), min(end, pd.Timestamp(year, 12, 31).date())
        years.append(dict(exit_year=year, **trade_metrics(group, lo, hi)))
    return pd.DataFrame(regimes), pd.DataFrame(years)
