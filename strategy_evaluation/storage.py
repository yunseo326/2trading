"""Immutable execution bundles and rebuildable indexes; one metric source."""
from __future__ import annotations

from dataclasses import asdict
from datetime import date, datetime, timezone
from hashlib import sha256
from html import escape
from pathlib import Path
import importlib.metadata
import json
import re
import shutil
import sys
import uuid
import zipfile

import pandas as pd

from .config import BacktestConfig
from .combinations import FeatureCombinationStrategy
from .engine import BacktestEngine
from .snapshot import load_snapshot, read_table
from .atom_inputs import load_core_feature_inputs

ROOT = Path(__file__).resolve().parent.parent
IDENTITY = ("source_project", "source_family", "strategy_code", "strategy_name", "version")


def file_hash(path):
    h = sha256()
    with Path(path).open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def write_json(path, value):
    path = Path(path)
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False, default=str, allow_nan=False) + "\n", encoding="utf-8")
    temporary.replace(path)


def snapshot_copy(source, destination):
    source, destination = Path(source).resolve(), Path(destination)
    files = sorted(p for p in source.rglob("*") if p.is_file())
    if any(p.is_symlink() or not p.resolve().is_relative_to(source) for p in files):
        raise ValueError("Snapshots cannot reference files outside their directory")
    hashes = {p.relative_to(source).as_posix(): file_hash(p) for p in files}
    digest = sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()
    target = destination / digest
    if not target.exists():
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copytree(source, target)
    copied = {p.relative_to(target).as_posix(): file_hash(p) for p in target.rglob("*") if p.is_file()}
    if copied != hashes:
        raise ValueError("Snapshot changed during copying or immutable snapshot was modified")
    return target, digest, hashes


def code_snapshot(path):
    sources = []
    for folder in ("strategy_evaluation", "src"):
        sources.extend((ROOT / folder).rglob("*.py"))
    hashes = {p.relative_to(ROOT).as_posix(): file_hash(p) for p in sorted(sources)}
    with zipfile.ZipFile(path, "x", compression=zipfile.ZIP_DEFLATED) as archive:
        for relative in hashes:
            archive.write(ROOT / relative, relative)
    return hashes


def enrich(frame, identity):
    out = frame.copy()
    for key, value in identity.items():
        out[key] = value
    return out


def export_result(result, strategy, provider, config, folder, identity):
    folder = Path(folder)
    positions = result.positions.copy()
    positions["signal_id"] = positions.entry_signal
    positions["trade_instance_id"] = positions.position_id
    positions["entry_price"] = positions.entry_price_split_adj
    positions["exit_price"] = positions.exit_price_split_adj
    positions["price_basis"] = "SPLIT_ONLY"
    positions["portfolio_policy"] = "FIXED_NOTIONAL_LOTS"
    positions["source_file"] = "trades.parquet"
    positions = enrich(positions, identity)
    positions.to_parquet(folder / "trades.parquet", index=False)
    positions[positions.status.eq("COMPLETED")].to_csv(folder / "actual_trade_records.csv", index=False)
    opened = positions[positions.status.eq("OPEN_AT_END")].copy()
    opened["last_backtest_date"] = config.end_date
    opened["holding_days_to_end"] = [sum(p.entry_date < d <= config.end_date
        for d in provider.sessions(config.start_date, config.end_date)) for p in opened.itertuples()]
    for name in ("last_valid_price_date", "last_valid_price_raw", "last_valid_price_split_adj"):
        opened[name] = None
    for idx, p in opened.iterrows():
        h = provider.history(p.ticker, config.end_date)
        if not h.empty:
            h = h[h.raw_close.gt(0) & h.split_adj_close.gt(0)].dropna(subset=["raw_close", "split_adj_close"])
        if not h.empty:
            opened.loc[idx, ["last_valid_price_date", "last_valid_price_raw", "last_valid_price_split_adj"]] = [
                str(h.index[-1].date()), h.raw_close.iloc[-1], h.split_adj_close.iloc[-1]]
    opened.to_csv(folder / "open_positions_at_end.csv", index=False)
    tables = {"rejected_entry_candidates": result.rejected, "data_exceptions": result.data_exceptions,
              "engine_exceptions": result.engine_exceptions, "fills": result.fills,
              "daily_positions": result.daily, "regime_metrics": result.regime_metrics,
              "annual_metrics": result.annual_metrics}
    for name, table in tables.items():
        enrich(table, identity).assign(source_file=f"{name}.csv").to_csv(folder / f"{name}.csv", index=False)
    signals = enrich(result.signals, identity)
    signals["source_file"] = "signal_journal.parquet"
    signals.to_parquet(folder / "signal_journal.parquet", index=False)
    signals.to_csv(folder / "signal_journal.csv", index=False)
    if hasattr(strategy, "evaluations"):
        enrich(pd.DataFrame(strategy.evaluations), identity).to_parquet(folder / "feature_evaluations.parquet", index=False)
    score = dict(**identity, **result.score, source_file="trades.parquet",
                 run_status="COMPLETED", canonical_version=identity["version"])
    pd.DataFrame([score]).to_csv(folder / "scorecard.csv", index=False)
    schema = {}
    for path in sorted(folder.glob("*.csv")):
        frame = pd.read_csv(path, nrows=0)
        schema[path.name] = dict(columns=frame.columns.tolist())
    write_json(folder / "schema.json", dict(schema_version="core-v6-output-2", files=schema,
        return_unit="fraction", price_basis="SPLIT_ONLY_WITH_SEPARATE_RAW",
        trade_return="net of entry and exit fees; gross_trade_return excludes fees",
        null_encoding="empty CSV cell / parquet null", signal_scope="DAILY_ENTRY_CANDIDATE_EVENT",
        position_scope="LOT", dates="America/New_York session date"))
    headline = "SCREENING ONLY — Core v6 연구 비교 / 절대 투자수익 추정용 아님"
    display = pd.DataFrame([score]).T.rename(columns={0: "값"}).fillna("N/A").to_html(escape=True)
    warnings = "<p>trade_return은 수수료 차감 후, gross_trade_return은 차감 전입니다. 슬리피지는 미적용입니다.</p><p>가격·신호 스냅샷과 run_config.json을 함께 확인하세요.</p>"
    (folder / "report.html").write_text(
        '<!doctype html><html lang="ko"><meta charset="utf-8"><title>전략 평가</title>'
        '<style>body{font:16px sans-serif;max-width:1100px;margin:36px auto;padding:20px}td,th{padding:8px;text-align:left}table{border-collapse:collapse}tr{border-bottom:1px solid #ddd}</style>'
        f"<h1>{escape(identity['strategy_name'])}</h1><p>{headline}</p>{warnings}{display}"
        '<p><a href="actual_trade_records.csv">완료 거래</a> · <a href="signal_journal.csv">후보 신호</a> · '
        '<a href="open_positions_at_end.csv">미청산</a> · <a href="rejected_entry_candidates.csv">거절 후보</a></p></html>', encoding="utf-8")


def rebuild_indexes(root):
    root = Path(root)
    root.mkdir(parents=True, exist_ok=True)
    lock = root / ".index.lock"
    handle = lock.open("x")
    try:
        runs, scores = [], []
        registry_columns = [*IDENTITY, "strategy_id", "experiment_id", "run_id", "parent_run_id", "variant", "parameters_hash",
            "hypothesis", "changes", "stage", "run_status", "created_at", "finished_at", "snapshot_id",
            "comparison_key", "synthetic", "run_path"]
        for path in sorted(root.glob("*/*/run_config.json")):
            cfg = json.loads(path.read_text(encoding="utf-8"))
            runs.append({k: cfg.get(k) for k in registry_columns} | {"run_path": str(path.parent.resolve())})
            score_path = path.parent / "scorecard.csv"
            if cfg["run_status"] == "COMPLETED" and score_path.exists():
                scores.append(pd.read_csv(score_path).assign(run_path=str(path.parent.resolve())))
        for name, frame in (("registry", pd.DataFrame(runs, columns=registry_columns)), ("strategy_results", pd.concat(scores, ignore_index=True) if scores else pd.DataFrame(columns=["run_id", "trade_count"]))):
            temp = root / f".{name}.tmp.csv"
            frame.to_csv(temp, index=False)
            temp.replace(root / f"{name}.csv")
    finally:
        handle.close()
        lock.unlink()


def run_experiment(definition, snapshot_dir, output_root=None):
    output_root = Path(output_root or ROOT / "experiments").resolve()
    required = set(IDENTITY) | {"experiment_id", "hypothesis", "changes", "stage", "parameters",
                               "required_lookback_sessions", "backtest", "validation_plan"}
    if not required.issubset(definition):
        raise ValueError(f"Missing experiment fields: {required - set(definition)}")
    if definition["stage"] not in {"BASELINE", "EXPLORATION", "CANDIDATE", "ROBUSTNESS"}:
        raise ValueError("Core v1 cannot promote strategies to FINAL/ENSEMBLE")
    for key in ("experiment_id", "strategy_code", "version"):
        if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,100}", definition[key]):
            raise ValueError(f"Unsafe identifier: {key}")
    if any(not definition[k] for k in ("hypothesis", "changes", "validation_plan")):
        raise ValueError("Record hypothesis, changes and validation plan BEFORE execution")
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "_" + uuid.uuid4().hex[:12]
    folder = output_root / definition["experiment_id"] / run_id
    folder.mkdir(parents=True, exist_ok=False)
    meta = dict(definition, run_id=run_id, created_at=datetime.now(timezone.utc).isoformat(), run_status="RUNNING")
    meta["strategy_id"] = ":".join(str(definition[k]) for k in ("source_project", "source_family", "strategy_code"))
    meta["parameters_hash"] = sha256(json.dumps(definition["parameters"], sort_keys=True).encode()).hexdigest()
    write_json(folder / "definition.json", definition)
    write_json(folder / "run_config.json", meta)
    rebuild_indexes(output_root)
    backtest_definition = definition["backtest"]
    round_trip_cost = float(backtest_definition.get("round_trip_cost_rate", 0.0))
    (folder / "strategy_definition.md").write_text(
        f"# {definition['strategy_name']}\n\n가설: {definition['hypothesis']}\n\n변경: {definition['changes']}\n\n"
        f"검증 계획: {definition['validation_plan']}\n\n실행 설정 원본: definition.json / run_config.json\n\n"
        "신호일 종가 체결, 고정 2000달러 notional, 동일 티커 복수 lot 허용.\n"
        "rank_score 내림차순 → strategy tie-break → ticker → signal_id.\n"
        f"왕복 수수료 {round_trip_cost:.4%} (진입/청산 균등 배분), 슬리피지 0, 장중 ATR 손절 없음, "
        "배당 보정 제외, 신호 유효기간은 전략이 관리. SCREENING ONLY.\n", encoding="utf-8")
    try:
        snap, snapshot_id, hashes = snapshot_copy(snapshot_dir, output_root.parent / "data" / "snapshots")
        meta.update(snapshot_id=snapshot_id, snapshot_path=str(snap), input_files=hashes)
        meta["code_files"] = code_snapshot(folder / "code_snapshot.zip")
        meta["python_version"] = sys.version
        meta["dependencies"] = {p: importlib.metadata.version(p) for p in ("pandas", "numpy", "pyarrow")}
        provider, manifest = load_snapshot(snap)
        meta["synthetic"] = bool(manifest.get("synthetic", False))
        meta["data_manifest"] = manifest
        meta["data_warnings"] = provider.warnings
        settings = dict(definition["backtest"])
        settings["start_date"] = date.fromisoformat(settings["start_date"])
        settings["end_date"] = date.fromisoformat(settings["end_date"])
        cfg = BacktestConfig(**settings)
        meta["effective_backtest"] = cfg.to_dict()
        meta["required_warmup_sessions"] = max(definition["required_lookback_sessions"], cfg.regime_required_lookback_sessions)
        if not meta["synthetic"]:
            from .preflight import inspect_snapshot, InputReadinessError
            readiness = inspect_snapshot(snap, cfg.start_date, cfg.end_date, meta["required_warmup_sessions"])
            write_json(folder / "preflight.json", readiness)
            if readiness["status"] != "READY_FOR_PILOT":
                raise InputReadinessError("Real input blocked: inspect preflight.json before research execution")
        feature_rows, atom_input_audit = load_core_feature_inputs(definition, snap, ROOT)
        meta["atom_inputs"] = atom_input_audit
        comparable_atom_inputs = [{k: v for k, v in item.items() if k != "run_path"}
                                  for item in atom_input_audit]
        comparable = dict(backtest=cfg.to_dict(), price_hashes={k:v for k,v in hashes.items() if not k.startswith("features.")},
                          atom_inputs=comparable_atom_inputs,
                          metrics_version="core-v6-output-2", engine_files={k:v for k,v in meta["code_files"].items() if k.startswith("strategy_evaluation/")})
        meta["comparison_key"] = sha256(json.dumps(comparable, sort_keys=True).encode()).hexdigest()
        write_json(folder / "run_config.json", meta)
        strategy = FeatureCombinationStrategy(definition, feature_rows, provider.session_closes, manifest["universe_symbols"])
        engine = BacktestEngine(cfg, provider, manifest["universe_symbols"])
        result = engine.run(strategy, run_id)
        identity = {k: definition[k] for k in IDENTITY} | {"experiment_id": definition["experiment_id"], "run_id": run_id,
            "comparison_key": meta["comparison_key"], "synthetic": meta["synthetic"],
            "strategy_id": meta["strategy_id"], "parameters_hash": meta["parameters_hash"],
            "variant": definition.get("variant", "baseline"), "parent_run_id": definition.get("parent_run_id"),
            "stage": definition["stage"]}
        export_result(result, strategy, provider, cfg, folder, identity)
        meta["run_status"] = "COMPLETED"
        meta["output_files"] = {p.name: file_hash(p) for p in folder.iterdir() if p.is_file() and p.name != "run_config.json"}
    except Exception as exc:
        from .preflight import InputReadinessError
        meta["run_status"] = "DATA_BLOCKED" if isinstance(exc, (FileNotFoundError, InputReadinessError)) else "FAILED"
        meta["error"] = f"{type(exc).__name__}: {exc}"
        write_json(folder / "run_failure.json", dict(run_status=meta["run_status"], error=meta["error"]))
        raise
    finally:
        meta["finished_at"] = datetime.now(timezone.utc).isoformat()
        write_json(folder / "run_config.json", meta)
        rebuild_indexes(output_root)
    return folder
