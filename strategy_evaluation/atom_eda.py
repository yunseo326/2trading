"""Versioned exploratory analysis for atoms in the canonical Core bundle."""
from __future__ import annotations

from datetime import datetime, timezone
from hashlib import sha256
from html import escape
from pathlib import Path
import json
import uuid

import numpy as np
import pandas as pd

from .storage import file_hash, write_json


ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CATALOG = ROOT / "experiments/signal_atoms/20260918T174625_core_universe_bundle/atom_catalog.json"
DEFAULT_PROFILE = ROOT / "experiments/profiles/atom_universe_v1.json"
DEFAULT_OUTPUT_ROOT = ROOT / "experiments/atom_eda_runs"
SPARSE_KIND = "SPARSE_EVENT_OR_SELECTION"


def _resolve(path: Path | str) -> Path:
    path = Path(path)
    return path.resolve() if path.is_absolute() else (ROOT / path).resolve()


def _safe_number(value):
    if pd.isna(value) or np.isinf(value):
        return None
    return float(value)


def _load_catalog(path: Path) -> list[dict]:
    catalog = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(catalog, list):
        raise ValueError("atom_catalog.json must contain a list")
    return catalog


def rebuild_atom_eda_registry(output_root: Path | str = DEFAULT_OUTPUT_ROOT) -> Path:
    """Rebuild the searchable index from immutable EDA manifests."""
    output_root = _resolve(output_root)
    output_root.mkdir(parents=True, exist_ok=True)
    rows = []
    for manifest_path in sorted(output_root.glob("*/manifest.json")):
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        if manifest.get("eda_contract") != "ATOM_EDA_V1":
            continue
        rows.append({
            "run_id": manifest.get("run_id"),
            "status": manifest.get("status"),
            "created_at": manifest.get("created_at"),
            "finished_at": manifest.get("finished_at"),
            "atom_count": len(manifest.get("requested_atoms", [])),
            "requested_atoms": json.dumps(manifest.get("requested_atoms", []), ensure_ascii=False),
            "horizons_sessions": json.dumps(manifest.get("horizons_sessions", [])),
            "snapshot_manifest_sha256": manifest.get("snapshot_manifest_sha256"),
            "catalog_sha256": manifest.get("catalog_sha256"),
            "profile_sha256": manifest.get("profile_sha256"),
            "run_path": str(manifest_path.parent.resolve()),
        })
    columns = ["run_id", "status", "created_at", "finished_at", "atom_count", "requested_atoms",
               "horizons_sessions", "snapshot_manifest_sha256", "catalog_sha256", "profile_sha256", "run_path"]
    temporary = output_root / ".registry.tmp.csv"
    pd.DataFrame(rows, columns=columns).to_csv(temporary, index=False)
    temporary.replace(output_root / "registry.csv")
    return output_root / "registry.csv"


def catalog_selectors(catalog: list[dict]) -> list[str]:
    counts = pd.Series([item["id"] for item in catalog]).value_counts().to_dict()
    return [item["id"] if counts[item["id"]] == 1 else f'{item["id"]}@{item["storage"]}' for item in catalog]


def _select_entries(catalog: list[dict], requested: list[str]) -> list[tuple[str, dict]]:
    selectors = catalog_selectors(catalog)
    exact = dict(zip(selectors, catalog))
    by_id: dict[str, list[tuple[str, dict]]] = {}
    for selector, entry in zip(selectors, catalog):
        by_id.setdefault(entry["id"], []).append((selector, entry))
    selected = []
    for item in requested:
        if item in exact:
            selected.append((item, exact[item]))
        elif item in by_id and len(by_id[item]) > 1:
            choices = [selector for selector, _ in by_id[item]]
            raise ValueError(f"Ambiguous atom ID {item!r}; choose one of {choices}")
        else:
            raise ValueError(f"Unknown atom ID or selector: {item}")
    return list(dict((selector, entry) for selector, entry in selected).items())


def _load_prices_and_sessions(snapshot: Path, profile: dict, horizons: tuple[int, ...]):
    price_path = snapshot / "prices.csv"
    session_path = snapshot / "sessions.csv"
    prices = pd.read_csv(price_path, usecols=["ticker", "date", "split_adj_close"])
    prices["date"] = pd.to_datetime(prices["date"])
    prices = prices[
        prices.date.between(pd.Timestamp(profile["start_date"]), pd.Timestamp(profile["end_date"]))
    ].copy()
    if prices.duplicated(["ticker", "date"]).any():
        raise ValueError("Snapshot prices contain duplicate ticker/date keys")
    prices = prices.set_index(["ticker", "date"])["split_adj_close"].sort_index()

    sessions = pd.read_csv(session_path, usecols=["date"])
    session_dates = pd.DatetimeIndex(pd.to_datetime(sessions["date"]).drop_duplicates().sort_values())
    session_dates = session_dates[
        (session_dates >= pd.Timestamp(profile["start_date"]))
        & (session_dates <= pd.Timestamp(profile["end_date"]))
    ]
    targets = {}
    for horizon in horizons:
        shifted = pd.Series(session_dates, index=session_dates).shift(-horizon)
        targets[horizon] = shifted
    return prices, targets, price_path, session_path


def _read_atom(entry: dict, atom_root: Path) -> tuple[pd.DataFrame, Path]:
    source = atom_root / entry["run_id"] / entry["storage"]
    if not source.exists():
        raise FileNotFoundError(source)
    atom_id = entry["id"]
    if entry.get("kind") == SPARSE_KIND:
        columns = ["ticker", "date", "atom", "score"]
        frame = pd.read_parquet(source, columns=columns, filters=[("atom", "==", atom_id)])
        frame = frame.drop(columns="atom")
        frame["value"] = True
    else:
        frame = pd.read_parquet(source, columns=["ticker", "date", atom_id]).rename(columns={atom_id: "value"})
    frame["ticker"] = frame["ticker"].astype(str)
    frame["date"] = pd.to_datetime(frame["date"])
    return frame, source


def _event_rows(frame: pd.DataFrame, kind: str) -> pd.DataFrame:
    if kind == SPARSE_KIND:
        return frame.copy()
    if kind == "bool":
        return frame[frame.value.fillna(False).astype(bool)].copy()
    return frame[frame.value.notna()].copy()


def _attach_forward_returns(
    observations: pd.DataFrame,
    prices: pd.Series,
    targets: dict[int, pd.Series],
) -> pd.DataFrame:
    out = observations.copy()
    key = pd.MultiIndex.from_arrays([out.ticker, out.date])
    out["entry_close"] = prices.reindex(key).to_numpy()
    for horizon, mapping in targets.items():
        target_dates = out.date.map(mapping)
        target_key = pd.MultiIndex.from_arrays([out.ticker, target_dates])
        future = prices.reindex(target_key).to_numpy()
        out[f"forward_return_{horizon}"] = future / out.entry_close - 1.0
    return out


def _numeric_segments(values: pd.Series) -> pd.Series:
    ranked = values.rank(method="first")
    buckets = min(10, int(values.notna().sum()))
    if buckets < 2:
        return pd.Series("ALL", index=values.index, dtype="object")
    labels = [f"Q{i:02d}" for i in range(1, buckets + 1)]
    return pd.qcut(ranked, q=buckets, labels=labels).astype("object")


def _segments(frame: pd.DataFrame, kind: str) -> pd.Series:
    if kind in {SPARSE_KIND, "bool"}:
        return pd.Series("ACTIVE_EVENT", index=frame.index, dtype="object")
    if kind in {"double", "float", "float64", "int8", "int16", "int32", "int64"}:
        return _numeric_segments(pd.to_numeric(frame.value, errors="coerce"))
    text = frame.value.astype("string").fillna("<NULL>")
    top = set(text.value_counts().head(20).index)
    return text.where(text.isin(top), "<OTHER>").astype("object")


def _summary(atom_id: str, entry: dict, frame: pd.DataFrame, events: pd.DataFrame) -> dict:
    values = frame.value
    duplicate_count = int(frame.duplicated(["ticker", "date"]).sum())
    result = {
        "atom": atom_id,
        "family": entry["family"],
        "kind": entry.get("kind"),
        "storage": entry["storage"],
        "run_id": entry["run_id"],
        "row_count": int(len(frame)),
        "non_null_count": int(values.notna().sum()),
        "null_rate": _safe_number(values.isna().mean()) if len(frame) else None,
        "active_or_observed_count": int(len(events)),
        "ticker_count": int(events.ticker.nunique()),
        "active_date_count": int(events.date.nunique()),
        "first_date": events.date.min().date().isoformat() if len(events) else None,
        "last_date": events.date.max().date().isoformat() if len(events) else None,
        "duplicate_ticker_date_count": duplicate_count,
        "unique_value_count": int(values.nunique(dropna=True)),
        "true_rate": None,
    }
    if entry.get("kind") == "bool" and len(frame):
        result["true_rate"] = _safe_number(values.fillna(False).astype(bool).mean())
    return result


def _distribution(atom_id: str, entry: dict, frame: pd.DataFrame) -> list[dict]:
    kind = entry.get("kind")
    values = frame.value.dropna()
    rows = []
    if kind == SPARSE_KIND:
        scores = pd.to_numeric(frame.get("score"), errors="coerce").dropna()
        for label, value in scores.quantile([0, .01, .05, .25, .5, .75, .95, .99, 1]).items():
            rows.append({"atom": atom_id, "measure": "score_quantile", "level": str(label), "count": len(scores), "value": _safe_number(value)})
    elif kind in {"double", "float", "float64", "int8", "int16", "int32", "int64"}:
        numeric = pd.to_numeric(values, errors="coerce").dropna()
        for label, value in numeric.quantile([0, .01, .05, .25, .5, .75, .95, .99, 1]).items():
            rows.append({"atom": atom_id, "measure": "value_quantile", "level": str(label), "count": len(numeric), "value": _safe_number(value)})
    else:
        counts = values.astype("string").value_counts(dropna=False).head(50)
        for level, count in counts.items():
            rows.append({"atom": atom_id, "measure": "value_count", "level": str(level), "count": int(count), "value": _safe_number(count / len(frame))})
    return rows


def _yearly(atom_id: str, events: pd.DataFrame) -> list[dict]:
    if events.empty:
        return []
    work = events.assign(year=events.date.dt.year)
    grouped = work.groupby("year", sort=True)
    return [{"atom": atom_id, "year": int(year), "count": int(len(group)),
             "ticker_count": int(group.ticker.nunique()), "active_date_count": int(group.date.nunique())}
            for year, group in grouped]


def _concentration(atom_id: str, events: pd.DataFrame) -> tuple[list[dict], dict]:
    counts = events.ticker.value_counts()
    total = int(counts.sum())
    rows = [{"atom": atom_id, "rank": rank, "ticker": ticker, "count": int(count),
             "share": _safe_number(count / total) if total else None}
            for rank, (ticker, count) in enumerate(counts.head(20).items(), 1)]
    shares = counts / total if total else counts.astype(float)
    stats = {"atom": atom_id, "top_1_ticker_share": _safe_number(shares.head(1).sum()) if total else None,
             "top_10_ticker_share": _safe_number(shares.head(10).sum()) if total else None,
             "ticker_hhi": _safe_number((shares ** 2).sum()) if total else None}
    return rows, stats


def _forward_stats(atom_id: str, frame: pd.DataFrame, horizons: tuple[int, ...]) -> list[dict]:
    rows = []
    for segment, group in frame.groupby("segment", dropna=False, sort=True):
        for horizon in horizons:
            values = group[f"forward_return_{horizon}"].dropna()
            rows.append({
                "atom": atom_id,
                "segment": str(segment),
                "horizon_sessions": horizon,
                "count": int(len(values)),
                "missing_count": int(group[f"forward_return_{horizon}"].isna().sum()),
                "mean_return": _safe_number(values.mean()) if len(values) else None,
                "median_return": _safe_number(values.median()) if len(values) else None,
                "positive_rate": _safe_number(values.gt(0).mean()) if len(values) else None,
                "p10_return": _safe_number(values.quantile(.10)) if len(values) else None,
                "p90_return": _safe_number(values.quantile(.90)) if len(values) else None,
            })
    return rows


def _write_report(output: Path, summaries: pd.DataFrame, forward: pd.DataFrame, manifest: dict):
    summary_html = summaries.fillna("N/A").to_html(index=False, escape=True)
    preview_cols = ["atom", "segment", "horizon_sessions", "count", "mean_return", "median_return", "positive_rate"]
    forward_html = forward[preview_cols].fillna("N/A").to_html(index=False, escape=True)
    atom_names = ", ".join(escape(item) for item in manifest["requested_atoms"])
    (output / "analysis_report.html").write_text(
        "<!doctype html><html lang='ko'><meta charset='utf-8'><title>Atom EDA</title>"
        "<style>body{font:15px sans-serif;max-width:1400px;margin:32px auto;padding:20px}"
        "table{border-collapse:collapse;font-size:13px}th,td{padding:6px;border-bottom:1px solid #ddd;text-align:right}"
        "th:first-child,td:first-child{text-align:left}.warn{background:#fff4d6;padding:14px}</style>"
        f"<h1>Atom EDA</h1><p>{atom_names}</p>"
        "<div class='warn'><b>탐색 통계:</b> 선행수익률은 신호일 split-adjusted 종가부터 고정 시장 세션 뒤 종가까지의 단순 수익률입니다. "
        "비용·포지션 한도·랭킹·중복 사건 제거가 없으므로 전략 성과나 독립 OOS 결과가 아닙니다. 현재 구성종목의 과거 재생에는 생존편향이 있습니다.</div>"
        f"<h2>커버리지</h2>{summary_html}<h2>선행수익률</h2>{forward_html}"
        "<p>정밀 원본: <a href='summary.csv'>summary.csv</a> · <a href='forward_returns.csv'>forward_returns.csv</a> · "
        "<a href='yearly.csv'>yearly.csv</a> · <a href='distributions.csv'>distributions.csv</a> · "
        "<a href='ticker_concentration.csv'>ticker_concentration.csv</a> · <a href='manifest.json'>manifest.json</a></p></html>",
        encoding="utf-8",
    )


def run_atom_eda(
    atom_ids: list[str],
    *,
    catalog_path: Path | str = DEFAULT_CATALOG,
    profile_path: Path | str = DEFAULT_PROFILE,
    output_root: Path | str = DEFAULT_OUTPUT_ROOT,
    horizons: tuple[int, ...] = (1, 5, 20),
    atom_root: Path | str | None = None,
) -> Path:
    catalog_path, profile_path, output_root = map(_resolve, (catalog_path, profile_path, output_root))
    atom_root = _resolve(atom_root or ROOT / "experiments/signal_atoms")
    horizons = tuple(sorted(set(int(item) for item in horizons)))
    if not atom_ids or any(item <= 0 for item in horizons):
        raise ValueError("Provide at least one atom and positive forward-return horizons")
    catalog = _load_catalog(catalog_path)
    atom_ids = list(dict.fromkeys(atom_ids))
    selected_entries = _select_entries(catalog, atom_ids)
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    snapshot = _resolve(profile["snapshot"])
    actual_manifest_hash = file_hash(snapshot / "manifest.json")
    if actual_manifest_hash != profile["snapshot_manifest_sha256"]:
        raise ValueError("Snapshot manifest hash does not match the atom-universe profile")

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "_" + uuid.uuid4().hex[:12]
    output = output_root / run_id
    output.mkdir(parents=True, exist_ok=False)
    manifest = {
        "eda_contract": "ATOM_EDA_V1",
        "run_id": run_id,
        "status": "RUNNING",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "requested_atoms": atom_ids,
        "horizons_sessions": list(horizons),
        "catalog_path": str(catalog_path),
        "catalog_sha256": file_hash(catalog_path),
        "profile_path": str(profile_path),
        "profile_sha256": file_hash(profile_path),
        "snapshot_path": str(snapshot),
        "snapshot_manifest_sha256": actual_manifest_hash,
        "scope": "DESCRIPTIVE_EDA_AND_OVERLAPPING_FORWARD_RETURNS_NOT_A_BACKTEST",
        "return_unit": "fraction",
        "price_basis": "SPLIT_ADJUSTED_CLOSE_NO_DIVIDENDS",
        "survivorship_bias": profile.get("survivorship_bias"),
        "analysis_code": {
            "strategy_evaluation/atom_eda.py": file_hash(Path(__file__)),
            "strategy_evaluation/__main__.py": file_hash(Path(__file__).with_name("__main__.py")),
        },
    }
    write_json(output / "manifest.json", manifest)
    try:
        prices, targets, price_path, session_path = _load_prices_and_sessions(snapshot, profile, horizons)
        manifest["snapshot_inputs"] = {
            "prices.csv": file_hash(price_path),
            "sessions.csv": file_hash(session_path),
        }
        summaries, distributions, yearly, concentrations, forward_rows = [], [], [], [], []
        concentration_stats, sources = [], []
        source_hashes = {}
        for atom_id, entry in selected_entries:
            frame, source = _read_atom(entry, atom_root)
            events = _event_rows(frame, entry.get("kind"))
            summary = _summary(atom_id, entry, frame, events)
            concentration, concentration_stat = _concentration(atom_id, events)
            summary.update(concentration_stat)
            summaries.append(summary)
            distributions.extend(_distribution(atom_id, entry, frame))
            yearly.extend(_yearly(atom_id, events))
            concentrations.extend(concentration)
            concentration_stats.append(concentration_stat)
            analyzed = _attach_forward_returns(events, prices, targets)
            analyzed["segment"] = _segments(analyzed, entry.get("kind"))
            forward_rows.extend(_forward_stats(atom_id, analyzed, horizons))
            source_key = str(source.resolve())
            if source_key not in source_hashes:
                source_hashes[source_key] = file_hash(source)
            sources.append({"atom": atom_id, "family": entry["family"], "kind": entry.get("kind"),
                            "run_id": entry["run_id"], "storage": entry["storage"],
                            "source_path": source_key, "source_sha256": source_hashes[source_key]})

        tables = {
            "summary.csv": pd.DataFrame(summaries),
            "yearly.csv": pd.DataFrame(yearly),
            "distributions.csv": pd.DataFrame(distributions),
            "ticker_concentration.csv": pd.DataFrame(concentrations),
            "forward_returns.csv": pd.DataFrame(forward_rows),
        }
        for name, table in tables.items():
            table.to_csv(output / name, index=False)
        manifest["atom_sources"] = sources
        manifest["status"] = "COMPLETED"
        manifest["finished_at"] = datetime.now(timezone.utc).isoformat()
        manifest["output_files"] = {name: file_hash(output / name) for name in tables}
        _write_report(output, tables["summary.csv"], tables["forward_returns.csv"], manifest)
        manifest["output_files"]["analysis_report.html"] = file_hash(output / "analysis_report.html")
        write_json(output / "manifest.json", manifest)
    except Exception as exc:
        manifest["status"] = "FAILED"
        manifest["finished_at"] = datetime.now(timezone.utc).isoformat()
        manifest["error"] = f"{type(exc).__name__}: {exc}"
        write_json(output / "manifest.json", manifest)
        rebuild_atom_eda_registry(output_root)
        raise
    rebuild_atom_eda_registry(output_root)
    return output
