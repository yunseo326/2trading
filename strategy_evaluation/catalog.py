"""Reference legacy evidence without rewriting, relabeling or fabricating old runs."""
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import json
import zipfile
import pandas as pd
from .storage import ROOT, file_hash, write_json


def build_legacy_catalog(root=ROOT):
    root = Path(root)
    history, experiments = root / "history", root / "experiments"
    history.mkdir(exist_ok=True)
    experiments.mkdir(exist_ok=True)
    sources = sorted(root.glob("*.py"))
    for package in ("strategy", "events", "features"):
        sources.extend(sorted((root / package).glob("*.py")))
    hashes = {p.relative_to(root).as_posix(): file_hash(p) for p in sources}
    digest = sha256(json.dumps(hashes, sort_keys=True).encode()).hexdigest()[:16]
    archive = history / f"legacy_sources_{digest}.zip"
    if not archive.exists():
        with zipfile.ZipFile(archive, "x", compression=zipfile.ZIP_DEFLATED) as z:
            for rel in hashes:
                z.write(root / rel, rel)
        write_json(history / f"legacy_sources_{digest}.json", dict(files=hashes, archive=archive.name,
            captured_at=datetime.now(timezone.utc).isoformat(),
            note="Source preservation only; requires original root paths, inputs and dependencies to replay. Not Core v6."))
    file_rows = []
    operational = {"daily_one_click.py", "build_daily_best5_dashboard.py", "build_best5_aug28_holdings.py",
                   "backtest_top5_channel_combinations.py", "portfolio_backtest.py"}
    common = {"config.py", "data_fetch.py", "universe.py", "analysis_common.py", "fetch_daily_prices.py", "report_design.py"}
    for p in sources:
        role = "LEGACY_RESEARCH_OR_REPLAY"
        if p.name in operational:
            role = "LEGACY_OPERATIONAL_DEPENDENCY"
        elif p.name in common or p.parent.name in {"strategy", "events", "features"}:
            role = "SHARED_OR_STRATEGY_MODULE"
        elif p.name.startswith("build_"):
            role = "LEGACY_BUILDER_REVIEW_DEPENDENCIES_BEFORE_MOVE"
        file_rows.append(dict(path=p.relative_to(root).as_posix(), role=role,
                              sha256=hashes[p.relative_to(root).as_posix()], archive=archive.name))
    pd.DataFrame(file_rows).to_csv(history / "source_inventory.csv", index=False)
    tables = [root / "results" / "expanded_strategy_results_2026-09-13.csv"]
    tables += sorted((root / "incoming_experiments").glob("*/strategy_results.csv"))
    rows = []
    for path in tables:
        if not path.exists():
            continue
        digest = file_hash(path)
        table = pd.read_csv(path, keep_default_na=False)
        for idx, row in table.iterrows():
            version = row.get("canonical_version") or row.get("version", "")
            identity = {k: row.get(k, "") for k in ("source_project", "source_family", "strategy_code", "strategy_name", "market")}
            identity.update(version=version)
            signature = sha256((str(path.relative_to(root)) + str(idx) + digest).encode()).hexdigest()[:24]
            ledger = path.parent / "actual_trade_records.csv" if path.parent.parent.name == "incoming_experiments" else root / "results" / "expanded_actual_trade_records_2026-09-13.csv"
            signal_path = path.parent / "rejected_signals.csv"
            rows.append(dict(**identity, legacy_record_id=signature, research_status="LEGACY_IMPORTED_NOT_CORE_V6",
                summary_path=str(path.resolve()), summary_row_1based=idx + 2, summary_sha256=digest,
                selected_ledger_path=str(ledger.resolve()) if ledger.exists() else "",
                ledger_filter=json.dumps(identity, ensure_ascii=False),
                ledger_mapping_status="FILTER_REQUIRED_CHECK_EQUIVALENT_VERSIONS",
                signal_evidence_path=str(signal_path.resolve()) if signal_path.exists() else "",
                signal_evidence_scope="UNSELECTED_CANDIDATES_ONLY" if signal_path.exists() else "NOT_LINKED",
                source_file_reported=row.get("source_file", ""),
                experiment_executed_at="", hypothesis="NOT_RECORDED_BEFORE_RUN",
                observed_start=row.get("start_date") or row.get("first_signal_date", ""),
                observed_end=row.get("end_date") or row.get("last_exit_date", ""),
                trade_count=row.get("trade_count") or row.get("trades", ""),
                mean_trade_return=row.get("mean_trade_return", ""),
                median_trade_return=row.get("median_trade_return", ""),
                combination_or_policy=version,
                source_note=row.get("source_note") or row.get("result_note", "")))
    missing_path = root / "results" / "not_included_strategy_inventory_2026-09-13.csv"
    if missing_path.exists():
        missing = pd.read_csv(missing_path, keep_default_na=False)
        digest = file_hash(missing_path)
        for idx, row in missing.iterrows():
            rows.append(dict(legacy_record_id=f"unexecuted_{digest[:12]}_{idx}",
                strategy_name=row.get("canonical_strategy", ""), version=row.get("versions_or_variants", ""),
                source_project=row.get("source_projects", ""),
                research_status=row.get("test_status", "UNKNOWN"), summary_path=str(missing_path.resolve()),
                summary_row_1based=idx + 2, summary_sha256=digest, experiment_executed_at="",
                hypothesis="NOT_RECORDED_BEFORE_RUN", source_note=row.get("why_not_in_results", ""),
                selected_ledger_path="", ledger_mapping_status="NO_VERIFIED_SELECTED_LEDGER"))
    pd.DataFrame(rows).to_csv(experiments / "legacy_catalog.csv", index=False)
    evidence = []
    for base in ("results", "incoming_experiments"):
        for p in sorted((root / base).rglob("*")):
            if p.is_file() and p.suffix in {".csv", ".parquet", ".json", ".md"}:
                evidence.append(dict(path=str(p.resolve()), bytes=p.stat().st_size,
                    role="LEGACY_EVIDENCE", name=p.name,
                    modified_at=datetime.fromtimestamp(p.stat().st_mtime, timezone.utc).isoformat(),
                    modified_at_is_execution_time=False))
    pd.DataFrame(evidence).to_csv(experiments / "legacy_evidence_index.csv", index=False)
    ledgers = [root / "results" / "expanded_actual_trade_records_2026-09-13.csv"]
    ledgers += sorted((root / "incoming_experiments").glob("*/actual_trade_records.csv"))
    ledger_groups = []
    for path in ledgers:
        if not path.exists():
            continue
        keys = ["source_project", "source_family", "strategy_code", "strategy_name", "version"]
        frame = pd.read_csv(path, usecols=lambda c: c in keys + ["signal_date", "entry_date", "exit_date"], keep_default_na=False)
        digest = file_hash(path)
        for key, group in frame.groupby(keys, dropna=False):
            ledger_groups.append(dict(zip(keys, key)) | dict(ledger_path=str(path.resolve()),
                ledger_sha256=digest, rows=len(group), first_entry_date=group.entry_date.min(),
                last_exit_date=group.exit_date.max(), execution_basis="LEGACY_NOT_CORE_V6"))
    pd.DataFrame(ledger_groups).to_csv(experiments / "legacy_ledger_index.csv", index=False)
    return dict(source_files=len(file_rows), legacy_catalog_rows=len(rows), evidence_files=len(evidence),
                ledger_groups=len(ledger_groups), archive=str(archive))
