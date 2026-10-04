"""ATOM_POSTHOC_V2 native-feature analysis without changing V1 code or runs."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
from pathlib import Path
import json
import math
import os
import platform
import socket
import sys
import time
import traceback
import uuid

import numpy as np
import pandas as pd

from .atom_eda import (_event_rows, _load_catalog, _resolve, _select_entries,
                       catalog_selectors, SPARSE_KIND)
from .atom_posthoc import (_date_folds, _feature_specs, _load_context, _metrics,
                           _models, _outcomes, _paired_block_bootstrap,
                           _predicate_mask, _rule_search, _number as _safe_number,
                           _semantic_kind, _sensitivity_rows, _trimmed)
from .storage import file_hash, write_json
from .atom_posthoc_v2_native import external_native_panel


ROOT = Path(__file__).resolve().parent.parent
CONTRACT = "ATOM_POSTHOC_V2"
DEFAULT_OUTPUT_ROOT = ROOT / "experiments/atom_posthoc_v2_runs"
DEFAULT_MAPPING = ROOT / "experiments/profiles/atom_posthoc_feature_map_v2.json"
V1_BASELINE = ROOT / "experiments/atom_posthoc_runs/20260920T091357_2fd3e121b5d4"
BASE_TABLES = [
    "summary.csv", "regime_metrics.csv", "time_metrics.csv", "feature_bins.csv",
    "feature_importance.csv", "candidate_rules.csv", "candidate_stability.csv",
    "top_bottom_examples.csv", "concentration.csv", "data_quality.csv",
    "model_diagnostics.csv", "fold_assignments.csv", "rule_search_audit.csv",
    "feature_specifications.csv",
]
V2_TABLES = BASE_TABLES + ["mapping_registry.csv", "feature_lineage.csv",
                           "mapping_failures.csv", "v1_comparison.csv"]
REQUIRED_FILES = V2_TABLES + ["mapping_registry.json", "candidate_definitions.json",
                              "analysis_report.html", "v1_comparison_report.html", "manifest.json"]
OUTCOME_COMPARE_FIELDS = [
    "source_occurrence_count", "evaluable_count", "end_of_period_missing_count",
    "price_missing_count", "spy_missing_count", "mean_return", "median_return",
    "positive_rate", "p10_return", "p90_return", "cvar10_return",
    "mean_spy_excess_return", "mean_universe_excess_return", "mean_mae", "mean_mfe",
]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _selector_hash(selector: str) -> str:
    return sha256(selector.encode()).hexdigest()[:12]


def _source_path(atom_root: Path, item: dict) -> Path:
    return (atom_root / item["source_run_id"] / item["source_storage"]).resolve()


def load_mapping(path: Path | str = DEFAULT_MAPPING) -> dict:
    path = _resolve(path)
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("contract") != "ATOM_POSTHOC_FEATURE_MAP_V2":
        raise ValueError("invalid V2 feature mapping contract")
    entries = payload.get("mappings", [])
    selectors = [x["selector"] for x in entries]
    if len(selectors) != len(set(selectors)):
        raise ValueError("duplicate selector in V2 feature mapping")
    return payload


def validate_mapping(payload: dict, requested: list[str], atom_root: Path) -> list[str]:
    issues = []
    schemas = {}
    hashes = {}
    by_selector = {x["selector"]: x for x in payload["mappings"]}
    if set(requested) - set(by_selector):
        issues.append("missing mappings: " + ", ".join(sorted(set(requested)-set(by_selector))))
    for selector in requested:
        item = by_selector.get(selector)
        if not item:
            continue
        if item.get("confidence") not in {"HIGH", "MEDIUM", "MAPPING_BLOCKED"}:
            issues.append(f"{selector}: invalid confidence")
        if item.get("confidence") == "MAPPING_BLOCKED":
            if not item.get("failure_code") or not item.get("failure_reason"):
                issues.append(f"{selector}: blocked mapping lacks reason")
            continue
        if not item.get("evidence") or not item.get("causal_basis"):
            issues.append(f"{selector}: evidence/causal basis missing")
        source = _source_path(atom_root, item)
        if not source.exists():
            issues.append(f"{selector}: missing source {source}")
            continue
        if source not in hashes:
            hashes[source] = file_hash(source)
            try:
                import pyarrow.parquet as pq
                schemas[source] = set(pq.ParquetFile(source).schema_arrow.names)
            except Exception as exc:
                issues.append(f"{selector}: cannot inspect source schema: {exc}")
                continue
        if hashes[source] != item.get("source_sha256"):
            issues.append(f"{selector}: source hash mismatch")
        for feature in item.get("features", []):
            if feature.get("source_type") not in {"ATOM_VALUE", "SIGNAL_FIELD", "WIDE_COLUMN", "RECOMPUTED_COLUMN"}:
                issues.append(f"{selector}: unsupported source_type")
            if not feature.get("name") or not feature.get("transform"):
                issues.append(f"{selector}: incomplete feature definition")
            column = feature.get("source_column")
            if feature.get("source_type") in {"SIGNAL_FIELD", "WIDE_COLUMN"} and column not in schemas[source]:
                issues.append(f"{selector}: missing source column {column}")
    return issues


def _read_atom_full(entry: dict, atom_root: Path) -> tuple[pd.DataFrame, Path]:
    source = atom_root / entry["run_id"] / entry["storage"]
    if entry.get("kind") == SPARSE_KIND:
        available = ["ticker", "date", "atom", "score", "reference_value", "distance_pct", "close"]
        frame = pd.read_parquet(source, columns=available, filters=[("atom", "==", entry["id"])])
        frame = frame.drop(columns="atom")
        frame["value"] = True
    else:
        frame = pd.read_parquet(source, columns=["ticker", "date", entry["id"]]).rename(columns={entry["id"]: "value"})
    frame["ticker"] = frame.ticker.astype(str)
    frame["date"] = pd.to_datetime(frame.date)
    return frame, source


def _native_frame(mapping: dict, events: pd.DataFrame, atom_root: Path,
                  recomputed: pd.DataFrame | None = None) -> tuple[pd.DataFrame, list[dict]]:
    out = events[["ticker", "date"]].copy()
    lineage = []
    wide_features = [x for x in mapping["features"] if x["source_type"] == "WIDE_COLUMN"]
    wide = None
    if wide_features:
        source = _source_path(atom_root, mapping)
        columns = ["ticker", "date"] + sorted(set(x["source_column"] for x in wide_features) | ({"close"} if any(x["transform"] == "relative_to_close" for x in wide_features) else set()))
        wide = pd.read_parquet(source, columns=columns)
        wide["ticker"] = wide.ticker.astype(str); wide["date"] = pd.to_datetime(wide.date)
        wide = events[["ticker", "date"]].merge(wide, on=["ticker", "date"], how="left", validate="many_to_one")
    recomputed_features = [x for x in mapping["features"] if x["source_type"] == "RECOMPUTED_COLUMN"]
    recomputed_rows = None
    if recomputed_features:
        if recomputed is None:
            raise ValueError(f"{mapping['selector']}: recomputed feature source missing")
        columns = ["ticker", "date"] + sorted({x["source_column"] for x in recomputed_features})
        recomputed_rows = events[["ticker", "date"]].merge(recomputed[columns], on=["ticker", "date"], how="left", validate="many_to_one")
    for feature in mapping["features"]:
        source_type, column = feature["source_type"], feature.get("source_column")
        if source_type == "ATOM_VALUE":
            values = events["value"]
        elif source_type == "SIGNAL_FIELD":
            values = events[column]
        elif source_type == "WIDE_COLUMN":
            values = wide[column]
        else:
            values = recomputed_rows[column]
        transform = feature["transform"]
        if transform == "relative_to_close":
            values = pd.to_numeric(values, errors="coerce") / pd.to_numeric(wide["close"], errors="coerce") - 1.0
        elif transform == "numeric":
            values = pd.to_numeric(values, errors="coerce")
        elif transform == "boolean":
            values = values.astype("boolean").astype(object)
        elif transform == "categorical":
            # V1's predicate generator recognizes categorical data by object
            # dtype.  Arrow-backed pandas strings would otherwise be treated
            # as numeric candidates and compared to float thresholds.
            values = values.astype("string").astype(object)
        else:
            raise ValueError(f"unsupported transform {transform}")
        if transform in {"categorical", "boolean"}:
            out[feature["name"]] = pd.Series(values.to_numpy(dtype=object), index=out.index, dtype=object)
        else:
            out[feature["name"]] = values.to_numpy()
        lineage.append({"selector": mapping["selector"], "feature": feature["name"],
                        "source_type": source_type, "source_column": column,
                        "transform": transform, "confidence": mapping["confidence"],
                        "evidence": mapping["evidence"], "causal_basis": mapping["causal_basis"],
                        "available_at": mapping["available_at"],
                        "source_path": (str(_source_path(atom_root, mapping)) if source_type != "RECOMPUTED_COLUMN" else mapping["rule_source"]),
                        "source_sha256": mapping["source_sha256"]})
    return out, lineage


def _compare_v1(v2: pd.DataFrame, v1_root: Path) -> pd.DataFrame:
    old = pd.read_csv(v1_root / "summary.csv")
    rows = []
    for _, current in v2.iterrows():
        prior = old[(old.atom == current.atom) & (old.horizon_sessions == current.horizon_sessions)]
        if len(prior) != 1:
            rows.append({"atom": current.atom, "horizon_sessions": current.horizon_sessions,
                         "population_contract_match": False, "mismatch_fields": "MISSING_V1_ROW"})
            continue
        prior = prior.iloc[0]; mismatches = []
        for field in OUTCOME_COMPARE_FIELDS:
            a, b = current.get(field), prior.get(field)
            if pd.isna(a) and pd.isna(b):
                continue
            if isinstance(a, (float, np.floating)) or isinstance(b, (float, np.floating)):
                if not np.isclose(float(a), float(b), rtol=0, atol=1e-12, equal_nan=True): mismatches.append(field)
            elif a != b:
                mismatches.append(field)
        rows.append({"atom": current.atom, "horizon_sessions": int(current.horizon_sessions),
                     "population_contract_match": not mismatches,
                     "mismatch_fields": "|".join(mismatches)})
    return pd.DataFrame(rows)


def rebuild_registry(output_root: Path | str = DEFAULT_OUTPUT_ROOT) -> Path:
    root = _resolve(output_root); root.mkdir(parents=True, exist_ok=True)
    rows = []
    for path in sorted(root.glob("*/manifest.json")):
        m = json.loads(path.read_text(encoding="utf-8"))
        if m.get("posthoc_contract") != CONTRACT: continue
        p = m.get("progress", {})
        rows.append({"run_id": m.get("run_id"), "status": m.get("status"), "created_at": m.get("created_at"),
                     "finished_at": m.get("finished_at"), "atom_count": len(m.get("requested_atoms", [])),
                     "completed_units": p.get("completed_units", 0), "expected_units": p.get("expected_units", 0),
                     "mapping_blocked": p.get("mapping_blocked", 0), "run_path": str(path.parent.resolve())})
    pd.DataFrame(rows, columns=["run_id","status","created_at","finished_at","atom_count","completed_units","expected_units","mapping_blocked","run_path"]).to_csv(root/"registry.csv", index=False)
    return root/"registry.csv"


def status_run(run_directory: Path | str) -> dict:
    run = _resolve(run_directory); m = json.loads((run/"manifest.json").read_text(encoding="utf-8")); p=m.get("progress",{})
    return {"run_id":m.get("run_id"),"run_path":str(run),"status":m.get("status"),"stage":p.get("stage"),
            "current_unit":p.get("current_unit"),"completed_units":p.get("completed_units",0),"expected_units":p.get("expected_units",0),
            "success":p.get("success",0),"mapping_blocked":p.get("mapping_blocked",0),"errors":p.get("errors",0),"last_updated_at":p.get("last_updated_at")}


def verify_run(run_directory: Path | str) -> dict:
    run=_resolve(run_directory); issues=[]
    if not (run/"manifest.json").exists(): return {"verification_status":"FAIL","issues":["missing manifest.json"]}
    m=json.loads((run/"manifest.json").read_text(encoding="utf-8"))
    if m.get("status") != "COMPLETED": return {"verification_status":"NOT_READY","run_id":m.get("run_id"),"status":m.get("status"),"issues":[]}
    for name in REQUIRED_FILES:
        if not (run/name).exists(): issues.append(f"missing {name}")
    for path,expected in m.get("input_hashes",{}).items():
        p=Path(path)
        if not p.exists() or file_hash(p)!=expected: issues.append(f"input hash mismatch: {path}")
    for name,expected in m.get("output_hashes",{}).items():
        if not (run/name).exists() or file_hash(run/name)!=expected: issues.append(f"output hash mismatch: {name}")
    summary=pd.read_csv(run/"summary.csv") if (run/"summary.csv").exists() else pd.DataFrame()
    expected=len(m.get("requested_atoms",[]))*len(m.get("horizons_sessions",[]))
    if len(summary)!=expected: issues.append(f"processing units {len(summary)} != {expected}")
    compare=pd.read_csv(run/"v1_comparison.csv") if (run/"v1_comparison.csv").exists() else pd.DataFrame()
    if len(compare)!=expected or (len(compare) and not compare.population_contract_match.astype(bool).all()): issues.append("V1 population/outcome comparison mismatch")
    failures=pd.read_csv(run/"mapping_failures.csv") if (run/"mapping_failures.csv").exists() else pd.DataFrame()
    if len(failures) and (failures.failure_code.isna().any() or failures.failure_reason.isna().any()): issues.append("mapping failure without code/reason")
    return {"verification_status":"PASS" if not issues else "FAIL","run_id":m.get("run_id"),
            "atom_count":len(m.get("requested_atoms",[])),"processing_units":len(summary),"expected_units":expected,"issues":issues}


def _write_reports(run: Path, manifest: dict, summary: pd.DataFrame, candidates: pd.DataFrame, comparison: pd.DataFrame):
    warning=("ATOM_POSTHOC_V2는 전체기간 사후 내부 진단이며 OOS 또는 전략 승격 근거가 아닙니다. "
             "native feature는 신호일 종가까지의 값만 사용하며 V1 모집단·결과 계약은 유지합니다.")
    links=" · ".join(f"<a href='{escape(x)}'>{escape(x)}</a>" for x in REQUIRED_FILES if x not in {"analysis_report.html","manifest.json"})
    (run/"analysis_report.html").write_text("<!doctype html><html lang='ko'><meta charset='utf-8'><title>Atom Post-hoc V2</title>"
        "<style>body{font:14px sans-serif;max-width:1500px;margin:30px auto}table{border-collapse:collapse;font-size:12px}td,th{padding:5px;border:1px solid #ddd}.warn{background:#fff1cc;padding:14px}</style>"
        f"<h1>ATOM_POSTHOC_V2 {escape(manifest['run_id'])}</h1><div class='warn'>{escape(warning)}</div>"
        f"<h2>처리 단위</h2>{summary.fillna('N/A').to_html(index=False)}<h2>후보</h2>{candidates.fillna('N/A').to_html(index=False)}<p>{links}</p></html>",encoding="utf-8")
    (run/"v1_comparison_report.html").write_text("<!doctype html><html lang='ko'><meta charset='utf-8'><title>V2 vs V1</title>"
        f"<h1>V2 vs V1 모집단·결과 계약</h1><p>V1: {escape(str(manifest['v1_baseline_run']))}</p>"
        f"{comparison.fillna('N/A').to_html(index=False)}",encoding="utf-8")


def run_posthoc_v2(definition_path: Path | str, resume_run_id: str | None=None) -> Path:
    started=time.perf_counter(); definition_path=_resolve(definition_path); definition=json.loads(definition_path.read_text(encoding="utf-8"))
    if definition.get("contract")!=CONTRACT: raise ValueError(f"definition contract must be {CONTRACT}")
    catalog_path=_resolve(definition["catalog"]); profile_path=_resolve(definition["atom_universe_profile"]); mapping_path=_resolve(definition["mapping_registry"])
    catalog=_load_catalog(catalog_path); requested=list(dict.fromkeys(definition["atoms"])); selected=_select_entries(catalog,requested)
    atom_root=_resolve(definition.get("atom_root","experiments/signal_atoms")); profile=json.loads(profile_path.read_text(encoding="utf-8")); snapshot=_resolve(profile["snapshot"])
    mapping_payload=load_mapping(mapping_path); mapping_by={x["selector"]:x for x in mapping_payload["mappings"]}
    mapping_issues=validate_mapping(mapping_payload,requested,atom_root)
    if mapping_issues: raise ValueError("; ".join(mapping_issues))
    horizons=tuple(sorted(set(map(int,definition["horizons_sessions"])))); output_root=_resolve(definition.get("output_root",DEFAULT_OUTPUT_ROOT)); output_root.mkdir(parents=True,exist_ok=True)
    v1_root=_resolve(definition.get("v1_baseline_run",V1_BASELINE)); code_paths=[Path(__file__),ROOT/"strategy_evaluation/atom_posthoc_v2_native.py",ROOT/"src/trading_signals/vendor/external_price_strategies/indicators.py",ROOT/"run_atom_posthoc_v2.ps1",ROOT/"tools/build_atom_posthoc_v2_mapping.py"]
    rule_paths=sorted({_resolve(item["rule_source"]) for item in mapping_by.values() if item.get("rule_source")})
    source_paths=sorted({_source_path(atom_root,mapping_by[x]) for x in requested})
    inputs=[definition_path,catalog_path,profile_path,mapping_path,snapshot/"manifest.json",snapshot/"prices.csv",snapshot/"sessions.csv",v1_root/"manifest.json",v1_root/"summary.csv"]+code_paths+rule_paths+source_paths
    input_hashes={str(p):file_hash(p) for p in inputs}
    environment={"python":sys.version,"platform":platform.platform(),"hostname":socket.gethostname(),"numpy":np.__version__,"pandas":pd.__version__}
    try:
        import sklearn; environment["scikit_learn"]=sklearn.__version__
    except ImportError: environment["scikit_learn"]=None
    if resume_run_id:
        run=output_root/resume_run_id; manifest=json.loads((run/"manifest.json").read_text(encoding="utf-8")); run_id=resume_run_id
        if manifest.get("status")=="COMPLETED": raise ValueError("completed run cannot be resumed")
        if manifest.get("input_hashes")!=input_hashes or manifest.get("environment")!=environment: raise ValueError("resume input/code/environment mismatch")
    else:
        run_id=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")+"_"+uuid.uuid4().hex[:12]; run=output_root/run_id; run.mkdir(parents=True,exist_ok=False)
        manifest={"posthoc_contract":CONTRACT,"run_id":run_id,"status":"RUNNING","created_at":_now(),"requested_atoms":requested,
                  "horizons_sessions":list(horizons),"definition_path":str(definition_path),"mapping_registry":str(mapping_path),
                  "v1_baseline_run":str(v1_root),"input_hashes":input_hashes,"environment":environment,"seed":definition["seed"],
                  "scope":"NATIVE_FEATURE_POSTHOC_NOT_OOS_NOT_BACKTEST","progress":{"stage":"INITIALIZING","completed_units":0,
                  "expected_units":len(requested)*len(horizons),"success":0,"mapping_blocked":0,"errors":0,"last_updated_at":_now()}}
    print(f"run_id={run_id}\noutput_path={run.resolve()}",flush=True)
    lock=run/"RUNNING.lock"
    if resume_run_id and lock.exists():
        try: os.kill(int(lock.read_text(encoding="ascii")),0)
        except (ValueError,ProcessLookupError,PermissionError,OSError): lock.unlink(missing_ok=True)
        else: raise RuntimeError("run is already active")
    try:
        fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY); os.write(fd,str(os.getpid()).encode()); os.close(fd)
    except FileExistsError: raise RuntimeError("run is already active")
    write_json(run/"manifest.json",manifest); attempts=run/"attempts"; attempts.mkdir(exist_ok=True); checkpoints=run/"checkpoints"; checkpoints.mkdir(exist_ok=True)
    completed_keys=[]
    for path in checkpoints.glob("*.json"):
        if path.name.endswith(".rows.json"):
            continue
        try:
            if json.loads(path.read_text(encoding="utf-8")).get("status")=="COMPLETED": completed_keys.append(path.stem)
        except (OSError, ValueError, json.JSONDecodeError):
            pass
    completed_blocked=sum(1 for selector in requested for horizon in horizons if f"{_selector_hash(selector)}_h{horizon}" in completed_keys and mapping_by[selector]["confidence"]=="MAPPING_BLOCKED")
    manifest["progress"].update(completed_units=len(completed_keys),success=len(completed_keys)-completed_blocked,
                                mapping_blocked=completed_blocked,errors=0,last_updated_at=_now())
    write_json(run/"manifest.json",manifest)
    attempt_path=attempts/f"attempt_{len(list(attempts.glob('attempt_*.json')))+1:03d}.json"; attempt={"status":"RUNNING","started_at":_now(),"pid":os.getpid(),"resume":bool(resume_run_id)}; write_json(attempt_path,attempt)
    tables={name:[] for name in V2_TABLES}; candidate_defs=[]
    try:
        manifest["progress"].update(stage="LOADING_CONTEXT",last_updated_at=_now()); write_json(run/"manifest.json",manifest)
        prices,context,spy_close,sessions=_load_context(snapshot,definition); common=[x["feature"] for x in _feature_specs()]
        tables["feature_specifications.csv"].extend(_feature_specs())
        for item in mapping_payload["mappings"]:
            if item["selector"] not in requested or item["confidence"]=="MAPPING_BLOCKED":
                continue
            for feature in item["features"]:
                tables["feature_specifications.csv"].append({
                    "feature":feature["name"],"type":feature["transform"],
                    "availability":item["available_at"],"causal":True,
                    "source":f"{item['selector']}:{feature.get('source_column')}",
                })
        tables["mapping_registry.csv"].extend([{k:(json.dumps(v,ensure_ascii=False,sort_keys=True) if isinstance(v,(list,dict)) else v) for k,v in item.items()} for item in mapping_payload["mappings"] if item["selector"] in requested])
        write_json(run/"mapping_registry.json",{"contract":mapping_payload["contract"],"mappings":[mapping_by[x] for x in requested]})
        external_requested={mapping_by[selector]["atom_id"] for selector in requested if mapping_by[selector]["source_storage"]=="external_atom_features.parquet"}
        external_panel=None
        for selector,entry in selected:
            mapping=mapping_by[selector]; raw,source=_read_atom_full(entry,atom_root); events=_event_rows(raw,entry.get("kind")); events=events[events.date.between(pd.Timestamp(definition["start_date"]),pd.Timestamp(definition["end_date"]))].copy()
            semantic=_semantic_kind(entry); events["atom_value"]=events.value.astype(str) if semantic=="DERIVED_STATE_CATEGORICAL" else pd.to_numeric(events.value,errors="coerce")
            blocked=mapping["confidence"]=="MAPPING_BLOCKED"; native_names=[]; runtime_failure=None
            recomputed=None
            if not blocked and any(feature["source_type"]=="RECOMPUTED_COLUMN" for feature in mapping["features"]):
                if external_panel is None:
                    history=pd.read_csv(snapshot/"prices.csv",usecols=["ticker","date","split_adj_open","split_adj_high","split_adj_low","split_adj_close","volume"])
                    history["date"]=pd.to_datetime(history.date); history=history[history.date<=pd.Timestamp(definition["end_date"])]
                    external_panel=external_native_panel(history,external_requested)
                parity=raw[raw.date.between(pd.Timestamp(definition["start_date"]),pd.Timestamp(definition["end_date"]))][["ticker","date","value"]].merge(
                    external_panel[["ticker","date",mapping["atom_id"]]],on=["ticker","date"],how="left",validate="one_to_one")
                mismatch=parity[mapping["atom_id"]].isna() | parity.value.fillna(False).astype(bool).ne(parity[mapping["atom_id"]].fillna(False).astype(bool))
                if mismatch.any():
                    blocked=True; runtime_failure=("PARITY_FAILED",f"{int(mismatch.sum())} recomputed boolean rows differ from canonical storage")
                else:
                    recomputed=external_panel
            if blocked:
                failure_code,failure_reason=runtime_failure or (mapping["failure_code"],mapping["failure_reason"])
                tables["mapping_failures.csv"].append({"atom":selector,"failure_code":failure_code,"failure_reason":failure_reason})
                merged=events.merge(context,on=["ticker","date"],how="left",validate="many_to_one")
            else:
                native,lineage=_native_frame(mapping,events,atom_root,recomputed); tables["feature_lineage.csv"].extend(lineage); native_names=[x["name"] for x in mapping["features"]]
                merged=events.merge(context,on=["ticker","date"],how="left",validate="many_to_one").merge(native,on=["ticker","date"],how="left",validate="many_to_one")
            features=list(dict.fromkeys((["atom_value"] if semantic.startswith("DERIVED_STATE") else [])+native_names+common)); features=[x for x in features if x in merged]
            for horizon in horizons:
                key=f"{_selector_hash(selector)}_h{horizon}"; checkpoint=checkpoints/f"{key}.json"; rows_path=checkpoints/f"{key}.rows.json"
                if checkpoint.exists() and json.loads(checkpoint.read_text(encoding="utf-8")).get("status")=="COMPLETED":
                    payload=json.loads(rows_path.read_text(encoding="utf-8")); [tables[n].extend(r) for n,r in payload["tables"].items()]; candidate_defs.extend(payload["candidate_definitions"]); continue
                manifest["progress"].update(stage="ANALYZING",current_unit=f"{selector}@{horizon}",last_updated_at=_now()); write_json(run/"manifest.json",manifest)
                print(f"[{manifest['progress']['completed_units']+1}/{manifest['progress']['expected_units']}] {selector} h={horizon}",flush=True)
                unit={name:[] for name in V2_TABLES}; unit_defs=[]
                try:
                    out=_outcomes(merged,prices,spy_close,sessions,horizon); evaluable=out.raw_return.notna(); population=out[evaluable].copy(); minimum=max(int(definition["minimum_candidate_count"]),math.ceil(int(evaluable.sum())*float(definition["minimum_candidate_fraction"])))
                    for feature in features:
                        if feature in population and pd.api.types.is_numeric_dtype(population[feature]):
                            population[feature]=pd.to_numeric(population[feature],errors="coerce").replace([np.inf,-np.inf],np.nan)
                    active_features=[feature for feature in features if population[feature].notna().any()]
                    miss=population[features].isna().any(axis=1) if features else pd.Series(False,index=population.index); met=_metrics(population.raw_return)
                    summary={"atom":selector,"atom_id":entry["id"],"family":entry["family"],"semantic_type":semantic,"feature_profile_status":"MAPPING_BLOCKED" if blocked else "NATIVE_MAPPED",
                             "mapping_confidence":mapping["confidence"],"horizon_sessions":horizon,"source_occurrence_count":len(events),"evaluable_count":int(evaluable.sum()),"feature_missing_any_count":int(miss.sum()),
                             "end_of_period_missing_count":int(out.target_date.isna().sum()),"price_missing_count":int(out.target_date.notna().sum()-evaluable.sum()),"spy_missing_count":int(population.spy_excess_return.isna().sum()),
                             "minimum_candidate_count":minimum,"unique_dates":int(population.date.nunique()),"unique_tickers":int(population.ticker.nunique()),"unique_years":int(population.date.dt.year.nunique()),
                             "mean_mae":_safe_number(population.mae.mean()),"mean_mfe":_safe_number(population.mfe.mean()),"mean_spy_excess_return":_safe_number(population.spy_excess_return.mean()),
                             "mean_universe_excess_return":_safe_number(population.universe_excess_return.mean()),"mean_universe_comparison_count":_safe_number(population.universe_comparison_count.mean()),
                             "mean_universe_missing_rate":_safe_number(population.universe_missing_rate.mean()),"mean_after_top5pct_success_removal":_trimmed(population.raw_return,.05),"mean_after_top10pct_success_removal":_trimmed(population.raw_return,.10),**met}
                    unit["summary.csv"].append(summary)
                    for issue,count in (("END_OF_PERIOD",out.target_date.isna().sum()),("PRICE_MISSING",out.target_date.notna().sum()-evaluable.sum()),("SPY_MISSING",population.spy_excess_return.isna().sum()),("FEATURE_MISSING_ANY",miss.sum())):
                        unit["data_quality.csv"].append({"atom":selector,"horizon_sessions":horizon,"issue":issue,"count":int(count)})
                    for regime,g in population.groupby("market_regime",dropna=False): unit["regime_metrics.csv"].append({"atom":selector,"horizon_sessions":horizon,"regime":str(regime),"count":len(g),**_metrics(g.raw_return)})
                    for year,g in population.groupby(population.date.dt.year): unit["time_metrics.csv"].append({"atom":selector,"horizon_sessions":horizon,"year":int(year),"count":len(g),**_metrics(g.raw_return)})
                    for kind,counts in (("ticker",population.ticker.value_counts()),("date",population.date.value_counts()),("year",population.date.dt.year.value_counts())):
                        unit["concentration.csv"].append({"atom":selector,"horizon_sessions":horizon,"dimension":kind,"top1_share":_safe_number(counts.head(1).sum()/len(population)) if len(population) else None,"top5_share":_safe_number(counts.head(5).sum()/len(population)) if len(population) else None,"hhi":_safe_number(((counts/len(population))**2).sum()) if len(population) else None})
                    examples=pd.concat([population.nlargest(10,"raw_return").assign(example_side="TOP"),population.nsmallest(10,"raw_return").assign(example_side="BOTTOM")])
                    for _,r in examples.iterrows(): unit["top_bottom_examples.csv"].append({"atom":selector,"horizon_sessions":horizon,"side":r.example_side,"ticker":r.ticker,"date":r.date.date().isoformat(),"target_date":r.target_date.date().isoformat(),"raw_return":r.raw_return,"mae":r.mae,"mfe":r.mfe})
                    for feature in features:
                        vals=population[feature]
                        if pd.api.types.is_numeric_dtype(vals):
                            numeric=pd.to_numeric(vals,errors="coerce").replace([np.inf,-np.inf],np.nan)
                            raw_edges=numeric.dropna().quantile([0,.1,.25,.5,.75,.9,1]).tolist()
                            edges=sorted({float(x) for x in raw_edges if pd.notna(x) and np.isfinite(float(x))}); bins=pd.cut(numeric,edges,include_lowest=True,duplicates="drop") if len(edges)>1 else pd.Series("ALL",index=vals.index)
                        else: bins=vals.astype("string").fillna("<UNKNOWN>")
                        for level,g in population.groupby(bins,observed=True,dropna=False): unit["feature_bins.csv"].append({"atom":selector,"horizon_sessions":horizon,"feature":feature,"bin":str(level),"count":len(g),**_metrics(g.raw_return)})
                    _,fold_rows=_date_folds(population,horizon)
                    for row in fold_rows: unit["fold_assignments.csv"].append({"atom":selector,"horizon_sessions":horizon,**row})
                    if blocked:
                        unit["model_diagnostics.csv"].append({"atom":selector,"horizon_sessions":horizon,"model":"all","status":"MAPPING_BLOCKED"})
                        candidate={"atom":selector,"horizon_sessions":horizon,"selection_status":"MAPPING_BLOCKED","status":"MAPPING_BLOCKED","original_count":int(evaluable.sum()),"candidate_count":0,"minimum_candidate_count":minimum}
                        manifest["progress"]["mapping_blocked"]+=1
                    else:
                        diag,imp=_models(population,active_features,horizon,int(definition["seed"]),int(definition["model_max_rows"])); [unit["model_diagnostics.csv"].append({"atom":selector,"horizon_sessions":horizon,**r}) for r in diag]; [unit["feature_importance.csv"].append({"atom":selector,"horizon_sessions":horizon,**r}) for r in imp]
                        ranked=pd.DataFrame(imp).groupby("feature").importance.mean().sort_values(ascending=False).head(5).index.tolist() if imp else []
                        fallback=[]
                        if not ranked:
                            bf=pd.DataFrame(unit["feature_bins.csv"])
                            if len(bf): bf["lift"]=bf.mean_return-population.raw_return.mean(); fallback=bf.groupby("feature").lift.max().sort_values(ascending=False).head(5).index.tolist()
                        search=list(dict.fromkeys(native_names+ranked+fallback+(["atom_value"] if semantic.startswith("DERIVED_STATE") else []))); search=[x for x in search if x in active_features]
                        audit,winner,selection_status=_rule_search(population,search,semantic,minimum,int(definition["maximum_rules_per_unit"]));
                        for r in audit: unit["rule_search_audit.csv"].append({"atom":selector,"horizon_sessions":horizon,**{k:(json.dumps(v,ensure_ascii=False,sort_keys=True) if k=="predicates" else v) for k,v in r.items()}})
                        selected_count=winner["count"] if winner else 0; candidate={"atom":selector,"horizon_sessions":horizon,"selection_status":selection_status,"rule_id":winner["rule_id"] if winner else None,"predicate":json.dumps(winner["predicates"],ensure_ascii=False,sort_keys=True) if winner else None,"original_count":int(evaluable.sum()),"candidate_count":selected_count,"minimum_candidate_count":minimum,"signal_reduction_rate":_safe_number(1-selected_count/evaluable.sum()) if evaluable.sum() else None,"baseline_mean_return":_safe_number(population.raw_return.mean()),"candidate_mean_return":winner["mean_return"] if winner else None,"improvement":winner["improvement"] if winner else None,"status":"POSTHOC_CANDIDATE" if selection_status=="SELECTED" else selection_status,"feature_source":"NATIVE_MAPPED_FORCED_UNION"}
                        if winner:
                            mask=np.ones(len(population),bool)
                            for pred in winner["predicates"]: mask&=_predicate_mask(population,pred).to_numpy()
                            chosen=population[mask]; bcfg=definition["bootstrap"]; bootstrap=_paired_block_bootstrap(population,pd.Series(mask,index=population.index),sessions,block=int(bcfg["calendar_block_sessions"]),resamples=int(bcfg["resamples"]),seed=int(definition["seed"])+horizon); candidate["paired_bootstrap"]=json.dumps(bootstrap,ensure_ascii=False,sort_keys=True)
                            warnings=[]
                            if chosen.raw_return.quantile(.1)<population.raw_return.quantile(.1): warnings.append("P10_WORSE")
                            if _metrics(chosen.raw_return)["cvar10_return"]<_metrics(population.raw_return)["cvar10_return"]: warnings.append("CVAR10_WORSE")
                            if chosen.mae.mean()<population.mae.mean(): warnings.append("MAE_WORSE")
                            if chosen.ticker.value_counts(normalize=True).head(5).sum()>population.ticker.value_counts(normalize=True).head(5).sum(): warnings.append("TICKER_CONCENTRATION_WORSE")
                            candidate["risk_warnings"]=json.dumps(warnings,ensure_ascii=False)
                            for r in _sensitivity_rows(population,winner,minimum): unit["candidate_stability.csv"].append({"atom":selector,"horizon_sessions":horizon,"rule_id":winner["rule_id"],**r})
                            for year in sorted(population.date.dt.year.unique()):
                                base=population[population.date.dt.year.ne(year)].raw_return.mean(); cand=chosen[chosen.date.dt.year.ne(year)].raw_return.mean()
                                unit["candidate_stability.csv"].append({"atom":selector,"horizon_sessions":horizon,"rule_id":winner["rule_id"],"test":"LEAVE_ONE_YEAR_OUT","excluded":int(year),"count":int(chosen.date.dt.year.ne(year).sum()),"improvement":_safe_number(cand-base)})
                            for ticker in chosen.ticker.value_counts().head(5).index:
                                base=population[population.ticker.ne(ticker)].raw_return.mean(); cand=chosen[chosen.ticker.ne(ticker)].raw_return.mean()
                                unit["candidate_stability.csv"].append({"atom":selector,"horizon_sessions":horizon,"rule_id":winner["rule_id"],"test":"LEAVE_TOP_TICKER_OUT","excluded":ticker,"count":int(chosen.ticker.ne(ticker).sum()),"improvement":_safe_number(cand-base)})
                            unit_defs.append({"atom":selector,"horizon_sessions":horizon,"status":candidate["status"],"predicate":winner["predicates"],"native_features":native_names,"evidence_features":search,"original_count":int(evaluable.sum()),"candidate_count":selected_count,"improvement":winner["improvement"],"risk_change":{"p10":_safe_number(chosen.raw_return.quantile(.1)-population.raw_return.quantile(.1)),"cvar10":_safe_number(_metrics(chosen.raw_return)["cvar10_return"]-_metrics(population.raw_return)["cvar10_return"]),"mae":_safe_number(chosen.mae.mean()-population.mae.mean())},"warning":"POSTHOC_INTERNAL_DIAGNOSTIC_NOT_OOS"})
                        manifest["progress"]["success"]+=1
                    unit["candidate_rules.csv"].append(candidate); payload={"tables":unit,"candidate_definitions":unit_defs}; write_json(rows_path,payload); write_json(checkpoint,{"status":"COMPLETED","finished_at":_now(),"rows_sha256":file_hash(rows_path)})
                    for name,rows in unit.items(): tables[name].extend(rows)
                    candidate_defs.extend(unit_defs)
                except Exception as exc:
                    manifest["progress"]["errors"]+=1; write_json(checkpoint,{"status":"ERROR","finished_at":_now(),"error":f"{type(exc).__name__}: {exc}","traceback":traceback.format_exc()}); raise
                finally:
                    is_completed=checkpoint.exists() and json.loads(checkpoint.read_text(encoding="utf-8")).get("status")=="COMPLETED"
                    if is_completed: manifest["progress"]["completed_units"]+=1
                    manifest["progress"]["last_updated_at"]=_now(); write_json(run/"manifest.json",manifest)
        for name,rows in tables.items():
            if name=="mapping_failures.csv" and not rows:
                pd.DataFrame(columns=["atom","failure_code","failure_reason"]).to_csv(run/name,index=False)
            else:
                pd.DataFrame(rows).to_csv(run/name,index=False)
        write_json(run/"candidate_definitions.json",{"contract":CONTRACT,"candidates":candidate_defs})
        summary=pd.DataFrame(tables["summary.csv"]); comparison=_compare_v1(summary,v1_root); comparison.to_csv(run/"v1_comparison.csv",index=False)
        candidates=pd.DataFrame(tables["candidate_rules.csv"]); _write_reports(run,manifest,summary,candidates,comparison)
        if not comparison.population_contract_match.all(): raise RuntimeError("V1 population/outcome comparison mismatch")
        manifest["status"]="COMPLETED"; manifest["finished_at"]=_now(); manifest["progress"].update(stage="COMPLETED",current_unit=None,last_updated_at=_now()); manifest["runtime"]={"elapsed_seconds":time.perf_counter()-started}
        manifest["output_hashes"]={name:file_hash(run/name) for name in REQUIRED_FILES if name!="manifest.json"}; write_json(run/"manifest.json",manifest); attempt.update(status="COMPLETED",finished_at=_now()); write_json(attempt_path,attempt)
    except BaseException as exc:
        manifest["status"]="FAILED"; manifest["finished_at"]=_now(); manifest["error"]=f"{type(exc).__name__}: {exc}"; manifest["progress"].update(stage="FAILED",last_updated_at=_now()); write_json(run/"manifest.json",manifest); attempt.update(status="FAILED",finished_at=_now(),error=f"{type(exc).__name__}: {exc}"); write_json(attempt_path,attempt); raise
    finally:
        lock.unlink(missing_ok=True); rebuild_registry(output_root)
    return run


def main():
    parser=argparse.ArgumentParser(description="ATOM_POSTHOC_V2 native-feature analysis")
    parser.add_argument("--definition",type=Path); parser.add_argument("--resume"); parser.add_argument("--status-run",type=Path); parser.add_argument("--verify-run",type=Path); parser.add_argument("--rebuild-registry",action="store_true")
    args=parser.parse_args(); actions=sum(bool(x) for x in (args.definition,args.status_run,args.verify_run,args.rebuild_registry))
    if actions!=1: parser.error("exactly one action is required")
    if args.status_run: print(json.dumps(status_run(args.status_run),ensure_ascii=False,indent=2))
    elif args.verify_run:
        result=verify_run(args.verify_run); print(json.dumps(result,ensure_ascii=False,indent=2)); raise SystemExit(0 if result["verification_status"] in {"PASS","NOT_READY"} else 2)
    elif args.rebuild_registry: print(rebuild_registry())
    else: print(run_posthoc_v2(args.definition,resume_run_id=args.resume))


if __name__=="__main__": main()
