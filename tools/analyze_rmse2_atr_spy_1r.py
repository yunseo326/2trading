from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd


ATOM = "channel_rmse_2_0_below_break"
R_MULTIPLE = 1.0
ATR_THRESHOLD = 0.045
SPY60_THRESHOLD = -0.07
SIDE_COST = 0.001


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def safe(value: object) -> object:
    if pd.isna(value):
        return None
    if isinstance(value, (np.integer, np.floating)):
        return value.item()
    return value


def metrics(group: pd.DataFrame) -> dict[str, object]:
    if group.empty:
        return {"count": 0}
    p10 = group.holding_day_return.quantile(0.10)
    net_p10 = group.net_holding_day_return.quantile(0.10)
    return {
        "count": int(len(group)),
        "mean_holding_sessions": group.holding_sessions.mean(),
        "mean_return": group.raw_return.mean(),
        "median_return": group.raw_return.median(),
        "mean_holding_day_return": group.holding_day_return.mean(),
        "median_holding_day_return": group.holding_day_return.median(),
        "positive_holding_day_rate": group.holding_day_return.gt(0).mean(),
        "holding_day_return_over_1pct_rate": group.holding_day_return.gt(0.01).mean(),
        "p10_holding_day_return": p10,
        "cvar10_holding_day_return": group.loc[
            group.holding_day_return.le(p10), "holding_day_return"
        ].mean(),
        "mean_net_return_cost_0_2pct": group.net_return.mean(),
        "mean_net_holding_day_return_cost_0_2pct": group.net_holding_day_return.mean(),
        "p10_net_holding_day_return_cost_0_2pct": net_p10,
        "mean_mae": group.mae.mean(),
        "mean_mfe": group.mfe.mean(),
        "mean_holding_day_universe_excess": group.holding_day_universe_excess.mean(),
    }


def add_metrics(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    out["holding_day_return"] = (1.0 + out.raw_return).pow(
        1.0 / out.holding_sessions
    ) - 1.0
    out["net_return"] = (
        out.exit_price * (1.0 - SIDE_COST)
        / (out.entry_price * (1.0 + SIDE_COST))
        - 1.0
    )
    out["net_holding_day_return"] = (1.0 + out.net_return).pow(
        1.0 / out.holding_sessions
    ) - 1.0
    universe_return = out.raw_return - out.universe_excess_return
    universe_holding_day = (1.0 + universe_return).pow(
        1.0 / out.holding_sessions
    ) - 1.0
    out["holding_day_universe_excess"] = (
        out.holding_day_return - universe_holding_day
    )
    out["holding_bucket"] = pd.cut(
        out.holding_sessions,
        bins=[0, 1, 2, 5, np.inf],
        labels=["1 session", "2 sessions", "3-5 sessions", "6+ sessions"],
        right=True,
    )
    out["year"] = pd.to_datetime(out.date).dt.year
    return out


def render_markdown(overall: pd.DataFrame, buckets: pd.DataFrame) -> str:
    base = overall.loc[overall.cohort.eq("BASE")].iloc[0]
    filtered = overall.loc[overall.cohort.eq("FILTERED")].iloc[0]
    delta = filtered.mean_holding_day_return - base.mean_holding_day_return
    lines = [
        "# RMSE2 하단 이탈 + ATR≥4.5% + SPY60≤-7% + 1R",
        "",
        "## 결론",
        "",
        f"완료된 1R 사건 {int(base['count']):,}건 중 {int(filtered['count']):,}건이 필터를 통과했다. ",
        f"평균 보유 세션당 수익률은 {base.mean_holding_day_return:.4%}에서 "
        f"{filtered.mean_holding_day_return:.4%}로 {delta:+.4%}p 변했다.",
        "",
        "## 보유기간별 차이",
        "",
        "| 보유기간 | 원본 건수 | 필터 건수 | 원본 평균/세션 | 필터 평균/세션 | 차이 | 비용후 필터 평균/세션 |",
        "|---|---:|---:|---:|---:|---:|---:|",
    ]
    pivot = buckets.set_index(["holding_bucket", "cohort"])
    for bucket in ["1 session", "2 sessions", "3-5 sessions", "6+ sessions"]:
        a = pivot.loc[(bucket, "BASE")]
        f = pivot.loc[(bucket, "FILTERED")]
        lines.append(
            f"| {bucket} | {int(a['count']):,} | {int(f['count']):,} | "
            f"{a.mean_holding_day_return:.4%} | {f.mean_holding_day_return:.4%} | "
            f"{f.mean_holding_day_return-a.mean_holding_day_return:+.4%}p | "
            f"{f.mean_net_holding_day_return_cost_0_2pct:.4%} |"
        )
    lines.extend(
        [
            "",
            "## 해석 제한",
            "",
            "- 지정 소스 run의 완료 사건을 사후 필터링한 결과이며 독립 OOS가 아니다.",
            "- 사건은 포트폴리오 슬롯 제한 없이 서로 독립이다.",
            "- 원본 1R 계약의 ATR stop/target과 return-inside 청산을 그대로 사용했다.",
            "- 비용후 값은 편도 0.1%, 왕복 약 0.2%를 거래가격에 적용한 민감도다.",
            "- 필터는 신호일에 알려진 ATR14 비율과 SPY 60세션 과거수익률만 사용한다.",
            "",
        ]
    )
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-run", required=True)
    parser.add_argument("--output-root", default="results/rmse2_atr45_spy60m7_1r_analysis")
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    source = (root / args.source_run).resolve()
    source_manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    if source_manifest.get("run_id") != "20260922T124005_f7f0f168034c":
        raise ValueError("Unexpected source run")

    detail_paths = [
        root / "experiments/atom_exit_posthoc_runs/20260922T065123_48fe6ae5b6d1/trades.parquet",
        source / "atom_remaining_runs/20260922T161628_ea904b366201/trades.parquet",
    ]
    columns = [
        "ticker", "atom", "r_multiple", "date", "exit_date", "entry_price",
        "exit_price", "holding_sessions", "raw_return", "status", "exit_reason",
        "mae", "mfe", "universe_excess_return", "atr14_pct", "spy_return_60",
    ]
    frames = []
    for shard, path in zip(["BASE_167", "REMAINING_333"], detail_paths):
        frame = pd.read_parquet(path, columns=columns)
        frame = frame.loc[
            frame.atom.eq(ATOM)
            & frame.r_multiple.eq(R_MULTIPLE)
            & frame.status.eq("COMPLETED")
            & frame.holding_sessions.gt(0)
        ].copy()
        frame["universe_shard"] = shard
        frames.append(frame)
    data = add_metrics(pd.concat(frames, ignore_index=True))
    filtered = data.loc[
        data.atr14_pct.ge(ATR_THRESHOLD)
        & data.spy_return_60.le(SPY60_THRESHOLD)
    ].copy()

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = root / args.output_root / run_id
    output.mkdir(parents=True)

    overall_rows = []
    for cohort, group in [("BASE", data), ("FILTERED", filtered)]:
        overall_rows.append({"cohort": cohort, **metrics(group)})
    overall = pd.DataFrame(overall_rows).map(safe)
    overall.to_csv(output / "overall_comparison.csv", index=False)

    bucket_rows = []
    for cohort, group in [("BASE", data), ("FILTERED", filtered)]:
        for bucket in ["1 session", "2 sessions", "3-5 sessions", "6+ sessions"]:
            part = group.loc[group.holding_bucket.astype(str).eq(bucket)]
            bucket_rows.append(
                {"cohort": cohort, "holding_bucket": bucket, **metrics(part)}
            )
    buckets = pd.DataFrame(bucket_rows).map(safe)
    buckets.to_csv(output / "holding_session_comparison.csv", index=False)

    yearly_rows = []
    for cohort, group in [("BASE", data), ("FILTERED", filtered)]:
        for year, part in group.groupby("year"):
            yearly_rows.append({"cohort": cohort, "year": int(year), **metrics(part)})
    pd.DataFrame(yearly_rows).map(safe).to_csv(output / "yearly_comparison.csv", index=False)

    filtered[
        [
            "universe_shard", "ticker", "date", "exit_date", "holding_sessions",
            "holding_bucket", "exit_reason", "atr14_pct", "spy_return_60",
            "raw_return", "holding_day_return", "net_return",
            "net_holding_day_return", "mae", "mfe", "universe_excess_return",
            "holding_day_universe_excess",
        ]
    ].to_parquet(output / "filtered_trades.parquet", index=False)

    report = render_markdown(overall, buckets)
    (output / "analysis_report.md").write_text(report, encoding="utf-8")
    (output / "analysis_report.html").write_text(
        "<!doctype html><meta charset='utf-8'><title>RMSE2 filter analysis</title>"
        "<style>body{font-family:Arial,sans-serif;max-width:1100px;margin:40px auto;line-height:1.5}"
        "table{border-collapse:collapse}th,td{padding:7px 10px;border:1px solid #ccc}"
        "th{background:#17365d;color:white}code{background:#eee;padding:2px 4px}</style>"
        + overall.to_html(index=False)
        + buckets.to_html(index=False)
        + "<pre>" + report + "</pre>",
        encoding="utf-8",
    )
    manifest = {
        "contract": "RMSE2_ATR45_SPY60M7_1R_POSTHOC_FILTER_V1",
        "run_id": run_id,
        "status": "COMPLETED",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source_run_id": source_manifest["run_id"],
        "scope": "SOURCE_1R_COMPLETED_EVENTS_POSTHOC_NOT_OOS_NOT_PORTFOLIO",
        "definition": {
            "atom": ATOM,
            "r_multiple": R_MULTIPLE,
            "atr14_pct_ge": ATR_THRESHOLD,
            "spy_return_60_le": SPY60_THRESHOLD,
            "round_trip_cost_sensitivity": 0.002,
            "holding_buckets": ["1", "2", "3-5", "6+"],
        },
        "input_hashes": {
            **{str(path.relative_to(root)): sha256(path) for path in detail_paths},
            str((source / "manifest.json").relative_to(root)): sha256(source / "manifest.json"),
            str(Path(__file__).resolve().relative_to(root)): sha256(Path(__file__).resolve()),
        },
        "output_hashes": {
            name: sha256(output / name)
            for name in [
                "overall_comparison.csv", "holding_session_comparison.csv",
                "yearly_comparison.csv", "filtered_trades.parquet",
                "analysis_report.md", "analysis_report.html",
            ]
        },
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(output)


if __name__ == "__main__":
    main()
