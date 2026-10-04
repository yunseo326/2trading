"""Restore persisted, actually selected historical trades without creating strategies.

Only ledgers that record both selected entries and their matching exits are included.
Candidate/event path tables and NAV-only outputs are documented in coverage, not
silently promoted to actual portfolio trades.
"""
from __future__ import annotations

import math
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parent
sys.path.append(str(ROOT / ".runtime_pkgs"))

import numpy as np
import pandas as pd


RESULTS = ROOT / "results"
STAMP = "2026-09-13"
DETAIL_CSV = RESULTS / f"historical_selected_trade_records_{STAMP}.csv"
DETAIL_PARQUET = RESULTS / f"historical_selected_trade_records_{STAMP}.parquet"
METRICS_CSV = RESULTS / f"historical_selected_trade_metrics_{STAMP}.csv"
COVERAGE_CSV = RESULTS / f"historical_selected_trade_coverage_{STAMP}.csv"
JOURNAL_CSV = RESULTS / f"historical_selected_trade_journal_{STAMP}.csv"

STRATEGY_NAMES = {
    "S8": "S8 Larry Williams 변동성 돌파",
    "S3": "S3 Darvas Box 돌파",
    "S13": "S13 NR7 돌파",
    "RMSE2": "RMSE×2 하단 평균회귀",
    "TKFIB": "전환선·기준선 + 피보나치 (TKFIB)",
}


def session_calendar() -> np.ndarray:
    # The project has no separate SPY cache.  Its long price-context table contains
    # the union of observed US-equity sessions used by the historical backtests.
    path = RESULTS / "price_context_long.parquet"
    frame = pd.read_parquet(path, columns=["date"])
    dates = pd.DatetimeIndex(frame["date"]).tz_localize(None).normalize().unique().sort_values()
    return dates.to_numpy(dtype="datetime64[ns]")


def session_distance(entries: pd.Series, exits: pd.Series, sessions: np.ndarray) -> np.ndarray:
    entry_values = pd.to_datetime(entries).to_numpy(dtype="datetime64[ns]")
    exit_values = pd.to_datetime(exits).to_numpy(dtype="datetime64[ns]")
    # Count market sessions strictly after entry and through exit. This equals the
    # positional distance when both dates are sessions, and gives zero for same-day exits.
    return np.searchsorted(sessions, exit_values, side="right") - np.searchsorted(
        sessions, entry_values, side="right"
    )


def candidate_signal_map() -> pd.DataFrame:
    cols = ["code", "ticker", "entry_date", "event_date"]
    source = pd.read_parquet(RESULTS / "best5_candidates_enriched.parquet", columns=cols)
    source["entry_date"] = pd.to_datetime(source["entry_date"])
    source["event_date"] = pd.to_datetime(source["event_date"])
    if source.duplicated(["code", "ticker", "entry_date"]).any():
        raise RuntimeError("candidate signal key is not unique")
    return source.rename(columns={"code": "strategy_code", "event_date": "signal_date"})


def normalize(frame: pd.DataFrame, sessions: np.ndarray) -> pd.DataFrame:
    date_cols = ["signal_date", "entry_date", "exit_date"]
    for col in date_cols:
        frame[col] = pd.to_datetime(frame[col]).dt.normalize()
    for col in ["entry_price", "exit_price"]:
        frame[col] = pd.to_numeric(frame[col], errors="coerce")
    invalid = (~np.isfinite(frame.entry_price)) | (~np.isfinite(frame.exit_price)) | (frame.entry_price <= 0)
    if invalid.any():
        raise RuntimeError(f"invalid prices in {int(invalid.sum())} restored trades")
    frame["trade_return"] = frame.exit_price / frame.entry_price - 1.0
    frame["holding_days"] = session_distance(frame.entry_date, frame.exit_date, sessions).astype(int)
    frame["holding_day_return"] = np.where(
        frame.holding_days > 0,
        np.power(1.0 + frame.trade_return, 1.0 / frame.holding_days) - 1.0,
        np.nan,
    )
    frame["signal_date_status"] = np.where(frame.signal_date.notna(), "RECORDED", "MISSING_IN_SOURCE")
    cols = [
        "source_family", "strategy_code", "strategy_name", "version", "source_file",
        "ticker", "signal_date", "entry_date", "entry_price", "exit_date", "exit_price",
        "exit_reason", "holding_days", "trade_return", "holding_day_return",
        "signal_date_status",
    ]
    return frame[cols]


def pair_ledger(
    path: Path,
    group_cols: list[str],
    entry_actions: set[str],
    exit_actions: set[str],
    source_family: str,
    version_builder,
    signals: pd.DataFrame,
    sessions: np.ndarray,
    return_col: str,
) -> pd.DataFrame:
    ledger = pd.read_csv(path, encoding="utf-8-sig", low_memory=False)
    ledger["date"] = pd.to_datetime(ledger["date"])
    ledger["_row"] = np.arange(len(ledger))
    keys = group_cols + ["ticker"]
    is_entry = ledger.action.isin(entry_actions)
    is_exit = ledger.action.isin(exit_actions)
    ledger["_entry_no"] = is_entry.groupby([ledger[c] for c in keys], sort=False).cumsum()
    ledger["_exit_no"] = is_exit.groupby([ledger[c] for c in keys], sort=False).cumsum()
    entries = ledger.loc[is_entry, keys + ["_entry_no", "date", "price", "action"]].rename(
        columns={"_entry_no": "trade_no", "date": "entry_date", "price": "entry_price", "action": "entry_action"}
    )
    exits = ledger.loc[is_exit, keys + ["_exit_no", "date", "price", "action", "reason", return_col]].rename(
        columns={"_exit_no": "trade_no", "date": "exit_date", "price": "exit_price", "action": "exit_action", "reason": "exit_reason"}
    )
    paired = entries.merge(exits, on=keys + ["trade_no"], how="outer", validate="one_to_one", indicator=True)
    if not paired._merge.eq("both").all():
        counts = paired._merge.value_counts().to_dict()
        raise RuntimeError(f"unpaired ledger rows in {path.name}: {counts}")
    paired = paired.drop(columns="_merge")
    paired["strategy_code"] = paired[group_cols[0]].astype(str)
    paired = paired.merge(signals, on=["strategy_code", "ticker", "entry_date"], how="left", validate="many_to_one")
    paired["strategy_name"] = paired.strategy_code.map(STRATEGY_NAMES).fillna(paired.strategy_code)
    paired["version"] = version_builder(paired)
    paired["source_family"] = source_family
    paired["source_file"] = path.name
    logged = pd.to_numeric(paired[return_col], errors="coerce") / 100.0
    calculated = paired.exit_price / paired.entry_price - 1.0
    mismatch = logged.notna() & ((logged - calculated).abs() > 2e-6)
    if mismatch.any():
        raise RuntimeError(f"return mismatch in {path.name}: {int(mismatch.sum())}")
    return normalize(paired, sessions)


def best5_trades(sessions: np.ndarray) -> pd.DataFrame:
    path = RESULTS / "best5_accepted_trade_journal.csv"
    frame = pd.read_csv(path, encoding="utf-8-sig")
    # Rows marked open_at_end were valued at the data cutoff, not actually sold.
    frame = frame.loc[~frame.open_at_end.astype(bool)].copy()
    code_map = {
        "top5_S8_solo": "S8", "baseline_below": "RMSE2", "top5_S3_solo": "S3",
        "top5_S13_solo": "S13", "combo_45_below": "TKFIB",
    }
    cap_map = {"S8": 10, "S3": 10, "S13": 10, "RMSE2": 5, "TKFIB": 5}
    frame["strategy_code"] = frame.strategy.map(code_map)
    frame["strategy_name"] = frame.strategy_code.map(STRATEGY_NAMES)
    frame["signal_date"] = frame.event_date
    frame["version"] = frame.apply(
        lambda r: f"Best5 max-CAGR v2 | {r['selection']} | cap{cap_map[r['strategy_code']]} | gross",
        axis=1,
    )
    frame["source_family"] = "Best5 accepted portfolio"
    frame["source_file"] = path.name
    return normalize(frame, sessions)


def trendline_trades(sessions: np.ndarray) -> pd.DataFrame:
    rows = []
    for direction in ["trend", "reverse"]:
        for ticker in ["AAPL", "NVDA"]:
            path = RESULTS / f"backtest_trendlines_{ticker}_{direction}_2026-08-23.csv"
            frame = pd.read_csv(path)
            frame = frame.loc[frame.status.eq("closed")].copy()
            frame["ticker"] = ticker
            frame["strategy_code"] = f"TRENDBREAK_{direction.upper()}"
            frame["strategy_name"] = (
                "Trendlines with Breaks 정추세" if direction == "trend" else "Trendlines with Breaks 역추세"
            )
            entry_values = pd.to_datetime(frame.entry_date).to_numpy(dtype="datetime64[ns]")
            positions = np.searchsorted(sessions, entry_values, side="left") - 1
            if (positions < 0).any():
                raise RuntimeError(f"no prior signal session for {path.name}")
            frame["signal_date"] = sessions[positions]
            frame["version"] = "v1 realtime | next-open | ATR14×2 fixed stop | gross"
            frame["source_family"] = "Trendline independent trades"
            frame["source_file"] = path.name
            frame["exit_reason"] = frame.reason
            rows.append(normalize(frame, sessions))
    return pd.concat(rows, ignore_index=True)


def build_metrics(detail: pd.DataFrame) -> pd.DataFrame:
    group_cols = ["source_family", "strategy_code", "strategy_name", "version"]
    rows = []
    for key, group in detail.groupby(group_cols, sort=True, dropna=False):
        n = len(group)
        start = group.signal_date.min()
        end = group.exit_date.max()
        years = (end - start).days / 365.25 if pd.notna(start) and pd.notna(end) else np.nan
        top_n = max(1, math.ceil(n * 0.05))
        total = group.trade_return.sum()
        top_sum = group.nlargest(top_n, "trade_return").trade_return.sum()
        valid_daily = group.holding_day_return.dropna()
        rows.append({
            "source_family": key[0], "strategy_code": key[1], "strategy_name": key[2], "version": key[3],
            "first_signal_date": start, "last_exit_date": end, "trades": n,
            "trades_per_year": n / years if np.isfinite(years) and years > 0 else np.nan,
            "mean_trade_return": group.trade_return.mean(),
            "median_trade_return": group.trade_return.median(),
            "mean_holding_day_return": valid_daily.mean() if len(valid_daily) else np.nan,
            "median_holding_day_return": valid_daily.median() if len(valid_daily) else np.nan,
            "top_5pct_trade_count": top_n,
            "top_5pct_contribution": top_sum / total if abs(total) > 1e-15 else np.nan,
            "zero_holding_day_trades": int(group.holding_days.eq(0).sum()),
            "missing_signal_dates": int(group.signal_date.isna().sum()),
            "unique_tickers": int(group.ticker.nunique()),
        })
    return pd.DataFrame(rows).sort_values(["source_family", "strategy_code", "version"]).reset_index(drop=True)


def coverage() -> pd.DataFrame:
    return pd.DataFrame([
        ["S03-S04", "Trendlines with Breaks v1 realtime", "INCLUDED", "Closed trades directly persisted; signal date restored as the prior trading session."],
        ["S20", "Best5 max-CAGR v2 accepted portfolios", "INCLUDED", "Only accepted closed trades; data-cutoff open positions excluded because no actual sell occurred."],
        ["S22", "S8/S3 ATR replacement v1", "INCLUDED", "Entry and exit actions paired within each persisted policy, period, and cost mode."],
        ["S23", "Best5 rotation + stop grid v1", "INCLUDED", "Entry and exit actions paired within each persisted strategy/config ledger."],
        ["S24", "S8 reverse design baseline", "ALIAS_NOT_DUPLICATED", "The persisted baseline ledger is the same authoritative no-rotation path already present in ATR replacement net baseline."],
        ["S01", "ML Regression Trend monthly", "NO_TRADES", "Screener output only; no entry/exit portfolio rules existed."],
        ["S02", "Trendlines backpaint v0", "NO_TRADES", "Look-ahead visualization was abandoned before a valid execution record."],
        ["S05-S13", "Channel/Bollinger and feature event paths", "CANDIDATES_NOT_SELECTED", "Files contain every signal's hypothetical path. Portfolio outputs retain NAV only, so actual selected trades cannot be proven."],
        ["S14-S19", "Top5 raw paths and channel combinations", "CANDIDATES_NOT_SELECTED", "Raw path tables are not slot-selected ledgers; included only where Best5 accepted journal or rotation ledger proves selection."],
        ["S25", "S8 continuous exit walk-forward", "SUMMARY_ONLY", "Selections and aggregate results remain, but its completed trade ledger was not persisted."],
        ["S26", "S8 AI ranking overlays", "SUMMARY_ONLY", "Portfolio checks and model outputs remain, but selected buy/sell ledger was not persisted."],
        ["S27", "S8 + S3 overlap portfolios", "SUMMARY_ONLY", "Aggregate NAV/annual results remain, but selected buy/sell ledger was not persisted."],
    ], columns=["strategy_index", "strategy_or_version", "status", "reason"])


def main() -> None:
    sessions = session_calendar()
    signals = candidate_signal_map()
    parts = [best5_trades(sessions), trendline_trades(sessions)]

    atr_path = RESULTS / "atr_rotation_trades.csv"
    parts.append(pair_ledger(
        atr_path,
        ["strategy", "period", "policy", "cost_mode"],
        {"entry", "rotation_entry"}, {"natural_exit", "rotation_exit"},
        "ATR replacement ledger",
        lambda d: "ATR replacement v1 | " + d.period.astype(str) + " | " + d.policy.astype(str) + " | " + d.cost_mode.astype(str),
        signals, sessions, "realised_return_pct",
    ))

    rotation_path = RESULTS / "rotation_stop_trades.csv"
    parts.append(pair_ledger(
        rotation_path,
        ["strategy", "config", "rotation", "stop"],
        {"entry", "rotation_entry"}, {"exit", "stop_exit", "rotation_exit"},
        "Rotation-stop research ledger",
        lambda d: "Rotation-stop WF v1 | " + d.config.astype(str) + " | one-way cost 0.10%",
        signals, sessions, "return_pct",
    ))

    detail = pd.concat(parts, ignore_index=True)
    detail = detail.sort_values(["source_family", "strategy_code", "version", "entry_date", "ticker", "exit_date"]).reset_index(drop=True)
    detail.insert(0, "trade_id", np.arange(1, len(detail) + 1))
    metrics = build_metrics(detail)
    cover = coverage()

    if int(metrics.trades.sum()) != len(detail):
        raise RuntimeError("metrics do not reconcile to detail")
    if detail.signal_date.isna().any():
        raise RuntimeError(f"missing signal dates: {int(detail.signal_date.isna().sum())}")
    if (detail.holding_days < 0).any():
        raise RuntimeError("negative holding-day distance")

    detail.to_csv(DETAIL_CSV, index=False, encoding="utf-8-sig", date_format="%Y-%m-%d")
    detail.to_parquet(DETAIL_PARQUET, index=False)
    journal = detail[detail.source_family.isin(["Best5 accepted portfolio", "Trendline independent trades"])]
    journal.to_csv(JOURNAL_CSV, index=False, encoding="utf-8-sig", date_format="%Y-%m-%d")
    metrics.to_csv(METRICS_CSV, index=False, encoding="utf-8-sig", date_format="%Y-%m-%d")
    cover.to_csv(COVERAGE_CSV, index=False, encoding="utf-8-sig")
    print(f"detail_rows={len(detail):,}")
    print(f"versions={len(metrics):,}")
    print(f"families={detail.source_family.value_counts().to_dict()}")
    print(f"zero_holding_days={int(detail.holding_days.eq(0).sum()):,}")
    print(f"outputs={DETAIL_CSV.name},{DETAIL_PARQUET.name},{JOURNAL_CSV.name},{METRICS_CSV.name},{COVERAGE_CSV.name}")


if __name__ == "__main__":
    main()
