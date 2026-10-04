"""Validate and summarize the completed common-contract research backlog.

This analysis is intentionally trade/holding-period based.  It does not infer
NAV, CAGR, MDD, Sharpe, cash accounting, or portfolio-level superiority.
"""
from __future__ import annotations

import csv
import json
import math
import sys
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
RUNTIME_PACKAGES = ROOT / ".runtime_pkgs"
if RUNTIME_PACKAGES.is_dir() and str(RUNTIME_PACKAGES) not in sys.path:
    sys.path.insert(0, str(RUNTIME_PACKAGES))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd

from experiments.verify_pipeline_runs import latest_registry_rows, validate_pipeline


BACKLOG = ROOT / "experiments" / "pipelines" / "common_contract_backlog.txt"
REGISTRY = ROOT / "experiments" / "pipeline_registry.csv"
REFERENCE_IDS = ("a1_donchian20_baseline", "s8_common_contract")


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def row_count(path: Path) -> int:
    if not path.is_file() or path.stat().st_size == 0:
        return 0
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        next(reader, None)
        return sum(1 for row in reader if any(str(value).strip() for value in row))


def classify(pipeline_id: str) -> tuple[str, str]:
    if pipeline_id == "a1_donchian20_baseline":
        return "basic_hold20", "REFERENCE"
    if pipeline_id in {"s8_common_contract", "s13_common_contract", "rmse2_common_contract"}:
        return "basic_hold20", "BACKLOG" if pipeline_id != "s8_common_contract" else "REFERENCE"
    if pipeline_id == "trendbreak_full_universe":
        return "trendbreak_event_exit", "BACKLOG"
    if pipeline_id.startswith("external_"):
        return "external_entry_hold20", "BACKLOG"
    if pipeline_id.startswith("multiple_low_retouch_"):
        return "retouch_entry_hold60", "BACKLOG"
    if pipeline_id.startswith("panel_sr_rev_"):
        return "panel_reversal_hold5", "BACKLOG"
    if pipeline_id.startswith("panel_") and ("_rmse2_" in pipeline_id or "_mr_" in pipeline_id):
        return "panel_state_exit_hold60", "BACKLOG"
    if pipeline_id.startswith("panel_"):
        return "panel_monthly_hold20", "BACKLOG"
    return "other", "BACKLOG"


def pipeline_ids_from_backlog() -> tuple[list[str], dict[str, Path]]:
    paths = [line.strip() for line in BACKLOG.read_text(encoding="utf-8").splitlines() if line.strip()]
    ids: list[str] = []
    definitions: dict[str, Path] = {}
    for relative in paths:
        path = (ROOT / relative).resolve()
        value = read_json(path)
        pipeline_id = str(value["pipeline_id"])
        if pipeline_id in definitions:
            raise ValueError(f"Duplicate pipeline_id in backlog: {pipeline_id}")
        ids.append(pipeline_id)
        definitions[pipeline_id] = path
    return ids, definitions


def all_registry_rows() -> list[dict[str, str]]:
    return pd.read_csv(REGISTRY, dtype=str).fillna("").to_dict("records")


def selected_attempt_audit(expected_ids: list[str], selected: dict[str, dict[str, str]]) -> pd.DataFrame:
    rows = []
    for row in all_registry_rows():
        pipeline_id = row.get("pipeline_id", "")
        if pipeline_id not in expected_ids:
            continue
        selected_row = selected.get(pipeline_id)
        rows.append({
            "pipeline_id": pipeline_id,
            "pipeline_run_id": row.get("pipeline_run_id"),
            "final_status": row.get("final_status"),
            "selected_completed_run": bool(
                selected_row and selected_row.get("pipeline_run_id") == row.get("pipeline_run_id")
            ),
            "backtest_run_id": row.get("backtest_run_id"),
            "pipeline_path": row.get("pipeline_path"),
        })
    return pd.DataFrame(rows).sort_values(["pipeline_id", "pipeline_run_id"], kind="stable")


def summary_row(pipeline_id: str, row: dict[str, str], validation_status: str) -> dict[str, Any]:
    pipeline_path = Path(row["pipeline_path"])
    manifest = read_json(pipeline_path / "pipeline_manifest.json")
    backtest_path = Path(manifest["backtest_run_path"])
    config = read_json(backtest_path / "run_config.json")
    analysis = read_json(pipeline_path / "analysis" / "analysis_summary.json")
    definition = read_json(Path(manifest["effective_strategy_definition"]))
    metrics = analysis["metrics"]
    contract_group, scope = classify(pipeline_id)
    rejected = row_count(backtest_path / "rejected_entry_candidates.csv")
    open_positions = row_count(backtest_path / "open_positions_at_end.csv")
    data_exceptions = row_count(backtest_path / "data_exceptions.csv")
    engine_exceptions = row_count(backtest_path / "engine_exceptions.csv")
    parameters = definition.get("parameters", {})
    return {
        "scope": scope,
        "contract_group": contract_group,
        "pipeline_id": pipeline_id,
        "pipeline_run_id": manifest.get("pipeline_run_id"),
        "backtest_run_id": manifest.get("backtest_run_id"),
        "strategy_name": definition.get("strategy_name"),
        "strategy_code": definition.get("strategy_code"),
        "validation_status": validation_status,
        "comparison_status": analysis.get("comparison_status"),
        "atom_stage_status": manifest.get("stages", {}).get("atoms", {}).get("status"),
        "max_holding_sessions": parameters.get("max_holding_sessions"),
        "has_feature_exit": parameters.get("exit") is not None,
        "trade_count": metrics.get("trade_count"),
        "mean_trade_return": metrics.get("mean_trade_return"),
        "median_trade_return": metrics.get("median_trade_return"),
        "win_rate": metrics.get("win_rate"),
        "average_win": metrics.get("average_win"),
        "average_loss": metrics.get("average_loss"),
        "mean_holding_days": metrics.get("mean_holding_days"),
        "median_holding_days": metrics.get("median_holding_days"),
        "max_holding_days": metrics.get("max_holding_days"),
        "mean_holding_day_return": metrics.get("mean_holding_day_return"),
        "mean_transaction_cost_return": metrics.get("mean_transaction_cost_return"),
        "top_5pct_contribution": metrics.get("top_5pct_contribution"),
        "rejected_entry_candidates": rejected,
        "open_positions_at_end": open_positions,
        "data_exceptions": data_exceptions,
        "engine_exceptions": engine_exceptions,
        "snapshot_id": config.get("snapshot_id"),
        "execution_model": config.get("effective_backtest", {}).get("execution_model"),
        "round_trip_cost_rate": config.get("effective_backtest", {}).get("round_trip_cost_rate"),
        "pipeline_path": str(pipeline_path),
        "analysis_report": str(pipeline_path / "analysis" / "analysis_report.html"),
    }


def add_comparison_columns(frame: pd.DataFrame) -> pd.DataFrame:
    baseline = frame.loc[frame.pipeline_id.eq("a1_donchian20_baseline")]
    if baseline.empty:
        frame["mean_return_difference_vs_a1"] = math.nan
        frame["median_return_difference_vs_a1"] = math.nan
        frame["win_rate_difference_vs_a1"] = math.nan
        return frame
    base = baseline.iloc[0]
    frame["mean_return_difference_vs_a1"] = frame.mean_trade_return - base.mean_trade_return
    frame["median_return_difference_vs_a1"] = frame.median_trade_return - base.median_trade_return
    frame["win_rate_difference_vs_a1"] = frame.win_rate - base.win_rate
    frame["rank_mean_return_within_contract"] = (
        frame.groupby("contract_group")["mean_trade_return"].rank(method="min", ascending=False)
    )
    frame["rank_holding_day_return_within_contract"] = (
        frame.groupby("contract_group")["mean_holding_day_return"].rank(method="min", ascending=False)
    )
    return frame


def pct(value: Any) -> str:
    return "N/A" if value is None or pd.isna(value) else f"{float(value) * 100:.4f}%"


def html_report(frame: pd.DataFrame, groups: pd.DataFrame, attempts: pd.DataFrame,
                validation_payload: dict[str, Any], output: Path) -> None:
    display = frame.copy()
    for column in (
        "mean_trade_return", "median_trade_return", "win_rate", "mean_holding_day_return",
        "mean_transaction_cost_return", "top_5pct_contribution", "mean_return_difference_vs_a1",
        "median_return_difference_vs_a1", "win_rate_difference_vs_a1",
    ):
        display[column] = display[column].map(pct)
    columns = [
        "contract_group", "pipeline_id", "validation_status", "comparison_status", "trade_count",
        "mean_trade_return", "median_trade_return", "win_rate", "mean_holding_days",
        "mean_holding_day_return", "mean_return_difference_vs_a1",
        "rank_mean_return_within_contract", "rejected_entry_candidates", "open_positions_at_end",
        "data_exceptions", "engine_exceptions",
    ]
    failed = [result for result in validation_payload["results"] if result["status"] != "PASS"]
    incomplete_attempts = attempts.loc[~attempts.final_status.eq("COMPLETED")]
    sections = []
    for group, part in display.sort_values(
        ["contract_group", "rank_mean_return_within_contract", "pipeline_id"], kind="stable"
    ).groupby("contract_group", sort=True):
        sections.append(f"<h2>{escape(group)}</h2>{part[columns].to_html(index=False, escape=True)}")
    output.write_text(
        "<!doctype html><html lang='ko'><meta charset='utf-8'>"
        "<title>Common-contract pipeline analysis</title>"
        "<style>body{font:14px sans-serif;max-width:1500px;margin:28px auto;padding:18px}"
        "table{border-collapse:collapse;width:100%;margin:12px 0 28px}th,td{padding:6px;"
        "border-bottom:1px solid #ddd;text-align:right}th:first-child,td:first-child{text-align:left}"
        ".warn{background:#fff3cd;padding:12px}.ok{background:#e8f5e9;padding:12px}</style>"
        "<h1>공통 계약 pipeline 검증·거래 분석</h1>"
        f"<p class='{'ok' if not failed else 'warn'}'>검증: "
        f"{len(validation_payload['results']) - len(failed)}/{len(validation_payload['results'])} PASS</p>"
        "<p class='warn'><strong>해석 범위:</strong> 거래·보유기간 분석만 포함한다. "
        "NAV·CAGR·MDD·Sharpe·현금회계는 계산하지 않았다. 서로 다른 contract_group의 "
        "수익률 순위를 전략 우열로 해석하지 않는다.</p>"
        f"<h2>계약 그룹 요약</h2>{groups.to_html(index=False, escape=True)}"
        f"<h2>미완료·실패 시도 이력</h2>{incomplete_attempts.to_html(index=False, escape=True)}"
        + "".join(sections)
        + "</html>",
        encoding="utf-8",
    )


def main() -> int:
    backlog_ids, _ = pipeline_ids_from_backlog()
    expected_ids = list(REFERENCE_IDS) + backlog_ids
    selected = latest_registry_rows()
    validations = [validate_pipeline(pipeline_id, selected.get(pipeline_id), skip_hashes=False)
                   for pipeline_id in expected_ids]
    validation_payload = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "expected_pipeline_count": len(expected_ids),
        "backlog_pipeline_count": len(backlog_ids),
        "overall_status": "PASS" if all(item.passed for item in validations) else "FAIL",
        "results": [item.result() for item in validations],
    }

    summary_rows = []
    for validation in validations:
        row = selected.get(validation.pipeline_id)
        if row and row.get("final_status") == "COMPLETED" and validation.passed:
            summary_rows.append(summary_row(validation.pipeline_id, row, "PASS"))
    frame = add_comparison_columns(pd.DataFrame(summary_rows))
    attempts = selected_attempt_audit(expected_ids, selected)
    groups = (
        frame.groupby("contract_group", as_index=False)
        .agg(
            strategies=("pipeline_id", "count"),
            total_completed_trades=("trade_count", "sum"),
            median_strategy_mean_return=("mean_trade_return", "median"),
            median_strategy_win_rate=("win_rate", "median"),
            median_holding_days=("mean_holding_days", "median"),
            engine_exceptions=("engine_exceptions", "sum"),
        )
        .sort_values("contract_group", kind="stable")
    )

    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = ROOT / "results" / "common_contract_analysis" / stamp
    output.mkdir(parents=True, exist_ok=False)
    frame.sort_values(["contract_group", "rank_mean_return_within_contract", "pipeline_id"], kind="stable").to_csv(
        output / "strategy_summary.csv", index=False
    )
    groups.to_csv(output / "contract_group_summary.csv", index=False)
    attempts.to_csv(output / "attempt_audit.csv", index=False)
    (output / "validation.json").write_text(
        json.dumps(validation_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    html_report(frame, groups, attempts, validation_payload, output / "analysis_report.html")

    passed = sum(item.passed for item in validations)
    print(f"validation: {passed}/{len(validations)} PASS")
    print(f"backlog definitions: {len(backlog_ids)}")
    print(f"analyzed completed strategies including references: {len(frame)}")
    print(f"historical non-completed attempts: {int((~attempts.final_status.eq('COMPLETED')).sum())}")
    print(f"report: {output / 'analysis_report.html'}")
    print(f"summary: {output / 'strategy_summary.csv'}")
    print(f"overall_status: {validation_payload['overall_status']}")
    return 0 if validation_payload["overall_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
