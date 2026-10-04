"""Strategy-specific exit post-hoc analysis using stored entry signals."""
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
import traceback
import uuid

import numpy as np
import pandas as pd

from src.trading_signals.vendor.external_price_strategies import strategies as source_strategies
from .atom_posthoc import (_date_folds, _feature_specs, _load_context, _metrics, _models,
                           _predicate_mask, _rule_search, _number as _safe_number)
from .atom_posthoc_v2_native import EXTERNAL_FEATURES_BY_STRATEGY, external_native_panel
from .atom_eda import _resolve
from .storage import file_hash, write_json


ROOT = Path(__file__).resolve().parent.parent
CONTRACT = "STRATEGY_EXIT_POSTHOC_V1"
DEFAULT_OUTPUT_ROOT = ROOT / "experiments/strategy_exit_posthoc_runs"
TABLES = ["summary.csv", "feature_importance.csv", "model_diagnostics.csv",
          "candidate_rules.csv", "rule_search_audit.csv", "fold_assignments.csv",
          "feature_lineage.csv", "data_quality.csv"]
REQUIRED = TABLES + ["trades.parquet", "exit_registry.csv", "exit_registry.json",
                     "selected_universe.csv", "entry_parity.csv", "ambiguities.csv",
                     "candidate_definitions.json", "analysis_report.html", "manifest.json"]
CUSTOM_FUNCTIONS = {
    "C1_mean_reversion": "C1b_mean_reversion_custom_exit",
    "C2_support_resistance": "C2b_support_resistance_custom_exit",
    "S10_turtle_soup_reversal": "S10b_turtle_soup_custom_exit",
    "S15_week52_low_reversal": "S15b_week52_low_reversal_custom_exit",
    "S17_fibonacci_retracement_bounce": "S17b_fibonacci_bounce_custom_exit",
    "S20_inverse_head_and_shoulders": "S20b_inverse_head_and_shoulders_custom_exit",
}


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def select_universe(tickers: list[str], count: int, seed: int) -> list[str]:
    clean = sorted({str(ticker) for ticker in tickers if str(ticker) != "SPY"})
    if count <= 0 or count > len(clean):
        raise ValueError(f"universe_count must be in 1..{len(clean)}")
    return sorted(clean, key=lambda ticker: sha256(f"{seed}:{ticker}".encode()).hexdigest())[:count]


def _standard_price_frame(frame: pd.DataFrame) -> pd.DataFrame:
    rename = {"split_adj_open": "open", "split_adj_high": "high",
              "split_adj_low": "low", "split_adj_close": "close"}
    return frame.rename(columns=rename).set_index("date")[["open", "high", "low", "close", "volume"]].astype(float)


def simulate_ticker(price: pd.DataFrame, signals: pd.DataFrame, entry_dates: list[pd.Timestamp],
                    strategy: str, r_multiple: float, max_hold: int | None) -> pd.DataFrame:
    """Independently evaluate stored entry events; STOP wins same-bar collisions."""
    rows = []
    dates = pd.DatetimeIndex(price.index)
    loc = {day: idx for idx, day in enumerate(dates)}
    opened, high, low, close = (price[column].to_numpy(float) for column in ("open", "high", "low", "close"))
    stop_values = pd.to_numeric(signals.reindex(dates).stop_price, errors="coerce").to_numpy(float)
    exit_signal = (signals.reindex(dates).get("exit_signal", pd.Series(False, index=dates))
                   .fillna(False).astype(bool).to_numpy())
    for entry_date in entry_dates:
        idx = loc.get(pd.Timestamp(entry_date))
        if idx is None:
            rows.append({"strategy": strategy, "r_multiple": r_multiple, "date": entry_date,
                         "status": "ENTRY_PRICE_MISSING", "exit_reason": "ENTRY_PRICE_MISSING"})
            continue
        entry_price, stop = close[idx], stop_values[idx]
        if not np.isfinite(entry_price) or not np.isfinite(stop) or stop >= entry_price:
            rows.append({"strategy": strategy, "r_multiple": r_multiple, "date": dates[idx],
                         "entry_price": entry_price, "stop_price": stop, "status": "INVALID_STOP",
                         "exit_reason": "INVALID_STOP"})
            continue
        risk = entry_price - stop
        target = entry_price + float(r_multiple) * risk
        exit_idx = None; exit_price = None; reason = None
        lows = []; highs = []
        for j in range(idx + 1, len(dates)):
            lows.append(low[j]); highs.append(high[j])
            if low[j] <= stop:
                exit_idx, exit_price, reason = j, min(opened[j], stop), "STOP"
                break
            if high[j] >= target:
                exit_idx, exit_price, reason = j, max(opened[j], target), f"TARGET_{r_multiple:g}R"
                break
            if exit_signal[j]:
                exit_idx, exit_price, reason = j, close[j], "RULE_EXIT"
                break
            if max_hold is not None and j - idx >= int(max_hold):
                exit_idx, exit_price, reason = j, close[j], f"MAX_HOLD_{max_hold}"
                break
        mae = (min(lows) / entry_price - 1.0) if lows else None
        mfe = (max(highs) / entry_price - 1.0) if highs else None
        if exit_idx is None:
            rows.append({"strategy": strategy, "r_multiple": r_multiple, "date": dates[idx],
                         "entry_price": entry_price, "stop_price": stop, "target_price": target,
                         "status": "OPEN_AT_END", "exit_reason": "OPEN_AT_END", "mae": mae, "mfe": mfe})
        else:
            rows.append({"strategy": strategy, "r_multiple": r_multiple, "date": dates[idx],
                         "exit_date": dates[exit_idx], "entry_price": entry_price, "exit_price": exit_price,
                         "stop_price": stop, "target_price": target, "holding_sessions": exit_idx - idx,
                         "raw_return": exit_price / entry_price - 1.0, "status": "COMPLETED",
                         "exit_reason": reason, "mae": mae, "mfe": mfe})
    return pd.DataFrame(rows)


def _load_registry(path: Path) -> dict:
    payload = json.loads(path.read_text(encoding="utf-8"))
    if payload.get("contract") != "STRATEGY_EXIT_REGISTRY_V1":
        raise ValueError("invalid exit registry contract")
    names = [item["strategy"] for item in payload["strategies"]]
    if len(names) != len(set(names)):
        raise ValueError("duplicate strategy in exit registry")
    return payload


def _attach_benchmarks(trades: pd.DataFrame, prices: pd.DataFrame, tickers: list[str]) -> pd.DataFrame:
    out = trades.copy()
    completed = out.status.eq("COMPLETED")
    if not completed.any():
        out["spy_excess_return"] = np.nan; out["universe_excess_return"] = np.nan
        return out
    pivot = prices[prices.ticker.isin([*tickers, "SPY"])].pivot(index="date", columns="ticker", values="split_adj_close")
    pair_cache = {}
    spy_returns = []; universe_returns = []
    for _, row in out.iterrows():
        if row.status != "COMPLETED" or pd.isna(row.exit_date):
            spy_returns.append(np.nan); universe_returns.append(np.nan); continue
        key = (pd.Timestamp(row.date), pd.Timestamp(row.exit_date))
        if key not in pair_cache:
            start, end = key
            if start not in pivot.index or end not in pivot.index:
                pair_cache[key] = (np.nan, np.nan)
            else:
                returns = pivot.loc[end, tickers] / pivot.loc[start, tickers] - 1.0
                spy = pivot.loc[end, "SPY"] / pivot.loc[start, "SPY"] - 1.0 if "SPY" in pivot else np.nan
                pair_cache[key] = (spy, returns.replace([np.inf, -np.inf], np.nan).mean())
        spy, universe = pair_cache[key]
        spy_returns.append(row.raw_return - spy if pd.notna(spy) else np.nan)
        universe_returns.append(row.raw_return - universe if pd.notna(universe) else np.nan)
    out["spy_excess_return"] = spy_returns; out["universe_excess_return"] = universe_returns
    return out


def _serialise_rule(row: dict) -> dict:
    return {key: (json.dumps(value, ensure_ascii=False, sort_keys=True) if key == "predicates" else value)
            for key, value in row.items()}


def _report(run: Path, manifest: dict, summary: pd.DataFrame, candidates: pd.DataFrame) -> None:
    links = " · ".join(f"<a href='{escape(name)}'>{escape(name)}</a>" for name in REQUIRED if name not in {"manifest.json", "analysis_report.html"})
    html = ("<!doctype html><html lang='ko'><meta charset='utf-8'><title>Strategy Exit Post-hoc</title>"
            "<style>body{font:14px sans-serif;max-width:1500px;margin:30px auto}table{border-collapse:collapse;font-size:12px}td,th{padding:5px;border:1px solid #ddd}.warn{background:#fff1cc;padding:14px}</style>"
            f"<h1>{escape(manifest['run_id'])}</h1><div class='warn'>저장 매수 신호는 유지하고 전략별 손절·1R/2R/3R·고유 매도 신호만 적용한 사후 내부 진단입니다. 포트폴리오 백테스트나 OOS 검증이 아닙니다.</div>"
            f"<h2>요약</h2>{summary.fillna('N/A').to_html(index=False)}"
            f"<h2>후보</h2>{candidates.fillna('N/A').to_html(index=False)}<p>{links}</p></html>")
    (run / "analysis_report.html").write_text(html, encoding="utf-8")


def status_run(run_directory: Path | str) -> dict:
    run = _resolve(run_directory); manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    return {"run_id": manifest.get("run_id"), "status": manifest.get("status"), **manifest.get("progress", {}), "run_path": str(run)}


def verify_run(run_directory: Path | str) -> dict:
    run = _resolve(run_directory); issues = []
    if not (run / "manifest.json").exists():
        return {"verification_status": "FAIL", "issues": ["missing manifest.json"]}
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    if manifest.get("status") != "COMPLETED":
        return {"verification_status": "NOT_READY", "run_id": manifest.get("run_id"), "status": manifest.get("status"), "issues": []}
    for name in REQUIRED:
        if not (run / name).exists(): issues.append(f"missing {name}")
    for path, expected in manifest.get("input_hashes", {}).items():
        if not Path(path).exists() or file_hash(Path(path)) != expected: issues.append(f"input hash mismatch: {path}")
    for name, expected in manifest.get("output_hashes", {}).items():
        if not (run / name).exists() or file_hash(run / name) != expected: issues.append(f"output hash mismatch: {name}")
    summary = pd.read_csv(run / "summary.csv") if (run / "summary.csv").exists() else pd.DataFrame()
    expected_units = len(manifest.get("strategies", [])) * len(manifest.get("r_multiples", []))
    if len(summary) != expected_units: issues.append(f"summary units {len(summary)} != {expected_units}")
    parity = pd.read_csv(run / "entry_parity.csv") if (run / "entry_parity.csv").exists() else pd.DataFrame()
    if len(parity) != len(manifest.get("strategies", [])) or (len(parity) and parity.mismatch_count.sum()):
        issues.append("entry parity mismatch")
    selected = pd.read_csv(run / "selected_universe.csv") if (run / "selected_universe.csv").exists() else pd.DataFrame()
    if len(selected) != manifest.get("universe_count"): issues.append("selected universe count mismatch")
    return {"verification_status": "PASS" if not issues else "FAIL", "run_id": manifest.get("run_id"),
            "strategy_count": len(manifest.get("strategies", [])), "processing_units": len(summary),
            "expected_units": expected_units, "issues": issues}


def rebuild_registry(output_root: Path | str = DEFAULT_OUTPUT_ROOT) -> Path:
    root = _resolve(output_root); root.mkdir(parents=True, exist_ok=True); rows = []
    for path in sorted(root.glob("*/manifest.json")):
        manifest = json.loads(path.read_text(encoding="utf-8"))
        if manifest.get("contract") != CONTRACT: continue
        progress = manifest.get("progress", {})
        rows.append({"run_id": manifest.get("run_id"), "status": manifest.get("status"),
                     "strategy_count": len(manifest.get("strategies", [])), "universe_count": manifest.get("universe_count"),
                     "completed_units": progress.get("completed_units", 0), "expected_units": progress.get("expected_units", 0),
                     "run_path": str(path.parent.resolve())})
    pd.DataFrame(rows, columns=["run_id", "status", "strategy_count", "universe_count", "completed_units", "expected_units", "run_path"]).to_csv(root / "registry.csv", index=False)
    return root / "registry.csv"


def run_analysis(definition_path: Path | str, resume_run_id: str | None = None) -> Path:
    definition_path = _resolve(definition_path); definition = json.loads(definition_path.read_text(encoding="utf-8"))
    if definition.get("contract") != CONTRACT: raise ValueError(f"definition contract must be {CONTRACT}")
    registry_path = _resolve(definition["exit_registry"]); registry = _load_registry(registry_path)
    registry_by = {item["strategy"]: item for item in registry["strategies"]}
    strategies = list(dict.fromkeys(definition["strategies"])); missing = sorted(set(strategies) - set(registry_by))
    if missing: raise ValueError("strategies missing from registry: " + ", ".join(missing))
    r_multiples = tuple(float(value) for value in definition.get("r_multiples", [1, 2, 3]))
    if r_multiples != (1.0, 2.0, 3.0): raise ValueError("r_multiples must be exactly [1, 2, 3]")
    profile_path = _resolve(definition["atom_universe_profile"]); profile = json.loads(profile_path.read_text(encoding="utf-8")); snapshot = _resolve(profile["snapshot"])
    source_run = ROOT / "experiments/signal_atoms" / registry["source_run_id"]
    signal_path = source_run / "signals.parquet"
    output_root = _resolve(definition.get("output_root", DEFAULT_OUTPUT_ROOT)); output_root.mkdir(parents=True, exist_ok=True)
    code_paths = [Path(__file__), ROOT / "strategy_evaluation/atom_posthoc_v2_native.py",
                  ROOT / "src/trading_signals/vendor/external_price_strategies/strategies.py",
                  ROOT / "src/trading_signals/vendor/external_price_strategies/indicators.py",
                  ROOT / "tools/build_strategy_exit_registry.py", ROOT / "run_strategy_exit_posthoc.ps1"]
    inputs = [definition_path, registry_path, profile_path, snapshot / "manifest.json", snapshot / "prices.csv",
              snapshot / "sessions.csv", signal_path, source_run / "manifest.json", source_run / "external_strategy_definitions.json", *code_paths]
    input_hashes = {str(path.resolve()): file_hash(path.resolve()) for path in inputs}
    environment = {"python": sys.version, "platform": platform.platform(), "hostname": socket.gethostname(),
                   "numpy": np.__version__, "pandas": pd.__version__}
    if resume_run_id:
        run = output_root / resume_run_id; manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8")); run_id = resume_run_id
        if manifest.get("status") == "COMPLETED": raise ValueError("completed run cannot be resumed")
        if manifest.get("input_hashes") != input_hashes or manifest.get("environment") != environment:
            raise ValueError("resume input/code/environment mismatch")
    else:
        run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "_" + uuid.uuid4().hex[:12]
        run = output_root / run_id; run.mkdir(parents=True, exist_ok=False)
        manifest = {"contract": CONTRACT, "run_id": run_id, "status": "RUNNING", "created_at": _now(),
                    "definition_path": str(definition_path), "strategies": strategies, "r_multiples": list(r_multiples),
                    "universe_count": int(definition["universe_count"]), "input_hashes": input_hashes, "environment": environment,
                    "scope": "STORED_ENTRIES_STRATEGY_EXITS_POSTHOC_NOT_PORTFOLIO_NOT_OOS",
                    "progress": {"stage": "INITIALIZING", "completed_units": 0,
                                 "expected_units": len(strategies) * len(r_multiples), "current_strategy": None, "last_updated_at": _now()}}
    print(f"run_id={run_id}\noutput_path={run.resolve()}", flush=True)
    lock = run / "RUNNING.lock"
    if resume_run_id and lock.exists():
        try: os.kill(int(lock.read_text(encoding="ascii")), 0)
        except (ValueError, ProcessLookupError, PermissionError, OSError): lock.unlink(missing_ok=True)
        else: raise RuntimeError("run is already active")
    fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY); os.write(fd, str(os.getpid()).encode()); os.close(fd)
    checkpoints = run / "checkpoints"; checkpoints.mkdir(exist_ok=True); write_json(run / "manifest.json", manifest)
    tables = {name: [] for name in TABLES}; all_trades = []; candidate_defs = []; parity_rows = []
    try:
        manifest["progress"].update(stage="LOADING_INPUTS", last_updated_at=_now()); write_json(run / "manifest.json", manifest)
        all_prices = pd.read_csv(snapshot / "prices.csv", usecols=["ticker", "date", "split_adj_open", "split_adj_high", "split_adj_low", "split_adj_close", "volume"])
        all_prices["date"] = pd.to_datetime(all_prices.date); all_prices = all_prices[all_prices.date <= pd.Timestamp(definition["end_date"])]
        available = sorted(set(all_prices.ticker) - {"SPY"}); selected_tickers = select_universe(available, int(definition["universe_count"]), int(definition["universe_seed"]))
        pd.DataFrame({"ticker": selected_tickers, "selection_method": "SHA256_SEED_ORDER", "seed": int(definition["universe_seed"])}).to_csv(run / "selected_universe.csv", index=False)
        history = all_prices[all_prices.ticker.isin(selected_tickers)].copy()
        base_prices, context, _, sessions = _load_context(snapshot, definition)
        benchmark_prices = base_prices[base_prices.ticker.isin([*selected_tickers, "SPY"])].copy()
        common_features = [item["feature"] for item in _feature_specs()]
        component_atoms = {atom for strategy in strategies for atom in registry_by[strategy]["component_atoms"]}
        native = external_native_panel(history, component_atoms)
        rename = {column: f"native_raw__{column}" for column in native.columns if column not in {"ticker", "date"} and not column.startswith("external_component__")}
        rename.update({column: f"native__{column}" for column in native.columns if column.startswith("external_component__")})
        native = native.rename(columns=rename)
        # Component atoms are states, not continuous magnitudes.  Keeping them
        # categorical prevents numeric quantiles from inventing proxy thresholds.
        for column in [name for name in native if name.startswith("native__external_component__")]:
            native[column] = native[column].map({True: "TRUE", False: "FALSE"}).astype("object")
        entry_frames = []
        for strategy in strategies:
            atom = registry_by[strategy]["entry_atom"]
            frame = pd.read_parquet(signal_path, columns=["ticker", "date", "atom", "score"], filters=[("atom", "==", atom)])
            frame["date"] = pd.to_datetime(frame.date); frame = frame[frame.ticker.isin(selected_tickers) & frame.date.between(pd.Timestamp(definition["start_date"]), pd.Timestamp(definition["end_date"]))]
            frame["strategy"] = strategy; entry_frames.append(frame.drop(columns="atom"))
        stored_entries = pd.concat(entry_frames, ignore_index=True) if entry_frames else pd.DataFrame()
        for position, strategy in enumerate(strategies, 1):
            key = sha256(strategy.encode()).hexdigest()[:12]; checkpoint = checkpoints / f"{key}.json"; rows_path = checkpoints / f"{key}.rows.json"; trades_path = checkpoints / f"{key}.trades.parquet"
            if checkpoint.exists() and json.loads(checkpoint.read_text(encoding="utf-8")).get("status") == "COMPLETED":
                payload = json.loads(rows_path.read_text(encoding="utf-8")); [tables[name].extend(rows) for name, rows in payload["tables"].items()]
                candidate_defs.extend(payload["candidate_definitions"]); parity_rows.append(payload["parity"]); all_trades.append(pd.read_parquet(trades_path)); continue
            manifest["progress"].update(stage="ANALYZING", current_strategy=strategy, last_updated_at=_now()); write_json(run / "manifest.json", manifest)
            print(f"[{position}/{len(strategies)}] {strategy}", flush=True)
            unit = {name: [] for name in TABLES}; unit_defs = []; strategy_trades = []; recomputed_keys = []
            try:
                function_name = registry_by[strategy]["signal_function"]; function = source_strategies.SINGLE_NAME[function_name]
                source_entries = stored_entries[stored_entries.strategy.eq(strategy)]
                for ticker in selected_tickers:
                    ticker_prices = history[history.ticker.eq(ticker)].sort_values("date")
                    if ticker_prices.empty: continue
                    price = _standard_price_frame(ticker_prices); signal = function(price)
                    valid_signal = signal.index.to_series().between(pd.Timestamp(definition["start_date"]), pd.Timestamp(definition["end_date"])) & signal.entry.eq(1)
                    recomputed_keys.extend((ticker, pd.Timestamp(day)) for day in signal.index[valid_signal])
                    ticker_entries = source_entries[source_entries.ticker.eq(ticker)].date.tolist()
                    for r_multiple in r_multiples:
                        simulated = simulate_ticker(price, signal, ticker_entries, strategy, r_multiple, registry_by[strategy]["max_holding_sessions"])
                        if len(simulated): simulated.insert(0, "ticker", ticker); strategy_trades.append(simulated)
                stored_keys = set(zip(source_entries.ticker.astype(str), pd.to_datetime(source_entries.date)))
                recomputed_set = set(recomputed_keys); mismatch = len(stored_keys ^ recomputed_set)
                parity = {"strategy": strategy, "stored_entry_count": len(stored_keys), "recomputed_entry_count": len(recomputed_set), "mismatch_count": mismatch}
                if mismatch: raise RuntimeError(f"{strategy}: stored/recomputed entry mismatch {mismatch}")
                trade_frame = pd.concat(strategy_trades, ignore_index=True) if strategy_trades else pd.DataFrame()
                trade_frame = _attach_benchmarks(trade_frame, benchmark_prices, selected_tickers)
                # V1's time-fold model contract purges observations by outcome
                # availability.  For strategy exits that availability is the exit
                # session itself (open-at-end rows never enter the model).
                trade_frame["target_date"] = pd.to_datetime(trade_frame.get("exit_date"), errors="coerce")
                trade_frame = trade_frame.merge(source_entries[["ticker", "date", "score"]], on=["ticker", "date"], how="left", validate="many_to_one")
                trade_frame = trade_frame.merge(context, on=["ticker", "date"], how="left", validate="many_to_one").merge(native, on=["ticker", "date"], how="left", validate="many_to_one")
                raw_names = [f"native_raw__{name}" for name in EXTERNAL_FEATURES_BY_STRATEGY[strategy]]
                component_names = [f"native__{name}" for name in registry_by[strategy]["component_atoms"]]
                native_features = ["score", *raw_names, *component_names]
                features = list(dict.fromkeys([*common_features, *native_features])); features = [name for name in features if name in trade_frame]
                for feature in native_features:
                    if feature in trade_frame:
                        unit["feature_lineage.csv"].append({"strategy": strategy, "feature": feature,
                            "source": "STORED_ENTRY_SIGNAL" if feature == "score" else "RECOMPUTED_SOURCE_INDICATOR_OR_COMPONENT",
                            "available_at": "SIGNAL_DAY_CLOSE", "causal": True})
                for r_multiple in r_multiples:
                    rows = trade_frame[trade_frame.r_multiple.eq(r_multiple)].copy(); completed = rows[rows.status.eq("COMPLETED") & rows.raw_return.notna()].copy()
                    active = [feature for feature in features if completed[feature].notna().any()]
                    for feature in active:
                        if pd.api.types.is_numeric_dtype(completed[feature]): completed[feature] = pd.to_numeric(completed[feature], errors="coerce").replace([np.inf, -np.inf], np.nan)
                    metrics = _metrics(completed.raw_return)
                    summary = {"strategy": strategy, "r_multiple": r_multiple, "entry_count": int(len(rows)),
                               "completed_count": int(len(completed)), "open_at_end_count": int(rows.status.eq("OPEN_AT_END").sum()),
                               "invalid_stop_count": int(rows.status.eq("INVALID_STOP").sum()),
                               "mean_holding_sessions": _safe_number(completed.holding_sessions.mean()),
                               "mean_mae": _safe_number(completed.mae.mean()), "mean_mfe": _safe_number(completed.mfe.mean()),
                               "mean_spy_excess_return": _safe_number(completed.spy_excess_return.mean()),
                               "mean_universe_excess_return": _safe_number(completed.universe_excess_return.mean()), **metrics}
                    unit["summary.csv"].append(summary)
                    for issue, count in rows.status.value_counts(dropna=False).items(): unit["data_quality.csv"].append({"strategy": strategy, "r_multiple": r_multiple, "issue": str(issue), "count": int(count)})
                    minimum = max(int(definition["minimum_candidate_count"]), math.ceil(len(completed) * float(definition["minimum_candidate_fraction"])))
                    if len(completed) < 2:
                        unit["model_diagnostics.csv"].append({"strategy": strategy, "r_multiple": r_multiple, "model": "all", "status": "INSUFFICIENT_COMPLETED_TRADES"})
                        candidate = {"strategy": strategy, "r_multiple": r_multiple, "selection_status": "INSUFFICIENT_COMPLETED_TRADES", "original_count": len(completed), "candidate_count": 0}
                    else:
                        diag, importance = _models(completed, active, int(r_multiple), int(definition["seed"]), int(definition["model_max_rows"]))
                        for row in diag: unit["model_diagnostics.csv"].append({"strategy": strategy, "r_multiple": r_multiple, **row})
                        for row in importance: unit["feature_importance.csv"].append({"strategy": strategy, "r_multiple": r_multiple, **row})
                        ranked = pd.DataFrame(importance).groupby("feature").importance.mean().sort_values(ascending=False).head(5).index.tolist() if importance else []
                        informative_native = [name for name in native_features if name in active and completed[name].nunique(dropna=True) > 1]
                        search = [name for name in dict.fromkeys([*informative_native, *ranked]) if name in active]
                        audit, winner, selection = _rule_search(completed, search, "SPARSE_EVENT", minimum, int(definition["maximum_rules_per_unit"]))
                        for row in audit: unit["rule_search_audit.csv"].append({"strategy": strategy, "r_multiple": r_multiple, **_serialise_rule(row)})
                        _, fold_rows = _date_folds(completed, max(1, int(round(r_multiple))))
                        for row in fold_rows: unit["fold_assignments.csv"].append({"strategy": strategy, "r_multiple": r_multiple, **row})
                        selected_count = winner["count"] if winner else 0
                        candidate = {"strategy": strategy, "r_multiple": r_multiple, "selection_status": selection,
                                     "rule_id": winner["rule_id"] if winner else None,
                                     "predicate": json.dumps(winner["predicates"], ensure_ascii=False, sort_keys=True) if winner else None,
                                     "original_count": len(completed), "candidate_count": selected_count,
                                     "baseline_mean_return": _safe_number(completed.raw_return.mean()),
                                     "candidate_mean_return": winner["mean_return"] if winner else None,
                                     "improvement": winner["improvement"] if winner else None,
                                     "feature_source": "V1_MARKET_CONTROLS_PLUS_V2_NATIVE_FORCED_UNION"}
                        if winner: unit_defs.append({"strategy": strategy, "r_multiple": r_multiple, "predicates": winner["predicates"], "native_features": native_features})
                    unit["candidate_rules.csv"].append(candidate)
                trade_frame.to_parquet(trades_path, index=False)
                payload = {"tables": unit, "candidate_definitions": unit_defs, "parity": parity}; write_json(rows_path, payload)
                write_json(checkpoint, {"status": "COMPLETED", "finished_at": _now(), "rows_sha256": file_hash(rows_path), "trades_sha256": file_hash(trades_path)})
                for name, rows in unit.items(): tables[name].extend(rows)
                candidate_defs.extend(unit_defs); parity_rows.append(parity); all_trades.append(trade_frame)
                manifest["progress"]["completed_units"] += len(r_multiples); manifest["progress"]["last_updated_at"] = _now(); write_json(run / "manifest.json", manifest)
            except Exception as exc:
                write_json(checkpoint, {"status": "ERROR", "finished_at": _now(), "error": f"{type(exc).__name__}: {exc}", "traceback": traceback.format_exc()}); raise
        for name, rows in tables.items(): pd.DataFrame(rows).to_csv(run / name, index=False)
        trades = pd.concat(all_trades, ignore_index=True) if all_trades else pd.DataFrame(); trades.to_parquet(run / "trades.parquet", index=False)
        pd.DataFrame(parity_rows).to_csv(run / "entry_parity.csv", index=False)
        pd.DataFrame(registry["strategies"])[pd.DataFrame(registry["strategies"]).strategy.isin(strategies)].to_csv(run / "exit_registry.csv", index=False)
        write_json(run / "exit_registry.json", {"contract": registry["contract"], "strategies": [registry_by[name] for name in strategies]})
        pd.DataFrame(registry["resolved_assumptions"]).assign(strategies=lambda x: x.strategies.map(lambda value: json.dumps(value, ensure_ascii=False))).to_csv(run / "ambiguities.csv", index=False)
        write_json(run / "candidate_definitions.json", {"contract": CONTRACT, "candidates": candidate_defs})
        summary = pd.DataFrame(tables["summary.csv"]); candidates = pd.DataFrame(tables["candidate_rules.csv"]); _report(run, manifest, summary, candidates)
        manifest["status"] = "COMPLETED"; manifest["finished_at"] = _now(); manifest["progress"].update(stage="COMPLETED", current_strategy=None, last_updated_at=_now())
        manifest["output_hashes"] = {name: file_hash(run / name) for name in REQUIRED if name != "manifest.json"}; write_json(run / "manifest.json", manifest)
    except BaseException as exc:
        manifest["status"] = "FAILED"; manifest["finished_at"] = _now(); manifest["error"] = f"{type(exc).__name__}: {exc}"; manifest["progress"].update(stage="FAILED", last_updated_at=_now()); write_json(run / "manifest.json", manifest); raise
    finally:
        lock.unlink(missing_ok=True); rebuild_registry(output_root)
    return run


def main() -> None:
    parser = argparse.ArgumentParser(description="Stored-entry strategy-specific exit post-hoc")
    parser.add_argument("--definition", type=Path); parser.add_argument("--resume")
    parser.add_argument("--status-run", type=Path); parser.add_argument("--verify-run", type=Path)
    parser.add_argument("--rebuild-registry", action="store_true")
    args = parser.parse_args(); actions = sum(bool(value) for value in (args.definition, args.status_run, args.verify_run, args.rebuild_registry))
    if actions != 1: parser.error("exactly one action is required")
    if args.status_run: print(json.dumps(status_run(args.status_run), ensure_ascii=False, indent=2))
    elif args.verify_run:
        result = verify_run(args.verify_run); print(json.dumps(result, ensure_ascii=False, indent=2)); raise SystemExit(0 if result["verification_status"] in {"PASS", "NOT_READY"} else 2)
    elif args.rebuild_registry: print(rebuild_registry())
    else: print(run_analysis(args.definition, args.resume))


if __name__ == "__main__": main()
