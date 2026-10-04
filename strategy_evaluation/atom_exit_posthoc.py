"""Exit post-hoc for every canonical atom, with explicit semantic blocks."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
import json
import math
import os
from pathlib import Path
import traceback
import uuid

import numpy as np
import pandas as pd

from src.trading_signals.vendor.external_price_strategies import indicators as ind
from .atom_eda import _load_catalog, _resolve, _select_entries, catalog_selectors
from .atom_posthoc import _date_folds, _feature_specs, _load_context, _metrics, _models, _rule_search, _number as _safe_number
from .atom_posthoc_v2 import _native_frame, _read_atom_full, load_mapping
from .storage import file_hash, write_json
from .strategy_exit_posthoc import _attach_benchmarks, _standard_price_frame, select_universe, simulate_ticker


ROOT = Path(__file__).resolve().parent.parent
CONTRACT = "ATOM_EXIT_POSTHOC_V1"
OUTPUT_ROOT = ROOT / "experiments/atom_exit_posthoc_runs"
TABLES = ["summary.csv", "feature_importance.csv", "model_diagnostics.csv", "candidate_rules.csv",
          "rule_search_audit.csv", "fold_assignments.csv", "feature_lineage.csv", "data_quality.csv"]
REQUIRED = TABLES + ["trades.parquet", "mapping_registry.csv", "mapping_registry.json",
                     "mapping_failures.csv", "selected_universe.csv", "candidate_definitions.json",
                     "analysis_report.html", "manifest.json"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _load_exit_registry(path: Path) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("contract") != "ATOM_EXIT_REGISTRY_V1":
        raise ValueError("invalid atom exit registry contract")
    selectors = [row["selector"] for row in payload["mappings"]]
    if len(selectors) != len(set(selectors)):
        raise ValueError("duplicate selector in atom exit registry")
    if len(selectors) != payload.get("catalog_count"):
        raise ValueError("atom exit registry count mismatch")
    for row in payload["mappings"]:
        if row["mapping_status"] == "MAPPING_BLOCKED" and (not row.get("failure_code") or not row.get("failure_reason")):
            raise ValueError(f"{row['selector']}: unexplained mapping block")
    return payload


def _signal_frame(price: pd.DataFrame, entry_dates: list[pd.Timestamp], exit_dates: set[pd.Timestamp]) -> pd.DataFrame:
    signal = pd.DataFrame({"entry": 0, "stop_price": np.nan, "exit_signal": False}, index=price.index)
    atr14 = ind.atr(price, 14)
    entry_index = signal.index.intersection(pd.DatetimeIndex(entry_dates))
    signal.loc[entry_index, "entry"] = 1
    signal.loc[entry_index, "stop_price"] = price.loc[entry_index, "close"] - 2.0 * atr14.loc[entry_index]
    signal.loc[signal.index.intersection(pd.DatetimeIndex(exit_dates)), "exit_signal"] = True
    return signal


def _report(run: Path, manifest: dict, summary: pd.DataFrame, candidates: pd.DataFrame) -> None:
    links = " · ".join(f"<a href='{escape(name)}'>{escape(name)}</a>" for name in REQUIRED if name not in {"manifest.json", "analysis_report.html"})
    warning = ("저장 atom 사건은 유지합니다. 원 stop이 없는 atom의 R 단위는 신호일 ATR(14) 2배 fallback이며, "
               "상태·component·매도전용·panel atom은 이유와 함께 차단됩니다. 전체기간 사후 진단이지 OOS/포트폴리오 성과가 아닙니다.")
    html = ("<!doctype html><html lang='ko'><meta charset='utf-8'><title>Atom Exit Post-hoc</title>"
            "<style>body{font:14px sans-serif;max-width:1500px;margin:30px auto}table{border-collapse:collapse;font-size:12px}td,th{padding:5px;border:1px solid #ddd}.warn{background:#fff1cc;padding:14px}</style>"
            f"<h1>{escape(manifest['run_id'])}</h1><div class='warn'>{escape(warning)}</div>"
            f"<h2>요약</h2>{summary.fillna('N/A').to_html(index=False)}"
            f"<h2>후보</h2>{candidates.fillna('N/A').to_html(index=False)}<p>{links}</p></html>")
    (run / "analysis_report.html").write_text(html, encoding="utf-8")


def status_run(run_directory: Path | str) -> dict:
    run = _resolve(run_directory)
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    return {"run_id": manifest.get("run_id"), "status": manifest.get("status"),
            **manifest.get("progress", {}), "run_path": str(run)}


def verify_run(run_directory: Path | str) -> dict:
    run = _resolve(run_directory); issues = []
    if not (run / "manifest.json").exists():
        return {"verification_status": "FAIL", "issues": ["missing manifest.json"]}
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("status") != "COMPLETED":
        return {"verification_status": "NOT_READY", "run_id": manifest.get("run_id"), "issues": []}
    for name in REQUIRED:
        if not (run / name).exists(): issues.append(f"missing {name}")
    for path, expected in manifest.get("input_hashes", {}).items():
        if not Path(path).exists() or file_hash(Path(path)) != expected: issues.append(f"input hash mismatch: {path}")
    for name, expected in manifest.get("output_hashes", {}).items():
        if not (run / name).exists() or file_hash(run / name) != expected: issues.append(f"output hash mismatch: {name}")
    summary = pd.read_csv(run / "summary.csv") if (run / "summary.csv").exists() else pd.DataFrame()
    expected = len(manifest.get("atoms", [])) * len(manifest.get("r_multiples", []))
    if len(summary) != expected: issues.append(f"summary units {len(summary)} != {expected}")
    failures = pd.read_csv(run / "mapping_failures.csv") if (run / "mapping_failures.csv").exists() else pd.DataFrame()
    if len(failures) != manifest.get("mapping_blocked_count"): issues.append("mapping failure count mismatch")
    selected = pd.read_csv(run / "selected_universe.csv") if (run / "selected_universe.csv").exists() else pd.DataFrame()
    if len(selected) != manifest.get("universe_count") or ("SPY" in set(selected.get("ticker", []))): issues.append("selected universe contract mismatch")
    return {"verification_status": "PASS" if not issues else "FAIL", "run_id": manifest.get("run_id"),
            "atom_count": len(manifest.get("atoms", [])), "processing_units": len(summary),
            "expected_units": expected, "issues": issues}


def rebuild_registry(output_root: Path | str = OUTPUT_ROOT) -> Path:
    root = _resolve(output_root); root.mkdir(parents=True, exist_ok=True); rows = []
    for path in sorted(root.glob("*/manifest.json")):
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if manifest.get("contract") != CONTRACT: continue
        progress = manifest.get("progress", {})
        rows.append({"run_id": manifest.get("run_id"), "status": manifest.get("status"),
                     "atom_count": len(manifest.get("atoms", [])), "universe_count": manifest.get("universe_count"),
                     "completed_units": progress.get("completed_units", 0), "expected_units": progress.get("expected_units", 0),
                     "run_path": str(path.parent.resolve())})
    pd.DataFrame(rows, columns=["run_id","status","atom_count","universe_count","completed_units","expected_units","run_path"]).to_csv(root / "registry.csv", index=False)
    return root / "registry.csv"


def run_analysis(definition_path: Path | str, resume_run_id: str | None = None) -> Path:
    definition_path = _resolve(definition_path)
    definition = json.loads(definition_path.read_text(encoding="utf-8"))
    if definition.get("contract") != CONTRACT: raise ValueError(f"definition contract must be {CONTRACT}")
    catalog_path = _resolve(definition["catalog"]); catalog = _load_catalog(catalog_path)
    all_selectors = catalog_selectors(catalog); requested = all_selectors if definition.get("all_catalog") else definition["atoms"]
    selected_entries = dict(_select_entries(catalog, requested))
    catalog_by_selector = dict(zip(all_selectors, catalog))
    registry_path = _resolve(definition["exit_registry"]); registry = _load_exit_registry(registry_path)
    registry_by = {row["selector"]: row for row in registry["mappings"]}
    if set(requested) - set(registry_by): raise ValueError("requested atom missing from exit registry")
    r_multiples = tuple(map(float, definition.get("r_multiples", [1, 2, 3])))
    if r_multiples != (1.0, 2.0, 3.0): raise ValueError("r_multiples must be exactly [1, 2, 3]")
    profile_path = _resolve(definition["atom_universe_profile"]); profile = json.loads(profile_path.read_text(encoding="utf-8")); snapshot = _resolve(profile["snapshot"])
    atom_root = _resolve(definition.get("atom_root", "experiments/signal_atoms")); output_root = _resolve(definition.get("output_root", OUTPUT_ROOT)); output_root.mkdir(parents=True, exist_ok=True)
    v2_mapping = load_mapping(definition["native_feature_mapping"]); v2_by = {row["selector"]: row for row in v2_mapping["mappings"]}
    code_paths = [Path(__file__), ROOT/"strategy_evaluation/strategy_exit_posthoc.py",
                  ROOT/"strategy_evaluation/atom_posthoc.py", ROOT/"strategy_evaluation/atom_posthoc_v2.py",
                  ROOT/"src/trading_signals/vendor/external_price_strategies/indicators.py",
                  ROOT/"tools/build_atom_exit_registry.py", ROOT/"run_atom_exit_posthoc.ps1"]
    needed_exit_ids = {registry_by[name].get("rule_exit_atom") for name in requested if registry_by[name].get("rule_exit_atom")}
    exit_entries = {selector: item for selector, item in catalog_by_selector.items()
                    if item["storage"] == "signals.parquet" and item["id"] in needed_exit_ids}
    source_paths = sorted({(atom_root/item["run_id"]/item["storage"]).resolve() for item in [*selected_entries.values(), *exit_entries.values()]})
    inputs = [definition_path, catalog_path, registry_path, profile_path, _resolve(definition["native_feature_mapping"]), snapshot/"manifest.json", snapshot/"prices.csv", snapshot/"sessions.csv", *code_paths, *source_paths]
    input_hashes = {str(path.resolve()): file_hash(path.resolve()) for path in inputs}
    if resume_run_id:
        run = output_root / resume_run_id; manifest = json.loads((run/"manifest.json").read_text(encoding="utf-8")); run_id = resume_run_id
        if manifest.get("status") == "COMPLETED": raise ValueError("completed run cannot be resumed")
        if manifest.get("input_hashes") != input_hashes: raise ValueError("resume input/code mismatch")
    else:
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "_" + uuid.uuid4().hex[:12]
        run = output_root/run_id; run.mkdir(parents=True, exist_ok=False)
        blocked_count = sum(registry_by[name]["mapping_status"] == "MAPPING_BLOCKED" for name in requested)
        manifest = {"contract": CONTRACT, "run_id": run_id, "status": "RUNNING", "created_at": _now(),
                    "definition_path": str(definition_path), "atoms": requested, "r_multiples": list(r_multiples),
                    "universe_count": int(definition["universe_count"]), "mapping_blocked_count": blocked_count,
                    "input_hashes": input_hashes, "scope": "STORED_ATOM_EVENTS_EXIT_POSTHOC_NOT_PORTFOLIO_NOT_OOS",
                    "progress": {"stage": "INITIALIZING", "completed_units": 0, "expected_units": len(requested)*3,
                                 "current_atom": None, "last_updated_at": _now()}}
    print(f"run_id={run_id}\noutput_path={run.resolve()}", flush=True)
    lock = run/"RUNNING.lock"
    if resume_run_id and lock.exists():
        try: os.kill(int(lock.read_text(encoding="ascii")), 0)
        except (ValueError, ProcessLookupError, PermissionError, OSError): lock.unlink(missing_ok=True)
        else: raise RuntimeError("run is already active")
    fd = os.open(lock, os.O_CREAT|os.O_EXCL|os.O_WRONLY); os.write(fd, str(os.getpid()).encode()); os.close(fd)
    checkpoints = run/"checkpoints"; checkpoints.mkdir(exist_ok=True); write_json(run/"manifest.json", manifest)
    tables = {name: [] for name in TABLES}; all_trades = []; candidate_defs = []
    try:
        all_prices = pd.read_csv(snapshot/"prices.csv", usecols=["ticker","date","split_adj_open","split_adj_high","split_adj_low","split_adj_close","volume"])
        all_prices["date"] = pd.to_datetime(all_prices.date); all_prices = all_prices[all_prices.date <= pd.Timestamp(definition["end_date"])]
        selected_tickers = select_universe(list(all_prices.ticker.unique()), int(definition["universe_count"]), int(definition["universe_seed"]))
        pd.DataFrame({"ticker": selected_tickers, "selection_method": "SHA256_SEED_ORDER", "seed": int(definition["universe_seed"])}).to_csv(run/"selected_universe.csv", index=False)
        history = all_prices[all_prices.ticker.isin(selected_tickers)].copy()
        base_prices, context, _, _ = _load_context(snapshot, definition); benchmark = base_prices[base_prices.ticker.isin([*selected_tickers,"SPY"])].copy()
        common_features = [row["feature"] for row in _feature_specs()]
        event_cache = {}
        executable_entries = {selector: entry for selector, entry in selected_entries.items()
                              if registry_by[selector]["mapping_status"] == "EXECUTABLE"}
        for selector, entry in {**executable_entries, **exit_entries}.items():
            frame, _ = _read_atom_full(entry, atom_root); frame = frame[frame.ticker.isin(selected_tickers) & frame.date.between(pd.Timestamp(definition["start_date"]), pd.Timestamp(definition["end_date"]))]
            event_cache[selector] = frame
        id_to_signal_selector = {entry["id"]: selector for selector, entry in {**executable_entries, **exit_entries}.items() if entry["storage"] == "signals.parquet"}
        for position, selector in enumerate(requested, 1):
            checkpoint = checkpoints/(sha256(selector.encode()).hexdigest()[:12]+".json")
            rows_path = checkpoint.with_suffix(".rows.json"); trades_path = checkpoint.with_suffix(".trades.parquet")
            if checkpoint.exists() and json.loads(checkpoint.read_text(encoding="utf-8")).get("status") == "COMPLETED":
                payload=json.loads(rows_path.read_text(encoding="utf-8")); [tables[name].extend(rows) for name,rows in payload["tables"].items()]; candidate_defs.extend(payload["candidates"]); all_trades.append(pd.read_parquet(trades_path)); continue
            manifest["progress"].update(stage="ANALYZING", current_atom=selector, last_updated_at=_now()); write_json(run/"manifest.json", manifest)
            print(f"[{position}/{len(requested)}] {selector}", flush=True)
            unit={name:[] for name in TABLES}; unit_candidates=[]; mapping=registry_by[selector]
            try:
                if mapping["mapping_status"] == "MAPPING_BLOCKED":
                    for r in r_multiples:
                        unit["summary.csv"].append({"atom":selector,"r_multiple":r,"mapping_status":"MAPPING_BLOCKED","failure_code":mapping["failure_code"],"entry_count":0,"completed_count":0})
                        unit["candidate_rules.csv"].append({"atom":selector,"r_multiple":r,"selection_status":"MAPPING_BLOCKED","original_count":0,"candidate_count":0})
                    trade_frame=pd.DataFrame(columns=["ticker","atom","r_multiple","date","status"])
                else:
                    events=event_cache[selector].copy(); strategy_trades=[]
                    exit_selector=id_to_signal_selector.get(mapping.get("rule_exit_atom")); exit_events=event_cache.get(exit_selector, pd.DataFrame(columns=["ticker","date"]))
                    for ticker in selected_tickers:
                        ticker_prices=history[history.ticker.eq(ticker)].sort_values("date")
                        if ticker_prices.empty: continue
                        price=_standard_price_frame(ticker_prices); entries=events[events.ticker.eq(ticker)].date.tolist(); exits=set(exit_events[exit_events.ticker.eq(ticker)].date)
                        signal=_signal_frame(price,entries,exits)
                        for r in r_multiples:
                            simulated=simulate_ticker(price,signal,entries,selector,r,None)
                            if len(simulated): simulated.insert(0,"ticker",ticker); strategy_trades.append(simulated)
                    trade_frame=pd.concat(strategy_trades,ignore_index=True) if strategy_trades else pd.DataFrame(columns=["ticker","strategy","r_multiple","date","status"])
                    trade_frame=trade_frame.rename(columns={"strategy":"atom"}); trade_frame=_attach_benchmarks(trade_frame,benchmark,selected_tickers)
                    event_features=events.copy(); native_names=[]
                    if selector in v2_by and v2_by[selector]["confidence"] != "MAPPING_BLOCKED":
                        native,lineage=_native_frame(v2_by[selector],events,atom_root); event_features=event_features.merge(native,on=["ticker","date"],how="left",validate="one_to_one")
                        native_names=[row["feature"] for row in lineage]; unit["feature_lineage.csv"].extend({"atom":selector,**row} for row in lineage)
                    else:
                        for source,name in (("score","native__score"),("reference_value","native__reference_value"),("distance_pct","native__distance_pct")):
                            if source in event_features: event_features[name]=pd.to_numeric(event_features[source],errors="coerce"); native_names.append(name); unit["feature_lineage.csv"].append({"atom":selector,"selector":selector,"feature":name,"source_type":"SIGNAL_FIELD","source_column":source,"transform":"numeric","confidence":"HIGH","available_at":"SIGNAL_DAY_CLOSE"})
                    keep=["ticker","date",*native_names]; trade_frame=trade_frame.merge(event_features[keep],on=["ticker","date"],how="left",validate="many_to_one").merge(context,on=["ticker","date"],how="left",validate="many_to_one")
                    trade_frame["target_date"]=pd.to_datetime(trade_frame.get("exit_date"),errors="coerce")
                    features=[name for name in dict.fromkeys([*common_features,*native_names]) if name in trade_frame]
                    for r in r_multiples:
                        rows=trade_frame[trade_frame.r_multiple.eq(r)].copy(); completed=rows[rows.status.eq("COMPLETED") & rows.raw_return.notna()].copy(); active=[name for name in features if completed[name].notna().any()]
                        metrics=_metrics(completed.raw_return)
                        unit["summary.csv"].append({"atom":selector,"r_multiple":r,"mapping_status":"EXECUTABLE","failure_code":None,"entry_count":len(rows),"completed_count":len(completed),"open_at_end_count":int(rows.status.eq("OPEN_AT_END").sum()),"invalid_stop_count":int(rows.status.eq("INVALID_STOP").sum()),"mean_holding_sessions":_safe_number(completed.holding_sessions.mean()),"mean_mae":_safe_number(completed.mae.mean()),"mean_mfe":_safe_number(completed.mfe.mean()),"mean_spy_excess_return":_safe_number(completed.spy_excess_return.mean()),"mean_universe_excess_return":_safe_number(completed.universe_excess_return.mean()),**metrics})
                        for issue,count in rows.status.value_counts(dropna=False).items(): unit["data_quality.csv"].append({"atom":selector,"r_multiple":r,"issue":str(issue),"count":int(count)})
                        minimum=max(int(definition["minimum_candidate_count"]),math.ceil(len(completed)*float(definition["minimum_candidate_fraction"])))
                        if len(completed)<2:
                            unit["model_diagnostics.csv"].append({"atom":selector,"r_multiple":r,"model":"all","status":"INSUFFICIENT_COMPLETED_TRADES"}); candidate={"atom":selector,"r_multiple":r,"selection_status":"INSUFFICIENT_COMPLETED_TRADES","original_count":len(completed),"candidate_count":0}
                        else:
                            diag,importance=_models(completed,active,1,int(definition["seed"]),int(definition["model_max_rows"])); [unit["model_diagnostics.csv"].append({"atom":selector,"r_multiple":r,**row}) for row in diag]; [unit["feature_importance.csv"].append({"atom":selector,"r_multiple":r,**row}) for row in importance]
                            ranked=pd.DataFrame(importance).groupby("feature").importance.mean().sort_values(ascending=False).head(5).index.tolist() if importance else []
                            informative=[name for name in native_names if name in active and completed[name].nunique(dropna=True)>1]; search=list(dict.fromkeys([*informative,*ranked])); audit,winner,selection=_rule_search(completed,search,"SPARSE_EVENT",minimum,int(definition["maximum_rules_per_unit"])); [unit["rule_search_audit.csv"].append({"atom":selector,"r_multiple":r,**{**row,"predicates":json.dumps(row["predicates"],ensure_ascii=False,sort_keys=True)}}) for row in audit]
                            _,fold_rows=_date_folds(completed,1); [unit["fold_assignments.csv"].append({"atom":selector,"r_multiple":r,**row}) for row in fold_rows]
                            candidate={"atom":selector,"r_multiple":r,"selection_status":selection,"rule_id":winner["rule_id"] if winner else None,"predicate":json.dumps(winner["predicates"],ensure_ascii=False,sort_keys=True) if winner else None,"original_count":len(completed),"candidate_count":winner["count"] if winner else 0,"baseline_mean_return":_safe_number(completed.raw_return.mean()),"candidate_mean_return":winner["mean_return"] if winner else None,"improvement":winner["improvement"] if winner else None,"feature_source":"V1_MARKET_CONTROLS_PLUS_V2_NATIVE_FORCED_UNION"}
                            if winner: unit_candidates.append({"atom":selector,"r_multiple":r,"predicates":winner["predicates"],"native_features":native_names})
                        unit["candidate_rules.csv"].append(candidate)
                trade_frame.to_parquet(trades_path,index=False); payload={"tables":unit,"candidates":unit_candidates}; write_json(rows_path,payload); write_json(checkpoint,{"status":"COMPLETED","finished_at":_now(),"rows_sha256":file_hash(rows_path),"trades_sha256":file_hash(trades_path)})
                [tables[name].extend(rows) for name,rows in unit.items()]; candidate_defs.extend(unit_candidates); all_trades.append(trade_frame); manifest["progress"]["completed_units"]+=3; manifest["progress"]["last_updated_at"]=_now(); write_json(run/"manifest.json",manifest)
            except Exception as exc:
                write_json(checkpoint,{"status":"ERROR","error":f"{type(exc).__name__}: {exc}","traceback":traceback.format_exc()}); raise
        for name,rows in tables.items(): pd.DataFrame(rows).to_csv(run/name,index=False)
        pd.concat(all_trades,ignore_index=True).to_parquet(run/"trades.parquet",index=False)
        mapped=pd.DataFrame([registry_by[name] for name in requested]); mapped.to_csv(run/"mapping_registry.csv",index=False); write_json(run/"mapping_registry.json",{"contract":registry["contract"],"mappings":[registry_by[name] for name in requested]}); mapped[mapped.mapping_status.eq("MAPPING_BLOCKED")][["selector","failure_code","failure_reason"]].to_csv(run/"mapping_failures.csv",index=False); write_json(run/"candidate_definitions.json",{"contract":CONTRACT,"candidates":candidate_defs})
        summary=pd.DataFrame(tables["summary.csv"]); candidates=pd.DataFrame(tables["candidate_rules.csv"]); _report(run,manifest,summary,candidates)
        manifest["status"]="COMPLETED"; manifest["finished_at"]=_now(); manifest["progress"].update(stage="COMPLETED",completed_units=manifest["progress"]["expected_units"],current_atom=None,last_updated_at=_now()); manifest["output_hashes"]={name:file_hash(run/name) for name in REQUIRED if name!="manifest.json"}; write_json(run/"manifest.json",manifest)
    except BaseException as exc:
        manifest["status"]="FAILED"; manifest["finished_at"]=_now(); manifest["error"]=f"{type(exc).__name__}: {exc}"; manifest["progress"].update(stage="FAILED",last_updated_at=_now()); write_json(run/"manifest.json",manifest); raise
    finally:
        lock.unlink(missing_ok=True); rebuild_registry(output_root)
    return run


def main() -> None:
    parser=argparse.ArgumentParser(); parser.add_argument("--definition",type=Path); parser.add_argument("--resume"); parser.add_argument("--status-run",type=Path); parser.add_argument("--verify-run",type=Path); parser.add_argument("--rebuild-registry",action="store_true"); args=parser.parse_args()
    actions=sum(bool(value) for value in (args.definition,args.status_run,args.verify_run,args.rebuild_registry))
    if actions!=1: parser.error("exactly one action is required")
    if args.status_run: print(json.dumps(status_run(args.status_run),ensure_ascii=False,indent=2))
    elif args.verify_run:
        result=verify_run(args.verify_run); print(json.dumps(result,ensure_ascii=False,indent=2)); raise SystemExit(0 if result["verification_status"] in {"PASS","NOT_READY"} else 2)
    elif args.rebuild_registry: print(rebuild_registry())
    else: print(run_analysis(args.definition,args.resume))


if __name__ == "__main__": main()
