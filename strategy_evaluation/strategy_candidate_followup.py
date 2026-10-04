"""Fixed-condition follow-up for the 500-name strategy-exit post-hoc run.

This analysis freezes user-selected predicates and reports the discovery 167-name
shard separately from the untouched 333-name shard.  It does not relabel the
result as a portfolio backtest or independent time OOS validation.
"""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from html import escape
from pathlib import Path
import json
import sys
import uuid

import numpy as np
import pandas as pd

from src.trading_signals.vendor.external_price_strategies import strategies as source_strategies
from .storage import ROOT, file_hash, write_json
from .strategy_exit_posthoc import _standard_price_frame, simulate_ticker


CONTRACT = "STRATEGY_CANDIDATE_FOLLOWUP_V1"
COST_RATE = 0.002


def _metrics(frame: pd.DataFrame) -> dict:
    done = frame[frame.status.eq("COMPLETED") & frame.raw_return.notna()].copy()
    if done.empty:
        return {"trade_count": 0}
    done["net_return"] = done.raw_return - COST_RATE
    held = pd.to_numeric(done.holding_sessions, errors="coerce")
    done["holding_session_return"] = np.where(
        held.gt(0) & done.net_return.gt(-1), (1 + done.net_return) ** (1 / held) - 1, np.nan)
    return {
        "trade_count": int(len(done)),
        "mean_holding_sessions": float(held.mean()),
        "median_holding_sessions": float(held.median()),
        "mean_gross_return": float(done.raw_return.mean()),
        "mean_net_return": float(done.net_return.mean()),
        "median_net_return": float(done.net_return.median()),
        "win_rate_net": float(done.net_return.gt(0).mean()),
        "mean_holding_session_return_net": float(done.holding_session_return.mean()),
        "median_holding_session_return_net": float(done.holding_session_return.median()),
        "p10_net_return": float(done.net_return.quantile(.1)),
        "cvar10_net_return": float(done.loc[done.net_return.le(done.net_return.quantile(.1)), "net_return"].mean()),
    }


def _read_strategy(path: Path, strategy: str, columns: list[str], shard: str) -> pd.DataFrame:
    frame = pd.read_parquet(path, columns=columns, filters=[("strategy", "==", strategy)])
    frame.insert(0, "universe_shard", shard)
    frame["date"] = pd.to_datetime(frame.date)
    if "exit_date" in frame:
        frame["exit_date"] = pd.to_datetime(frame.exit_date)
    return frame


def _summaries(label: str, candidate: pd.DataFrame, baseline: pd.DataFrame,
               r_multiple: float, rows: list[dict]) -> None:
    for shard in ("BASE_167", "REMAINING_333", "FULL_500"):
        cand = candidate if shard == "FULL_500" else candidate[candidate.universe_shard.eq(shard)]
        base = baseline if shard == "FULL_500" else baseline[baseline.universe_shard.eq(shard)]
        cm, bm = _metrics(cand), _metrics(base)
        row = {"research": label, "universe_shard": shard, "r_multiple": r_multiple,
               "baseline_trade_count": bm.get("trade_count", 0), **cm}
        for key in ("mean_net_return", "mean_holding_session_return_net", "win_rate_net",
                    "mean_holding_sessions", "p10_net_return", "cvar10_net_return"):
            row[f"delta_{key}"] = (cm.get(key) - bm.get(key)
                                   if cm.get(key) is not None and bm.get(key) is not None else None)
        rows.append(row)


def _render_report(run: Path, summary: pd.DataFrame, yearly: pd.DataFrame,
                   exit_reasons: pd.DataFrame, overlap: pd.DataFrame) -> None:
    def table(frame: pd.DataFrame) -> str:
        return frame.fillna("N/A").to_html(index=False, border=0)
    html = f"""<!doctype html><html lang='ko'><meta charset='utf-8'>
<title>전략 후보 후속 연구</title><style>body{{font:14px sans-serif;max-width:1500px;margin:28px auto;line-height:1.5}}
table{{border-collapse:collapse;font-size:12px}}td,th{{padding:5px;border:1px solid #ddd}}.warn{{background:#fff2cc;padding:14px}}</style>
<h1>전략 후보 후속 연구</h1><div class='warn'>9월 22일 사후분석 뒤 조건을 고정한 재검사입니다. BASE_167은 조건 발견에 사용된 종목군,
REMAINING_333은 별도 종목군입니다. 시간순 독립 OOS나 포트폴리오 CAGR 검증은 아닙니다. 수익률은 왕복비용 0.2% 차감 후이며,
보유세션당 수익률은 (1+순수익률)^(1/보유세션)-1입니다.</div>
<h2>핵심 요약</h2>{table(summary)}<h2>연도별</h2>{table(yearly)}
<h2>청산 사유</h2>{table(exit_reasons)}<h2>S21·S10 신호 중복</h2>{table(overlap)}
<p><a href='summary.csv'>summary.csv</a> · <a href='yearly.csv'>yearly.csv</a> ·
<a href='exit_reasons.csv'>exit_reasons.csv</a> · <a href='overlap.csv'>overlap.csv</a> ·
<a href='combined_trades.parquet'>combined_trades.parquet</a></p></html>"""
    (run / "analysis_report.html").write_text(html, encoding="utf-8")


def run(definition_path: Path | str) -> Path:
    definition_path = Path(definition_path).resolve()
    definition = json.loads(definition_path.read_text(encoding="utf-8"))
    if definition.get("contract") != CONTRACT:
        raise ValueError(f"definition contract must be {CONTRACT}")
    parent = (ROOT / definition["parent_run"]).resolve()
    parent_manifest = json.loads((parent / "manifest.json").read_text(encoding="utf-8"))
    base = Path(parent_manifest["strategy_base_run"])
    child_id = parent_manifest["progress"]["strategy_child_run"]
    child = parent / "strategy_remaining_runs" / child_id
    paths = [(base / "trades.parquet", "BASE_167"), (child / "trades.parquet", "REMAINING_333")]
    output_root = (ROOT / definition.get("output_root", "experiments/strategy_candidate_followup_runs")).resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "_" + uuid.uuid4().hex[:12]
    out = output_root / run_id
    out.mkdir()
    manifest = {"contract": CONTRACT, "run_id": run_id, "status": "RUNNING",
                "created_at": datetime.now(timezone.utc).isoformat(), "definition_path": str(definition_path),
                "parent_run": str(parent), "scope": "FIXED_POSTHOC_FOLLOWUP_NOT_PORTFOLIO_NOT_TIME_OOS",
                "cost_rate": COST_RATE}
    write_json(out / "manifest.json", manifest)

    common = ["ticker", "strategy", "r_multiple", "date", "exit_date", "holding_sessions",
              "raw_return", "status", "exit_reason"]
    specs = {
        "S22_HIGH20_LE_NEG13_64_1R": ("S22_rsi_adx_ibs", "high20_distance", lambda x: x <= -0.1364, [1.0]),
        "S12_GAP_GE_15": ("S12_episodic_pivot", "native_raw__gap", lambda x: x >= 0.15, [1.0, 2.0, 3.0]),
        "S9_ROC63_GE_40": ("S9_ema_pullback_continuation", "native_raw__roc63_prior", lambda x: x >= 0.40, [1.0, 2.0, 3.0]),
    }
    summary_rows: list[dict] = []
    yearly_rows: list[dict] = []
    reason_rows: list[dict] = []
    for label, (strategy, feature, predicate, multiples) in specs.items():
        frames = [_read_strategy(path, strategy, [*common, feature], shard) for path, shard in paths]
        all_rows = pd.concat(frames, ignore_index=True)
        for multiple in multiples:
            baseline = all_rows[all_rows.r_multiple.eq(multiple)].copy()
            candidate = baseline[predicate(pd.to_numeric(baseline[feature], errors="coerce"))].copy()
            _summaries(label, candidate, baseline, multiple, summary_rows)
            completed = candidate[candidate.status.eq("COMPLETED")].copy()
            completed["year"] = completed.exit_date.dt.year
            for (shard, year), group in completed.groupby(["universe_shard", "year"]):
                yearly_rows.append({"research": label, "universe_shard": shard, "r_multiple": multiple,
                                    "year": int(year), **_metrics(group)})
            for (shard, reason), group in completed.groupby(["universe_shard", "exit_reason"]):
                reason_rows.append({"research": label, "universe_shard": shard, "r_multiple": multiple,
                                    "exit_reason": reason, **_metrics(group)})

    entry_cols = ["ticker", "strategy", "r_multiple", "date", "status"]
    entries = []
    for path, shard in paths:
        for strategy in ("S21_rsi2_sma200_connors_exit", "S10_turtle_soup_reversal"):
            frame = _read_strategy(path, strategy, entry_cols, shard)
            entries.append(frame[frame.r_multiple.eq(1.0)].drop_duplicates(["ticker", "date", "strategy"]))
    entry = pd.concat(entries, ignore_index=True)
    s21 = entry[entry.strategy.eq("S21_rsi2_sma200_connors_exit")]
    s10 = entry[entry.strategy.eq("S10_turtle_soup_reversal")]
    overlap_keys = s21[["universe_shard", "ticker", "date"]].merge(
        s10[["universe_shard", "ticker", "date"]], on=["universe_shard", "ticker", "date"])
    overlap_rows = []
    for shard in ("BASE_167", "REMAINING_333", "FULL_500"):
        a = s21 if shard == "FULL_500" else s21[s21.universe_shard.eq(shard)]
        b = s10 if shard == "FULL_500" else s10[s10.universe_shard.eq(shard)]
        o = overlap_keys if shard == "FULL_500" else overlap_keys[overlap_keys.universe_shard.eq(shard)]
        overlap_rows.append({"universe_shard": shard, "s21_entries": len(a), "s10_entries": len(b),
                             "intersection_entries": len(o), "intersection_share_of_s21": len(o) / len(a) if len(a) else None,
                             "intersection_share_of_s10": len(o) / len(b) if len(b) else None})

    snapshot = (ROOT / definition["snapshot"]).resolve()
    needed = sorted(overlap_keys.ticker.unique())
    prices = pd.read_csv(snapshot / "prices.csv", usecols=["ticker", "date", "split_adj_open",
                         "split_adj_high", "split_adj_low", "split_adj_close", "volume"])
    prices["date"] = pd.to_datetime(prices.date)
    prices = prices[prices.ticker.isin(needed)]
    combined_frames = []
    contracts = [("S21_EXIT_CONTRACT", "S21_rsi2_sma200_connors_exit", 5),
                 ("S10_EXIT_CONTRACT", "S10b_turtle_soup_custom_exit", None)]
    for ticker, keys in overlap_keys.groupby("ticker"):
        price = _standard_price_frame(prices[prices.ticker.eq(ticker)].sort_values("date"))
        entry_dates = keys.date.tolist()
        shard_by_date = keys.set_index("date").universe_shard.to_dict()
        for label, function_name, max_hold in contracts:
            signal = source_strategies.SINGLE_NAME[function_name](price)
            for multiple in (1.0, 2.0, 3.0):
                sim = simulate_ticker(price, signal, entry_dates, label, multiple, max_hold)
                if len(sim):
                    sim.insert(0, "ticker", ticker)
                    sim.insert(0, "universe_shard", sim.date.map(shard_by_date))
                    combined_frames.append(sim)
    combined = pd.concat(combined_frames, ignore_index=True) if combined_frames else pd.DataFrame()
    combined.to_parquet(out / "combined_trades.parquet", index=False)
    original_by_contract = {}
    for label, original_strategy in (("S21_EXIT_CONTRACT", "S21_rsi2_sma200_connors_exit"),
                                     ("S10_EXIT_CONTRACT", "S10_turtle_soup_reversal")):
        original_by_contract[label] = pd.concat(
            [_read_strategy(path, original_strategy, common, shard) for path, shard in paths],
            ignore_index=True)
    for label in ("S21_EXIT_CONTRACT", "S10_EXIT_CONTRACT"):
        for multiple in (1.0, 2.0, 3.0):
            candidate = combined[combined.strategy.eq(label) & combined.r_multiple.eq(multiple)].copy()
            # The comparison baseline is the same intersection entries under the other exit contract.
            other = "S10_EXIT_CONTRACT" if label == "S21_EXIT_CONTRACT" else "S21_EXIT_CONTRACT"
            baseline = combined[combined.strategy.eq(other) & combined.r_multiple.eq(multiple)].copy()
            _summaries("S21_AND_S10__" + label + "__VS_OTHER_EXIT", candidate, baseline, multiple, summary_rows)
            original = original_by_contract[label]
            original = original[original.r_multiple.eq(multiple)].copy()
            _summaries("S21_AND_S10__" + label + "__VS_ORIGINAL", candidate, original, multiple, summary_rows)
            completed = candidate[candidate.status.eq("COMPLETED")].copy()
            completed["exit_date"] = pd.to_datetime(completed.exit_date)
            completed["year"] = completed.exit_date.dt.year
            for (shard, year), group in completed.groupby(["universe_shard", "year"]):
                yearly_rows.append({"research": "S21_AND_S10__" + label, "universe_shard": shard,
                                    "r_multiple": multiple, "year": int(year), **_metrics(group)})
            for (shard, reason), group in completed.groupby(["universe_shard", "exit_reason"]):
                reason_rows.append({"research": "S21_AND_S10__" + label, "universe_shard": shard,
                                    "r_multiple": multiple, "exit_reason": reason, **_metrics(group)})

    summary = pd.DataFrame(summary_rows)
    yearly = pd.DataFrame(yearly_rows)
    reasons = pd.DataFrame(reason_rows)
    overlap = pd.DataFrame(overlap_rows)
    summary.to_csv(out / "summary.csv", index=False)
    yearly.to_csv(out / "yearly.csv", index=False)
    reasons.to_csv(out / "exit_reasons.csv", index=False)
    overlap.to_csv(out / "overlap.csv", index=False)
    _render_report(out, summary, yearly, reasons, overlap)
    outputs = ["summary.csv", "yearly.csv", "exit_reasons.csv", "overlap.csv",
               "combined_trades.parquet", "analysis_report.html"]
    manifest.update(status="COMPLETED", finished_at=datetime.now(timezone.utc).isoformat(),
                    input_hashes={str(definition_path): file_hash(definition_path),
                                  str(parent / "manifest.json"): file_hash(parent / "manifest.json")},
                    output_hashes={name: file_hash(out / name) for name in outputs})
    write_json(out / "manifest.json", manifest)
    print(out)
    return out


if __name__ == "__main__":
    if len(sys.argv) != 2:
        raise SystemExit("usage: python -m strategy_evaluation.strategy_candidate_followup DEFINITION.json")
    run(sys.argv[1])
