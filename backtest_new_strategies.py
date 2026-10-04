"""Run the causal residual, PCA, multi-low trend and momentum strategy study.

Examples
--------
Full cached S&P 500 study (missing factor ETFs are downloaded and cached)::

    python backtest_new_strategies.py

Small smoke run::

    python backtest_new_strategies.py --tickers AAPL,MSFT,NVDA --strategies trend,short_momentum
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from dataclasses import asdict, dataclass
from datetime import date
from html import escape
from pathlib import Path

import numpy as np
import pandas as pd

from config import DataConfig
from data_fetch import fetch_price_data_cached
from portfolio_backtest import PortfolioPolicy, simulate_portfolio
from report_design import CSS, FONTS, tbl
from strategy.research_strategies import (
    SECTOR_ETFS,
    TradeRule,
    causal_factor_residuals,
    causal_pca_residuals,
    close_matrix,
    confirmed_trend_retouch,
    cumulative_residual_level,
    event_trades,
    log_returns,
    month_end_signal_dates,
    normalize_ohlcv,
    rolling_rmse_lower_state,
    rolling_zscore,
)
from universe import load_sp500_universe

ROOT = Path(__file__).parent
PRICE_CACHE = ROOT / "cache" / "prices"
RESULTS = ROOT / "results"
REPORTS = ROOT / "reports"
DEFAULT_START = pd.Timestamp("2016-01-01")
POLICY = PortfolioPolicy("equal10_score", max_positions=10, position_pct=0.10,
                         priority="score_desc")

ALL_GROUPS = (
    "sector_rmse", "sector_mean_reversion", "sector_reversal",
    "pca_rmse", "pca_mean_reversion", "trend",
    "sector_neutral_momentum", "short_momentum", "residual_momentum", "pead",
)


@dataclass(frozen=True)
class VersionSpec:
    group: str
    strategy: str
    version: str
    parameters: dict


def version_specs() -> list[VersionSpec]:
    specs: list[VersionSpec] = []
    for window in (60, 120):
        specs.append(VersionSpec("sector_rmse", "Sector Residual RMSE2", f"OLS{window}",
                                 {"factor_window": window, "channel_window": 250,
                                  "refit_every": 21, "rmse_mult": 2.0, "max_hold": 60}))
        specs.append(VersionSpec("sector_mean_reversion", "Sector-factor Residual Mean Reversion",
                                 f"OLS{window}", {"factor_window": window, "z_window": 60,
                                                   "entry_z": -2.0, "exit_z": 0.0,
                                                   "max_hold": 60}))
    for label, payload in (
        ("5D", {"lookback": 5}), ("20D", {"lookback": 20}),
        ("Blend5D20D", {"lookbacks": [5, 20], "weights": [0.5, 0.5]}),
    ):
        specs.append(VersionSpec("sector_reversal", "Sector Residual Reversal Ranking", label,
                                 {**payload, "hold_sessions": 5, "rebalance": "daily"}))
    for window, components in ((60, 3), (120, 3), (60, 5)):
        suffix = f"PCA{window}_K{components}"
        common = {"pca_window": window, "components": components, "refit_every": 21,
                  "min_universe": 100}
        specs.append(VersionSpec("pca_rmse", "PCA Residual RMSE2", suffix,
                                 {**common, "channel_window": 250, "rmse_mult": 2.0,
                                  "max_hold": 60}))
        specs.append(VersionSpec("pca_mean_reversion", "PCA Residual Mean Reversion", suffix,
                                 {**common, "z_window": 60, "entry_z": -2.0,
                                  "exit_z": 0.0, "max_hold": 60}))
    for right, scale in ((5, "Weekly"), (12, "Monthly"), (45, "Long")):
        for robust in (False, True):
            label = f"Trend_{scale}_{'Robust' if robust else 'Raw'}"
            specs.append(VersionSpec("trend", "Multiple-low Trend Retouch", label,
                                     {"confirmation_right": right, "robust": robust,
                                      "max_points": 5, "min_points": 3, "min_r2": 0.6,
                                      "atr_length": 14, "distance_atr": [0.0, 0.5],
                                      "max_hold": 60}))
    for label, lookback, skip in (("12-1", 252, 21), ("9-1", 189, 21), ("12-2", 252, 42)):
        specs.append(VersionSpec("sector_neutral_momentum", "12-1 Sector-neutral Momentum",
                                 label, {"lookback": lookback, "skip": skip,
                                         "rebalance": "monthly", "top_n": 10}))
    for lookback in (63, 21, 126):
        specs.append(VersionSpec("short_momentum", "Short Cross-sectional Momentum",
                                 f"MOM{lookback}", {"lookback": lookback,
                                                   "rebalance": "monthly", "top_n": 10}))
        specs.append(VersionSpec("residual_momentum", "Residual Momentum",
                                 f"RESMOM{lookback}", {"factor_window": 60,
                                                      "lookback": lookback,
                                                      "rebalance": "monthly", "top_n": 10}))
    for version in ("PEAD_Only", "Revision_Only", "PEAD_Plus_Revision"):
        specs.append(VersionSpec("pead", "PEAD + Estimate Revision", version,
                                 {"status_reason": "POINT_IN_TIME_ESTIMATE_DATA_UNAVAILABLE"}))
    return specs


def _price_path(ticker: str) -> Path | None:
    candidates = sorted(PRICE_CACHE.glob(f"{ticker.replace('/', '_')}_1d_*.parquet"))
    if not candidates:
        return None
    def preference(path: Path):
        name = path.name
        return ("20y" in name, "10y" in name, path.stat().st_size)
    return max(candidates, key=preference)


def load_cached_price(ticker: str) -> pd.DataFrame | None:
    path = _price_path(ticker)
    if path is None:
        return None
    return normalize_ohlcv(pd.read_parquet(path))


def load_factor_price(ticker: str, allow_fetch: bool) -> tuple[pd.DataFrame | None, str]:
    path = PRICE_CACHE / f"{ticker}_1d_20y.parquet"
    if path.is_file():
        return normalize_ohlcv(pd.read_parquet(path)), "CACHE"
    if not allow_fetch:
        return None, "MISSING_CACHE"
    try:
        frame = fetch_price_data_cached(DataConfig(ticker=ticker, interval="1d", period="20y"),
                                        max_age_hours=24 * 365)
        return normalize_ohlcv(frame), "YFINANCE_AUTO_ADJUSTED"
    except Exception as exc:
        return None, f"FETCH_FAILED:{type(exc).__name__}:{exc}"


def _top_rows(scores: pd.Series, top_n: int, ascending: bool) -> pd.Series:
    valid = scores.dropna().rename_axis("ticker").reset_index(name="score")
    if valid.empty:
        return pd.Series(dtype=float)
    valid["ticker"] = valid.ticker.astype(str)
    valid = valid.sort_values(["score", "ticker"], ascending=[ascending, True], kind="mergesort")
    result = valid.head(top_n).set_index("ticker").score
    return result


def fixed_hold_rank_trades(
    scores: pd.DataFrame,
    prices: dict[str, pd.DataFrame],
    signal_dates: pd.DatetimeIndex,
    strategy: str,
    version: str,
    start: pd.Timestamp,
    end: pd.Timestamp,
    hold_sessions: int,
    ascending: bool,
    top_n: int = 10,
) -> tuple[list[dict], list[dict]]:
    calendar = scores.index
    trades, exceptions = [], []
    for signal_date in signal_dates:
        if signal_date not in scores.index or signal_date < start or signal_date > end:
            continue
        signal_pos = int(calendar.get_loc(signal_date))
        entry_pos = signal_pos + 1
        exit_pos = entry_pos + hold_sessions
        if exit_pos >= len(calendar) or calendar[exit_pos] > end:
            exceptions.append({"date": signal_date, "category": "OPEN_AT_DATA_END",
                               "strategy": strategy, "version": version})
            continue
        selected = _top_rows(scores.loc[signal_date], top_n, ascending)
        for ticker, raw_score in selected.items():
            frame = prices.get(str(ticker))
            entry_date, exit_date = calendar[entry_pos], calendar[exit_pos]
            if (frame is None or entry_date not in frame.index or exit_date not in frame.index
                    or not np.isfinite([frame.at[entry_date, "Open"], frame.at[exit_date, "Open"]]).all()):
                exceptions.append({"ticker": ticker, "date": signal_date,
                                   "category": "MISSING_EXECUTION_BAR",
                                   "strategy": strategy, "version": version})
                continue
            entry_price = float(frame.at[entry_date, "Open"])
            exit_price = float(frame.at[exit_date, "Open"])
            selection = -float(raw_score) if ascending else float(raw_score)
            trades.append({
                "strategy": strategy, "version": version, "ticker": ticker,
                "signal_date": signal_date, "event_date": signal_date,
                "entry_date": entry_date, "entry_price": entry_price,
                "exit_date": exit_date, "exit_price": exit_price,
                "exit_reason": f"fixed_hold_{hold_sessions}", "exit_timing": "open",
                "score": float(raw_score), "selection_score": selection,
                "return_pct": (exit_price / entry_price - 1.0) * 100.0,
            })
    return trades, exceptions


def monthly_rank_trades(
    scores: pd.DataFrame,
    prices: dict[str, pd.DataFrame],
    strategy: str,
    version: str,
    start: pd.Timestamp,
    end: pd.Timestamp,
    top_n: int = 10,
) -> tuple[list[dict], list[dict]]:
    dates = month_end_signal_dates(scores.index[scores.index <= end])
    calendar = scores.index
    entries: list[tuple[pd.Timestamp, pd.Timestamp]] = []
    for signal_date in dates:
        pos = int(calendar.get_loc(signal_date))
        if pos + 1 < len(calendar) and calendar[pos + 1] <= end:
            entries.append((signal_date, calendar[pos + 1]))
    trades, exceptions = [], []
    for i, (signal_date, entry_date) in enumerate(entries[:-1]):
        if signal_date < start:
            continue
        exit_date = entries[i + 1][1]
        selected = _top_rows(scores.loc[signal_date], top_n, ascending=False)
        for ticker, raw_score in selected.items():
            frame = prices.get(str(ticker))
            if (frame is None or entry_date not in frame.index or exit_date not in frame.index
                    or not np.isfinite([frame.at[entry_date, "Open"], frame.at[exit_date, "Open"]]).all()):
                exceptions.append({"ticker": ticker, "date": signal_date,
                                   "category": "MISSING_EXECUTION_BAR",
                                   "strategy": strategy, "version": version})
                continue
            entry_price = float(frame.at[entry_date, "Open"])
            exit_price = float(frame.at[exit_date, "Open"])
            trades.append({
                "strategy": strategy, "version": version, "ticker": ticker,
                "signal_date": signal_date, "event_date": signal_date,
                "entry_date": entry_date, "entry_price": entry_price,
                "exit_date": exit_date, "exit_price": exit_price,
                "exit_reason": "monthly_rebalance", "exit_timing": "open",
                "score": float(raw_score), "selection_score": float(raw_score),
                "return_pct": (exit_price / entry_price - 1.0) * 100.0,
            })
    if entries:
        exceptions.append({"date": entries[-1][0], "category": "OPEN_AT_DATA_END",
                           "strategy": strategy, "version": version})
    return trades, exceptions


def sector_relative_return_scores(
    closes: pd.DataFrame,
    sector_closes: pd.DataFrame,
    ticker_to_sector: dict[str, str],
    lookback: int,
) -> pd.DataFrame:
    stock_ret = closes / closes.shift(lookback) - 1.0
    result = pd.DataFrame(np.nan, index=closes.index, columns=closes.columns)
    for ticker in closes:
        sector = ticker_to_sector.get(str(ticker))
        if sector in sector_closes:
            result[ticker] = stock_ret[ticker] - (
                sector_closes[sector] / sector_closes[sector].shift(lookback) - 1.0
            )
    return result


def sector_standardize(scores: pd.DataFrame, ticker_to_sector: dict[str, str]) -> pd.DataFrame:
    result = pd.DataFrame(np.nan, index=scores.index, columns=scores.columns)
    groups: dict[str, list[str]] = {}
    for ticker in scores:
        groups.setdefault(ticker_to_sector.get(str(ticker), "UNKNOWN"), []).append(str(ticker))
    for tickers in groups.values():
        block = scores[tickers]
        mean = block.mean(axis=1)
        std = block.std(axis=1, ddof=0).replace(0, np.nan)
        result[tickers] = block.sub(mean, axis=0).div(std, axis=0)
    return result


def _metrics(equity: pd.DataFrame, accepted: pd.DataFrame, summary: dict,
             spy: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> dict:
    result = dict(summary)
    daily = pd.to_numeric(equity.get("daily_return_pct"), errors="coerce").dropna() / 100.0
    result["sharpe"] = float(np.sqrt(252) * daily.mean() / daily.std(ddof=0)) \
        if len(daily) > 1 and daily.std(ddof=0) > 0 else np.nan
    result["calmar"] = result["cagr_pct"] / abs(result["max_dd_pct"]) \
        if result.get("max_dd_pct") else np.nan
    result["avg_gross_exposure_pct"] = float(equity.gross_exposure_pct.mean()) \
        if "gross_exposure_pct" in equity else np.nan
    if accepted.empty:
        result.update({"win_rate_pct": np.nan, "avg_trade_return_pct": np.nan,
                       "median_trade_return_pct": np.nan, "annual_turnover_pct": 0.0})
    else:
        returns = pd.to_numeric(accepted.return_pct, errors="coerce")
        result["win_rate_pct"] = float((returns > 0).mean() * 100)
        result["avg_trade_return_pct"] = float(returns.mean())
        result["median_trade_return_pct"] = float(returns.median())
        years = max((end - start).days / 365.25, 1e-9)
        avg_nav = float(equity.nav.mean()) if "nav" in equity and len(equity) else 100_000.0
        result["annual_turnover_pct"] = float(
            accepted.selected_position_size.sum() * 2 / avg_nav / years * 100
        )
    bench = spy.loc[(spy.index >= start) & (spy.index <= end), "Close"].dropna()
    if len(bench) > 1:
        years = max((bench.index[-1] - bench.index[0]).days / 365.25, 1e-9)
        result["spy_total_return_pct"] = float((bench.iloc[-1] / bench.iloc[0] - 1) * 100)
        result["spy_cagr_pct"] = float((bench.iloc[-1] / bench.iloc[0]) ** (1 / years) * 100 - 100)
    else:
        result["spy_total_return_pct"] = result["spy_cagr_pct"] = np.nan
    return result


def annual_metrics(equity: pd.DataFrame, strategy: str, version: str) -> pd.DataFrame:
    rows = []
    if equity.empty:
        return pd.DataFrame()
    data = equity.copy()
    data["date"] = pd.to_datetime(data.date)
    for year, group in data.groupby(data.date.dt.year):
        group = group.sort_values("date")
        first_ret = float(group.daily_return_pct.iloc[0]) / 100.0
        start_nav = float(group.nav.iloc[0]) / (1 + first_ret) if 1 + first_ret else np.nan
        end_nav = float(group.nav.iloc[-1])
        ret = (end_nav / start_nav - 1) * 100 if start_nav > 0 else np.nan
        running = np.maximum.accumulate(np.r_[start_nav, group.nav.to_numpy(float)])[1:]
        mdd = float(np.min((group.nav.to_numpy(float) / running - 1) * 100))
        rows.append({"strategy": strategy, "version": version, "year": int(year),
                     "return_pct": ret, "max_dd_pct": mdd})
    return pd.DataFrame(rows)


def _sparkline(equity: pd.DataFrame, column: str = "nav", width: int = 250,
               height: int = 54) -> str:
    if equity.empty or column not in equity:
        return ""
    values = pd.to_numeric(equity[column], errors="coerce").to_numpy(float)
    if len(values) > 180:
        take = np.linspace(0, len(values) - 1, 180).astype(int)
        values = values[take]
    lo, hi = np.nanmin(values), np.nanmax(values)
    scale = hi - lo if hi > lo else 1.0
    pts = []
    for i, val in enumerate(values):
        x = i * width / max(len(values) - 1, 1)
        y = height - 3 - (val - lo) / scale * (height - 6)
        pts.append(f"{x:.1f},{y:.1f}")
    klass = "drawdown" if column == "drawdown_pct" else "nav"
    label = "Drawdown curve" if column == "drawdown_pct" else "NAV curve"
    return (f"<svg class='{klass}' viewBox='0 0 {width} {height}' role='img' aria-label='{label}'>"
            f"<polyline points='{' '.join(pts)}' fill='none' stroke='currentColor' "
            "stroke-width='2'/></svg>")


def build_report(summary: pd.DataFrame, statuses: pd.DataFrame,
                 equities: dict[tuple[str, str], pd.DataFrame], output: Path,
                 start: pd.Timestamp, end: pd.Timestamp, exceptions: pd.DataFrame) -> None:
    completed = summary[summary.status.eq("COMPLETED")].copy() if not summary.empty else summary
    display_cols = ["strategy", "version", "status", "n_accepted", "cagr_pct", "max_dd_pct",
                    "sharpe", "calmar", "win_rate_pct", "annual_turnover_pct",
                    "max_concurrent_positions", "spy_cagr_pct"]
    table = completed[[c for c in display_cols if c in completed]].copy()
    cards = []
    for row in completed.itertuples(index=False):
        key = (row.strategy, row.version)
        cards.append(
            f"<div class='card'><h3>{escape(row.strategy)} · {escape(row.version)}</h3>"
            f"<small>NAV</small>{_sparkline(equities.get(key, pd.DataFrame()), 'nav')}"
            f"<small>Drawdown</small>{_sparkline(equities.get(key, pd.DataFrame()), 'drawdown_pct')}"
            f"<p>CAGR {row.cagr_pct:.2f}% · MDD {row.max_dd_pct:.2f}% · "
            f"거래 {int(row.n_accepted):,}건</p></div>"
        )
    blocked = statuses[~statuses.status.eq("COMPLETED")]
    statuses = statuses.fillna("")
    html = f"""<!doctype html><html lang='ko'><head><meta charset='utf-8'>
<meta name='viewport' content='width=device-width,initial-scale=1'>{FONTS}<style>{CSS}
svg{{width:100%;height:54px;color:var(--channel)}} svg.drawdown{{color:var(--neg)}}
.card small{{color:var(--mut);font:10px var(--mono)}} .card p{{margin-top:8px}}</style>
<title>신규 잔차·추세선·모멘텀 전략 백테스트</title></head><body>
<div class='page narrow'><main><div class='eyebrow'>CAUSAL STRATEGY RESEARCH</div>
<h1>신규 잔차·추세선·모멘텀 전략 백테스트</h1>
<p class='dek'>{start.date()}~{end.date()} · 현재 S&amp;P 500 스냅샷 · gross · 최대 10 lot · lot당 NAV 10%</p>
<div class='warn'>현재 구성종목을 과거 전체에 적용하므로 생존편향이 있습니다. 상장폐지·티커 변경은 복원하지 않았고,
ETF 상장 전·결측·마지막 미체결은 예외 파일에 보존했습니다.</div>
<div class='statbar'><div class='stat'><b>{len(completed)}</b><span>완료 버전</span></div>
<div class='stat'><b>{len(blocked)}</b><span>차단/예외/실패</span></div>
<div class='stat'><b>{len(exceptions):,}</b><span>데이터 예외</span></div></div>
<h2>성과 요약</h2>{tbl(table)}
<h2>버전별 NAV</h2><div class='card-grid'>{''.join(cards)}</div>
<h2>상태와 차단 사유</h2>{tbl(statuses)}
<h2>해석 주의</h2><ul><li>모든 신호는 종가 확정 후 다음 거래일 시가에 체결했습니다.</li>
<li>PCA와 요인 회귀는 현재 관측치가 아닌 직전 거래일까지의 창으로만 적합했습니다.</li>
<li>거래비용과 슬리피지는 포함하지 않은 gross 결과입니다.</li></ul>
<footer>Generated {date.today().isoformat()} · research only</footer></main></div></body></html>"""
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(html, encoding="utf-8")


def _append_records(target: list[dict], rows: list[dict], spec: VersionSpec) -> None:
    for row in rows:
        row.setdefault("strategy", spec.strategy)
        row.setdefault("version", spec.version)
        target.append(row)


def lot_namespace(strategy: str, version: str) -> str:
    raw = f"{strategy}-{version}".upper()
    return re.sub(r"[^A-Z0-9]+", "-", raw).strip("-")


def run(args: argparse.Namespace) -> dict[str, Path]:
    start = pd.Timestamp(args.start).normalize()
    selected_groups = set(x.strip() for x in args.strategies.split(",") if x.strip())
    unknown = selected_groups - set(ALL_GROUPS)
    if unknown:
        raise ValueError(f"unknown strategy groups: {sorted(unknown)}")
    universe = load_sp500_universe(prefer_cache=True, max_age_days=100_000)
    if args.tickers:
        requested = [x.strip().upper() for x in args.tickers.split(",") if x.strip()]
        universe = universe[universe.ticker.isin(requested)].copy()
    ticker_to_sector = universe.set_index("ticker").sector.astype(str).to_dict()

    prices: dict[str, pd.DataFrame] = {}
    exceptions: list[dict] = []
    data_quality: list[dict] = []
    for ticker in universe.ticker.astype(str):
        try:
            frame = load_cached_price(ticker)
        except Exception as exc:
            frame = None
            exceptions.append({"ticker": ticker, "category": "PRICE_READ_FAILED",
                               "detail": f"{type(exc).__name__}: {exc}"})
        if frame is None:
            exceptions.append({"ticker": ticker, "category": "PRICE_CACHE_MISSING",
                               "detail": "No cached daily parquet; not auto-reconstructed"})
        else:
            prices[ticker] = frame
            data_quality.append({
                "ticker": ticker, "asset_type": "stock", "sector": ticker_to_sector.get(ticker),
                "source": _price_path(ticker).name if _price_path(ticker) else "unknown",
                "first_date": frame.index.min(), "last_date": frame.index.max(),
                "rows": len(frame),
                "missing_ohlc_pct": float(frame[["Open", "High", "Low", "Close"]].isna().mean().mean() * 100),
            })

    factor_prices: dict[str, pd.DataFrame] = {}
    factor_sources: dict[str, str] = {}
    for ticker in ("SPY", *SECTOR_ETFS.values()):
        frame, source = load_factor_price(ticker, allow_fetch=not args.no_fetch_factors)
        factor_sources[ticker] = source
        if frame is None:
            exceptions.append({"ticker": ticker, "category": "FACTOR_DATA_MISSING", "detail": source})
        else:
            factor_prices[ticker] = frame
            data_quality.append({
                "ticker": ticker, "asset_type": "factor", "sector": next(
                    (sector for sector, etf in SECTOR_ETFS.items() if etf == ticker),
                    "Market" if ticker == "SPY" else None,
                ),
                "source": source, "first_date": frame.index.min(), "last_date": frame.index.max(),
                "rows": len(frame),
                "missing_ohlc_pct": float(frame[["Open", "High", "Low", "Close"]].isna().mean().mean() * 100),
            })
    if "SPY" not in factor_prices:
        raise RuntimeError("SPY factor price is required; provide cache or allow factor fetch")
    end = pd.Timestamp(args.end).normalize() if args.end else factor_prices["SPY"].index.max()
    calendar = factor_prices["SPY"].index[factor_prices["SPY"].index <= end]
    if calendar.empty:
        raise RuntimeError("empty SPY trading calendar")
    end = calendar.max()
    for quality in data_quality:
        first = pd.Timestamp(quality["first_date"])
        last = pd.Timestamp(quality["last_date"])
        if first > start:
            exceptions.append({
                "ticker": quality["ticker"], "date": first,
                "category": "HISTORY_STARTS_AFTER_BACKTEST",
                "detail": f"requested={start.date()} available={first.date()}",
            })
        if last < end:
            exceptions.append({
                "ticker": quality["ticker"], "date": last,
                "category": "HISTORY_ENDS_BEFORE_BACKTEST",
                "detail": f"requested={end.date()} available={last.date()}",
            })

    closes = close_matrix(prices, calendar)
    stock_returns = log_returns(closes)
    factor_closes = close_matrix(factor_prices, calendar)
    factor_returns = log_returns(factor_closes)
    sector_return_frame = pd.DataFrame({
        sector: factor_returns[etf] if etf in factor_returns else np.nan
        for sector, etf in SECTOR_ETFS.items()
    }, index=calendar)
    sector_close_frame = pd.DataFrame({
        sector: factor_closes[etf] if etf in factor_closes else np.nan
        for sector, etf in SECTOR_ETFS.items()
    }, index=calendar)

    specs = [s for s in version_specs() if s.group in selected_groups]
    spec_lookup = {(s.strategy, s.version): s for s in specs}
    candidate_map: dict[tuple[str, str], list[dict]] = {key: [] for key in spec_lookup}
    status_rows: list[dict] = []

    def add_failure(spec: VersionSpec, exc: Exception):
        status_rows.append({"strategy": spec.strategy, "version": spec.version,
                            "status": "FAILED", "reason": f"{type(exc).__name__}: {exc}"})

    # Sector factor residual families, shared across three strategy groups.
    factor_cache: dict[int, pd.DataFrame] = {}
    factor_needed = selected_groups & {"sector_rmse", "sector_mean_reversion", "residual_momentum"}
    for window in ({60, 120} if factor_needed else set()):
        print(f"[compute] causal SPY+sector residuals window={window}", flush=True)
        factor_cache[window] = causal_factor_residuals(
            stock_returns, factor_returns["SPY"], sector_return_frame,
            ticker_to_sector, window,
        )
    for spec in [s for s in specs if s.group in {"sector_rmse", "sector_mean_reversion"}]:
        try:
            print(f"[strategy] {spec.strategy} / {spec.version}", flush=True)
            residual = factor_cache[int(spec.parameters["factor_window"])]
            level = cumulative_residual_level(residual)
            for ticker in level:
                if spec.group == "sector_rmse":
                    state = rolling_rmse_lower_state(level[ticker])
                    below = state.below.fillna(False).astype(bool)
                    signal = below & ~below.shift(1, fill_value=False)
                    exit_signal = state.inside.fillna(False).astype(bool)
                    score = ((state.trend - 2 * state.rmse - level[ticker]).clip(lower=0)
                             / state.rmse.replace(0, np.nan))
                else:
                    z = rolling_zscore(level[ticker], 60)
                    signal = z.lt(-2.0) & ~z.shift(1).lt(-2.0).fillna(False)
                    exit_signal = z.ge(0.0)
                    score = -z
                rows, errs = event_trades(
                    ticker, prices[ticker], signal, exit_signal, score,
                    TradeRule(spec.strategy, spec.version, 60), start, end,
                )
                candidate_map[(spec.strategy, spec.version)].extend(rows)
                _append_records(exceptions, errs, spec)
        except Exception as exc:
            add_failure(spec, exc)

    # Daily sector reversal ranking.
    for spec in [s for s in specs if s.group == "sector_reversal"]:
        try:
            print(f"[strategy] {spec.strategy} / {spec.version}", flush=True)
            if "lookback" in spec.parameters:
                score_frame = sector_relative_return_scores(
                    closes, sector_close_frame, ticker_to_sector, int(spec.parameters["lookback"])
                )
            else:
                a = sector_relative_return_scores(closes, sector_close_frame, ticker_to_sector, 5)
                b = sector_relative_return_scores(closes, sector_close_frame, ticker_to_sector, 20)
                score_frame = (a.rank(axis=1, pct=True) + b.rank(axis=1, pct=True)) / 2.0
            rows, errs = fixed_hold_rank_trades(
                score_frame, prices, calendar, spec.strategy, spec.version,
                start, end, 5, ascending=True,
            )
            candidate_map[(spec.strategy, spec.version)].extend(rows)
            _append_records(exceptions, errs, spec)
        except Exception as exc:
            add_failure(spec, exc)

    # PCA residual families; each PCA feature is shared by its two consumers.
    pca_groups = selected_groups & {"pca_rmse", "pca_mean_reversion"}
    pca_cache: dict[tuple[int, int], pd.DataFrame] = {}
    if pca_groups:
        for window, components in ((60, 3), (120, 3), (60, 5)):
            print(f"[compute] causal PCA residuals window={window} k={components}", flush=True)
            residual, errs = causal_pca_residuals(
                stock_returns, window, components, refit_every=21,
                min_universe=100,
            )
            pca_cache[(window, components)] = residual
            for err in errs:
                err.update({"strategy": "PCA residual families",
                            "version": f"PCA{window}_K{components}"})
                exceptions.append(err)
    for spec in [s for s in specs if s.group in {"pca_rmse", "pca_mean_reversion"}]:
        try:
            print(f"[strategy] {spec.strategy} / {spec.version}", flush=True)
            key = (int(spec.parameters["pca_window"]), int(spec.parameters["components"]))
            level = cumulative_residual_level(pca_cache[key])
            for ticker in level:
                if spec.group == "pca_rmse":
                    state = rolling_rmse_lower_state(level[ticker])
                    below = state.below.fillna(False).astype(bool)
                    signal = below & ~below.shift(1, fill_value=False)
                    exit_signal = state.inside.fillna(False).astype(bool)
                    score = ((state.trend - 2 * state.rmse - level[ticker]).clip(lower=0)
                             / state.rmse.replace(0, np.nan))
                else:
                    z = rolling_zscore(level[ticker], 60)
                    signal = z.lt(-2.0) & ~z.shift(1).lt(-2.0).fillna(False)
                    exit_signal = z.ge(0.0)
                    score = -z
                rows, errs = event_trades(
                    ticker, prices[ticker], signal, exit_signal, score,
                    TradeRule(spec.strategy, spec.version, 60), start, end,
                )
                candidate_map[(spec.strategy, spec.version)].extend(rows)
                _append_records(exceptions, errs, spec)
        except Exception as exc:
            add_failure(spec, exc)

    # Confirmed multiple-low trend retouch.
    for spec in [s for s in specs if s.group == "trend"]:
        try:
            print(f"[strategy] {spec.strategy} / {spec.version}", flush=True)
            for ticker, frame in prices.items():
                feature = confirmed_trend_retouch(
                    frame, int(spec.parameters["confirmation_right"]),
                    bool(spec.parameters["robust"]), min_r2=float(spec.parameters["min_r2"]),
                )
                rows, errs = event_trades(
                    ticker, frame, feature.entry_signal, feature.exit_signal,
                    0.5 - feature.distance_atr,
                    TradeRule(spec.strategy, spec.version, 60), start, end,
                )
                candidate_map[(spec.strategy, spec.version)].extend(rows)
                _append_records(exceptions, errs, spec)
        except Exception as exc:
            add_failure(spec, exc)

    # Monthly momentum families.
    for spec in [s for s in specs if s.group == "sector_neutral_momentum"]:
        try:
            print(f"[strategy] {spec.strategy} / {spec.version}", flush=True)
            p = spec.parameters
            raw = closes.shift(int(p["skip"])) / closes.shift(int(p["lookback"])) - 1.0
            score_frame = sector_standardize(raw, ticker_to_sector)
            rows, errs = monthly_rank_trades(score_frame, prices, spec.strategy, spec.version,
                                              start, end)
            candidate_map[(spec.strategy, spec.version)].extend(rows)
            _append_records(exceptions, errs, spec)
        except Exception as exc:
            add_failure(spec, exc)
    for spec in [s for s in specs if s.group == "short_momentum"]:
        try:
            print(f"[strategy] {spec.strategy} / {spec.version}", flush=True)
            lookback = int(spec.parameters["lookback"])
            score_frame = closes / closes.shift(lookback) - 1.0
            rows, errs = monthly_rank_trades(score_frame, prices, spec.strategy, spec.version,
                                              start, end)
            candidate_map[(spec.strategy, spec.version)].extend(rows)
            _append_records(exceptions, errs, spec)
        except Exception as exc:
            add_failure(spec, exc)
    for spec in [s for s in specs if s.group == "residual_momentum"]:
        try:
            print(f"[strategy] {spec.strategy} / {spec.version}", flush=True)
            lookback = int(spec.parameters["lookback"])
            score_frame = factor_cache[60].rolling(lookback, min_periods=lookback).sum()
            rows, errs = monthly_rank_trades(score_frame, prices, spec.strategy, spec.version,
                                              start, end)
            candidate_map[(spec.strategy, spec.version)].extend(rows)
            _append_records(exceptions, errs, spec)
        except Exception as exc:
            add_failure(spec, exc)

    # Point-in-time fundamentals deliberately remain blocked.
    for spec in [s for s in specs if s.group == "pead"]:
        status_rows.append({"strategy": spec.strategy, "version": spec.version,
                            "status": "DATA_BLOCKED",
                            "reason": spec.parameters["status_reason"]})

    # Deterministic lot ids and separate ten-slot portfolio for every version.
    all_candidates, all_accepted, all_annual, all_nav = [], [], [], []
    summaries, equities = [], {}
    failed_keys = {(r["strategy"], r["version"]) for r in status_rows if r["status"] == "FAILED"}
    blocked_keys = {(r["strategy"], r["version"]) for r in status_rows
                    if r["status"] == "DATA_BLOCKED"}
    for key, rows in candidate_map.items():
        if key in failed_keys or key in blocked_keys:
            continue
        strategy, version = key
        print(f"[portfolio] {strategy} / {version} candidates={len(rows):,}", flush=True)
        candidates = pd.DataFrame(rows)
        if candidates.empty:
            status = "DATA_EXCEPTION" if any(
                e.get("strategy") == strategy and e.get("version") == version for e in exceptions
            ) else "COMPLETED"
            status_rows.append({"strategy": strategy, "version": version, "status": status,
                                "reason": "NO_ELIGIBLE_TRADES"})
            summaries.append({"strategy": strategy, "version": version, "status": status,
                              "n_candidates": 0, "n_accepted": 0})
            continue
        candidates = candidates.sort_values(
            ["entry_date", "selection_score", "ticker"], ascending=[True, False, True],
            kind="mergesort",
        ).reset_index(drop=True)
        namespace = lot_namespace(strategy, version)
        candidates.insert(2, "lot_id", [f"{namespace}-{i:07d}"
                                         for i in range(1, len(candidates) + 1)])
        accepted_sink: list[dict] = []
        equity, base = simulate_portfolio(
            candidates, POLICY, unique_ticker=False, price_data=prices,
            accepted_sink=accepted_sink,
        )
        accepted = pd.DataFrame(accepted_sink)
        metrics = _metrics(equity, accepted, base, factor_prices["SPY"], start, end)
        row = {"strategy": strategy, "version": version, "status": "COMPLETED", **metrics}
        summaries.append(row)
        status_rows.append({"strategy": strategy, "version": version,
                            "status": "COMPLETED", "reason": ""})
        all_candidates.append(candidates)
        if not accepted.empty:
            all_accepted.append(accepted)
        all_annual.append(annual_metrics(equity, strategy, version))
        all_nav.append(equity.assign(strategy=strategy, version=version))
        equities[key] = equity

    stamp = date.today().isoformat()
    prefix = args.output_prefix or f"new_strategy_backtest_{stamp}"
    RESULTS.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)
    outputs = {
        "config": RESULTS / f"{prefix}_config.csv",
        "candidates": RESULTS / f"{prefix}_candidates.csv",
        "trades": RESULTS / f"{prefix}_trades.csv",
        "summary": RESULTS / f"{prefix}_summary.csv",
        "annual": RESULTS / f"{prefix}_annual.csv",
        "nav": RESULTS / f"{prefix}_nav.csv",
        "exceptions": RESULTS / f"{prefix}_exceptions.csv",
        "data_quality": RESULTS / f"{prefix}_data_quality.csv",
        "status": RESULTS / f"{prefix}_status.csv",
        "report": REPORTS / f"{prefix}.html",
    }
    pd.DataFrame([{
        "group": s.group, "strategy": s.strategy, "version": s.version,
        "parameters": json.dumps(s.parameters, ensure_ascii=False, sort_keys=True),
        "start": start.date(), "end": end.date(), "max_positions": 10,
        "position_pct": 0.10, "cost_basis": "gross", "universe_date": universe.scrape_date.iloc[0]
        if len(universe) and "scrape_date" in universe else "unknown",
        "factor_sources": json.dumps(factor_sources, ensure_ascii=False, sort_keys=True),
    } for s in specs]).to_csv(outputs["config"], index=False)
    candidates_out = pd.concat(all_candidates, ignore_index=True) if all_candidates else pd.DataFrame()
    accepted_out = pd.concat(all_accepted, ignore_index=True) if all_accepted else pd.DataFrame()
    summary_out = pd.DataFrame(summaries)
    annual_out = pd.concat(all_annual, ignore_index=True) if all_annual else pd.DataFrame()
    nav_out = pd.concat(all_nav, ignore_index=True) if all_nav else pd.DataFrame()
    exceptions_out = pd.DataFrame(exceptions)
    status_out = pd.DataFrame(status_rows).drop_duplicates(["strategy", "version"], keep="last")
    candidates_out.to_csv(outputs["candidates"], index=False)
    accepted_out.to_csv(outputs["trades"], index=False)
    summary_out.to_csv(outputs["summary"], index=False)
    annual_out.to_csv(outputs["annual"], index=False)
    nav_out.to_csv(outputs["nav"], index=False)
    exceptions_out.to_csv(outputs["exceptions"], index=False)
    pd.DataFrame(data_quality).to_csv(outputs["data_quality"], index=False)
    status_out.to_csv(outputs["status"], index=False)
    build_report(summary_out, status_out, equities, outputs["report"], start, end, exceptions_out)
    return outputs


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start", default=DEFAULT_START.date().isoformat())
    parser.add_argument("--end", default=None, help="YYYY-MM-DD; default is latest complete SPY session")
    parser.add_argument("--strategies", default=",".join(ALL_GROUPS),
                        help=f"comma-separated groups: {','.join(ALL_GROUPS)}")
    parser.add_argument("--tickers", default=None, help="optional comma-separated smoke-test universe")
    parser.add_argument("--no-fetch-factors", action="store_true",
                        help="do not download missing SPY/sector ETF caches")
    parser.add_argument("--output-prefix", default=None)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    outputs = run(args)
    for kind, path in outputs.items():
        print(f"[{kind}] {path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
