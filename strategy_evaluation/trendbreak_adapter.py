"""Bridge the existing realtime Trendlines-with-Breaks signals to Core v6.

Core uses same-close research execution.  The legacy strategy's next-open and
intraday ATR stop semantics remain outside this bridge, so no-stop Core runs
are not relabelled as historical legacy reproductions.
"""
from __future__ import annotations

from pathlib import Path
import json
import shutil
import sys

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent
RUNTIME = ROOT / ".runtime_pkgs"
if RUNTIME.exists() and str(RUNTIME) not in sys.path:
    sys.path.append(str(RUNTIME))

from src.trading_signals.primitives.config import TRENDLINES_CONFIG
from src.trading_signals.primitives.trendlines import build_trendlines_realtime, compute_atr
from src.trading_signals.primitives.legacy_audit import simulate_long_only
from .snapshot import read_table


def _ohlc(group: pd.DataFrame) -> pd.DataFrame:
    frame = group.copy()
    frame.index = pd.to_datetime(frame.date)
    return pd.DataFrame({
        "Open": frame.split_adj_open.astype(float),
        "High": frame.split_adj_high.astype(float),
        "Low": frame.split_adj_low.astype(float),
        "Close": frame.split_adj_close.astype(float),
        "Volume": pd.to_numeric(frame.get("volume"), errors="coerce"),
    }, index=frame.index).sort_index()


def prepare(source: str | Path, destination: str | Path,
            start: str = "2021-08-24", end: str = "2025-12-31") -> Path:
    source, destination = Path(source), Path(destination)
    if destination.exists():
        raise FileExistsError(f"Refusing to overwrite adapter snapshot: {destination}")
    destination.mkdir(parents=True)
    prices = read_table(source / ("prices.parquet" if (source / "prices.parquet").exists() else "prices.csv"))
    selected = prices[prices.ticker.isin(["AAPL", "NVDA", "SPY"])].copy()
    if set(selected.ticker.unique()) != {"AAPL", "NVDA", "SPY"}:
        raise ValueError("AAPL, NVDA and SPY are required for representative parity")
    selected.to_csv(destination / "prices.csv", index=False)
    securities = pd.read_csv(source / "securities.csv", keep_default_na=False)
    securities[securities.ticker.isin(["AAPL", "NVDA", "SPY"])].to_csv(
        destination / "securities.csv", index=False)
    shutil.copy2(source / "sessions.csv", destination / "sessions.csv")
    manifest = json.loads((source / "manifest.json").read_text(encoding="utf-8"))
    manifest.update(universe_name="Representative TrendBreak AAPL/NVDA",
                    universe_symbols=["AAPL", "NVDA"], parent_snapshot=str(source.resolve()))
    (destination / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    provenance = json.loads((source / "provenance.json").read_text(encoding="utf-8"))
    provenance["derivation"] = "AAPL/NVDA representative subset plus SPY; prices unchanged"
    shutil.copy2(source / "audit.json", destination / "audit.json")
    (destination / "provenance.json").write_text(json.dumps(provenance, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")

    sessions = pd.read_csv(destination / "sessions.csv")
    closes = dict(zip(sessions.date, sessions.close_at))
    features, recomputed = [], []
    for ticker in ("AAPL", "NVDA"):
        frame = _ohlc(selected[selected.ticker.eq(ticker)])
        result = build_trendlines_realtime(frame, TRENDLINES_CONFIG)
        atr = compute_atr(frame, TRENDLINES_CONFIG.length)
        trades = simulate_long_only(result, atr, "break_up", "break_down")
        for trade in trades:
            trade["ticker"] = ticker
            trade["return_pct"] = (trade["exit_price"] / trade["entry_price"] - 1) * 100
            recomputed.append(trade)
        for feature, column in (("trendbreak_entry", "break_up"), ("trendbreak_exit", "break_down")):
            for stamp in result.index[result[column].fillna(False)]:
                day = stamp.date().isoformat()
                if day not in closes:
                    continue
                features.append({"ticker": ticker, "date": day, "feature": feature, "value": 1.0,
                                 "available_at": closes[day], "feature_version": "trendbreak_realtime_v1",
                                 "source_event_id": f"{ticker}:{day}:{feature}"})
    pd.DataFrame(features).to_csv(destination / "features.csv", index=False)
    pd.DataFrame(recomputed).to_csv(destination / "legacy_recomputed_trades.csv", index=False)
    definition = {
        "source_project": "2trading", "source_family": "Trendline independent trades",
        "strategy_code": "TRENDBREAK_TREND_CORE_CLOSE_PROXY",
        "strategy_name": "Trendlines with Breaks trend — Core close proxy",
        "version": "v1_core_close_proxy",
        "experiment_id": "trendbreak_core_semantic_parity", "stage": "BASELINE",
        "hypothesis": "The causal realtime break signals can traverse Core v6 while execution differences remain explicit",
        "changes": "Same signal function; legacy next-open and ATR14x2 intraday stop are intentionally not relabeled as Core close fills",
        "validation_plan": "Compare AAPL/NVDA signal dates and trade semantics with persisted and recomputed legacy ledgers; do not compare returns as equivalent",
        "required_lookback_sessions": 60,
        "parameters": {"entry": {"feature": "trendbreak_entry", "op": "gt", "value": 0.5},
                       "exit": {"feature": "trendbreak_exit", "op": "gt", "value": 0.5},
                       "rank_feature": "trendbreak_entry", "max_holding_sessions": 10000,
                       "feature_max_age_sessions": 0, "allow_multiple_lots_per_ticker": False},
        "backtest": {"start_date": start, "end_date": end}
    }
    (destination / "trendbreak_definition.json").write_text(json.dumps(definition, indent=2, ensure_ascii=False)+"\n", encoding="utf-8")
    return destination


def compare(adapter_snapshot: str | Path, core_run: str | Path, output: str | Path) -> Path:
    adapter_snapshot, core_run, output = Path(adapter_snapshot), Path(core_run), Path(output)
    features = pd.read_csv(adapter_snapshot / "features.csv")
    recomputed = pd.read_csv(adapter_snapshot / "legacy_recomputed_trades.csv")
    core = pd.read_parquet(core_run / "trades.parquet")
    persisted_rows = pd.read_csv(ROOT / "results/expanded_actual_trade_records_2026-09-13.csv", low_memory=False)
    persisted = persisted_rows[persisted_rows.strategy_code.eq("TRENDBREAK_TREND")].copy()
    persisted = persisted[persisted.ticker.isin(["AAPL", "NVDA"])]
    start, end = pd.Timestamp("2021-08-24"), pd.Timestamp("2025-12-31")
    recomputed["entry_date"] = pd.to_datetime(recomputed.entry_date)
    recomputed = recomputed[recomputed.entry_date.between(start, end)]
    persisted["entry_date"] = pd.to_datetime(persisted.entry_date)
    persisted = persisted[persisted.entry_date.between(start, end)]
    rows = []
    for ticker in ("AAPL", "NVDA"):
        r, p, c = (frame[frame.ticker.eq(ticker)] for frame in (recomputed, persisted, core))
        rows.append({"ticker": ticker,
                     "causal_break_up_events": int(((features.ticker == ticker) & (features.feature == "trendbreak_entry")).sum()),
                     "legacy_recomputed_trades": len(r), "legacy_persisted_trades": len(p),
                     "core_proxy_positions": len(c),
                     "legacy_stop_exits": int(r.reason.eq("stop").sum()),
                     "core_stop_exits": 0,
                     "legacy_execution": "signal close -> next session open; intraday fixed ATR stop",
                     "core_execution": "signal close -> same close; feature exit; no intraday stop",
                     "return_comparable": False})
    comparison = pd.DataFrame(rows)
    output.mkdir(parents=True, exist_ok=True)
    comparison.to_csv(output / "semantic_comparison.csv", index=False)
    md = """# TRENDBREAK_TREND 공통 엔진 거래 의미 대조

동일한 `build_trendlines_realtime`의 `break_up`/`break_down`을 사용했다. 신호의 인과성은
유지되지만 체결 의미는 동일하지 않다.

| 구분 | 기존 원장 | Core 연결판 |
|---|---|---|
| 진입 | 신호 다음 세션 시가 | 신호 당일 종가 |
| 신호 청산 | 반대 신호 다음 세션 시가 | 반대 신호 당일 종가 |
| 손절 | 진입가-2×ATR14, 장중 low·gap 반영 | 지원하지 않음 |
| 동시 lot | 종목별 flat일 때만 진입 | 어댑터에서 종목별 1 lot로 제한 |
| 가격 기준 | 과거 저장 당시 dividend-adjusted cache | 검증된 split-only OHLC |

따라서 Core 실행의 수익률은 기존 전략 재현값이 아니며, 신호·슬롯·원장 연결 검증용
`CORE_CLOSE_PROXY` 별도 버전이다. next-open 주문과 장중 stop 체결을 공통 엔진 계약에
추가하기 전에는 기존 `TRENDBREAK_TREND`를 Core 성과로 승격하지 않는다.
"""
    (output / "semantic_comparison.md").write_text(md, encoding="utf-8")
    return output


def main():
    import argparse
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest="command", required=True)
    prep = sub.add_parser("prepare")
    prep.add_argument("--source", required=True); prep.add_argument("--destination", required=True)
    comp = sub.add_parser("compare")
    comp.add_argument("--snapshot", required=True); comp.add_argument("--core-run", required=True); comp.add_argument("--output", required=True)
    args = parser.parse_args()
    if args.command == "prepare": print(prepare(args.source, args.destination))
    else: print(compare(args.snapshot, args.core_run, args.output))


if __name__ == "__main__":
    main()
