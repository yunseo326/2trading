"""Top5 전략을 2010~2026 기간과 1% 손절위험 배분으로 다시 비교한다.

후보군/신호/청산/보유한도/우선순위/비용은 2trading 실험을 유지하고,
기간과 자금배분만 기존 trading 실험에 맞춘다. 원본 결과는 덮어쓰지 않는다.
"""

from __future__ import annotations

import heapq
from pathlib import Path

import numpy as np
import pandas as pd

import backtest_top5_channel_combinations as top5


ROOT = Path(__file__).parent
SOURCE_CACHE = Path(r"C:\Users\SAMSUNG\trading\data_cache")
RESULTS = ROOT / "results"
START = pd.Timestamp("2010-01-01")
END = pd.Timestamp("2026-08-10")
INITIAL_CAPITAL = 100_000.0
RISK_PCT = 0.01


def load_long_price(ticker: str) -> pd.DataFrame | None:
    matches = sorted(SOURCE_CACHE.glob(f"US_{ticker}_2006-09-01_*.parquet"))
    if not matches:
        return None
    # 가장 최근 종료일 파일을 사용한다.
    df = pd.read_parquet(matches[-1]).sort_index()
    df.index = pd.to_datetime(df.index).tz_localize(None)
    df = df.rename(columns={c: str(c).title() for c in df.columns})
    return df.loc[:END]


def make_trades(ticker: str, df: pd.DataFrame, strategy: str) -> list[dict]:
    sig = top5.signals(df)
    dates = df.index
    open_ = df["Open"].to_numpy(float)
    high = df["High"].to_numpy(float)
    low = df["Low"].to_numpy(float)
    close = df["Close"].to_numpy(float)
    atr = sig["atr"].to_numpy(float)
    box_bottom = sig["s3_box_bottom"].to_numpy(float)
    positions = np.flatnonzero(sig[strategy].to_numpy(bool) & (dates >= START) & (dates <= END))
    out: list[dict] = []
    for pos in positions:
        entry_pos = pos + 1
        if entry_pos >= len(df) or dates[entry_pos] > END or np.isnan(atr[pos]):
            continue
        entry = open_[entry_pos]
        base_stop = close[pos] - max(2.5 * atr[pos], 0.025 * close[pos])
        stop = min(base_stop, box_bottom[pos]) if strategy == "S3" else base_stop
        if not np.isfinite(stop) or entry <= stop:
            continue
        target = entry + top5.RR[strategy] * (entry - stop)
        end_pos = min(pos + top5.HORIZON, len(df) - 1)
        while end_pos > entry_pos and dates[end_pos] > END:
            end_pos -= 1
        exit_pos, exit_price, reason = end_pos, close[end_pos], "horizon"
        for i in range(entry_pos, end_pos + 1):
            if low[i] <= stop:
                exit_pos, exit_price, reason = i, min(open_[i], stop), "stop"
                break
            if high[i] >= target:
                exit_pos, exit_price, reason = i, max(open_[i], target), "target"
                break
        out.append({
            "ticker": ticker,
            "event_date": dates[pos],
            "entry_date": dates[entry_pos],
            "exit_date": dates[exit_pos],
            "entry_price": entry,
            "stop_price": stop,
            "stop_distance_pct": (entry - stop) / entry,
            "return_pct": (exit_price / entry - 1) * 100,
            "dev_pct": 0.0,
            "exit_reason": reason,
        })
    return out


def simulate_risk_sized(trades: pd.DataFrame, cap: int, priority: str) -> dict:
    trades = trades.sort_values(["entry_date", "ticker"])
    by_date = {d: g for d, g in trades.groupby("entry_date", sort=True)}
    capital = cash = INITIAL_CAPITAL
    active: set[str] = set()
    exits: list[tuple] = []
    equity = [capital]
    accepted = rejected = seq = 0

    for date, candidates in by_date.items():
        while exits and exits[0][0] <= date:
            _, size, ret, _, ticker = heapq.heappop(exits)
            pnl = size * ret / 100
            capital += pnl
            cash += size + pnl
            active.discard(ticker)
            equity.append(capital)

        if priority == "signal_strength":
            candidates = candidates.sort_values(["dev_pct", "ticker"], ascending=[False, True])
        for _, trade in candidates.iterrows():
            ticker = str(trade.ticker)
            stop_frac = float(trade.stop_distance_pct)
            if ticker in active or len(active) >= cap or stop_frac <= 0:
                rejected += 1
                continue
            # trading 엔진과 같이 가용현금의 1%를 손절 시 최대 손실로 둔다.
            size = min(cash, cash * RISK_PCT / stop_frac)
            if size <= 0:
                rejected += 1
                continue
            cash -= size
            active.add(ticker)
            seq += 1
            accepted += 1
            heapq.heappush(exits, (trade.exit_date, size, float(trade.return_pct), seq, ticker))

    while exits:
        _, size, ret, _, ticker = heapq.heappop(exits)
        pnl = size * ret / 100
        capital += pnl
        cash += size + pnl
        active.discard(ticker)
        equity.append(capital)

    eq = np.asarray(equity, dtype=float)
    dd = eq / np.maximum.accumulate(eq) - 1
    years = (trades.exit_date.max() - trades.entry_date.min()).days / 365.25
    return {
        "cap": cap,
        "priority": priority,
        "n_candidates": len(trades),
        "n_accepted": accepted,
        "n_rejected": rejected,
        "final_capital": capital,
        "total_return_pct": (capital / INITIAL_CAPITAL - 1) * 100,
        "cagr_pct": ((capital / INITIAL_CAPITAL) ** (1 / years) - 1) * 100,
        "max_dd_pct": dd.min() * 100,
    }


def main() -> None:
    base = pd.read_csv(RESULTS / "combo_baseline_backtest_above.csv", usecols=["ticker"])
    tickers = sorted(base.ticker.unique())
    records = {strategy: [] for strategy in top5.LABELS}
    missing = []
    for n, ticker in enumerate(tickers, 1):
        df = load_long_price(ticker)
        if df is None:
            missing.append(ticker)
            continue
        for strategy in top5.LABELS:
            records[strategy].extend(make_trades(ticker, df, strategy))
        if n % 100 == 0:
            print(f"prices {n}/{len(tickers)}", flush=True)

    rows = []
    for strategy, trades in records.items():
        frame = pd.DataFrame(trades)
        frame.to_parquet(RESULTS / f"top5_{strategy.lower()}_2010_2026_trades.parquet", index=False)
        for cap in (5, 10):
            for priority in ("fifo", "signal_strength"):
                rows.append({"strategy": strategy, "label": top5.LABELS[strategy],
                             "start": str(START.date()), "end": str(END.date()),
                             "risk_pct": RISK_PCT, "costs": 0.0,
                             **simulate_risk_sized(frame, cap, priority)})
    out = pd.DataFrame(rows)
    out.to_csv(RESULTS / "top5_period_risk_sizing_comparison.csv", index=False)
    (RESULTS / "top5_period_risk_sizing_missing.txt").write_text("\n".join(missing), encoding="utf-8")
    print(out.sort_values("cagr_pct", ascending=False).to_string(index=False))
    print(f"missing={len(missing)}")


if __name__ == "__main__":
    main()
