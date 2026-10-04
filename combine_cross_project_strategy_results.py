from __future__ import annotations

import hashlib
import math
from pathlib import Path

import pandas as pd


ROOT = Path(r"C:\Users\SAMSUNG\2trading")
EXT = Path(r"C:\Users\SAMSUNG")
STAMP = "2026-09-13"
RESULTS = ROOT / "results"
REPORTS = ROOT / "reports"

CURRENT_METRICS = RESULTS / "historical_selected_trade_metrics_2026-09-13.csv"
CURRENT_TRADES = RESULTS / "historical_selected_trade_records_2026-09-13.csv"
EXTERNAL_METRICS = EXT / "historical_actual_trades_metrics.csv"
EXTERNAL_TRADES = EXT / "historical_actual_trades_exact.csv"

OUT_RESULTS = RESULTS / f"combined_strategy_results_deduplicated_{STAMP}.csv"
OUT_MISSING = RESULTS / f"combined_unexecuted_strategy_list_{STAMP}.csv"
OUT_DEDUPE = RESULTS / f"combined_strategy_deduplication_audit_{STAMP}.csv"
OUT_REPORT = REPORTS / f"combined_strategy_results_{STAMP}.md"


HASH_COLS_CURRENT = [
    "ticker", "signal_date", "entry_date", "entry_price", "exit_date", "exit_price",
    "exit_reason", "holding_days", "trade_return", "holding_day_return",
]
HASH_COLS_EXTERNAL = HASH_COLS_CURRENT.copy()


def ledger_id(frame: pd.DataFrame, cols: list[str]) -> str:
    normalized = frame[cols].copy().sort_values(cols, kind="stable", na_position="first")
    payload = normalized.to_csv(index=False, lineterminator="\n", float_format="%.15g")
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def choose_canonical(rows: pd.DataFrame) -> int:
    def score(item: tuple[int, pd.Series]) -> tuple[int, int, str]:
        idx, row = item
        version = str(row["version"])
        cost_rank = 0 if version.endswith("| net") else 1 if version.endswith("| gross") else 0
        return cost_rank, len(version), version

    return min(rows.iterrows(), key=score)[0]


def build_current_results() -> tuple[pd.DataFrame, pd.DataFrame]:
    metrics = pd.read_csv(CURRENT_METRICS)
    trades = pd.read_csv(CURRENT_TRADES)
    keys = ["source_family", "strategy_code", "version"]
    signatures = []
    for key, group in trades.groupby(keys, sort=False, dropna=False):
        signatures.append((*key, ledger_id(group, HASH_COLS_CURRENT)))
    sig = pd.DataFrame(signatures, columns=keys + ["ledger_signature"])
    metrics = metrics.merge(sig, on=keys, how="left", validate="one_to_one")

    result_rows: list[dict] = []
    audit_rows: list[dict] = []
    for signature, group in metrics.groupby("ledger_signature", sort=False, dropna=False):
        canonical_idx = choose_canonical(group)
        canonical = group.loc[canonical_idx].to_dict()
        aliases = sorted(group["version"].astype(str).tolist())
        canonical.update(
            source_project="2trading",
            canonical_version=canonical["version"],
            equivalent_version_count=len(aliases),
            equivalent_versions=" ; ".join(aliases),
            years_span=(pd.Timestamp(canonical["last_exit_date"]) - pd.Timestamp(canonical["first_signal_date"])).days / 365.25,
            harmonized_top_5pct_contribution=canonical["top_5pct_contribution"],
            source_reported_top_5pct_contribution=canonical["top_5pct_contribution"],
            source_top_5pct_definition="sum(top ceil(N*5%) trade_return) / sum(all trade_return)",
            result_note=(
                "Identical selected-trade ledgers collapsed; all historical version labels retained."
                if len(aliases) > 1 else "Unique selected-trade ledger."
            ),
        )
        result_rows.append(canonical)
        if len(aliases) > 1:
            for alias in aliases:
                audit_rows.append(
                    {
                        "source_project": "2trading",
                        "strategy_code": canonical["strategy_code"],
                        "strategy_name": canonical["strategy_name"],
                        "ledger_signature": signature,
                        "canonical_version": canonical["canonical_version"],
                        "version_label": alias,
                        "dedupe_action": "KEPT_CANONICAL" if alias == canonical["canonical_version"] else "COLLAPSED_ALIAS",
                        "reason": "Ticker/date/price/return ledger is byte-normalized identical after excluding version labels.",
                    }
                )
    return pd.DataFrame(result_rows), pd.DataFrame(audit_rows)


def build_external_results() -> pd.DataFrame:
    metrics = pd.read_csv(EXTERNAL_METRICS)
    trades = pd.read_csv(EXTERNAL_TRADES)
    rows = []
    for (name, version), group in trades.groupby(["strategy_name", "version"], sort=False):
        m = metrics[(metrics["strategy_name"] == name) & (metrics["version"] == version)].iloc[0]
        n = len(group)
        k = int(math.ceil(n * 0.05))
        net_total = group["trade_return"].sum()
        harmonized = group.nlargest(k, "trade_return")["trade_return"].sum() / net_total if net_total != 0 else math.nan
        code = name.split("_", 1)[0]
        rows.append(
            {
                "source_project": "imported_trading_project",
                "source_family": "historical_actual_trades_exact.csv",
                "strategy_code": code,
                "strategy_name": name,
                "version": version,
                "first_signal_date": m["first_signal_date"],
                "last_exit_date": m["last_exit_date"],
                "trades": int(m["trades"]),
                "trades_per_year": m["trades_per_year"],
                "mean_trade_return": m["mean_trade_return"],
                "median_trade_return": m["median_trade_return"],
                "mean_holding_day_return": m["mean_holding_day_return"],
                "median_holding_day_return": m["median_holding_day_return"],
                "top_5pct_trade_count": int(m["top_5pct_trade_count"]),
                "top_5pct_contribution": harmonized,
                "zero_holding_day_trades": int(m["zero_holding_session_trades"]),
                "missing_signal_dates": 0,
                "unique_tickers": int(group["ticker"].nunique()),
                "ledger_signature": ledger_id(group, HASH_COLS_EXTERNAL),
                "canonical_version": version,
                "equivalent_version_count": 1,
                "equivalent_versions": version,
                "years_span": m["years_span"],
                "harmonized_top_5pct_contribution": harmonized,
                "source_reported_top_5pct_contribution": m["top_5pct_contribution"],
                "source_top_5pct_definition": "sum(top ceil(N*5%) trade_return) / sum(positive trade_return)",
                "result_note": "Unique imported selected-trade ledger; harmonized Top 5% uses the 2trading net-sum denominator.",
            }
        )
    out = pd.DataFrame(rows)
    out = out.rename(columns={"missing_signal_dates": "missing_signal_dates"})
    return out


def missing_row(project: str, category: str, canonical: str, version: str, status: str, evidence: str, reason: str) -> dict:
    return {
        "source_project": project,
        "category": category,
        "canonical_strategy": canonical,
        "version_or_variant": version,
        "test_status": status,
        "remaining_evidence": evidence,
        "why_not_in_results": reason,
    }


def build_missing_list() -> pd.DataFrame:
    rows: list[dict] = []
    add = rows.append

    current = [
        ("S01", "ML Regression Trend monthly", "v1", "PARTIALLY_TESTED", "Screener output", "No entry/exit portfolio rules."),
        ("S02", "Trendlines with Breaks backpaint", "v0", "PARTIALLY_TESTED", "Look-ahead visualization", "Abandoned before a valid execution record."),
        ("S05", "RANSAC/ATR Channel Below Mean Reversion", "v1", "TESTED", "Candidate paths and NAV summaries", "No persisted slot-selected ledger."),
        ("S06", "RANSAC/ATR Channel Above Continuation", "v1", "TESTED", "Candidate paths and NAV summaries", "No persisted slot-selected ledger."),
        ("S07", "Bollinger Below Mean Reversion", "v1", "TESTED", "Candidate paths and NAV summaries", "No persisted slot-selected ledger."),
        ("S08", "Bollinger Above Continuation", "v1", "TESTED", "Candidate paths and NAV summaries", "No persisted slot-selected ledger."),
        ("S09", "Below Mean Reversion + ATR Fixed Stop", "v2", "TESTED", "Candidate paths and NAV summaries", "No persisted slot-selected ledger."),
        ("S10", "Above Continuation + ATR Target", "v2", "TESTED", "Candidate paths and NAV summaries", "No persisted slot-selected ledger."),
        ("S11", "Channel AND Bollinger", "v1/v2", "TESTED", "Candidate paths and NAV summaries", "No persisted slot-selected ledger."),
        ("S12", "RMSE×2 + leading indicators", "62 combinations v1/v2", "TESTED", "Candidate paths and aggregate performance", "No persisted slot-selected ledger."),
        ("S13", "RMSE Touch / Pullback / Double Pattern", "v1", "TESTED", "Candidate paths and aggregate performance", "No persisted slot-selected ledger."),
        ("S14", "A1_volatility_breakout", "imported v1 in 2trading", "TESTED", "Raw path and performance summary", "Raw path is not a slot-selected ledger."),
        ("S15", "S8_lw_volatility_breakout", "v1/v2 standalone paths in 2trading", "TESTED", "Raw path and performance summary", "Standalone raw path is not the accepted portfolio ledger."),
        ("S16", "S13_nr7_breakout", "current standalone path in 2trading", "TESTED", "Raw path and performance summary", "Standalone raw path is not the accepted portfolio ledger."),
        ("S17", "S17_fibonacci_retracement_bounce", "imported v1 in 2trading", "TESTED", "Raw path and performance summary", "Raw path is not a slot-selected ledger."),
        ("S18", "S3_darvas_box", "v1/v2 standalone paths in 2trading", "TESTED", "Raw path and performance summary", "Standalone raw path is not the accepted portfolio ledger."),
        ("S19", "Top5 × Channel AND/OR", "v1", "TESTED", "Signals and aggregate performance", "No persisted slot-selected ledger."),
        ("S25", "S8 continuous exit walk-forward", "v1", "TESTED", "Selections and aggregate performance", "Completed selected-trade ledger was not persisted."),
        ("S26", "S8 AI ranking overlays", "target/win/return", "TESTED", "Model outputs and portfolio checks", "Selected buy/sell ledger was not persisted."),
        ("S27", "S8 + S3 diversification/overlap", "v1/v2", "TESTED", "Aggregate NAV and annual results", "Selected buy/sell ledger was not persisted."),
    ]
    for code, name, version, status, evidence, reason in current:
        add(missing_row("2trading", "NO_ELIGIBLE_SELECTED_TRADE_LEDGER", name, f"{code} | {version}", status, evidence, reason))

    planned_2trading = [
        "12-1 cross-sectional relative momentum / sector-neutral relative strength",
        "SPY/sector-factor residual mean reversion",
        "PEAD from earnings surprise and analyst-estimate changes",
        "Value + profitability + financial health + price momentum",
        "Sector residual RMSE2",
        "PCA residual RMSE2",
    ]
    for name in planned_2trading:
        add(missing_row("2trading", "PLANNED_ONLY", name, "idea only", "PLANNED_ONLY", "Proposal text only", "No historical backtest or eligible trade ledger."))

    external_a = [
        ("A1_volatility_breakout", "v1/v2/v3 honest point-in-time capacity", "honest_walkforward_trades.csv"),
        ("S3_darvas_box", "v1 honest point-in-time capacity", "honest_walkforward_trades.csv"),
        ("S8_lw_volatility_breakout", "v1 honest point-in-time capacity", "honest_walkforward_trades.csv"),
        ("S13_nr7_breakout", "v1 honest point-in-time capacity", "honest_walkforward_trades.csv"),
        ("S14_adx_trend_breakout", "v1 honest point-in-time capacity", "honest_walkforward_trades.csv"),
        ("S17_fibonacci_retracement_bounce", "v1 honest point-in-time capacity", "honest_walkforward_trades.csv"),
        ("S21_rsi2_sma200_connors_exit", "v1 capacity final selection", "artifact_build/capacity_journal_best.json"),
        ("S22_rsi_adx_ibs", "v1 capacity final selection", "artifact_build/capacity_journal_best.json"),
        ("S23_momentum_12_1", "v1 weighting/cadence/screen capacity final", "artifact_build/capacity_journal_best.json"),
        ("S24_week52_high_proximity", "v1 band/cadence capacity final", "artifact_build/capacity_journal_best.json"),
    ]
    for name, version, evidence in external_a:
        add(missing_row("imported_trading_project", "SELECTED_RECORD_MISSING_FIELDS", name, version, "TESTED", evidence, "signal_date, entry_price and exit_price are missing."))

    external_b = [
        ("S27_pairs", "v1", "pairs_trading_trades.csv", "Pair-level combined return; two legs lack ticker-level entry/exit prices."),
        ("LETF-S8 infinite buying", "target10/target15", "letf_s8_cycle_log_target*.csv", "Cycle averages multiple buys; individual buy dates and prices are missing."),
        ("LETF-S12 DCA", "12-month", "letf_s12_dca_purchase_log.csv", "Buy records have no matching sell executions."),
    ]
    for name, version, evidence, reason in external_b:
        add(missing_row("imported_trading_project", "NOT_TICKER_ROUND_TRIP", name, version, "TESTED", evidence, reason))

    external_c_groups = {
        "G/A/C": [
            ("A2_timeseries_momentum", "v1/v2/v3"), ("A3_cross_sectional_momentum", "stock/sector-ETF"),
            ("C1_mean_reversion", "v1"), ("C2_support_resistance", "v1"), ("C3_low_volatility", "stock/sector-ETF"),
        ],
        "S1-S20": [
            ("S1_gap_and_go", "v1"), ("S2_vcp_breakout", "v1"), ("S4_rsi2_reversion", "v1"),
            ("S5_high_tight_flag", "v1"), ("S6_new_high_momentum", "v1"), ("S7_ttm_squeeze", "v1"),
            ("S9_ema_pullback_continuation", "v1"), ("S10_turtle_soup_reversal", "v1"),
            ("S11_golden_cross", "v1"), ("S12_episodic_pivot", "v1"), ("S15_week52_low_reversal", "v1"),
            ("S16_turn_of_month", "v1"), ("S18_pre_holiday_effect", "v1"),
            ("S19_double_bottom_breakout", "v1"), ("S20_inverse_head_and_shoulders", "v1"),
        ],
        "Custom exit / overlay": [
            ("C1b_mean_reversion_custom_exit", "v1"), ("C2b_support_resistance_custom_exit", "v1"),
            ("S10b_turtle_soup_custom_exit", "v1"), ("S15b_week52_low_reversal_custom_exit", "v1"),
            ("S17b_fibonacci_bounce_custom_exit", "v1"), ("S20b_inverse_head_and_shoulders_custom_exit", "v1"),
            ("Chandelier Exit overlay", "v1 on A1/A2/S8/S10/S14"),
        ],
        "Momentum screen": [
            ("MOMENTUM_trend_template", "v1"), ("MOMENTUM_cup_handle", "v1"),
            ("MOMENTUM_vcp_surge", "v1"), ("MOMENTUM_vcp_buildup", "v1"),
        ],
        "Event / fundamental": [
            ("INSIDER_CLUSTER", "v1"), ("SHORT_SQUEEZE", "v1"), ("QUALITY", "v1"),
            ("PBR_FSCORE", "v1"), ("VALUE_MOMENTUM", "v1"), ("PBR_FSCORE_VALUE_MOMENTUM", "v1"),
        ],
        "LETF": [
            ("LETF-S1 buy-and-hold", "TQQQ/QLD/QQQ"), ("LETF-S2/S7 MA200 rotation", "no-buffer / +4~4.5%,-3%"),
            ("LETF-S4 HFEA", "55/45"), ("LETF-S5 9Sig", "quarterly 9%"),
            ("LETF-S6 dual momentum GEM", "12-month"), ("LETF-S9 valuation_drawdown_vix", "v1"),
            ("LETF-S10 Faber 10m SMA", "TQQQ/QLD"), ("LETF-S11 vol targeted", "target30%, TQQQ/QLD"),
            ("LETF-S13 Ichimoku rotation", "TQQQ/QLD"),
        ],
        "Recurring / never-sell": [
            ("recurring plain DCA", "TQQQ/QLD/QQQ"), ("recurring 9Sig", "book-literal"),
            ("recurring 9Sig", "contribution-scaled"), ("recurring MA200 rotation", "normal"),
            ("recurring dual momentum rotation", "normal"), ("recurring Ichimoku rotation", "normal"),
            ("recurring disparity rotation", "60MA 92/105"), ("recurring infinite buying", "target10"),
            ("never-sell timing MA200", "normal/inverse"), ("never-sell timing disparity", "normal/inverse"),
            ("never-sell timing Ichimoku", "normal/inverse"), ("never-sell timing dual momentum", "normal/inverse"),
        ],
        "Ensemble / overlay": [
            ("ENSEMBLE_majority_vote_15", "v1"), ("ENSEMBLE_cross_style_confirm", "v1"),
            ("ENSEMBLE_momentum_only_majority", "v1"), ("ENSEMBLE_reversion_only_majority", "v1"),
            ("ENSEMBLE_regime_switch", "v1"), ("pyramiding repeat-signal overlay", "normal/exclude/prioritize"),
        ],
    }
    for family, items in external_c_groups.items():
        for name, version in items:
            add(missing_row("imported_trading_project", f"SUMMARY_ONLY:{family}", name, version, "TESTED", "Strategy-level performance summary", "No eligible selected ticker round-trip ledger."))

    add(missing_row("imported_trading_project", "PARTIALLY_TESTED", "rolling edge-decay meta allocator", "windows 2/3/5 folds", "PARTIALLY_TESTED", "Linked fold returns", "Not a ticker-order backtest."))
    add(missing_row("imported_trading_project", "PARTIALLY_TESTED", "overnight-return anomaly", "diagnostic only", "PARTIALLY_TESTED", "AAPL/MSFT/SPY diagnostic", "No formal strategy execution ledger."))
    for name in ["LETF strategy 3", "LETF strategy 76", "LETF strategy 78", "LETF strategy 79"]:
        add(missing_row("imported_trading_project", "PLANNED_OR_UNKNOWN", name, "UNKNOWN", "PLANNED_ONLY", "Conversation mention only", "Rules and implementation evidence are unavailable."))

    frame = pd.DataFrame(rows)
    semantic = {
        "A1_volatility_breakout": "A1_volatility_breakout",
        "S3_darvas_box": "S3_darvas_box",
        "S8_lw_volatility_breakout": "S8_lw_volatility_breakout",
        "S13_nr7_breakout": "S13_nr7_breakout",
        "S17_fibonacci_retracement_bounce": "S17_fibonacci_retracement_bounce",
    }
    frame["semantic_key"] = frame["canonical_strategy"].map(semantic).fillna(frame["canonical_strategy"].str.casefold())
    merged = []
    for _, group in frame.groupby("semantic_key", sort=False):
        first = group.iloc[0]
        merged.append(
            {
                "canonical_strategy": first["canonical_strategy"],
                "source_projects": " ; ".join(sorted(group["source_project"].unique())),
                "categories": " ; ".join(group["category"].drop_duplicates()),
                "versions_or_variants": " ; ".join(group["version_or_variant"].drop_duplicates()),
                "test_status": " ; ".join(group["test_status"].drop_duplicates()),
                "remaining_evidence": " ; ".join(group["remaining_evidence"].drop_duplicates()),
                "why_not_in_results": " ; ".join(group["why_not_in_results"].drop_duplicates()),
                "merged_source_rows": len(group),
            }
        )
    return pd.DataFrame(merged)


def main() -> None:
    current, dedupe = build_current_results()
    external = build_external_results()
    columns = [
        "source_project", "source_family", "strategy_code", "strategy_name", "canonical_version",
        "equivalent_version_count", "equivalent_versions", "first_signal_date", "last_exit_date",
        "trades", "years_span", "trades_per_year", "mean_trade_return", "median_trade_return",
        "mean_holding_day_return", "median_holding_day_return", "top_5pct_trade_count",
        "harmonized_top_5pct_contribution", "source_reported_top_5pct_contribution",
        "source_top_5pct_definition", "zero_holding_day_trades", "missing_signal_dates",
        "unique_tickers", "ledger_signature", "result_note",
    ]
    combined = pd.concat([current, external], ignore_index=True, sort=False)[columns]
    if combined["ledger_signature"].duplicated().any():
        raise AssertionError("Cross-project or residual duplicate ledger signature remains.")
    missing = build_missing_list()

    RESULTS.mkdir(parents=True, exist_ok=True)
    REPORTS.mkdir(parents=True, exist_ok=True)
    combined.to_csv(OUT_RESULTS, index=False, encoding="utf-8-sig")
    missing.to_csv(OUT_MISSING, index=False, encoding="utf-8-sig")
    dedupe.to_csv(OUT_DEDUPE, index=False, encoding="utf-8-sig")

    removed = int((dedupe["dedupe_action"] == "COLLAPSED_ALIAS").sum())
    report = f"""# 프로젝트 간 전략 결과 통합\n\n작성일: {STAMP}\n\n## 결과표\n\n- 통합 전 결과 행: {len(pd.read_csv(CURRENT_METRICS)) + len(pd.read_csv(EXTERNAL_METRICS)):,}\n- 동일 실제 거래 원장 별칭으로 제거한 행: {removed:,}\n- 통합 후 고유 실제 거래 원장: {len(combined):,}\n- 2trading 고유 원장: {len(current):,}\n- 가져온 프로젝트 고유 원장: {len(external):,}\n- 프로젝트 간 동일 원장: 0\n\n전체 결과는 `{OUT_RESULTS.name}`에 있다. Top 5% Contribution은 통합 비교를 위해\n`상위 ceil(N×5%) trade_return 합 / 전체 trade_return 합`으로 맞췄다. 가져온 프로젝트의\n원래 positive-profit-share 값과 정의는 별도 열에 보존했다.\n\n## 미실행 전략리스트\n\n이 문서에서 미실행은 엄밀히는 **통합 결과표에 넣을 수 있는 적격 실제 선택 왕복 체결이 없음**을 뜻한다.\n테스트 자체가 없었던 전략뿐 아니라 테스트 결과는 있지만 필수 체결 필드가 없는 전략도 포함한다.\n\n- 중복 의미 항목 병합 후 행: {len(missing):,}\n- 상세 목록: `{OUT_MISSING.name}`\n- 중복 판정 내역: `{OUT_DEDUPE.name}`\n\n## 중복 제거 기준\n\n1. 전략 ID 문자열이 같아도 규칙이 다르면 유지했다.\n2. 실제 거래 원장은 ticker, 신호일, 진입·청산일과 가격, 청산사유, 수익률이 모두 같은 경우만 중복으로 접었다.\n3. 접힌 모든 버전 이름은 `equivalent_versions`에 보존했다.\n4. 미실행 목록은 같은 경제적 전략명이 두 프로젝트에 나타난 5개 계열만 한 행으로 합치고, 서로 다른 버전·누락 사유를 모두 남겼다.\n"""
    OUT_REPORT.write_text(report, encoding="utf-8")

    print(f"combined_results={len(combined)}")
    print(f"current_unique_ledgers={len(current)}")
    print(f"external_unique_ledgers={len(external)}")
    print(f"collapsed_alias_rows={removed}")
    print(f"missing_rows={len(missing)}")
    print(f"outputs={OUT_RESULTS}|{OUT_MISSING}|{OUT_DEDUPE}|{OUT_REPORT}")


if __name__ == "__main__":
    main()
