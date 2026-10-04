"""Expand the two 167-ticker post-hoc runs to the full 500 without recomputing the base shard."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
import json
import os
from pathlib import Path
import shutil
import traceback
import uuid

import numpy as np
import pandas as pd

from . import atom_exit_posthoc, strategy_exit_posthoc
from .atom_eda import _resolve
from .atom_posthoc import _metrics, _number as _safe_number
from .storage import file_hash, write_json


ROOT = Path(__file__).resolve().parent.parent
CONTRACT = "POSTHOC_ALL_UNIVERSE_V1"
OUTPUT_ROOT = ROOT / "experiments/posthoc_all_universe_runs"
SHARD_TABLES = ["feature_importance.csv", "model_diagnostics.csv", "candidate_rules.csv",
                "rule_search_audit.csv", "fold_assignments.csv"]
CORE_TRADE_COLUMNS = ["ticker", "r_multiple", "date", "exit_date", "entry_price", "exit_price",
                      "stop_price", "target_price", "holding_sessions", "raw_return", "status",
                      "exit_reason", "mae", "mfe", "spy_excess_return"]
REQUIRED = ["manifest.json", "selected_universe.csv", "analysis_inventory.csv",
            "all_universe_summary.csv", "AI_DATA_GUIDE.md", "analysis_report.html",
            "strategy/summary.csv", "strategy/trades.parquet", "strategy/data_quality.csv",
            "strategy/entry_parity.csv", "atom/summary.csv", "atom/trades.parquet",
            "atom/data_quality.csv", "atom/mapping_failures.csv"]


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def universe_complement(all_tickers: list[str], base_tickers: list[str]) -> list[str]:
    universe = sorted({str(value) for value in all_tickers if str(value) != "SPY"})
    base = sorted(set(map(str, base_tickers)))
    if len(universe) != 500 or len(base) != 167 or not set(base) <= set(universe):
        raise ValueError("expected exact 500 universe and 167-ticker base shard")
    remainder = sorted(set(universe) - set(base))
    if len(remainder) != 333 or set(remainder) & set(base):
        raise ValueError("invalid complement shard")
    return remainder


def _load_completed_run(path: Path, contract: str, item_key: str) -> dict:
    manifest_path = path / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    if manifest.get("contract") != contract or manifest.get("status") != "COMPLETED":
        raise ValueError(f"base run is not completed {contract}: {path}")
    selected = pd.read_csv(path / "selected_universe.csv").ticker.astype(str).tolist()
    if len(selected) != 167 or len(set(selected)) != 167 or "SPY" in selected:
        raise ValueError(f"invalid base selected universe: {path}")
    if len(manifest.get(item_key, [])) == 0:
        raise ValueError(f"base run has no {item_key}: {path}")
    return manifest


def preflight(definition_path: Path | str) -> dict:
    definition_path = _resolve(definition_path)
    definition = json.loads(definition_path.read_text(encoding="utf-8"))
    if definition.get("contract") != CONTRACT:
        raise ValueError("invalid full-universe definition contract")
    strategy_base = _resolve(definition["strategy_base_run"])
    atom_base = _resolve(definition["atom_base_run"])
    strategy_manifest = _load_completed_run(strategy_base, strategy_exit_posthoc.CONTRACT, "strategies")
    atom_manifest = _load_completed_run(atom_base, atom_exit_posthoc.CONTRACT, "atoms")
    for module, path in ((strategy_exit_posthoc, strategy_base), (atom_exit_posthoc, atom_base)):
        result = module.verify_run(path)
        if result["verification_status"] != "PASS":
            raise ValueError(f"parent verification failed: {path}: {result['issues']}")
    strategy_selected = pd.read_csv(strategy_base / "selected_universe.csv").ticker.astype(str).tolist()
    atom_selected = pd.read_csv(atom_base / "selected_universe.csv").ticker.astype(str).tolist()
    if set(strategy_selected) != set(atom_selected):
        raise ValueError("the two parent runs do not share the same 167-ticker universe")
    strategy_definition = json.loads(Path(strategy_manifest["definition_path"]).read_text(encoding="utf-8"))
    atom_definition = json.loads(Path(atom_manifest["definition_path"]).read_text(encoding="utf-8"))
    for field in ("start_date", "end_date", "universe_seed"):
        if strategy_definition[field] != atom_definition[field]:
            raise ValueError(f"parent {field} mismatch")
    if strategy_manifest["r_multiples"] != atom_manifest["r_multiples"] or strategy_manifest["r_multiples"] != [1.0, 2.0, 3.0]:
        raise ValueError("parent R-target contract mismatch")
    profile = json.loads(_resolve(atom_definition["atom_universe_profile"]).read_text(encoding="utf-8"))
    snapshot = _resolve(profile["snapshot"])
    available = pd.read_csv(snapshot / "prices.csv", usecols=["ticker"]).ticker.drop_duplicates().astype(str).tolist()
    remainder = universe_complement(available, strategy_selected)
    if len(strategy_manifest["strategies"]) != 28 or len(atom_manifest["atoms"]) != 118:
        raise ValueError("expected exact 28 strategies and 118 remaining atoms")
    return {"preflight_status": "PASS", "strategy_base_run": str(strategy_base),
            "atom_base_run": str(atom_base), "base_tickers": 167, "remaining_tickers": len(remainder),
            "total_tickers": 500, "strategy_count": 28, "atom_count": 118,
            "expected_processing_units": (28 + 118) * 3,
            "snapshot": str(snapshot)}


def _patch_child_provenance(child: Path, base: Path, remainder: list[str]) -> None:
    selected_path = child / "selected_universe.csv"
    selected = pd.read_csv(selected_path)
    if set(selected.ticker.astype(str)) != set(remainder):
        raise ValueError("child run did not use the exact complement shard")
    selected["selection_method"] = "EXPLICIT_COMPLEMENT_OF_167_TICKER_BASE"
    selected["base_run"] = base.name
    selected.to_csv(selected_path, index=False)
    manifest_path = child / "manifest.json"
    manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    manifest["universe_shard"] = "REMAINING_333"
    manifest["base_run"] = str(base.resolve())
    manifest["input_hashes"][str(Path(__file__).resolve())] = file_hash(Path(__file__).resolve())
    manifest["input_hashes"][str((base / "manifest.json").resolve())] = file_hash(base / "manifest.json")
    manifest["input_hashes"][str((base / "selected_universe.csv").resolve())] = file_hash(base / "selected_universe.csv")
    manifest["output_hashes"]["selected_universe.csv"] = file_hash(selected_path)
    write_json(manifest_path, manifest)


def _run_complement(module, definition: dict, definition_path: Path, output_root: Path,
                    remainder: list[str], base: Path, resume_id: str | None) -> Path:
    definition = dict(definition)
    definition["universe_count"] = len(remainder)
    definition["output_root"] = str(output_root.resolve())
    if "all_catalog" in definition:
        definition["all_catalog"] = False
    write_json(definition_path, definition)
    if resume_id:
        completed = output_root / resume_id
        if json.loads((completed / "manifest.json").read_text(encoding="utf-8")).get("status") == "COMPLETED":
            if set(pd.read_csv(completed / "selected_universe.csv").ticker.astype(str)) != set(remainder):
                raise ValueError("resumed completed child is not the exact complement shard")
            return completed
    original = module.select_universe

    def exact_complement(tickers, count, seed):
        available = {str(value) for value in tickers if str(value) != "SPY"}
        if count != len(remainder) or not set(remainder) <= available:
            raise ValueError("complement selection contract mismatch")
        return list(remainder)

    module.select_universe = exact_complement
    try:
        child = module.run_analysis(definition_path, resume_id)
    finally:
        module.select_universe = original
    _patch_child_provenance(child, base, remainder)
    return child


def _recover_child_id(root: Path, definition_path: Path) -> str | None:
    """Recover a child checkpoint if the parent stopped before recording its ID."""
    if not root.exists(): return None
    matches=[]
    for path in root.glob("*/manifest.json"):
        payload=json.loads(path.read_text(encoding="utf-8"))
        if payload.get("definition_path") == str(definition_path.resolve()):
            matches.append(path.parent)
    if len(matches)>1:
        raise ValueError(f"multiple child runs require explicit resolution: {root}")
    return matches[0].name if matches else None


def _full_universe_returns(trades: pd.DataFrame, prices: pd.DataFrame, tickers: list[str]) -> pd.Series:
    """Vectorized mean constituent return for each unique entry/exit date pair."""
    completed = trades.status.eq("COMPLETED") & trades.exit_date.notna()
    result = pd.Series(np.nan, index=trades.index, dtype=float)
    if not completed.any(): return result
    pivot = prices[prices.ticker.isin(tickers)].pivot(index="date", columns="ticker", values="split_adj_close").reindex(columns=tickers)
    pairs = trades.loc[completed, ["date", "exit_date"]].drop_duplicates().copy()
    pairs["date"] = pd.to_datetime(pairs.date); pairs["exit_date"] = pd.to_datetime(pairs.exit_date)
    values = []
    for start in range(0, len(pairs), 1000):
        block = pairs.iloc[start:start+1000]
        left = pivot.reindex(pd.DatetimeIndex(block.date)).to_numpy(float)
        right = pivot.reindex(pd.DatetimeIndex(block.exit_date)).to_numpy(float)
        with np.errstate(divide="ignore", invalid="ignore"):
            returns = right / left - 1.0
        finite = np.isfinite(returns)
        values.extend(np.divide(np.where(finite, returns, 0.0).sum(axis=1), finite.sum(axis=1),
                                out=np.full(len(block), np.nan), where=finite.sum(axis=1) > 0))
    pairs["full_universe_return"] = values
    lookup = pairs.set_index(["date", "exit_date"]).full_universe_return
    keys = pd.MultiIndex.from_arrays([pd.to_datetime(trades.loc[completed,"date"]), pd.to_datetime(trades.loc[completed,"exit_date"])])
    result.loc[completed] = lookup.reindex(keys).to_numpy()
    return result


def _summary_rows(trades: pd.DataFrame, id_column: str, identifiers: list[str], r_values: list[float],
                  blocked: dict[str, str] | None = None) -> pd.DataFrame:
    rows = []; blocked = blocked or {}
    for identifier in identifiers:
        for r_value in r_values:
            if identifier in blocked:
                rows.append({id_column:identifier,"r_multiple":r_value,"mapping_status":"MAPPING_BLOCKED",
                             "failure_code":blocked[identifier],"entry_count":0,"completed_count":0})
                continue
            unit = trades[(trades[id_column] == identifier) & (trades.r_multiple == r_value)]
            completed = unit[unit.status.eq("COMPLETED") & unit.raw_return.notna()]
            rows.append({id_column:identifier,"r_multiple":r_value,"mapping_status":"EXECUTABLE",
                         "entry_count":int(len(unit)),"completed_count":int(len(completed)),
                         "open_at_end_count":int(unit.status.eq("OPEN_AT_END").sum()),
                         "invalid_stop_count":int(unit.status.eq("INVALID_STOP").sum()),
                         "mean_holding_sessions":_safe_number(completed.holding_sessions.mean()),
                         "mean_mae":_safe_number(completed.mae.mean()),"mean_mfe":_safe_number(completed.mfe.mean()),
                         "mean_spy_excess_return":_safe_number(completed.spy_excess_return.mean()),
                         "mean_universe_excess_return":_safe_number(completed.universe_excess_return.mean()),
                         **_metrics(completed.raw_return)})
    return pd.DataFrame(rows)


def _quality(trades: pd.DataFrame, id_column: str) -> pd.DataFrame:
    if trades.empty: return pd.DataFrame(columns=[id_column,"r_multiple","issue","count"])
    return (trades.groupby([id_column,"r_multiple","status"],dropna=False).size().rename("count").reset_index()
            .rename(columns={"status":"issue"}))


def _merge_shard_csv(base: Path, child: Path, target: Path, name: str) -> None:
    frames=[]
    for label,path in (("BASE_167",base/name),("REMAINING_333",child/name)):
        if path.exists():
            frame=pd.read_csv(path); frame.insert(0,"universe_shard",label); frames.append(frame)
    pd.concat(frames,ignore_index=True,sort=False).to_csv(target/name,index=False) if frames else pd.DataFrame().to_csv(target/name,index=False)


def _merge_domain(domain: str, base: Path, child: Path, target: Path, prices: pd.DataFrame,
                  tickers: list[str], manifest: dict) -> pd.DataFrame:
    target.mkdir(parents=True,exist_ok=True)
    id_column = "strategy" if domain == "strategy" else "atom"
    columns = [id_column, *CORE_TRADE_COLUMNS]
    base_trades=pd.read_parquet(base/"trades.parquet",columns=columns)
    child_trades=pd.read_parquet(child/"trades.parquet",columns=columns)
    base_tickers=set(pd.read_csv(base/"selected_universe.csv").ticker.astype(str))
    child_tickers=set(pd.read_csv(child/"selected_universe.csv").ticker.astype(str))
    if base_tickers & child_tickers or base_tickers | child_tickers != set(tickers):
        raise ValueError(f"{domain}: shards are not a disjoint full-500 partition")
    if not set(base_trades.ticker.dropna().astype(str)) <= base_tickers or not set(child_trades.ticker.dropna().astype(str)) <= child_tickers:
        raise ValueError(f"{domain}: trade ledger has ticker outside its shard")
    base_trades.insert(0,"universe_shard","BASE_167"); child_trades.insert(0,"universe_shard","REMAINING_333")
    trades=pd.concat([base_trades,child_trades],ignore_index=True,sort=False)
    trades["full_universe_return"]=_full_universe_returns(trades,prices,tickers)
    trades["universe_excess_return"]=trades.raw_return-trades.full_universe_return
    if trades.duplicated([id_column,"ticker","date","r_multiple"]).any():
        raise ValueError(f"{domain}: duplicate event across merged shards")
    trades.to_parquet(target/"trades.parquet",index=False)
    r_values=list(map(float,manifest["r_multiples"])); identifiers=manifest["strategies"] if domain=="strategy" else manifest["atoms"]
    blocked={}
    if domain=="atom":
        mapping=pd.read_csv(base/"mapping_registry.csv")
        blocked=dict(zip(mapping.loc[mapping.mapping_status.eq("MAPPING_BLOCKED"),"selector"],mapping.loc[mapping.mapping_status.eq("MAPPING_BLOCKED"),"failure_code"]))
        shutil.copy2(base/"mapping_registry.csv",target/"mapping_registry.csv"); shutil.copy2(base/"mapping_registry.json",target/"mapping_registry.json"); shutil.copy2(base/"mapping_failures.csv",target/"mapping_failures.csv")
    summary=_summary_rows(trades,id_column,identifiers,r_values,blocked); summary.to_csv(target/"summary.csv",index=False)
    _quality(trades,id_column).to_csv(target/"data_quality.csv",index=False)
    for name in SHARD_TABLES: _merge_shard_csv(base,child,target,name)
    lineage=pd.concat([pd.read_csv(base/"feature_lineage.csv"),pd.read_csv(child/"feature_lineage.csv")],ignore_index=True,sort=False).drop_duplicates(); lineage.to_csv(target/"feature_lineage.csv",index=False)
    if domain=="strategy":
        parity=pd.concat([pd.read_csv(base/"entry_parity.csv"),pd.read_csv(child/"entry_parity.csv")]).groupby("strategy",as_index=False)[["stored_entry_count","recomputed_entry_count","mismatch_count"]].sum(); parity.to_csv(target/"entry_parity.csv",index=False)
        shutil.copy2(base/"exit_registry.csv",target/"exit_registry.csv"); shutil.copy2(base/"exit_registry.json",target/"exit_registry.json"); shutil.copy2(base/"ambiguities.csv",target/"ambiguities.csv")
    write_json(target/"candidate_definitions.json",{"contract":CONTRACT,"scope":"SHARD_LOCAL_NOT_REFIT_ON_500",
               "base_167":json.loads((base/"candidate_definitions.json").read_text(encoding="utf-8")),
               "remaining_333":json.loads((child/"candidate_definitions.json").read_text(encoding="utf-8"))})
    return summary


def _guide(run: Path, manifest: dict) -> str:
    return f"""# 다른 AI를 위한 전체 유니버스 데이터 설명

## 범위

- 계약: `{CONTRACT}`
- 실행 ID: `{manifest['run_id']}`
- 거래대상: 고정 S&P 500 구성종목 500개. SPY는 벤치마크이며 거래대상이 아니다.
- 편향: 현재 구성종목을 과거에 재생하므로 생존편향이 있다.
- 기간: 2015-01-01~2025-12-31, split-adjusted 가격, 배당·포트폴리오 현금회계 없음.
- 이 결과는 전체기간 사후 사건 분석이며 OOS 성과나 실제 포트폴리오 수익률이 아니다.

## 계산 재사용

기존 167종목 부모 shard의 거래 원장을 그대로 보존하고, 그와 겹치지 않는 333종목만 새로
계산했다. 두 `selected_universe.csv`의 교집합은 0이고 합집합은 정확히 500이다.

## 두 분석 영역

1. `strategy/`: external composite 단일종목 전략 28개. 원 source stop, 1/2/3R, 고유 rule exit.
2. `atom/`: external component 63개를 제외한 canonical selector 118개. 독립 sparse 매수 event
   18개만 실행하고 상태·panel·매도전용 100개는 `MAPPING_BLOCKED`로 기록한다. 원 stop이 없는
   실행 atom은 신호일 ATR(14) 2배를 fallback risk로 사용한다.

## 핵심 파일

- `all_universe_summary.csv`: 두 영역의 438개 처리 단위를 공통 `analysis_domain`, `analysis_id`로 통합.
- `strategy/trades.parquet`, `atom/trades.parquet`: 거래/사건 단위 핵심 원장. `universe_shard`는
  재사용된 `BASE_167` 또는 새로 계산한 `REMAINING_333`이다. 상세 native/common feature 열은
  각 부모·보완 shard의 원본 `trades.parquet`에 보존된다.
- 각 영역 `summary.csv`: 두 shard 거래를 합친 뒤 500종목 기준으로 다시 계산한 기술통계.
- `selected_universe.csv`: 500개 ticker와 어느 shard에서 계산됐는지 기록.
- `mapping_failures.csv`: atom이 거래로 실행되지 않은 의미상 이유.
- 모델·feature importance·candidate rule 파일: 계산 절감을 위해 각 shard에서 얻은 결과를
  `universe_shard`와 함께 보존한 것이다. 500종목 통합 재학습 결과로 해석하면 안 된다.

## 주요 열

- `r_multiple`: 원 stop 또는 명시된 fallback risk 대비 1R/2R/3R 목표.
- `raw_return`: 한 독립 사건의 진입~청산 가격수익률(fraction).
- `spy_excess_return`: 동일 진입/청산일의 SPY 수익률 대비 초과수익.
- `full_universe_return`: 동일 날짜쌍의 500개 구성종목 평균수익률.
- `universe_excess_return`: `raw_return - full_universe_return`로 통합 후 다시 계산.
- `mae`, `mfe`: 보유 중 최대 불리/유리 가격 변동. 포트폴리오 MDD가 아니다.
- `status`: `COMPLETED`, `OPEN_AT_END`, `INVALID_STOP` 등 사건 상태.

## 결합 금지

한 ticker의 동시 신호는 서로 독립 사건이다. 두 영역 거래를 합산해 NAV/CAGR/Sharpe로 만들면
안 된다. 모델 및 후보 규칙도 shard-local이므로 전체 500종목 모델이라고 주장하면 안 된다.
"""


def run_expansion(definition_path: Path | str, resume_run_id: str | None = None) -> Path:
    definition_path=_resolve(definition_path); definition=json.loads(definition_path.read_text(encoding="utf-8"))
    if definition.get("contract")!=CONTRACT: raise ValueError(f"definition contract must be {CONTRACT}")
    preflight(definition_path)
    strategy_base=_resolve(definition["strategy_base_run"]); atom_base=_resolve(definition["atom_base_run"])
    strategy_manifest=_load_completed_run(strategy_base,strategy_exit_posthoc.CONTRACT,"strategies")
    atom_manifest=_load_completed_run(atom_base,atom_exit_posthoc.CONTRACT,"atoms")
    strategy_selected=pd.read_csv(strategy_base/"selected_universe.csv").ticker.astype(str).tolist(); atom_selected=pd.read_csv(atom_base/"selected_universe.csv").ticker.astype(str).tolist()
    if set(strategy_selected)!=set(atom_selected): raise ValueError("the two base runs must use the same 167 tickers")
    atom_definition=json.loads(Path(atom_manifest["definition_path"]).read_text(encoding="utf-8")); profile=json.loads(_resolve(atom_definition["atom_universe_profile"]).read_text(encoding="utf-8")); snapshot=_resolve(profile["snapshot"])
    prices=pd.read_csv(snapshot/"prices.csv",usecols=["ticker","date","split_adj_close"]); prices["date"]=pd.to_datetime(prices.date)
    all_tickers=sorted(set(prices.ticker)-{"SPY"}); remainder=universe_complement(all_tickers,strategy_selected)
    output_root=_resolve(definition.get("output_root",OUTPUT_ROOT)); output_root.mkdir(parents=True,exist_ok=True)
    input_paths=[definition_path, Path(__file__), ROOT/"run_posthoc_all_universe.ps1",
                 strategy_base/"manifest.json", strategy_base/"selected_universe.csv",
                 atom_base/"manifest.json", atom_base/"selected_universe.csv",
                 snapshot/"manifest.json"]
    input_hashes={str(path.resolve()):file_hash(path.resolve()) for path in input_paths}
    if resume_run_id:
        run=output_root/resume_run_id; manifest=json.loads((run/"manifest.json").read_text(encoding="utf-8")); run_id=resume_run_id
        if manifest.get("status")=="COMPLETED": raise ValueError("completed run cannot be resumed")
        if manifest.get("input_hashes")!=input_hashes: raise ValueError("resume input/code mismatch")
    else:
        run_id=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")+"_"+uuid.uuid4().hex[:12]; run=output_root/run_id; run.mkdir(parents=True,exist_ok=False)
        manifest={"contract":CONTRACT,"run_id":run_id,"status":"RUNNING","created_at":_now(),"definition_path":str(definition_path),
                  "strategy_base_run":str(strategy_base),"atom_base_run":str(atom_base),"base_count":167,"remaining_count":333,"full_count":500,
                  "input_hashes":input_hashes,
                  "progress":{"stage":"INITIALIZING","strategy_child_run":None,"atom_child_run":None,"last_updated_at":_now()}}
    print(f"run_id={run_id}\noutput_path={run.resolve()}",flush=True)
    lock=run/"RUNNING.lock"
    if resume_run_id and lock.exists():
        try: os.kill(int(lock.read_text(encoding="ascii")), 0)
        except (ValueError, ProcessLookupError, PermissionError, OSError): lock.unlink(missing_ok=True)
        else: raise RuntimeError("run is already active")
    fd=os.open(lock,os.O_CREAT|os.O_EXCL|os.O_WRONLY);os.write(fd,str(os.getpid()).encode());os.close(fd);write_json(run/"manifest.json",manifest)
    try:
        selected=pd.DataFrame({"ticker":strategy_selected+remainder,"universe_shard":["BASE_167"]*167+["REMAINING_333"]*333}).sort_values("ticker");selected.to_csv(run/"selected_universe.csv",index=False)
        strategy_definition=json.loads(Path(strategy_manifest["definition_path"]).read_text(encoding="utf-8")); atom_definition=json.loads(Path(atom_manifest["definition_path"]).read_text(encoding="utf-8"))
        strategy_def_path=run/"strategy_remaining_definition.json"; atom_def_path=run/"atom_remaining_definition.json"
        manifest["progress"].update(stage="STRATEGY_REMAINING_333",last_updated_at=_now());write_json(run/"manifest.json",manifest)
        strategy_child_id=manifest["progress"].get("strategy_child_run") or _recover_child_id(run/"strategy_remaining_runs",strategy_def_path)
        strategy_child=_run_complement(strategy_exit_posthoc,strategy_definition,strategy_def_path,run/"strategy_remaining_runs",remainder,strategy_base,strategy_child_id)
        manifest["progress"]["strategy_child_run"]=strategy_child.name;write_json(run/"manifest.json",manifest)
        manifest["progress"].update(stage="ATOM_REMAINING_333",last_updated_at=_now());write_json(run/"manifest.json",manifest)
        atom_child_id=manifest["progress"].get("atom_child_run") or _recover_child_id(run/"atom_remaining_runs",atom_def_path)
        atom_child=_run_complement(atom_exit_posthoc,atom_definition,atom_def_path,run/"atom_remaining_runs",remainder,atom_base,atom_child_id)
        manifest["progress"]["atom_child_run"]=atom_child.name;write_json(run/"manifest.json",manifest)
        for module, child in ((strategy_exit_posthoc,strategy_child),(atom_exit_posthoc,atom_child)):
            result=module.verify_run(child)
            if result["verification_status"]!="PASS": raise ValueError(f"complement child verification failed: {child}: {result['issues']}")
        manifest["progress"].update(stage="MERGING_500",last_updated_at=_now());write_json(run/"manifest.json",manifest)
        strategy_summary=_merge_domain("strategy",strategy_base,strategy_child,run/"strategy",prices,all_tickers,strategy_manifest)
        atom_summary=_merge_domain("atom",atom_base,atom_child,run/"atom",prices,all_tickers,atom_manifest)
        s=strategy_summary.rename(columns={"strategy":"analysis_id"});s.insert(0,"analysis_domain","STRATEGY")
        a=atom_summary.rename(columns={"atom":"analysis_id"});a.insert(0,"analysis_domain","ATOM")
        combined=pd.concat([s,a],ignore_index=True,sort=False);combined.to_csv(run/"all_universe_summary.csv",index=False)
        inventory=combined[["analysis_domain","analysis_id","mapping_status"]].drop_duplicates();inventory.to_csv(run/"analysis_inventory.csv",index=False)
        guide=_guide(run,manifest);(run/"AI_DATA_GUIDE.md").write_text(guide,encoding="utf-8")
        (run/"analysis_report.html").write_text("<!doctype html><meta charset='utf-8'><h1>Full 500 post-hoc</h1><p>기존 167 + 신규 333 shard 병합.</p>"+combined.fillna("N/A").to_html(index=False)+"<p><a href='AI_DATA_GUIDE.md'>AI data guide</a></p>",encoding="utf-8")
        manifest["status"]="COMPLETED";manifest["finished_at"]=_now();manifest["progress"].update(stage="COMPLETED",last_updated_at=_now());manifest["output_hashes"]={name:file_hash(run/name) for name in REQUIRED if name!="manifest.json"};write_json(run/"manifest.json",manifest)
    except BaseException as exc:
        manifest["status"]="FAILED";manifest["error"]=f"{type(exc).__name__}: {exc}";manifest["traceback"]=traceback.format_exc();manifest["progress"].update(stage="FAILED",last_updated_at=_now());write_json(run/"manifest.json",manifest);raise
    finally: lock.unlink(missing_ok=True)
    return run


def status_run(path: Path | str) -> dict:
    run=_resolve(path);manifest=json.loads((run/"manifest.json").read_text(encoding="utf-8"));return {"run_id":manifest.get("run_id"),"status":manifest.get("status"),**manifest.get("progress",{}),"run_path":str(run)}


def verify_run(path: Path | str) -> dict:
    run=_resolve(path);issues=[];manifest=json.loads((run/"manifest.json").read_text(encoding="utf-8"))
    if manifest.get("status")!="COMPLETED":return {"verification_status":"NOT_READY","run_id":manifest.get("run_id"),"status":manifest.get("status"),"issues":[]}
    for name in REQUIRED:
        if not (run/name).exists():issues.append(f"missing {name}")
    for name,expected in manifest.get("output_hashes",{}).items():
        if not (run/name).exists() or file_hash(run/name)!=expected:issues.append(f"output hash mismatch: {name}")
    for name,expected in manifest.get("input_hashes",{}).items():
        if not Path(name).exists() or file_hash(Path(name))!=expected:issues.append(f"input hash mismatch: {name}")
    selected=pd.read_csv(run/"selected_universe.csv");summary=pd.read_csv(run/"all_universe_summary.csv")
    if len(selected)!=500 or selected.ticker.nunique()!=500 or set(selected.universe_shard.value_counts())!={167,333}:issues.append("500-ticker shard union mismatch")
    if len(summary)!=438:issues.append(f"combined summary rows {len(summary)} != 438")
    return {"verification_status":"PASS" if not issues else "FAIL","run_id":manifest.get("run_id"),"ticker_count":len(selected),"summary_units":len(summary),"issues":issues}


def main() -> None:
    parser=argparse.ArgumentParser();parser.add_argument("--definition",type=Path);parser.add_argument("--resume");parser.add_argument("--preflight",type=Path);parser.add_argument("--status-run",type=Path);parser.add_argument("--verify-run",type=Path);args=parser.parse_args();actions=sum(bool(v) for v in (args.definition,args.preflight,args.status_run,args.verify_run))
    if actions!=1:parser.error("exactly one action is required")
    if args.preflight:print(json.dumps(preflight(args.preflight),ensure_ascii=False,indent=2))
    elif args.status_run:print(json.dumps(status_run(args.status_run),ensure_ascii=False,indent=2))
    elif args.verify_run:
        result=verify_run(args.verify_run);print(json.dumps(result,ensure_ascii=False,indent=2));raise SystemExit(0 if result["verification_status"] in {"PASS","NOT_READY"} else 2)
    else:print(run_expansion(args.definition,args.resume))


if __name__=="__main__":main()
