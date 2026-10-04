"""Deep, read-mostly validation of completed research pipeline runs.

The verifier selects the latest registry row for each requested pipeline ID,
checks immutable input/output evidence, and independently recalculates the
trade metrics from ``trades.parquet``.  It writes a timestamped JSON report
unless ``--no-report`` is supplied and exits nonzero when any check fails.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
RUNTIME_PACKAGES = ROOT / ".runtime_pkgs"
if RUNTIME_PACKAGES.is_dir() and str(RUNTIME_PACKAGES) not in sys.path:
    sys.path.insert(0, str(RUNTIME_PACKAGES))
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import pandas as pd

from strategy_evaluation.metrics import trade_metrics


DEFAULT_PIPELINES = (
    "s13_common_contract",
    "rmse2_common_contract",
    "trendbreak_full_universe",
)


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def read_json(path: Path) -> dict[str, Any]:
    return json.loads(path.read_text(encoding="utf-8"))


def data_row_count(path: Path) -> int:
    if not path.is_file() or path.stat().st_size == 0:
        return 0
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.reader(handle)
        next(reader, None)
        return sum(1 for row in reader if any(str(value).strip() for value in row))


def equivalent(left: Any, right: Any) -> bool:
    if left is None or right is None:
        return left is None and right is None
    if isinstance(left, bool) or isinstance(right, bool):
        return left == right
    if isinstance(left, (int, float)) and isinstance(right, (int, float)):
        if pd.isna(left) or pd.isna(right):
            return bool(pd.isna(left) and pd.isna(right))
        return math.isclose(float(left), float(right), rel_tol=1e-12, abs_tol=1e-12)
    return left == right


class Validation:
    def __init__(self, pipeline_id: str):
        self.pipeline_id = pipeline_id
        self.checks: list[dict[str, Any]] = []
        self.metrics: dict[str, Any] = {}
        self.pipeline_run_id: str | None = None
        self.pipeline_path: str | None = None

    def check(self, name: str, passed: bool, detail: Any = None) -> None:
        self.checks.append({"name": name, "passed": bool(passed), "detail": detail})

    @property
    def passed(self) -> bool:
        return bool(self.checks) and all(item["passed"] for item in self.checks)

    def result(self) -> dict[str, Any]:
        return {
            "pipeline_id": self.pipeline_id,
            "pipeline_run_id": self.pipeline_run_id,
            "pipeline_path": self.pipeline_path,
            "status": "PASS" if self.passed else "FAIL",
            "metrics": self.metrics,
            "checks": self.checks,
        }


def latest_registry_rows() -> dict[str, dict[str, str]]:
    path = ROOT / "experiments" / "pipeline_registry.csv"
    if not path.is_file():
        raise FileNotFoundError(path)
    rows = pd.read_csv(path, dtype=str).fillna("").to_dict("records")
    grouped: dict[str, list[dict[str, str]]] = {}
    for row in rows:
        pipeline_id = row.get("pipeline_id", "")
        if not pipeline_id:
            continue
        grouped.setdefault(pipeline_id, []).append(row)
    latest: dict[str, dict[str, str]] = {}
    for pipeline_id, candidates in grouped.items():
        completed = [row for row in candidates if row.get("final_status") == "COMPLETED"]
        pool = completed or candidates
        latest[pipeline_id] = max(pool, key=lambda row: row.get("pipeline_run_id", ""))
    return latest


def resolve_pipeline_path(row: dict[str, str]) -> Path:
    recorded = Path(row.get("pipeline_path", ""))
    if recorded.is_dir():
        return recorded.resolve()
    return (ROOT / "experiments" / "pipeline_runs" / row["pipeline_run_id"]).resolve()


def validate_pipeline(pipeline_id: str, row: dict[str, str] | None, skip_hashes: bool) -> Validation:
    out = Validation(pipeline_id)
    out.check("registry_row_exists", row is not None)
    if row is None:
        return out

    out.pipeline_run_id = row.get("pipeline_run_id")
    run = resolve_pipeline_path(row)
    out.pipeline_path = str(run)
    out.check("pipeline_directory_exists", run.is_dir(), str(run))
    manifest_path = run / "pipeline_manifest.json"
    out.check("pipeline_manifest_exists", manifest_path.is_file(), str(manifest_path))
    if not manifest_path.is_file():
        return out

    manifest = read_json(manifest_path)
    out.check("registry_manifest_pipeline_id_match", manifest.get("pipeline_id") == pipeline_id)
    out.check("registry_manifest_run_id_match", manifest.get("pipeline_run_id") == out.pipeline_run_id)
    out.check("registry_status_completed", row.get("final_status") == "COMPLETED", row.get("final_status"))
    out.check("manifest_status_completed", manifest.get("final_status") == "COMPLETED", manifest.get("final_status"))

    stages = manifest.get("stages", {})
    for name in ("snapshot", "backtest", "analysis"):
        status = stages.get(name, {}).get("status")
        out.check(f"stage_{name}_completed", status == "COMPLETED", status)
    atom_status = stages.get("atoms", {}).get("status")
    out.check("stage_atoms_resolved", atom_status in {"REUSED", "COMPLETED"}, atom_status)

    definition_path = Path(manifest.get("definition_path", ""))
    out.check("pipeline_definition_exists", definition_path.is_file(), str(definition_path))
    if definition_path.is_file():
        definition = read_json(definition_path)
        profile_path = ROOT / definition["snapshot_profile"]
        out.check("snapshot_profile_exists", profile_path.is_file(), str(profile_path))
        if profile_path.is_file():
            profile = read_json(profile_path)
            snapshot_path = ROOT / profile["snapshot"]
            snapshot_manifest = snapshot_path / "manifest.json"
            out.check("snapshot_manifest_exists", snapshot_manifest.is_file(), str(snapshot_manifest))
            if snapshot_manifest.is_file():
                actual_snapshot_hash = sha256(snapshot_manifest)
                out.check(
                    "snapshot_hash_matches_profile",
                    actual_snapshot_hash == profile.get("snapshot_manifest_sha256"),
                    actual_snapshot_hash,
                )
                out.check(
                    "snapshot_hash_matches_pipeline",
                    actual_snapshot_hash == manifest.get("snapshot_manifest_sha256"),
                    actual_snapshot_hash,
                )
                out.check("snapshot_id_matches", snapshot_path.name == manifest.get("snapshot_id"))

    atom_families = stages.get("atoms", {}).get("families", {})
    out.check("atom_families_present", bool(atom_families), sorted(atom_families))
    for family, evidence in atom_families.items():
        atom_run = ROOT / "experiments" / "signal_atoms" / str(evidence.get("run_id", ""))
        out.check(f"atom_{family}_status", evidence.get("status") in {"REUSED", "COMPLETED"}, evidence.get("status"))
        out.check(f"atom_{family}_manifest_exists", (atom_run / "manifest.json").is_file(), str(atom_run))

    backtest_path = Path(manifest.get("backtest_run_path", ""))
    out.check("backtest_directory_exists", backtest_path.is_dir(), str(backtest_path))
    run_config_path = backtest_path / "run_config.json"
    out.check("run_config_exists", run_config_path.is_file(), str(run_config_path))
    if not run_config_path.is_file():
        return out

    config = read_json(run_config_path)
    out.check("backtest_run_id_match", config.get("run_id") == manifest.get("backtest_run_id"))
    out.check("backtest_run_completed", config.get("run_status") == "COMPLETED", config.get("run_status"))
    out.check("backtest_snapshot_match", config.get("snapshot_id") == manifest.get("snapshot_id"))
    effective = config.get("effective_backtest", config.get("backtest", {}))
    out.check(
        "execution_model_active_close",
        effective.get("execution_model") == "SAME_DAY_CLOSE_RESEARCH_ONLY",
        effective.get("execution_model"),
    )
    out.check(
        "round_trip_cost_0_002",
        equivalent(effective.get("round_trip_cost_rate"), 0.002),
        effective.get("round_trip_cost_rate"),
    )

    missing_outputs = []
    hash_mismatches = []
    for filename, expected_hash in config.get("output_files", {}).items():
        path = backtest_path / filename
        if not path.is_file():
            missing_outputs.append(filename)
        elif not skip_hashes and sha256(path) != expected_hash:
            hash_mismatches.append(filename)
    out.check("all_backtest_outputs_exist", not missing_outputs, missing_outputs)
    out.check("backtest_output_hashes_match", skip_hashes or not hash_mismatches,
              "SKIPPED" if skip_hashes else hash_mismatches)

    analysis_dir = run / "analysis"
    required_analysis = {
        "analysis_summary.json", "analysis_report.html", "comparison.csv",
        "holding_analysis.csv", "trade_analysis.csv",
    }
    missing_analysis = sorted(name for name in required_analysis if not (analysis_dir / name).is_file())
    out.check("analysis_outputs_exist", not missing_analysis, missing_analysis)
    summary_path = analysis_dir / "analysis_summary.json"
    if not summary_path.is_file():
        return out

    summary = read_json(summary_path)
    out.check("analysis_run_id_match", summary.get("run_id") == manifest.get("backtest_run_id"))
    out.check("analysis_baseline_match", summary.get("baseline_run_id") == manifest.get("baseline_run_id"))
    out.check("comparison_comparable", summary.get("comparison_status") == "COMPARABLE", summary.get("comparison_status"))
    out.check("non_comparable_reasons_empty", not summary.get("non_comparable_reasons"), summary.get("non_comparable_reasons"))
    recalculation = summary.get("scorecard_recalculation", {})
    out.check("scorecard_recalculation_match", recalculation.get("status") == "MATCH", recalculation.get("status"))
    failed_score_checks = sorted(name for name, passed in recalculation.get("checks", {}).items() if not passed)
    out.check("all_scorecard_checks_pass", not failed_score_checks, failed_score_checks)

    trades_path = backtest_path / "trades.parquet"
    out.check("trades_parquet_exists", trades_path.is_file(), str(trades_path))
    if trades_path.is_file():
        trades = pd.read_parquet(trades_path)
        closed = trades.loc[trades.status.eq("COMPLETED")].copy()
        recomputed = trade_metrics(closed, effective["start_date"], effective["end_date"])
        reported = summary.get("metrics", {})
        mismatched_metrics = sorted(
            name for name, value in recomputed.items()
            if name in reported and not equivalent(value, reported[name])
        )
        out.check("trade_metrics_independent_recalculation", not mismatched_metrics, mismatched_metrics)
        out.check("trade_count_matches_ledger", len(closed) == int(reported.get("trade_count", -1)), len(closed))
        spy_count = int(closed.ticker.astype(str).eq("SPY").sum()) if "ticker" in closed else 0
        out.check("spy_not_traded", spy_count == 0, spy_count)
        out.metrics = {
            "trade_count": reported.get("trade_count"),
            "mean_trade_return": reported.get("mean_trade_return"),
            "median_trade_return": reported.get("median_trade_return"),
            "win_rate": reported.get("win_rate"),
            "mean_holding_days": reported.get("mean_holding_days"),
            "max_holding_days": reported.get("max_holding_days"),
        }

    engine_exceptions = data_row_count(backtest_path / "engine_exceptions.csv")
    out.check("engine_exceptions_empty", engine_exceptions == 0, engine_exceptions)
    return out


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Validate latest completed pipeline runs")
    parser.add_argument("pipeline_ids", nargs="*", default=list(DEFAULT_PIPELINES))
    parser.add_argument("--skip-hashes", action="store_true", help="Skip potentially slow output SHA-256 checks")
    parser.add_argument("--no-report", action="store_true", help="Do not write a timestamped JSON report")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    requested = list(dict.fromkeys(args.pipeline_ids or DEFAULT_PIPELINES))
    registry = latest_registry_rows()
    validations = [validate_pipeline(pipeline_id, registry.get(pipeline_id), args.skip_hashes)
                   for pipeline_id in requested]
    payload = {
        "created_at": datetime.now(timezone.utc).isoformat(),
        "requested_pipeline_ids": requested,
        "overall_status": "PASS" if all(item.passed for item in validations) else "FAIL",
        "results": [item.result() for item in validations],
    }

    print("pipeline_id | run_id | status | trades | mean_return | win_rate")
    print("-" * 92)
    for item in validations:
        metrics = item.metrics
        print(
            f"{item.pipeline_id} | {item.pipeline_run_id or '-'} | "
            f"{'PASS' if item.passed else 'FAIL'} | {metrics.get('trade_count', '-')} | "
            f"{metrics.get('mean_trade_return', '-')} | {metrics.get('win_rate', '-')}"
        )
        for check in item.checks:
            if not check["passed"]:
                print(f"  FAIL: {check['name']} -> {check.get('detail')}")

    if not args.no_report:
        report_dir = ROOT / "results" / "pipeline_validation"
        report_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        report_path = report_dir / f"pipeline_validation_{stamp}.json"
        report_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"report: {report_path}")
    print(f"overall_status: {payload['overall_status']}")
    return 0 if payload["overall_status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
