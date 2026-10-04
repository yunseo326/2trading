"""Post-hoc concentration and entry-condition analysis for the Core S8 run.

This is deliberately not an EDA over all atoms and not a new backtest. It reads
one completed S8 Core ledger, enriches its actual fills with close-known signal-
date conditions, and writes a versioned diagnostic bundle.
"""
from __future__ import annotations

import argparse
import json
import math
import uuid
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
from itertools import combinations
from pathlib import Path

import numpy as np
import pandas as pd

from strategy_evaluation.storage import file_hash, write_json


ROOT = Path(__file__).resolve().parent
DEFAULT_CORE_RUN = ROOT / "experiments/s8_common_contract_core/20260919T103518_2141df3e7607"
DEFAULT_OUTPUT_ROOT = ROOT / "results/s8_posthoc_analysis"
FEATURES = [
    "atr_pct", "atr_change_5", "ret_5", "ret_20", "ret_60", "sma20_gap",
    "sma50_gap", "sma200_gap", "distance_high_20", "distance_high_252",
    "volume_ratio_20", "prior_range_pct", "gap_return", "intraday_return",
    "close_location", "signal_excess", "log_dollar_volume", "spy_ret_20",
    "spy_sma200_gap", "spy_volatility_20", "entry_rank", "rank_percentile",
    "candidate_count",
]


def _num(value):
    if pd.isna(value) or np.isinf(value):
        return None
    return float(value)


def _wilder_atr(frame: pd.DataFrame, period: int = 14) -> pd.Series:
    previous = frame.close.shift(1)
    true_range = pd.concat([
        frame.high - frame.low,
        (frame.high - previous).abs(),
        (frame.low - previous).abs(),
    ], axis=1).max(axis=1)
    return true_range.ewm(alpha=1.0 / period, adjust=False, min_periods=period).mean()


def price_features(frame: pd.DataFrame) -> pd.DataFrame:
    """Calculate only same-day-close-known or prior-history conditions."""
    f = frame.sort_values("date").drop_duplicates("date", keep="last").copy()
    f = f.set_index("date")
    atr = _wilder_atr(f)
    atr_pct = atr / f.close
    prior_range = (f.high.shift(1) - f.low.shift(1))
    threshold = f.open + 0.5 * prior_range
    range_now = (f.high - f.low).replace(0, np.nan)
    result = pd.DataFrame(index=f.index)
    result["atr_pct"] = atr_pct
    result["atr_change_5"] = atr_pct / atr_pct.shift(5) - 1
    for period in (5, 20, 60):
        result[f"ret_{period}"] = f.close.pct_change(period, fill_method=None)
    for period in (20, 50, 200):
        result[f"sma{period}_gap"] = f.close / f.close.rolling(period, min_periods=period).mean() - 1
    result["distance_high_20"] = f.close / f.high.rolling(20, min_periods=20).max() - 1
    result["distance_high_252"] = f.close / f.high.rolling(252, min_periods=252).max() - 1
    result["volume_ratio_20"] = f.volume / f.volume.rolling(20, min_periods=20).mean()
    result["prior_range_pct"] = prior_range / f.close.shift(1)
    result["gap_return"] = f.open / f.close.shift(1) - 1
    result["intraday_return"] = f.close / f.open - 1
    result["close_location"] = (f.close - f.low) / range_now
    result["signal_excess"] = f.close / threshold - 1
    result["log_dollar_volume"] = np.log(f.close * f.volume.replace(0, np.nan))
    return result.reset_index()


def concentration_metrics(returns: pd.Series) -> tuple[pd.DataFrame, dict]:
    values = pd.to_numeric(returns, errors="coerce").dropna().sort_values(ascending=False).reset_index(drop=True)
    positive = values[values > 0]
    negative = values[values < 0]
    net_sum, positive_sum = float(values.sum()), float(positive.sum())
    rows = []
    for share in (.01, .05, .10, .20):
        count = max(1, math.ceil(len(values) * share))
        top_sum = float(values.head(count).sum())
        rows.append({
            "top_trade_fraction": share,
            "top_trade_count": count,
            "top_return_sum": top_sum,
            "share_of_positive_profit": top_sum / positive_sum if positive_sum else None,
            "share_of_net_return_sum": top_sum / net_sum if net_sum else None,
            "net_return_sum_after_removal": net_sum - top_sum,
            "mean_return_after_removal": _num(values.iloc[count:].mean()),
            "remaining_net_positive": bool(net_sum - top_sum > 0),
        })
    descending_cumulative = values.cumsum().to_numpy()
    dependency_count = int(np.searchsorted(descending_cumulative, net_sum, side="left") + 1) if net_sum > 0 else 0
    positive_cumulative = positive.cumsum().to_numpy()
    half_positive_count = int(np.searchsorted(positive_cumulative, positive_sum * .5, side="left") + 1) if positive_sum > 0 else 0
    summary = {
        "completed_trades": int(len(values)),
        "winning_trades": int(len(positive)),
        "losing_trades": int(len(negative)),
        "win_rate": _num((values > 0).mean()),
        "net_return_sum_fixed_notional_units": net_sum,
        "positive_return_sum": positive_sum,
        "negative_return_sum": float(negative.sum()),
        "largest_trades_whose_sum_equals_total_net": dependency_count,
        "largest_trade_fraction_whose_sum_equals_total_net": dependency_count / len(values) if len(values) else None,
        "largest_winners_for_half_positive_profit": half_positive_count,
        "winner_fraction_for_half_positive_profit": half_positive_count / len(positive) if len(positive) else None,
    }
    return pd.DataFrame(rows), summary


def _load_entry_features(trades: pd.DataFrame, prices_path: Path) -> pd.DataFrame:
    columns = ["ticker", "date", "split_adj_open", "split_adj_high", "split_adj_low",
               "split_adj_close", "volume"]
    prices = pd.read_csv(prices_path, usecols=columns).rename(columns={
        "split_adj_open": "open", "split_adj_high": "high", "split_adj_low": "low",
        "split_adj_close": "close",
    })
    prices["date"] = pd.to_datetime(prices.date)
    needed = set(trades.ticker.astype(str)) | {"SPY"}
    prices = prices[prices.ticker.isin(needed)].copy()
    pieces = []
    for ticker, group in prices.groupby("ticker", sort=False):
        calculated = price_features(group.drop(columns="ticker"))
        calculated.insert(0, "ticker", ticker)
        pieces.append(calculated)
    feature_frame = pd.concat(pieces, ignore_index=True)
    spy = feature_frame[feature_frame.ticker.eq("SPY")][["date", "ret_20", "sma200_gap"]].rename(columns={
        "ret_20": "spy_ret_20", "sma200_gap": "spy_sma200_gap",
    })
    spy_prices = prices[prices.ticker.eq("SPY")].sort_values("date")
    spy_prices["spy_volatility_20"] = spy_prices.close.pct_change(fill_method=None).rolling(20, min_periods=20).std()
    spy = spy.merge(spy_prices[["date", "spy_volatility_20"]], on="date", how="left")
    stock = feature_frame[~feature_frame.ticker.eq("SPY")]
    enriched = trades.merge(stock, left_on=["ticker", "entry_date"], right_on=["ticker", "date"], how="left")
    return enriched.merge(spy, left_on="entry_date", right_on="date", how="left", suffixes=("", "_spy")).drop(columns=["date", "date_spy"])


def _add_candidate_context(enriched: pd.DataFrame, signals: pd.DataFrame) -> pd.DataFrame:
    signals = signals.copy()
    signals["date"] = pd.to_datetime(signals.date)
    daily = signals.groupby("date").agg(candidate_count=("ticker", "size"),
                                         filled_count=("decision", lambda x: int(x.eq("FILLED").sum()))).reset_index()
    out = enriched.merge(daily, left_on="entry_date", right_on="date", how="left").drop(columns="date")
    denominator = (out.candidate_count - 1).replace(0, np.nan)
    out["rank_percentile"] = 1 - (out.entry_rank - 1) / denominator
    out["rank_percentile"] = out.rank_percentile.fillna(1.0)
    return out


def _feature_profiles(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    groups = ["LOSS_OR_FLAT", "ORDINARY_WIN", "TOP_5PCT_SUCCESS"]
    for feature in FEATURES:
        all_values = pd.to_numeric(frame[feature], errors="coerce")
        rest = all_values[~frame.is_top_success]
        elite = all_values[frame.is_top_success]
        pooled = all_values.std(ddof=1)
        for name in groups:
            mask = frame.outcome_group.eq(name)
            values = all_values[mask].dropna()
            rows.append({"feature": feature, "outcome_group": name, "count": len(values),
                         "mean": _num(values.mean()), "median": _num(values.median()),
                         "p25": _num(values.quantile(.25)), "p75": _num(values.quantile(.75)),
                         "elite_vs_rest_standardized_mean_difference":
                             _num((elite.mean() - rest.mean()) / pooled) if name == "TOP_5PCT_SUCCESS" and pooled else None})
    return pd.DataFrame(rows)


def _feature_bins(frame: pd.DataFrame) -> pd.DataFrame:
    rows = []
    positive_sum = frame.loc[frame.trade_return > 0, "trade_return"].sum()
    for feature in FEATURES:
        values = pd.to_numeric(frame[feature], errors="coerce")
        valid = values.notna()
        if valid.sum() < 20 or values[valid].nunique() < 4:
            continue
        bins = pd.qcut(values[valid].rank(method="first"), 5, labels=["Q1", "Q2", "Q3", "Q4", "Q5"])
        work = frame.loc[valid, ["trade_return", "is_top_success"]].copy()
        work["bin"] = bins
        for label, group in work.groupby("bin", observed=True):
            rows.append({"feature": feature, "bin": str(label), "count": len(group),
                         "top_success_count": int(group.is_top_success.sum()),
                         "top_success_rate": _num(group.is_top_success.mean()),
                         "mean_trade_return": _num(group.trade_return.mean()),
                         "median_trade_return": _num(group.trade_return.median()),
                         "win_rate": _num(group.trade_return.gt(0).mean()),
                         "positive_profit_share": _num(group.loc[group.trade_return > 0, "trade_return"].sum() / positive_sum)})
    return pd.DataFrame(rows)


def _wilson_lower(successes: int, count: int, z: float = 1.96) -> float:
    if count == 0:
        return float("nan")
    p = successes / count
    denominator = 1 + z * z / count
    center = p + z * z / (2 * count)
    spread = z * math.sqrt(p * (1 - p) / count + z * z / (4 * count * count))
    return (center - spread) / denominator


def _condition_rules(frame: pd.DataFrame, min_count: int = 100) -> tuple[pd.DataFrame, dict[str, pd.Series]]:
    conditions: dict[str, pd.Series] = {}
    numeric = frame[FEATURES].apply(pd.to_numeric, errors="coerce")
    for feature in FEATURES:
        values = numeric[feature]
        if values.notna().sum() < min_count or values.nunique() < 4:
            continue
        q25, q75 = values.quantile([.25, .75])
        conditions[f"{feature} <= Q25 ({q25:.6g})"] = values.le(q25) & values.notna()
        conditions[f"{feature} >= Q75 ({q75:.6g})"] = values.ge(q75) & values.notna()
    conditions["SPY above SMA200"] = frame.spy_sma200_gap.gt(0)
    conditions["SPY 20-session return > 0"] = frame.spy_ret_20.gt(0)
    conditions["entry rank <= 3"] = frame.entry_rank.le(3)
    conditions["signal closes in upper 25% of bar"] = frame.close_location.ge(.75)
    conditions["volume >= 1.5x 20-session average"] = frame.volume_ratio_20.ge(1.5)
    conditions["within 5% of 252-session high"] = frame.distance_high_252.ge(-.05)
    baseline = frame.is_top_success.mean()
    candidates = [(name, mask) for name, mask in conditions.items()]
    candidates += [(f"{left} AND {right}", lmask & rmask)
                   for (left, lmask), (right, rmask) in combinations(list(conditions.items()), 2)]
    rows = []
    for name, mask in candidates:
        group = frame[mask.fillna(False)]
        if len(group) < min_count:
            continue
        successes = int(group.is_top_success.sum())
        rate = successes / len(group)
        rows.append({"condition": name, "count": len(group), "coverage": len(group) / len(frame),
                     "top_success_count": successes, "top_success_rate": rate,
                     "top_success_lift": rate / baseline if baseline else None,
                     "top_success_rate_wilson_lower": _wilson_lower(successes, len(group)),
                     "mean_trade_return": _num(group.trade_return.mean()),
                     "median_trade_return": _num(group.trade_return.median()),
                     "win_rate": _num(group.trade_return.gt(0).mean()),
                     "positive_profit_sum": _num(group.loc[group.trade_return > 0, "trade_return"].sum()),
                     "net_return_sum": _num(group.trade_return.sum())})
    result = pd.DataFrame(rows)
    if not result.empty:
        result = result.sort_values(["top_success_rate_wilson_lower", "mean_trade_return", "count"], ascending=False)
    return result, conditions


def _stability(frame: pd.DataFrame, rules: pd.DataFrame, conditions: dict[str, pd.Series]) -> pd.DataFrame:
    rows = []
    for name in rules.head(25).condition if not rules.empty else []:
        mask = conditions.get(name)
        if mask is None and " AND " in name:
            left, right = name.split(" AND ", 1)
            mask = conditions[left] & conditions[right]
        for year, group in frame[mask.fillna(False)].groupby(frame.entry_date.dt.year):
            rows.append({"condition": name, "entry_year": int(year), "count": len(group),
                         "top_success_count": int(group.is_top_success.sum()),
                         "mean_trade_return": _num(group.trade_return.mean()),
                         "win_rate": _num(group.trade_return.gt(0).mean())})
    return pd.DataFrame(rows)


def _contribution_tables(frame: pd.DataFrame):
    total_positive = frame.loc[frame.trade_return > 0, "trade_return"].sum()
    ticker = frame.groupby("ticker").agg(trade_count=("trade_return", "size"),
        win_rate=("trade_return", lambda x: x.gt(0).mean()), mean_trade_return=("trade_return", "mean"),
        net_return_sum=("trade_return", "sum"), top_success_count=("is_top_success", "sum")).reset_index()
    ticker["positive_profit_share"] = ticker.ticker.map(
        frame[frame.trade_return > 0].groupby("ticker").trade_return.sum()) / total_positive
    ticker = ticker.sort_values("net_return_sum", ascending=False)
    yearly = frame.assign(entry_year=frame.entry_date.dt.year).groupby("entry_year").agg(
        trade_count=("trade_return", "size"), win_rate=("trade_return", lambda x: x.gt(0).mean()),
        mean_trade_return=("trade_return", "mean"), net_return_sum=("trade_return", "sum"),
        top_success_count=("is_top_success", "sum")).reset_index()
    return ticker, yearly


def _write_report(output: Path, summary: dict, concentration: pd.DataFrame, profiles: pd.DataFrame,
                  bins: pd.DataFrame, rules: pd.DataFrame, top_trades: pd.DataFrame):
    top5 = concentration.loc[concentration.top_trade_fraction.eq(.05)].iloc[0]
    top10 = concentration.loc[concentration.top_trade_fraction.eq(.10)].iloc[0]
    verdict = "상위 5% 제거 후에도 총합이 양수여서 극소수 성공만으로 유지되지는 않습니다."
    if not top5.remaining_net_positive:
        verdict = "상위 5%를 제거하면 총합이 음수로 바뀌어 소수 성공 의존도가 높습니다."
    elif not top10.remaining_net_positive:
        verdict += " 그러나 상위 10%를 제거하면 음수로 바뀌므로 넓은 우측 꼬리에는 의존합니다."
    elite_profiles = profiles[profiles.outcome_group.eq("TOP_5PCT_SUCCESS")].sort_values(
        "elite_vs_rest_standardized_mean_difference", key=lambda x: x.abs(), ascending=False).head(12)
    cols = ["ticker", "entry_date", "exit_date", "trade_return", "entry_rank", "atr_pct", "ret_20",
            "distance_high_252", "volume_ratio_20", "signal_excess", "spy_sma200_gap"]
    important_bins = bins[bins.feature.isin([
        "atr_pct", "prior_range_pct", "intraday_return", "distance_high_252",
        "signal_excess", "entry_rank", "spy_volatility_20", "volume_ratio_20",
    ])]
    (output / "analysis_report.html").write_text(
        "<!doctype html><html lang='ko'><meta charset='utf-8'><title>S8 사후분석</title>"
        "<style>body{font:15px sans-serif;max-width:1400px;margin:32px auto;padding:20px;line-height:1.55}"
        "table{border-collapse:collapse;font-size:13px;display:block;overflow:auto}th,td{padding:6px;border-bottom:1px solid #ddd;text-align:right}"
        "th:first-child,td:first-child{text-align:left}.warn{background:#fff4d6;padding:14px}.key{background:#edf7ed;padding:14px}</style>"
        f"<h1>S8 공통계약 사후분석</h1><div class='key'><b>집중도 판단:</b> {escape(verdict)} "
        f"완료 거래 {summary['completed_trades']:,}건 중 가장 큰 {summary['largest_trades_whose_sum_equals_total_net']}건"
        f"({summary['largest_trade_fraction_whose_sum_equals_total_net']:.1%})의 합이 전체 순수익 합과 같습니다.</div>"
        "<div class='warn'><b>사후 탐색:</b> 전체 2015–2025 결과를 본 뒤 조건을 찾았습니다. 다중 탐색, 겹치는 거래, "
        "현재 구성종목 생존편향이 있으므로 아래 조건은 설명 후보이지 신규 진입 규칙이나 OOS 증거가 아닙니다. "
        "신호일 종가 조건과 같은 종가 체결을 사용한 기존 연구 계약도 유지됩니다.</div>"
        f"<h2>수익 집중도</h2>{concentration.to_html(index=False)}"
        f"<h2>상위 성공 거래의 가장 다른 진입 특성</h2>{elite_profiles.to_html(index=False)}"
        f"<h2>핵심 특성 분위수별 결과</h2>{important_bins.to_html(index=False)}"
        f"<h2>사후 조건 조합 상위표</h2>{rules.head(25).to_html(index=False)}"
        f"<h2>상위 성공 거래 사례</h2>{top_trades[cols].head(30).to_html(index=False)}"
        "<p>원본 표: <a href='summary.json'>summary.json</a> · <a href='enriched_trades.parquet'>enriched_trades.parquet</a> · "
        "<a href='feature_group_profiles.csv'>feature_group_profiles.csv</a> · <a href='feature_bins.csv'>feature_bins.csv</a> · "
        "<a href='condition_rules.csv'>condition_rules.csv</a> · <a href='condition_year_stability.csv'>condition_year_stability.csv</a></p></html>",
        encoding="utf-8",
    )


def run_analysis(core_run: Path = DEFAULT_CORE_RUN, output_root: Path = DEFAULT_OUTPUT_ROOT) -> Path:
    core_run, output_root = Path(core_run).resolve(), Path(output_root).resolve()
    config = json.loads((core_run / "run_config.json").read_text(encoding="utf-8"))
    if config.get("run_status") != "COMPLETED" or config.get("strategy_code") != "S8_COMMON_CONTRACT_CORE":
        raise ValueError("Expected the completed S8 common-contract Core run")
    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S") + "_" + uuid.uuid4().hex[:12]
    output = output_root / run_id
    output.mkdir(parents=True, exist_ok=False)
    manifest = {"analysis_contract": "S8_POSTHOC_ENTRY_CONDITIONS_V1", "analysis_run_id": run_id,
                "status": "RUNNING", "created_at": datetime.now(timezone.utc).isoformat(),
                "source_core_run_id": config["run_id"], "source_core_run_path": str(core_run),
                "scope": "POSTHOC_EXPLANATORY_NOT_EDA_NOT_BACKTEST_NOT_OOS",
                "analysis_code_sha256": file_hash(Path(__file__))}
    write_json(output / "manifest.json", manifest)
    try:
        trades = pd.read_parquet(core_run / "trades.parquet")
        trades = trades[trades.status.eq("COMPLETED")].copy()
        trades["entry_date"] = pd.to_datetime(trades.entry_date)
        trades["exit_date"] = pd.to_datetime(trades.exit_date)
        signals = pd.read_parquet(core_run / "signal_journal.parquet")
        concentration, summary = concentration_metrics(trades.trade_return)
        elite_count = max(1, math.ceil(len(trades) * .05))
        elite_ids = set(trades.nlargest(elite_count, "trade_return").position_id)
        trades["is_top_success"] = trades.position_id.isin(elite_ids)
        trades["outcome_group"] = np.where(trades.is_top_success, "TOP_5PCT_SUCCESS",
            np.where(trades.trade_return.gt(0), "ORDINARY_WIN", "LOSS_OR_FLAT"))
        snapshot = Path(config["snapshot_path"])
        enriched = _load_entry_features(trades, snapshot / "prices.csv")
        enriched = _add_candidate_context(enriched, signals)
        profiles = _feature_profiles(enriched)
        bins = _feature_bins(enriched)
        rules, conditions = _condition_rules(enriched)
        stability = _stability(enriched, rules, conditions)
        ticker, yearly = _contribution_tables(enriched)
        top_trades = enriched.sort_values("trade_return", ascending=False)

        summary.update({"elite_definition": "TOP_5_PERCENT_OF_ALL_COMPLETED_TRADES_BY_NET_RETURN",
                        "elite_trade_count": elite_count,
                        "elite_minimum_trade_return": _num(top_trades.iloc[elite_count - 1].trade_return),
                        "interpretation": "POSTHOC_ASSOCIATION_ONLY_REQUIRES_TEMPORAL_VALIDATION"})
        tables = {
            "concentration.csv": concentration,
            "feature_group_profiles.csv": profiles,
            "feature_bins.csv": bins,
            "condition_rules.csv": rules,
            "condition_year_stability.csv": stability,
            "ticker_contribution.csv": ticker,
            "year_contribution.csv": yearly,
            "top_success_trades.csv": top_trades.head(elite_count),
        }
        enriched.to_parquet(output / "enriched_trades.parquet", index=False)
        for name, table in tables.items():
            table.to_csv(output / name, index=False)
        write_json(output / "summary.json", summary)
        _write_report(output, summary, concentration, profiles, bins, rules, top_trades)
        manifest.update(status="COMPLETED", finished_at=datetime.now(timezone.utc).isoformat(),
            source_files={name: file_hash(core_run / name) for name in ("run_config.json", "trades.parquet", "signal_journal.parquet")},
            snapshot_files={"prices.csv": file_hash(snapshot / "prices.csv"), "manifest.json": file_hash(snapshot / "manifest.json")})
        output_names = [*tables, "enriched_trades.parquet", "summary.json", "analysis_report.html"]
        manifest["output_files"] = {name: file_hash(output / name) for name in output_names}
        write_json(output / "manifest.json", manifest)
    except Exception as exc:
        manifest.update(status="FAILED", finished_at=datetime.now(timezone.utc).isoformat(),
                        error=f"{type(exc).__name__}: {exc}")
        write_json(output / "manifest.json", manifest)
        raise
    return output


def main():
    parser = argparse.ArgumentParser(description="Post-hoc S8 success concentration and entry conditions")
    parser.add_argument("--core-run", type=Path, default=DEFAULT_CORE_RUN)
    parser.add_argument("--output-root", type=Path, default=DEFAULT_OUTPUT_ROOT)
    args = parser.parse_args()
    print(run_analysis(args.core_run, args.output_root))


if __name__ == "__main__":
    main()
