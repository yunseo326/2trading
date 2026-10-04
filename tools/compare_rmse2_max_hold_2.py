from __future__ import annotations

import argparse
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import numpy as np
import pandas as pd

from strategy_evaluation.strategy_exit_posthoc import _standard_price_frame, simulate_ticker


ATOM = "channel_rmse_2_0_below_break"
ATR_THRESHOLD = 0.045
SPY60_THRESHOLD = -0.07
SIDE_COST = 0.001


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def add_returns(frame: pd.DataFrame) -> pd.DataFrame:
    out = frame.copy()
    out["holding_day_return"] = (1.0 + out.raw_return).pow(1.0 / out.holding_sessions) - 1.0
    out["net_return"] = (
        out.exit_price * (1.0 - SIDE_COST) / (out.entry_price * (1.0 + SIDE_COST)) - 1.0
    )
    out["net_holding_day_return"] = (
        (1.0 + out.net_return).pow(1.0 / out.holding_sessions) - 1.0
    )
    out["original_holding_bucket"] = pd.cut(
        out.holding_sessions,
        bins=[0, 1, 2, 5, np.inf],
        labels=["1 session", "2 sessions", "3-5 sessions", "6+ sessions"],
    )
    out["year"] = pd.to_datetime(out.date).dt.year
    return out


def metrics(group: pd.DataFrame) -> dict[str, float | int]:
    p10 = group.holding_day_return.quantile(0.10)
    net_p10 = group.net_holding_day_return.quantile(0.10)
    return {
        "count": int(len(group)),
        "mean_holding_sessions": float(group.holding_sessions.mean()),
        "mean_return": float(group.raw_return.mean()),
        "median_return": float(group.raw_return.median()),
        "positive_rate": float(group.raw_return.gt(0).mean()),
        "mean_holding_day_return": float(group.holding_day_return.mean()),
        "median_holding_day_return": float(group.holding_day_return.median()),
        "holding_day_return_over_1pct_rate": float(group.holding_day_return.gt(0.01).mean()),
        "p10_holding_day_return": float(p10),
        "cvar10_holding_day_return": float(
            group.loc[group.holding_day_return.le(p10), "holding_day_return"].mean()
        ),
        "mean_net_return_cost_0_2pct": float(group.net_return.mean()),
        "mean_net_holding_day_return_cost_0_2pct": float(
            group.net_holding_day_return.mean()
        ),
        "p10_net_holding_day_return_cost_0_2pct": float(net_p10),
        "mean_mae": float(group.mae.mean()),
        "mean_mfe": float(group.mfe.mean()),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source-run", required=True)
    parser.add_argument(
        "--output-root", default="results/rmse2_atr45_spy60m7_1r_max_hold_2_comparison"
    )
    args = parser.parse_args()

    root = Path(__file__).resolve().parents[1]
    source = (root / args.source_run).resolve()
    source_manifest_path = source / "manifest.json"
    source_manifest = json.loads(source_manifest_path.read_text(encoding="utf-8"))
    if source_manifest.get("run_id") != "20260922T124005_f7f0f168034c":
        raise ValueError("Unexpected source run")

    detail_paths = [
        root / "experiments/atom_exit_posthoc_runs/20260922T065123_48fe6ae5b6d1/trades.parquet",
        source / "atom_remaining_runs/20260922T161628_ea904b366201/trades.parquet",
    ]
    columns = [
        "ticker", "atom", "r_multiple", "date", "exit_date", "entry_price",
        "exit_price", "stop_price", "target_price", "holding_sessions", "raw_return",
        "status", "exit_reason", "mae", "mfe", "atr14_pct", "spy_return_60",
    ]
    frames = []
    for path in detail_paths:
        frame = pd.read_parquet(path, columns=columns)
        frame = frame.loc[
            frame.atom.eq(ATOM)
            & frame.r_multiple.eq(1.0)
            & frame.status.eq("COMPLETED")
            & frame.holding_sessions.gt(0)
            & frame.atr14_pct.ge(ATR_THRESHOLD)
            & frame.spy_return_60.le(SPY60_THRESHOLD)
        ].copy()
        frames.append(frame)
    original = add_returns(pd.concat(frames, ignore_index=True))
    if original.duplicated(["ticker", "date"]).any():
        raise ValueError("Filtered entries are not unique by ticker/date")

    mapping = pd.read_csv(source / "atom/mapping_registry.csv")
    mapping_row = mapping.loc[mapping.selector.eq(ATOM)].iloc[0]
    exit_atom = str(mapping_row.rule_exit_atom)
    signal_run = root / "experiments/signal_atoms" / str(mapping_row.source_run_id)
    signal_path = signal_run / "signals.parquet"
    exit_events = pd.read_parquet(
        signal_path, columns=["ticker", "date", "atom"], filters=[("atom", "==", exit_atom)]
    )
    exit_events["date"] = pd.to_datetime(exit_events.date)

    snapshot = root / "data/snapshots/6e377cefccd89dab345409d9210cd3060198554250d04ccc21455039fdeeb22f"
    price_path = snapshot / "prices.csv"
    tickers = sorted(original.ticker.unique())
    prices = pd.read_csv(
        price_path,
        usecols=[
            "ticker", "date", "split_adj_open", "split_adj_high", "split_adj_low",
            "split_adj_close", "volume",
        ],
    )
    prices = prices.loc[prices.ticker.isin(tickers)].copy()
    prices["date"] = pd.to_datetime(prices.date)

    simulated = []
    for ticker, entries in original.groupby("ticker", sort=False):
        ticker_prices = prices.loc[prices.ticker.eq(ticker)].sort_values("date")
        price = _standard_price_frame(ticker_prices)
        signals = pd.DataFrame(
            {"entry": 0, "stop_price": np.nan, "exit_signal": False}, index=price.index
        )
        entry_dates = pd.to_datetime(entries.date).tolist()
        stop_by_date = pd.Series(
            entries.stop_price.to_numpy(), index=pd.to_datetime(entries.date)
        )
        shared_entry_dates = signals.index.intersection(stop_by_date.index)
        signals.loc[shared_entry_dates, "entry"] = 1
        signals.loc[shared_entry_dates, "stop_price"] = stop_by_date.reindex(
            shared_entry_dates
        ).to_numpy()
        ticker_exits = exit_events.loc[exit_events.ticker.eq(ticker), "date"]
        signals.loc[signals.index.intersection(ticker_exits), "exit_signal"] = True
        result = simulate_ticker(price, signals, entry_dates, ATOM, 1.0, 2)
        result.insert(0, "ticker", ticker)
        simulated.append(result)
    max2 = pd.concat(simulated, ignore_index=True)
    if not max2.status.eq("COMPLETED").all():
        raise ValueError(f"Unexpected max-hold statuses: {max2.status.value_counts().to_dict()}")
    max2 = add_returns(max2)

    original_keys = original[["ticker", "date"]].sort_values(["ticker", "date"])
    max2_keys = max2[["ticker", "date"]].sort_values(["ticker", "date"])
    if not original_keys.reset_index(drop=True).equals(max2_keys.reset_index(drop=True)):
        raise ValueError("Max-hold simulation did not preserve entry keys")

    run_id = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    output = root / args.output_root / run_id
    output.mkdir(parents=True)

    summary_rows = []
    for cohort, frame in [("ORIGINAL_EXIT", original), ("MAX_HOLD_2", max2)]:
        summary_rows.append({"cohort": cohort, **metrics(frame)})
    summary = pd.DataFrame(summary_rows)
    summary.to_csv(output / "overall_comparison.csv", index=False)

    paired = original[
        [
            "ticker", "date", "exit_date", "holding_sessions", "original_holding_bucket", "exit_reason",
            "raw_return", "holding_day_return", "net_return", "net_holding_day_return",
            "mae", "mfe",
        ]
    ].merge(
        max2[
            [
                "ticker", "date", "exit_date", "holding_sessions", "exit_reason", "raw_return",
                "holding_day_return", "net_return", "net_holding_day_return", "mae", "mfe",
            ]
        ],
        on=["ticker", "date"],
        suffixes=("_original", "_max2"),
        validate="one_to_one",
    )
    paired["trade_return_delta"] = paired.raw_return_max2 - paired.raw_return_original
    paired["holding_day_return_delta"] = (
        paired.holding_day_return_max2 - paired.holding_day_return_original
    )
    paired["net_holding_day_return_delta"] = (
        paired.net_holding_day_return_max2 - paired.net_holding_day_return_original
    )
    paired.to_parquet(output / "paired_trades.parquet", index=False)

    affected = paired.loc[paired.holding_sessions_original.gt(2)]
    paired_summary = pd.DataFrame(
        [
            {
                "count": len(paired),
                "affected_count": len(affected),
                "affected_share": len(affected) / len(paired),
                "unchanged_count": int(paired.holding_sessions_original.le(2).sum()),
                "mean_trade_return_delta": paired.trade_return_delta.mean(),
                "mean_holding_day_return_delta": paired.holding_day_return_delta.mean(),
                "mean_net_holding_day_return_delta": paired.net_holding_day_return_delta.mean(),
                "affected_mean_trade_return_delta": affected.trade_return_delta.mean(),
                "affected_mean_holding_day_return_delta": affected.holding_day_return_delta.mean(),
                "affected_improved_rate": affected.trade_return_delta.gt(0).mean(),
                "affected_worsened_rate": affected.trade_return_delta.lt(0).mean(),
            }
        ]
    )
    paired_summary.to_csv(output / "paired_delta_summary.csv", index=False)

    bucket_rows = []
    for bucket, part in paired.groupby("original_holding_bucket", observed=True):
        for cohort, prefix in [("ORIGINAL_EXIT", "original"), ("MAX_HOLD_2", "max2")]:
            renamed = pd.DataFrame(
                {
                    "holding_sessions": part[f"holding_sessions_{prefix}"],
                    "raw_return": part[f"raw_return_{prefix}"],
                    "holding_day_return": part[f"holding_day_return_{prefix}"],
                    "net_return": part[f"net_return_{prefix}"],
                    "net_holding_day_return": part[f"net_holding_day_return_{prefix}"],
                    "mae": part[f"mae_{prefix}"],
                    "mfe": part[f"mfe_{prefix}"],
                }
            )
            bucket_rows.append(
                {"original_holding_bucket": str(bucket), "cohort": cohort, **metrics(renamed)}
            )
    buckets = pd.DataFrame(bucket_rows)
    buckets.to_csv(output / "original_holding_bucket_comparison.csv", index=False)

    exits = (
        max2.groupby("exit_reason")
        .agg(
            count=("raw_return", "size"),
            mean_return=("raw_return", "mean"),
            mean_holding_day_return=("holding_day_return", "mean"),
            mean_net_holding_day_return_cost_0_2pct=("net_holding_day_return", "mean"),
            mean_holding_sessions=("holding_sessions", "mean"),
            mean_mae=("mae", "mean"),
        )
        .reset_index()
    )
    exits["share"] = exits["count"] / len(max2)
    exits.to_csv(output / "max_hold_2_exit_reason.csv", index=False)

    yearly = []
    for cohort, frame in [("ORIGINAL_EXIT", original), ("MAX_HOLD_2", max2)]:
        for year, part in frame.groupby("year"):
            yearly.append({"cohort": cohort, "year": int(year), **metrics(part)})
    pd.DataFrame(yearly).to_csv(output / "yearly_comparison.csv", index=False)

    base = summary.loc[summary.cohort.eq("ORIGINAL_EXIT")].iloc[0]
    cap = summary.loc[summary.cohort.eq("MAX_HOLD_2")].iloc[0]
    report = "\n".join(
        [
            "# RMSE2 필터 전략의 최대 2세션 청산 비교",
            "",
            f"- 사건 수: {int(base['count']):,}",
            f"- 평균 거래수익률: {base.mean_return:.4%} → {cap.mean_return:.4%}",
            f"- 평균 보유세션: {base.mean_holding_sessions:.3f} → {cap.mean_holding_sessions:.3f}",
            f"- 평균 보유세션당 수익률: {base.mean_holding_day_return:.4%} → {cap.mean_holding_day_return:.4%}",
            f"- 비용후 평균 보유세션당 수익률: {base.mean_net_holding_day_return_cost_0_2pct:.4%} → {cap.mean_net_holding_day_return_cost_0_2pct:.4%}",
            f"- P10 세션당 수익률: {base.p10_holding_day_return:.4%} → {cap.p10_holding_day_return:.4%}",
            f"- CVaR10 세션당 수익률: {base.cvar10_holding_day_return:.4%} → {cap.cvar10_holding_day_return:.4%}",
            f"- 평균 MAE: {base.mean_mae:.4%} → {cap.mean_mae:.4%}",
            f"- 2세션 상한 영향 거래: {len(affected):,}건 ({len(affected) / len(paired):.2%})",
            f"- 영향 거래 중 거래수익 개선 비율: {affected.trade_return_delta.gt(0).mean():.2%}",
            f"- 영향 거래 평균 세션당 수익률 변화: {affected.holding_day_return_delta.mean():+.4%}p",
            "",
            "2세션 상한은 매 세션 stop, 1R target, return-inside를 먼저 평가하고, "
            "어느 것도 발생하지 않은 경우 두 번째 세션 종가에 청산했다.",
            "이 결과는 사후 필터 사건 비교이며 포트폴리오 또는 독립 OOS가 아니다.",
            "",
        ]
    )
    (output / "analysis_report.md").write_text(report, encoding="utf-8")
    (output / "analysis_report.html").write_text(
        "<!doctype html><meta charset='utf-8'><title>RMSE2 max hold 2</title>"
        "<style>body{font-family:Arial,sans-serif;max-width:1200px;margin:40px auto}"
        "table{border-collapse:collapse}th,td{padding:6px 9px;border:1px solid #ccc}"
        "th{background:#17365d;color:white}</style>"
        + f"<pre>{report}</pre>"
        + summary.to_html(index=False)
        + paired_summary.to_html(index=False)
        + buckets.to_html(index=False)
        + exits.to_html(index=False),
        encoding="utf-8",
    )

    inputs = [*detail_paths, source_manifest_path, source / "atom/mapping_registry.csv", signal_path, price_path, Path(__file__).resolve()]
    outputs = [
        "overall_comparison.csv", "original_holding_bucket_comparison.csv",
        "max_hold_2_exit_reason.csv", "yearly_comparison.csv", "paired_delta_summary.csv",
        "paired_trades.parquet",
        "analysis_report.md", "analysis_report.html",
    ]
    manifest = {
        "contract": "RMSE2_ATR45_SPY60M7_1R_MAX_HOLD_2_COMPARISON_V1",
        "run_id": run_id,
        "status": "COMPLETED",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "source_run_id": source_manifest["run_id"],
        "scope": "PAIRED_POSTHOC_EVENT_RESIMULATION_NOT_OOS_NOT_PORTFOLIO",
        "definition": {
            "entry_atom": ATOM,
            "atr14_pct_ge": ATR_THRESHOLD,
            "spy_return_60_le": SPY60_THRESHOLD,
            "r_multiple": 1.0,
            "candidate_max_holding_sessions": 2,
            "same_bar_priority": ["STOP", "TARGET", "RULE_EXIT", "MAX_HOLD"],
            "round_trip_cost_sensitivity": 0.002,
        },
        "input_hashes": {str(path.relative_to(root)): sha256(path) for path in inputs},
        "output_hashes": {name: sha256(output / name) for name in outputs},
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    print(output)


if __name__ == "__main__":
    main()
