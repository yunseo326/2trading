from __future__ import annotations

import argparse
import hashlib
import json
import sys
from datetime import datetime, timezone
from html import escape
from pathlib import Path

sys.path.append(r"C:\Users\SAMSUNG\2trading\.runtime_pkgs")

import numpy as np
import pandas as pd


BASE_ATOM = "channel_rmse_2_0_below_break"
R_MULTIPLE = 1.0
SIDE_COST = 0.001
ATR_THRESHOLD = 0.045
SPY60_THRESHOLD = -0.07


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    return h.hexdigest()


def add_metrics(d: pd.DataFrame) -> pd.DataFrame:
    d = d.copy()
    d["date"] = pd.to_datetime(d.date)
    d["year"] = d.date.dt.year
    d["holding_day_return"] = (1 + d.raw_return).pow(1 / d.holding_sessions) - 1
    d["net_return"] = d.exit_price * (1 - SIDE_COST) / (d.entry_price * (1 + SIDE_COST)) - 1
    d["net_holding_day_return"] = (1 + d.net_return).pow(1 / d.holding_sessions) - 1
    d["holding_bucket"] = pd.cut(
        d.holding_sessions, [0, 1, 2, 5, np.inf],
        labels=["1 session", "2 sessions", "3-5 sessions", "6+ sessions"],
    )
    return d


def summarize(d: pd.DataFrame) -> dict[str, object]:
    if d.empty:
        return {"count": 0}
    p10 = d.holding_day_return.quantile(.10)
    years = d.groupby("year").holding_day_return.mean()
    return {
        "count": len(d),
        "mean_holding_day_return": d.holding_day_return.mean(),
        "median_holding_day_return": d.holding_day_return.median(),
        "mean_net_holding_day_return_cost_0_2pct": d.net_holding_day_return.mean(),
        "positive_holding_day_rate": d.holding_day_return.gt(0).mean(),
        "holding_day_return_over_1pct_rate": d.holding_day_return.gt(.01).mean(),
        "p10_holding_day_return": p10,
        "cvar10_holding_day_return": d.loc[d.holding_day_return.le(p10), "holding_day_return"].mean(),
        "mean_holding_sessions": d.holding_sessions.mean(),
        "mean_mae": d.mae.mean(),
        "mean_mfe": d.mfe.mean(),
        "years_with_events": d.year.nunique(),
        "worst_year_mean_holding_day_return": years.min(),
        "largest_year_share": d.year.value_counts(normalize=True).max(),
    }


def cohort_table(base: pd.DataFrame, event_sets: dict[str, set[tuple]], panel: str) -> pd.DataFrame:
    baseline = summarize(base)
    rows = []
    for atom, keys in event_sets.items():
        mask = pd.Series(list(zip(base.ticker, base.date)), index=base.index).isin(keys)
        part = base.loc[mask]
        row = {"panel": panel, "and_atom": atom, **summarize(part)}
        row["retention_rate"] = len(part) / len(base) if len(base) else np.nan
        row["delta_mean_holding_day_return"] = row.get("mean_holding_day_return", np.nan) - baseline["mean_holding_day_return"]
        row["delta_net_holding_day_return_cost_0_2pct"] = row.get("mean_net_holding_day_return_cost_0_2pct", np.nan) - baseline["mean_net_holding_day_return_cost_0_2pct"]
        row["usable_sample"] = bool(len(part) >= 100 and row.get("years_with_events", 0) >= 8)
        rows.append(row)
    return pd.DataFrame(rows).sort_values(["usable_sample", "delta_mean_holding_day_return", "count"], ascending=[False, False, False])


def markdown(base: pd.DataFrame, filtered: pd.DataFrame, a: pd.DataFrame, b: pd.DataFrame) -> str:
    usable = a.loc[a.usable_sample & a.delta_mean_holding_day_return.gt(0)]
    top = usable.iloc[0] if not usable.empty else None
    lines = [
        "# RMSE2와 동일일 다른 atom AND 분석",
        "",
        "## 결론",
        "",
    ]
    if top is None:
        lines.append("표본 100건·8개 연도 이상 기준에서 보유 세션당 수익률을 개선한 조합은 없었다.")
    else:
        lines.append(
            f"우선 검증 후보는 **RMSE2 AND {top.and_atom}**이다. "
            f"{int(top['count']):,}건({top.retention_rate:.2%})에서 평균 보유 세션당 수익률이 "
            f"{summarize(base)['mean_holding_day_return']:.4%}에서 {top.mean_holding_day_return:.4%}로 "
            f"{top.delta_mean_holding_day_return:+.4%}p 변했다."
        )
    lines += [
        "",
        "- AND는 같은 티커·같은 신호일에 두 atom이 동시에 발생한 경우다.",
        "- 청산과 수익은 RMSE2의 기존 1R/ATR stop/return-inside 결과를 유지했다.",
        "- `rmse2_lower_break`는 RMSE2와 사실상 동일한 별칭이므로 신규 조합 후보에서 제외했다.",
        "- 100건 미만 조합은 방향 탐색만 가능하며 우선순위 근거로 쓰지 않았다.",
        "",
        "## 기존 ATR·SPY 필터 위에 atom을 추가한 결과",
        "",
        f"기존 필터 표본은 {len(filtered):,}건이다. 이 패널의 변화량은 이 {len(filtered):,}건을 기준으로 계산했다.",
        "",
        "## 해석 제한",
        "",
        "지정 run의 같은 사건을 사후 교집합한 in-sample 탐색이다. 포트폴리오 슬롯·동시 보유 제한을 적용한 독립 Core 백테스트나 OOS 검증은 아니다.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--source-run", required=True)
    p.add_argument("--output-root", default="results/rmse2_atom_and_analysis")
    args = p.parse_args()
    root = Path(__file__).resolve().parents[1]
    source = (root / args.source_run).resolve()
    source_manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    if source_manifest.get("run_id") != "20260922T124005_f7f0f168034c":
        raise ValueError("Unexpected source run")

    detail_paths = [
        root / "experiments/atom_exit_posthoc_runs/20260922T065123_48fe6ae5b6d1/trades.parquet",
        source / "atom_remaining_runs/20260922T161628_ea904b366201/trades.parquet",
    ]
    cols = ["ticker", "atom", "r_multiple", "date", "entry_price", "exit_price", "holding_sessions", "raw_return", "status", "mae", "mfe", "atr14_pct", "spy_return_60"]
    frames = []
    for path in detail_paths:
        d = pd.read_parquet(path, columns=cols)
        frames.append(d.loc[d.atom.eq(BASE_ATOM) & d.r_multiple.eq(R_MULTIPLE) & d.status.eq("COMPLETED") & d.holding_sessions.gt(0)])
    base = add_metrics(pd.concat(frames, ignore_index=True))
    filtered = base.loc[base.atr14_pct.ge(ATR_THRESHOLD) & base.spy_return_60.le(SPY60_THRESHOLD)].copy()

    merged_path = source / "atom/trades.parquet"
    events = pd.read_parquet(merged_path, columns=["atom", "ticker", "date", "r_multiple"])
    events = events.loc[events.r_multiple.eq(R_MULTIPLE)].copy()
    events["date"] = pd.to_datetime(events.date)
    event_sets = {
        atom: set(zip(g.ticker, g.date))
        for atom, g in events.groupby("atom")
        if atom not in {BASE_ATOM, "rmse2_lower_break"}
    }
    panel_all = cohort_table(base, event_sets, "RMSE2")
    panel_filtered = cohort_table(filtered, event_sets, "RMSE2_ATR45_SPY60M7")

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    out = root / args.output_root / run_id
    out.mkdir(parents=True)
    panel_all.to_csv(out / "rmse2_and_atom_comparison.csv", index=False)
    panel_filtered.to_csv(out / "filtered_rmse2_and_atom_comparison.csv", index=False)

    chosen = panel_all.loc[panel_all.usable_sample & panel_all.delta_mean_holding_day_return.gt(0), "and_atom"].tolist()
    session_rows, year_rows, trade_frames = [], [], []
    for panel_name, cohort, table in [("RMSE2", base, panel_all), ("RMSE2_ATR45_SPY60M7", filtered, panel_filtered)]:
        atoms = table.loc[table.usable_sample & table.delta_mean_holding_day_return.gt(0), "and_atom"].tolist()
        for atom in atoms:
            mask = pd.Series(list(zip(cohort.ticker, cohort.date)), index=cohort.index).isin(event_sets[atom])
            part = cohort.loc[mask].copy()
            part["panel"] = panel_name; part["and_atom"] = atom
            trade_frames.append(part)
            for bucket, g in part.groupby("holding_bucket", observed=False):
                session_rows.append({"panel": panel_name, "and_atom": atom, "holding_bucket": str(bucket), **summarize(g)})
            for year, g in part.groupby("year"):
                year_rows.append({"panel": panel_name, "and_atom": atom, "year": year, **summarize(g)})
    pd.DataFrame(session_rows).to_csv(out / "priority_session_comparison.csv", index=False)
    pd.DataFrame(year_rows).to_csv(out / "priority_yearly_comparison.csv", index=False)
    if trade_frames:
        pd.concat(trade_frames, ignore_index=True).to_parquet(out / "priority_trades.parquet", index=False)

    report = markdown(base, filtered, panel_all, panel_filtered)
    (out / "analysis_report.md").write_text(report, encoding="utf-8")
    html = "<!doctype html><meta charset='utf-8'><title>RMSE2 atom AND</title><style>body{font-family:Arial;max-width:1400px;margin:35px auto}table{border-collapse:collapse;font-size:12px}th,td{border:1px solid #ccc;padding:5px}th{background:#17365d;color:white;position:sticky;top:0}</style>"
    html += f"<pre>{escape(report)}</pre><h2>RMSE2 + atom</h2>{panel_all.to_html(index=False)}<h2>기존 ATR·SPY 필터 + atom</h2>{panel_filtered.to_html(index=False)}"
    (out / "analysis_report.html").write_text(html, encoding="utf-8")

    outputs = [p for p in out.iterdir() if p.name != "manifest.json"]
    manifest = {
        "contract": "RMSE2_OTHER_ATOM_SAME_TICKER_DATE_AND_POSTHOC_V1",
        "run_id": run_id, "status": "COMPLETED", "created_at": datetime.now(timezone.utc).isoformat(),
        "source_run_id": source_manifest["run_id"],
        "scope": "SOURCE_1R_COMPLETED_EVENTS_POSTHOC_NOT_OOS_NOT_PORTFOLIO",
        "definition": {"base_atom": BASE_ATOM, "r_multiple": R_MULTIPLE, "and_key": ["ticker", "date"], "secondary_panel": {"atr14_pct_ge": ATR_THRESHOLD, "spy_return_60_le": SPY60_THRESHOLD}, "usable_sample_rule": {"min_events": 100, "min_years": 8}},
        "reconciliation": {"rmse2_completed_1r_count": len(base), "prior_filtered_count": len(filtered), "other_atoms_tested": len(event_sets)},
        "input_hashes": {str(p.relative_to(root)): sha256(p) for p in [*detail_paths, merged_path, source / "manifest.json", Path(__file__).resolve()]},
        "output_hashes": {p.name: sha256(p) for p in outputs},
    }
    (out / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
    print(out)


if __name__ == "__main__":
    main()
