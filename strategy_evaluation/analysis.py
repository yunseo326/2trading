"""Trade- and holding-period analysis for completed Core research runs."""
from __future__ import annotations

from html import escape
import json
from pathlib import Path

import pandas as pd

from .metrics import trade_metrics
from .storage import write_json


TRADE_FIELDS = (
    "trade_count", "mean_trade_return", "median_trade_return", "win_rate",
    "average_win", "average_loss", "mean_gross_trade_return",
    "median_gross_trade_return", "mean_transaction_cost_return",
    "median_transaction_cost_return",
)
HOLDING_FIELDS = (
    "mean_holding_days", "median_holding_days", "holding_days_p25",
    "holding_days_p75", "holding_days_p90", "max_holding_days",
    "mean_holding_day_return", "median_holding_day_return",
)


def _read_run(run: Path) -> tuple[dict, dict, pd.DataFrame]:
    run = Path(run).resolve()
    config = json.loads((run / "run_config.json").read_text(encoding="utf-8"))
    if config.get("run_status") != "COMPLETED":
        raise ValueError(f"Analysis requires a completed run: {run}")
    score = pd.read_csv(run / "scorecard.csv").iloc[0].where(pd.notna, None).to_dict()
    trades = pd.read_parquet(run / "trades.parquet")
    closed = trades[trades.status.eq("COMPLETED")].copy()
    return config, score, closed


def _contract(config: dict) -> dict:
    backtest = config.get("effective_backtest", config.get("backtest", {}))
    return {
        "snapshot_id": config.get("snapshot_id"),
        "execution_model": backtest.get("execution_model"),
        "round_trip_cost_rate": backtest.get("round_trip_cost_rate", 0.0),
    }


def _metric_rows(metrics: dict, names: tuple[str, ...]) -> pd.DataFrame:
    return pd.DataFrame([{"metric": name, "value": metrics.get(name)} for name in names])


def analyze_run(run: Path, output_dir: Path, baseline_run: Path | None = None) -> dict:
    """Analyze one run, optionally comparing only the explicitly supplied baseline."""
    run, output_dir = Path(run).resolve(), Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    config, score, trades = _read_run(run)
    backtest = config.get("effective_backtest", config.get("backtest", {}))
    metrics = trade_metrics(trades, backtest["start_date"], backtest["end_date"])

    trade_frame = _metric_rows(metrics, TRADE_FIELDS)
    holding_frame = _metric_rows(metrics, HOLDING_FIELDS)
    trade_frame.to_csv(output_dir / "trade_analysis.csv", index=False)
    holding_frame.to_csv(output_dir / "holding_analysis.csv", index=False)

    score_checks = {}
    for name in set(TRADE_FIELDS + HOLDING_FIELDS) & set(score):
        left, right = metrics.get(name), score.get(name)
        left_missing = left is None or pd.isna(left)
        right_missing = right is None or pd.isna(right)
        score_checks[name] = (left_missing and right_missing) or (
            not left_missing and not right_missing and abs(float(left) - float(right)) <= 1e-12)

    comparison_status = "SELF_ONLY"
    reasons: list[str] = []
    baseline_id = None
    comparison = pd.DataFrame(columns=["metric", "current", "baseline", "difference", "comparison_status"])
    if baseline_run is not None:
        baseline_run = Path(baseline_run).resolve()
        base_config, _, base_trades = _read_run(baseline_run)
        base_backtest = base_config.get("effective_backtest", base_config.get("backtest", {}))
        base_metrics = trade_metrics(base_trades, base_backtest["start_date"], base_backtest["end_date"])
        baseline_id = base_config.get("run_id")
        current_contract, baseline_contract = _contract(config), _contract(base_config)
        reasons = [key for key in current_contract if current_contract[key] != baseline_contract[key]]
        comparison_status = "COMPARABLE" if not reasons else "NON_COMPARABLE"
        rows = []
        for name in TRADE_FIELDS + HOLDING_FIELDS:
            current, baseline = metrics.get(name), base_metrics.get(name)
            difference = None if current is None or baseline is None else float(current) - float(baseline)
            rows.append({"metric": name, "current": current, "baseline": baseline,
                         "difference": difference, "comparison_status": comparison_status})
        comparison = pd.DataFrame(rows)
    comparison.to_csv(output_dir / "comparison.csv", index=False)

    summary = {
        "run_id": config.get("run_id"), "baseline_run_id": baseline_id,
        "comparison_status": comparison_status, "non_comparable_reasons": reasons,
        "contract": _contract(config), "metrics": metrics,
        "scorecard_recalculation": {
            "status": "MATCH" if score_checks and all(score_checks.values()) else "MISMATCH",
            "checks": score_checks,
        },
        "scope": "TRADE_AND_HOLDING_ANALYSIS_ONLY_NO_PORTFOLIO_NAV",
    }
    write_json(output_dir / "analysis_summary.json", summary)

    def table(frame: pd.DataFrame) -> str:
        return frame.fillna("N/A").to_html(index=False, escape=True)

    warning = ""
    if comparison_status == "NON_COMPARABLE":
        warning = ("<p><strong>NON_COMPARABLE</strong>: 스냅샷·체결·비용 계약 중 "
                   f"다른 항목은 {escape(', '.join(reasons))}입니다. 수치는 병렬 표시만 하며 우열을 판정하지 않습니다.</p>")
    comparison_html = "" if baseline_run is None else f"<h2>명시 기준 run 비교</h2>{table(comparison)}"
    (output_dir / "analysis_report.html").write_text(
        '<!doctype html><html lang="ko"><meta charset="utf-8"><title>거래 분석</title>'
        '<style>body{font:15px sans-serif;max-width:1100px;margin:32px auto;padding:20px}'
        'table{border-collapse:collapse;width:100%}td,th{padding:7px;border-bottom:1px solid #ddd;text-align:left}</style>'
        f"<h1>거래·보유기간 분석</h1><p>run: {escape(str(config.get('run_id')))}</p>{warning}"
        f"<h2>거래당 결과</h2>{table(trade_frame)}<h2>보유기간 결과</h2>{table(holding_frame)}"
        f"{comparison_html}<p>NAV·CAGR·MDD·Sharpe·현금회계는 이 분석의 범위가 아닙니다.</p></html>",
        encoding="utf-8",
    )
    return summary
