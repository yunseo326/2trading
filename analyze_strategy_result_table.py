"""Analyze the consolidated strategy result table without portfolio mixing."""
from __future__ import annotations

from pathlib import Path
import pandas as pd
import numpy as np

ROOT = Path(__file__).resolve().parent
R = ROOT / "results"
REPORTS = ROOT / "reports"
STAMP = "2026-09-13"


DISPLAY = {
    "RMSE2": "RMSE×2 lower mean reversion",
    "S3": "S3 Darvas Box breakout",
    "S8": "S8 Larry Williams volatility breakout",
    "S13": "S13 NR7 breakout",
    "TKFIB": "TKFIB",
    "TRENDBREAK_REVERSE": "Trendlines with Breaks reverse",
    "TRENDBREAK_TREND": "Trendlines with Breaks trend",
}


def display_name(key: str) -> str:
    if key in DISPLAY:
        return DISPLAY[key]
    return (str(key).replace("RMSE��2", "RMSE×2").replace("Top5 ��", "Top5 ×"))


def tail_label(value: float) -> str:
    if pd.isna(value):
        return "UNKNOWN"
    if value > 1:
        return "VERY_HIGH_BOTTOM_95_DETRACTS"
    if value > .8:
        return "HIGH"
    if value > .5:
        return "MODERATE"
    return "LOW"


def main() -> None:
    d = pd.read_csv(R / f"expanded_strategy_results_{STAMP}.csv")
    d["strategy_id"] = d.strategy_code.fillna(d.strategy_name).astype(str)
    d["display_strategy"] = d.strategy_id.map(display_name)
    d["effective_trade_count"] = pd.to_numeric(d.trade_count, errors="coerce").combine_first(
        pd.to_numeric(d.trades, errors="coerce")
    )
    d["effective_top_5pct_contribution"] = pd.to_numeric(
        d.top_5pct_contribution, errors="coerce"
    ).combine_first(pd.to_numeric(d.harmonized_top_5pct_contribution, errors="coerce"))
    d["central_edge"] = np.where(
        (d.mean_trade_return > 0) & (d.median_trade_return > 0),
        "MEAN_AND_MEDIAN_POSITIVE",
        np.where(
            (d.mean_trade_return > 0) & (d.median_trade_return <= 0),
            "POSITIVE_MEAN_NONPOSITIVE_MEDIAN",
            "NONPOSITIVE_MEAN",
        ),
    )
    d["tail_dependence"] = d.effective_top_5pct_contribution.map(tail_label)
    d["sample_size"] = np.select(
        [d.effective_trade_count >= 1000, d.effective_trade_count >= 100],
        ["LARGE_1000_PLUS", "MEDIUM_100_PLUS"], default="SMALL_UNDER_100",
    )
    d["screening_flag"] = np.where(
        (d.effective_trade_count >= 100)
        & (d.mean_trade_return > 0)
        & (d.median_trade_return > 0)
        & (d.effective_top_5pct_contribution <= .8),
        "CENTRAL_EDGE_AND_TAIL_AT_MOST_MODERATE",
        np.where(
            (d.mean_trade_return > 0)
            & ((d.median_trade_return <= 0) | (d.effective_top_5pct_contribution > 1)),
            "TAIL_DEPENDENCE_CAUTION",
            "REVIEW",
        ),
    )
    version_analysis_cols = [
        "strategy_id", "display_strategy", "strategy_name", "strategy_code",
        "canonical_version", "source_project", "source_family", "market",
        "effective_trade_count", "years_span", "trades_per_year",
        "mean_trade_return", "median_trade_return", "mean_holding_day_return",
        "median_holding_day_return", "effective_top_5pct_contribution",
        "central_edge", "tail_dependence", "sample_size", "screening_flag",
        "result_note", "source_note",
    ]
    version_analysis = d[version_analysis_cols].copy()
    version_analysis.to_csv(
        R / f"strategy_version_analysis_{STAMP}.csv", index=False, encoding="utf-8-sig"
    )

    inventory_rows = []
    for key, g in d.groupby("strategy_id", sort=True):
        best_idx = g.median_trade_return.idxmax()
        best = d.loc[best_idx]
        inventory_rows.append({
            "strategy_id": key,
            "display_strategy": display_name(key),
            "strategy_names_in_table": " | ".join(sorted(set(g.strategy_name.dropna().astype(str)))),
            "result_rows": len(g),
            "version_count": g.canonical_version.nunique(dropna=True),
            "source_families": " | ".join(sorted(set(g.source_family.dropna().astype(str)))),
            "min_trade_count_per_version": g.effective_trade_count.min(),
            "max_trade_count_per_version": g.effective_trade_count.max(),
            "mean_and_median_positive_versions": int(
                ((g.mean_trade_return > 0) & (g.median_trade_return > 0)).sum()
            ),
            "top5_over_100pct_versions": int((g.effective_top_5pct_contribution > 1).sum()),
            "best_observed_median_version": best.canonical_version,
            "best_observed_median_trade_return": best.median_trade_return,
            "best_observed_mean_trade_return": best.mean_trade_return,
            "best_observed_top5_contribution": best.effective_top_5pct_contribution,
            "interpretation_note": (
                "Multiple tested versions; best-observed row is descriptive, not an out-of-sample recommendation."
                if len(g) > 1 else "Single result version in the table."
            ),
        })
    included = pd.DataFrame(inventory_rows)
    included.to_csv(R / f"included_strategy_inventory_{STAMP}.csv", index=False, encoding="utf-8-sig")

    remaining = pd.read_csv(R / f"remaining_unexecuted_strategies_{STAMP}.csv")
    remaining.insert(0, "inclusion_status", "NOT_IN_RESULT_TABLE")
    excluded = pd.read_csv(R / f"excluded_no_sell_dca_neversell_{STAMP}.csv")
    excluded.insert(0, "inclusion_status", "EXCLUDED_BY_USER_SCOPE")
    not_included = pd.concat([remaining, excluded], ignore_index=True, sort=False)
    not_included.to_csv(R / f"not_included_strategy_inventory_{STAMP}.csv", index=False, encoding="utf-8-sig")

    rows = len(d)
    strategies = d.strategy_id.nunique()
    multi = int((d.groupby("strategy_id").size() > 1).sum())
    central = int(((d.mean_trade_return > 0) & (d.median_trade_return > 0)).sum())
    tail_mean = int(((d.mean_trade_return > 0) & (d.median_trade_return <= 0)).sum())
    top5_gt1 = int((d.effective_top_5pct_contribution > 1).sum())
    screen = d[d.screening_flag.eq("CENTRAL_EDGE_AND_TAIL_AT_MOST_MODERATE")].copy()
    single_sizes = d.groupby("strategy_id").size()
    single_screen = screen[screen.strategy_id.map(single_sizes).eq(1)].sort_values(
        "median_trade_return", ascending=False
    )
    multi_screen = screen[screen.strategy_id.map(single_sizes).gt(1)]
    multi_best = multi_screen.loc[
        multi_screen.groupby("strategy_id").median_trade_return.idxmax()
    ].sort_values("median_trade_return", ascending=False)

    summary = pd.DataFrame([
        {"metric": "result_rows", "value": rows, "note": "Strategy-version result rows"},
        {"metric": "strategy_identifiers", "value": strategies, "note": "Canonical code, or strategy name when code is absent"},
        {"metric": "single_version_strategies", "value": strategies-multi, "note": "One result row"},
        {"metric": "multi_version_families", "value": multi, "note": "Two or more tested versions"},
        {"metric": "mean_and_median_positive_versions", "value": central, "note": "Descriptive central-edge screen"},
        {"metric": "positive_mean_nonpositive_median", "value": tail_mean, "note": "Possible right-tail dependence"},
        {"metric": "top5_contribution_over_100pct", "value": top5_gt1, "note": "Bottom 95% sum detracts from total"},
        {"metric": "not_in_result_table", "value": len(remaining), "note": "Current unresolved list"},
        {"metric": "excluded_by_user_scope", "value": len(excluded), "note": "DCA / never-sell"},
    ])
    summary.to_csv(R / f"strategy_analysis_summary_{STAMP}.csv", index=False, encoding="utf-8-sig")
    priority = pd.concat([
        single_screen.assign(review_group="SINGLE_VERSION_SCREEN"),
        multi_best.assign(review_group="MULTI_VERSION_BEST_OBSERVED"),
    ], ignore_index=True)
    priority.to_csv(R / f"strategy_priority_review_{STAMP}.csv", index=False, encoding="utf-8-sig")

    lines = [
        "# 전략 결과표 분석", "",
        "## 범위", "",
        f"결과표 {rows:,}행을 {strategies}개 전략 식별자로 정리했다. 이 분석은 개별 전략 결과의 분포와 근거를 검토한 것이며 전략 혼합 비중이나 통합 포트폴리오 최적화는 포함하지 않는다.", "",
        "## 핵심 판독", "",
        f"- 단일 결과 버전 전략은 {strategies-multi}개, 여러 실험 버전이 있는 전략군은 {multi}개다.",
        f"- 평균과 중앙값이 모두 양수인 결과 버전은 {central}/{rows}개다.",
        f"- 평균은 양수지만 중앙값이 0 이하인 버전은 {tail_mean}/{rows}개다. 전형적인 거래가 이익이 아니라 일부 큰 거래가 평균을 끌어올릴 수 있다.",
        f"- Top 5% Contribution이 100%를 넘는 버전은 {top5_gt1}/{rows}개다. 상위 5%의 이익보다 나머지 95%의 합계가 음수라는 뜻이다.",
        f"- Rotation-stop 연구 그리드가 {int((d.source_family=='Rotation-stop research ledger').sum())}/{rows}행이므로, 결과 행 수를 독립 전략 수로 해석하면 안 된다.", "",
        "## 단일 버전 전략 중 우선 검토 조건 충족", "",
        "조건: 거래 100건 이상, 평균·중앙값 수익률 양수, Top 5% Contribution 80% 이하.", "",
        "| 전략 | 거래 | 평균 | 중앙값 | Top 5% 기여 |", "|---|---:|---:|---:|---:|",
    ]
    for r in single_screen.itertuples(index=False):
        lines.append(
            f"| {r.display_strategy} | {int(r.effective_trade_count):,} | {r.mean_trade_return:.2%} | {r.median_trade_return:.2%} | {r.effective_top_5pct_contribution:.1%} |"
        )
    lines += ["", "## 다중 버전 전략군의 최고 관측 중앙값", "",
              "아래 행은 탐색 결과의 최고 관측치일 뿐이며, 버전 선택 편향 때문에 최종 대표 버전으로 확정할 수 없다.", "",
              "| 전략 | 관측 버전 | 거래 | 평균 | 중앙값 | Top 5% 기여 |", "|---|---|---:|---:|---:|---:|"]
    for r in multi_best.itertuples(index=False):
        version = str(r.canonical_version).replace("|", "/")
        lines.append(
            f"| {r.display_strategy} | {version} | {int(r.effective_trade_count):,} | {r.mean_trade_return:.2%} | {r.median_trade_return:.2%} | {r.effective_top_5pct_contribution:.1%} |"
        )
    lines += ["", "## 포함 전략", "",
              f"결과표에 포함된 전략 식별자는 {len(included)}개다. 전체 목록은 `results/included_strategy_inventory_{STAMP}.csv`에 있다.", ""]
    for r in included.itertuples(index=False):
        lines.append(f"- {r.strategy_id}: {r.display_strategy} ({r.version_count}개 버전, {r.result_rows}행)")
    lines += ["", "## 결과표에 없는 전략", "",
              f"미실행 목록은 {len(remaining)}개다. 별도로 DCA·never-sell {len(excluded)}개는 사용자 요청에 따라 범위에서 제외됐다.", ""]
    for readiness, g in remaining.groupby("execution_readiness", sort=False):
        lines.append(f"### {readiness} ({len(g)}개)")
        lines.append("")
        for name in g.canonical_strategy:
            lines.append(f"- {name}")
        lines.append("")
    lines += ["### EXCLUDED_BY_USER_SCOPE", ""]
    for name in excluded.canonical_strategy:
        lines.append(f"- {name}")
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / f"strategy_results_analysis_{STAMP}.md").write_text("\n".join(lines), encoding="utf-8")
    print({
        "result_rows": rows, "strategy_ids": strategies, "multi_version_families": multi,
        "central_positive_versions": central, "positive_mean_nonpositive_median": tail_mean,
        "top5_over_100pct": top5_gt1, "not_included": len(remaining),
        "excluded_by_scope": len(excluded), "screened_single": len(single_screen),
    })


if __name__ == "__main__":
    main()
