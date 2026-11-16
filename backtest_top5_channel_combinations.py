"""trading/top5result 5개 전략과 RMSE 채널 신호의 단독·AND 조합 백테스트."""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from portfolio_backtest import POLICIES, simulate_portfolio
from strategy.trendlines_with_breaks import compute_atr

ROOT = Path(__file__).parent
RESULTS = ROOT / "results"
CACHE = ROOT / "cache" / "prices"
START = pd.Timestamp("2016-01-01")
HORIZON = 60

LABELS = {
    "A1": "A1 20일 Donchian 돌파",
    "S8": "S8 Larry Williams 변동성 돌파",
    "S13": "S13 NR7 돌파",
    "S17": "S17 피보나치 눌림목 반등",
    "S3": "S3 Darvas Box 돌파",
}
RR = {"A1": 4.0, "S8": 4.0, "S13": 2.0, "S17": 3.0, "S3": 3.0}


def load_price(ticker: str) -> pd.DataFrame | None:
    path = CACHE / f"{ticker.replace('/', '_')}_1d_10y.parquet"
    if not path.exists():
        return None
    df = pd.read_parquet(path).sort_index()
    df.index = pd.to_datetime(df.index).tz_localize(None)
    return df


def signals(df: pd.DataFrame) -> pd.DataFrame:
    o, h, l, c = (df[x].astype(float) for x in ["Open", "High", "Low", "Close"])
    atr = compute_atr(df, 14)
    prior20_high = h.rolling(20).max().shift(1)
    rng = h - l
    nr7 = rng <= rng.rolling(7).min()
    swing_high, swing_low = h.rolling(50).max(), l.rolling(50).min()
    swing_range = (swing_high - swing_low).replace(0, np.nan)
    level618 = swing_high - 0.618 * swing_range
    level382 = swing_high - 0.382 * swing_range
    return pd.DataFrame({
        "A1": (c > prior20_high) & prior20_high.notna(),
        "S8": (c > o + 0.5 * rng.shift(1)) & atr.notna(),
        "S13": (c > h.shift(1)) & nr7.shift(1, fill_value=False) & atr.notna(),
        "S17": (l <= level382) & (l >= level618) & (c > o) & (c > level618),
        "S3": (c > prior20_high) & prior20_high.notna(),
        "atr": atr,
        "s3_box_bottom": l.rolling(20).min().shift(1),
    }, index=df.index)


def standalone_trades(ticker: str, df: pd.DataFrame, sig: pd.DataFrame, strategy: str) -> list[dict]:
    out = []
    dates = df.index
    open_ = df["Open"].to_numpy(float)
    high = df["High"].to_numpy(float)
    low = df["Low"].to_numpy(float)
    close = df["Close"].to_numpy(float)
    atr = sig["atr"].to_numpy(float)
    box_bottom = sig["s3_box_bottom"].to_numpy(float)
    positions = np.flatnonzero(sig[strategy].to_numpy(bool) & (dates >= START))
    for pos in positions:
        signal_date = dates[pos]
        entry_pos = pos + 1
        if entry_pos >= len(df) or np.isnan(atr[pos]):
            continue
        entry = open_[entry_pos]
        base_stop = close[pos] - max(2.5 * atr[pos], 0.025 * close[pos])
        stop = min(base_stop, box_bottom[pos]) if strategy == "S3" else base_stop
        if entry <= stop:
            continue
        target = entry + RR[strategy] * (entry - stop)
        end = min(pos + HORIZON, len(df) - 1)
        exit_pos, exit_price, reason = end, close[end], "horizon"
        for t in range(entry_pos, end + 1):
            if low[t] <= stop:
                exit_pos = t
                exit_price = min(open_[t], stop)
                reason = "stop"
                break
            if high[t] >= target:
                exit_pos = t
                exit_price = max(open_[t], target)
                reason = "target"
                break
        out.append({
            "ticker": ticker, "event_date": signal_date, "entry_date": dates[entry_pos],
            "entry_price": entry, "exit_date": dates[exit_pos], "exit_price": exit_price,
            "return_pct": (exit_price / entry - 1) * 100,
            "dev_pct": 0.0, "exit_reason": reason,
            "exit_timing": "close" if reason == "horizon" else "intraday",
            "data_truncated": reason == "horizon" and pos + HORIZON >= len(df),
        })
    return out


def summarize(name: str, label: str, trades: pd.DataFrame) -> list[dict]:
    rows = []
    for policy in POLICIES:
        _, result = simulate_portfolio(trades, policy, unique_ticker=True)
        rows.append({"strategy": name, "label": label, "policy": policy.name,
                     "n_trades": len(trades),
                     "trade_win_rate_pct": (trades.return_pct > 0).mean() * 100 if len(trades) else np.nan,
                     "trade_avg_return_pct": trades.return_pct.mean() if len(trades) else np.nan,
                     **result})
    return rows


def main() -> None:
    below = pd.read_csv(RESULTS / "combo_baseline_backtest_below.csv",
                        parse_dates=["event_date", "entry_date", "exit_date"])
    above = pd.read_csv(RESULTS / "combo_baseline_backtest_above.csv",
                        parse_dates=["event_date", "entry_date", "exit_date"])
    tickers = sorted(set(below.ticker) | set(above.ticker))
    signal_rows, standalone = [], {k: [] for k in LABELS}
    for i, ticker in enumerate(tickers, 1):
        df = load_price(ticker)
        if df is None:
            continue
        sig = signals(df)
        for strategy in LABELS:
            standalone[strategy].extend(standalone_trades(ticker, df, sig, strategy))
        event_dates = pd.DatetimeIndex(sorted(set(
            below.loc[below.ticker == ticker, "event_date"].tolist()
            + above.loc[above.ticker == ticker, "event_date"].tolist()
        )))
        available = event_dates.intersection(sig.index)
        for dt in available:
            signal_rows.append({"ticker": ticker, "event_date": dt,
                                **{k: bool(sig.at[dt, k]) for k in LABELS}})
        if i % 100 == 0:
            print(f"signals {i}/{len(tickers)}", flush=True)

    flags = pd.DataFrame(signal_rows)
    flags.to_parquet(RESULTS / "top5_signal_flags.parquet", index=False)
    for strategy, records in standalone.items():
        pd.DataFrame(records).to_csv(RESULTS / f"top5_{strategy.lower()}_standalone_trades.csv", index=False)
    above_m = above.merge(flags, on=["ticker", "event_date"], how="left")
    below_m = below.merge(flags, on=["ticker", "event_date"], how="left")
    rows = []
    for strategy, label in LABELS.items():
        solo = pd.DataFrame(standalone[strategy])
        rows.extend(summarize(f"{strategy}_standalone", f"{label} 단독", solo))
        channel = below_m if strategy == "S17" else above_m
        side = "below" if strategy == "S17" else "above"
        combined = channel[channel[strategy].fillna(False)].copy()
        rows.extend(summarize(f"channel_{side}_and_{strategy}",
                              f"RMSE {side} AND {label}", combined))

    top4 = ["A1", "S8", "S13", "S3"]
    above_any = above_m[above_m[top4].fillna(False).any(axis=1)].copy()
    rows.extend(summarize("channel_above_and_top4_any", "RMSE above AND 돌파 Top4 중 하나", above_any))
    all_solo = pd.concat([pd.DataFrame(v).assign(source=k) for k, v in standalone.items()], ignore_index=True)
    all_solo = all_solo.drop_duplicates(["ticker", "event_date"])
    rows.extend(summarize("top5_any_standalone", "Top5 중 하나 단독 앙상블", all_solo))

    policies = pd.DataFrame(rows)
    policies.to_csv(RESULTS / "top5_channel_combinations_portfolio_summary.csv", index=False)
    best = (policies.sort_values("cagr_pct", ascending=False)
            .groupby(["strategy", "label"], as_index=False).first()
            .sort_values("cagr_pct", ascending=False))
    best.to_csv(RESULTS / "top5_channel_combinations_best_summary.csv", index=False)
    print(best[["label", "n_trades", "trade_win_rate_pct", "policy", "n_accepted",
                "cagr_pct", "max_dd_pct", "final_capital"]].to_string(index=False))


if __name__ == "__main__":
    main()
