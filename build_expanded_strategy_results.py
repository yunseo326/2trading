"""Combine restored ledgers, refresh the missing list, and analyze pre-expansion overlap."""
from __future__ import annotations

from pathlib import Path
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parent
R = ROOT / "results"
REPORTS = ROOT / "reports"
REPORTS.mkdir(exist_ok=True)
STAMP = "2026-09-13"

RECOVERED = {
    "A1_volatility_breakout", "A2_timeseries_momentum", "A3_cross_sectional_momentum",
    "C1_mean_reversion", "C2_support_resistance", "C3_low_volatility",
    "S1_gap_and_go", "S2_vcp_breakout", "S3_darvas_box", "S4_rsi2_reversion",
    "S5_high_tight_flag",
    "S6_new_high_momentum", "S7_ttm_squeeze", "S8_lw_volatility_breakout",
    "S9_ema_pullback_continuation", "S10_turtle_soup_reversal",
    "S11_golden_cross", "S12_episodic_pivot",
    "S13_nr7_breakout", "S14_adx_trend_breakout", "S15_week52_low_reversal",
    "S16_turn_of_month", "S17_fibonacci_retracement_bounce", "S18_pre_holiday_effect",
    "S19_double_bottom_breakout",
    "S20_inverse_head_and_shoulders", "S21_rsi2_sma200_connors_exit",
    "S22_rsi_adx_ibs", "S23_momentum_12_1", "S24_week52_high_proximity",
    "RANSAC/ATR Channel Below Mean Reversion",
    "RANSAC/ATR Channel Above Continuation",
    "Bollinger Below Mean Reversion",
    "Bollinger Above Continuation",
    "Below Mean Reversion + ATR Fixed Stop",
    "Above Continuation + ATR Target",
    "Channel AND Bollinger",
    "RMSE��2 + leading indicators",
    "RMSE Touch / Pullback / Double Pattern",
    "Top5 �� Channel AND/OR",
    "S8 continuous exit walk-forward",
}


def normalize_detail(df: pd.DataFrame) -> pd.DataFrame:
    rename = {"symbol": "ticker", "pnl_pct": "trade_return"}
    df = df.rename(columns=rename).copy()
    if "market" not in df: df["market"] = "US"
    if "source_project" not in df: df["source_project"] = "2trading"
    for c in ["signal_date", "entry_date", "exit_date"]:
        if c in df: df[c] = pd.to_datetime(df[c], errors="coerce")
    return df


def pre_expansion_overlap():
    cur = normalize_detail(pd.read_csv(R / f"historical_selected_trade_journal_{STAMP}.csv"))
    ext = normalize_detail(pd.read_csv(Path(r"C:\Users\SAMSUNG\historical_actual_trades_exact.csv")))
    before = pd.concat([cur, ext], ignore_index=True, sort=False)
    before["strategy"] = before["strategy_name"].astype(str)
    if "strategy_code" in before:
        before["strategy"] = before["strategy_code"].where(
            before["strategy_code"].notna(), before["strategy"]
        )
    before["key"] = before.ticker.astype(str) + "|" + before.signal_date.dt.strftime("%Y-%m-%d")
    sets = {s: set(g.key.dropna()) for s, g in before.groupby("strategy")}
    rows = []
    for s, g in before.groupby("strategy"):
        other = set().union(*(v for k, v in sets.items() if k != s))
        overlap = g.key.isin(other)
        rows.append({
            "strategy_name": s, "trades": len(g), "overlap_trades": int(overlap.sum()),
            "unique_trade_share": float((~overlap).mean()),
            "mean_trade_return": g.trade_return.mean(),
            "median_trade_return": g.trade_return.median(),
            "mean_return_when_overlapping": g.loc[overlap, "trade_return"].mean(),
            "mean_return_when_unique": g.loc[~overlap, "trade_return"].mean(),
        })
    summary = pd.DataFrame(rows).sort_values("unique_trade_share", ascending=False)
    pairs = []
    names = sorted(sets)
    for i, a in enumerate(names):
        for b in names[i+1:]:
            inter = sets[a] & sets[b]; union = sets[a] | sets[b]
            pairs.append({"strategy_a": a, "strategy_b": b,
                          "same_ticker_signal_overlap": len(inter),
                          "jaccard": len(inter) / len(union) if union else np.nan})
    pair_df = pd.DataFrame(pairs).sort_values("same_ticker_signal_overlap", ascending=False)
    summary.to_csv(R / f"pre_expansion_portfolio_signal_overlap_{STAMP}.csv", index=False, encoding="utf-8-sig")
    pair_df.to_csv(R / f"pre_expansion_portfolio_pairwise_overlap_{STAMP}.csv", index=False, encoding="utf-8-sig")
    return summary, pair_df, before


def map_metric_rows(path: Path, family: str) -> pd.DataFrame:
    d = pd.read_csv(path)
    rename = {"years": "years_span"}
    if "canonical_version" not in d.columns:
        rename["version"] = "canonical_version"
    d = d.rename(columns=rename)
    d["source_project"] = "imported_trading_project"
    d["source_family"] = family
    d["strategy_code"] = d.strategy_name.str.extract(r"^(S\d+|A\d+|C\d+)", expand=False)
    d["equivalent_version_count"] = 1
    d["equivalent_versions"] = d["canonical_version"]
    d["dedup_note"] = "Newly restored from historical code or selected ledger."
    return d


def classify_remaining(row: pd.Series) -> tuple[str, str, str]:
    """Classify evidence availability without treating a summary as a trade ledger."""
    category = str(row.get("categories", ""))
    strategy = str(row.get("canonical_strategy", ""))
    if str(row.get("test_status", "")) == "PARTIALLY_TESTED":
        return (
            "NOT_A_FORMAL_ORDER_BACKTEST",
            "Only diagnostic or partial experimentation remains; there is no formal ticker-order execution definition to restore.",
            "DO NOT RUN without a historical rule",
        )
    if category == "NO_ELIGIBLE_SELECTED_TRADE_LEDGER":
        if strategy in {
            "Channel AND Bollinger", "RMSE��2 + leading indicators",
            "RMSE Touch / Pullback / Double Pattern", "Top5 �� Channel AND/OR",
        }:
            return (
                "REPLAYABLE_EXISTING_CANDIDATES",
                "Candidate signals and aggregate results remain; recreate the historical selection rule before recording selected trades.",
                "LOWER: overlap or large combination set",
            )
        return (
            "REPLAYABLE_EXISTING_CANDIDATES",
            "Selections, model outputs, or candidate paths remain; reconstruct the missing selected buy/sell ledger from the existing rule.",
            "MEDIUM: selected ledger reconstruction",
        )
    if category.startswith("SUMMARY_ONLY:Custom exit"):
        return (
            "REEXECUTION_NEEDS_INPUT_AUDIT",
            "Historical code is present, but only a performance summary was retained; verify historical price/input snapshots before rerunning.",
            "LOWER: mostly an exit-overlay variant of an existing strategy",
        )
    if category == "SUMMARY_ONLY:Momentum screen":
        return (
            "REEXECUTION_NEEDS_INPUT_AUDIT",
            "Screen code is present, but no historical selected order ledger remains; verify universe and price snapshot before rerunning.",
            "MEDIUM",
        )
    if category == "SUMMARY_ONLY:Event / fundamental":
        return (
            "REEXECUTION_NEEDS_INPUT_AUDIT",
            "Code exists but requires the contemporaneous fundamentals, insider, short-interest, or event data snapshot.",
            "MEDIUM: potentially distinct signals, but external data dependency",
        )
    if category == "SUMMARY_ONLY:LETF":
        return (
            "REEXECUTION_NEEDS_INPUT_AUDIT",
            "LETF code and summary remain, but no ticker-level completed trade ledger was retained; verify ETF price and rebalance inputs.",
            "LOWER: separate leveraged-ETF universe",
        )
    if category == "SUMMARY_ONLY:Ensemble / overlay":
        return (
            "REEXECUTION_NEEDS_INPUT_AUDIT",
            "Overlay code is present but depends on component strategy signals and historical selection state that were not preserved as one ledger.",
            "LOWER: derived from existing strategies",
        )
    if category == "NOT_TICKER_ROUND_TRIP":
        return (
            "NOT_ELIGIBLE_FOR_REQUESTED_LEDGER",
            "The retained record is a pair/cycle aggregate, not a ticker-level entry/exit round trip required by the result table.",
            "EXCLUDE from ticker round-trip metrics",
        )
    if category in {"PLANNED_ONLY", "PLANNED_OR_UNKNOWN"}:
        return (
            "NO_HISTORICAL_EXECUTION",
            "No historical backtest/eligible ledger, or rules and implementation evidence are unavailable.",
            "EXCLUDE under no-new-idea rule",
        )
    return ("NEEDS_MANUAL_AUDIT", "Evidence type has not been classified.", "MANUAL")


def main():
    overlap, pairs, before = pre_expansion_overlap()
    rerun = normalize_detail(pd.read_csv(R / f"rerun_missing_external_trade_records_{STAMP}.csv"))
    rebuilt = normalize_detail(pd.read_csv(R / f"reconstructed_imported_selected_trade_records_{STAMP}.csv"))
    current = normalize_detail(pd.read_csv(R / f"restored_current_selected_trade_records_{STAMP}.csv"))
    static = normalize_detail(pd.read_csv(R / f"restored_replayable_static_trade_records_{STAMP}.csv"))
    continuous = normalize_detail(pd.read_csv(R / f"restored_s8_continuous_trade_records_{STAMP}.csv"))
    all_detail = pd.concat(
        [before.drop(columns=["strategy", "key"]), rerun, rebuilt, current, static, continuous],
        ignore_index=True, sort=False,
    )
    identity = [
        "strategy_name", "version", "ticker", "signal_date", "entry_date",
        "entry_price", "exit_date", "exit_price",
    ]
    legacy = all_detail[all_detail.trade_instance_id.isna()].drop_duplicates(identity)
    replayed = all_detail[all_detail.trade_instance_id.notna()]
    all_detail = pd.concat([legacy, replayed], ignore_index=True, sort=False)
    all_detail.to_csv(R / f"expanded_actual_trade_records_{STAMP}.csv", index=False, encoding="utf-8-sig")

    base = pd.read_csv(R / f"combined_strategy_results_deduplicated_{STAMP}.csv")
    m1 = map_metric_rows(R / f"rerun_missing_external_trade_metrics_{STAMP}.csv", "canonical historical rerun")
    m2 = map_metric_rows(R / f"reconstructed_imported_selected_trade_metrics_{STAMP}.csv", "selected ledger field reconstruction")
    m3 = map_metric_rows(R / f"restored_current_selected_trade_metrics_{STAMP}.csv", "persisted candidate portfolio replay")
    m3["source_project"] = "2trading"
    m4 = map_metric_rows(R / f"restored_replayable_static_trade_metrics_{STAMP}.csv", "persisted candidate policy replay")
    m4["source_project"] = "2trading"
    m5 = map_metric_rows(R / f"restored_s8_continuous_trade_metrics_{STAMP}.csv", "continuous walk-forward event ledger")
    m5["source_project"] = "2trading"
    cols = list(dict.fromkeys(
        list(base.columns) + list(m1.columns) + list(m2.columns) + list(m3.columns)
        + list(m4.columns) + list(m5.columns)
    ))
    expanded = pd.concat(
        [base.reindex(columns=cols), m1.reindex(columns=cols), m2.reindex(columns=cols),
         m3.reindex(columns=cols), m4.reindex(columns=cols), m5.reindex(columns=cols)],
        ignore_index=True,
    )
    expanded.to_csv(R / f"expanded_strategy_results_{STAMP}.csv", index=False, encoding="utf-8-sig")

    missing = pd.read_csv(R / f"combined_unexecuted_strategy_list_{STAMP}.csv")
    excluded_no_sell = (
        missing.canonical_strategy.astype(str).str.contains(
            r"DCA|never[- ]sell", case=False, regex=True, na=False
        )
        | missing.categories.astype(str).str.contains(
            r"Recurring / never-sell", case=False, regex=False, na=False
        )
    )
    excluded = missing.loc[excluded_no_sell].copy()
    excluded["exclusion_reason"] = "User requested complete exclusion of no-sell DCA / never-sell strategies."
    excluded.to_csv(R / f"excluded_no_sell_dca_neversell_{STAMP}.csv", index=False, encoding="utf-8-sig")
    missing = missing.loc[~excluded_no_sell].copy()
    recovered_mask = (
        missing.canonical_strategy.isin(RECOVERED)
        | missing.canonical_strategy.astype(str).str.match(r"^RMSE.*leading indicators$", na=False)
        | missing.canonical_strategy.astype(str).str.match(r"^Top5 .* Channel AND/OR$", na=False)
    )
    missing["recovery_state"] = np.where(
        recovered_mask, "RECOVERED_OR_PARTIALLY_RECOVERED", "REMAINS_UNRESOLVED"
    )
    missing["recovery_note"] = np.where(
        recovered_mask,
        "At least one historically defined executable version now has an eligible selected ledger.",
        missing.why_not_in_results,
    )
    missing.to_csv(R / f"updated_unexecuted_strategy_status_{STAMP}.csv", index=False, encoding="utf-8-sig")
    unresolved = missing[missing.recovery_state.eq("REMAINS_UNRESOLVED")].copy()
    classification = unresolved.apply(classify_remaining, axis=1, result_type="expand")
    classification.columns = ["execution_readiness", "classification_reason", "replay_priority"]
    unresolved = pd.concat([unresolved, classification], axis=1)
    unresolved.to_csv(R / f"remaining_unexecuted_strategies_{STAMP}.csv", index=False, encoding="utf-8-sig")

    top_pairs = pairs.head(6)
    lines = [
        "# 미실행 전략 반영 전 포트폴리오 진단 및 복원 결과", "",
        "## 반영 전 진단", "",
        "기존 실제 선택 장부만 대상으로 같은 ticker·signal_date의 중복을 측정했다. 이는 자본배분을 적용한 포트폴리오 NAV 분석이 아니라 신호 보완성 진단이다.", "",
        "- TRENDBREAK_TREND는 25건 모두 기존 전략과 겹치지 않았지만, 평균 수익률이 양수인 동시에 중앙값은 음수여서 소수 대박 거래 의존 가능성이 있다.",
        "- S26_rsi14_sma200_dip은 1,192건 중 99.4%가 고유 신호였다. 평균은 양수, 중앙값은 음수였다.",
        "- S3와 S8의 동일 종목·동일 신호일 중복은 57건이었다. 중복 거래 평균은 각 전략의 고유 거래 평균보다 높았다.",
        "- RMSE2와 TKFIB의 중복은 245건으로 가장 많았다. 이 중복 하위집합의 평균 수익률도 각 고유 거래보다 높았다.",
        "- S13은 겹친 거래의 평균이 고유 거래보다 낮아, 단순 동시신호를 강화 신호로 볼 근거가 없었다.", "",
        "## 이번 복원", "",
        f"- 과거 코드 재실행: {len(rerun):,}건, {rerun.strategy_name.nunique()}개 전략.",
        f"- 선택 장부 가격·신호일 역복원: {len(rebuilt):,}건, {rebuilt.strategy_name.nunique()}개 전략.",
        f"- 저장 후보 장부의 과거 포트폴리오 정책 재생: {len(current):,}건, {current.strategy_name.nunique()}개 전략.",
        f"- 추가 실행 가능 후보 장부 재생: {len(static):,}건, {static.strategy_name.nunique()}개 전략군.",
        f"- S8 continuous exit 완료 거래 복원: {len(continuous):,}건.",
        f"- 통합 실제 매매 장부: {len(all_detail):,}건.",
        f"- 결과표: 기존 {len(base):,}행에서 {len(expanded):,}행으로 확대.",
        f"- DCA/never-sell 제외: {len(excluded):,}개 항목을 미실행 목록에서 삭제.",
        f"- 미해결 목록: 제외 후 {len(missing):,}개 중 {len(unresolved):,}개가 남음.", "",
        "## 결과 분석 전에 필요한 추가 정보", "",
        "1. 공통 초기자본과 전략별 자본 배분 비율.",
        "2. 같은 종목·같은 날 여러 전략이 신호를 낼 때 합산, 우선순위, 단일 포지션 중 어느 방식인지.",
        "3. 전체 포트폴리오 최대 동시보유 수와 종목별 최대 비중.",
        "4. 모든 전략에 적용할 공통 비용·슬리피지와 비교 기간·유니버스.",
        "5. 전략별 여러 버전 중 포트폴리오에 넣을 대표 버전 선정 기준.", "",
        "이 다섯 항목이 없으면 신호 겹침은 볼 수 있지만 조합의 CAGR, MDD, 자본효율은 공정하게 비교할 수 없다.", "",
        "## 아직 실행 결과로 전환하지 않은 항목", "",
        "규칙이 없는 계획안, 두 종목을 한 스프레드로 기록한 페어전략, KR 원본 가격 캐시가 없는 재실행은 임의로 완성하지 않았다. DCA/never-sell은 사용자 요청에 따라 미실행 목록에서 제외했다. 외부 프로젝트의 일부 커스텀·모멘텀·펀더멘털·앙상블 전략은 요약은 있으나 선택 장부 재생에 필요한 중간 객체가 남아 있지 않아 별도 재실행이 필요하다.", "",
        "## 중복이 큰 기존 전략 쌍", "",
        "| 전략 A | 전략 B | 동일 ticker·signal date | Jaccard |", "|---|---|---:|---:|",
    ]
    for r in top_pairs.itertuples(index=False):
        lines.append(f"| {r.strategy_a} | {r.strategy_b} | {r.same_ticker_signal_overlap:,} | {r.jaccard:.3f} |")
    lines += ["", "추가 전략 평가, 순위화, 최적 조합 탐색은 사용자 승인 전에는 실행하지 않았다."]
    (REPORTS / f"expanded_strategy_reconstruction_{STAMP}.md").write_text("\n".join(lines), encoding="utf-8")
    print({"detail": len(all_detail), "results": len(expanded), "unresolved": len(unresolved)})


if __name__ == "__main__":
    main()
