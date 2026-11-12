"""
backtest_channel_events.py
=============
채널(RANSAC 회귀) 이탈 이벤트(above/below)에 대한 실제 트레이드 시뮬레이션.

`events_1d.parquet`의 fwd_ret_60 등은 진입 지연·청산 규칙·손절이 전혀 없는
순수 기술통계다. 이 스크립트는 그 위에 실제 체결 규칙을 얹는다:

- below(하단 이탈, 반등 베팅): 다음 거래일 시가 진입. 채널 복귀 시(이벤트 테이블의
  `bars_to_reversion` 컬럼을 그대로 재사용) 그 확정 다음날 시가로 청산, 60봉 안에
  복귀 없으면 60봉째 종가로 강제청산.
- above(상단 이탈, 지속 베팅): 다음 거래일 시가 진입. ATR(14)x2.0 트레일링 스톱
  (종가 신고가 갱신 시에만 다음 봉부터 스톱 상향, 저가가 스톱 아래로 떨어지면
  그 봉에서 청산 — 시가가 이미 스톱 아래면 시가로 체결), 60봉 백스톱.
- 거래비용/슬리피지는 0으로 가정(미반영, `backtest.py`와 동일 관례) — 결과는 gross.
- 범위: 트레이드 단위 통계만. 여러 종목 동시보유 자본배분은 `portfolio_backtest.py`.

`bar_idx`는 캐시가 만료돼 재조회되면 어긋날 수 있어(yfinance period="10y"가
"오늘 기준" 최근 10년이라 시작일이 밀림) 신뢰하지 않는다. 대신 이벤트의 `date`
컬럼으로 원본 OHLCV 위치를 다시 찾는다(`locate_event_bar`).
"""

from __future__ import annotations

import argparse
import os
import sys
from dataclasses import replace
from pathlib import Path

import numpy as np
import pandas as pd

from config import DATA_CONFIG, TRENDLINES_CONFIG
from data_fetch import fetch_price_data_cached
from strategy.trendlines_with_breaks import compute_atr

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

RESULTS_DIR = Path(__file__).parent / "results"
EVENTS_PATH = RESULTS_DIR / "events_1d.parquet"

HORIZON = 60
ATR_LENGTH = TRENDLINES_CONFIG.length  # 14, backtest.py와 동일 관례
ATR_TRAIL_MULT = 2.0
CACHE_MAX_AGE_HOURS = 24 * 365  # build_events.py와 동일 - 캐시 사실상 무기한 재사용
BACKTEST_DATA_CONFIG = replace(
    DATA_CONFIG, interval="1d", period=os.environ.get("TREND_TOOLS_PRICE_PERIOD", "10y")
)


def _read_csv_allow_empty(path: Path) -> pd.DataFrame:
    try:
        return pd.read_csv(path)
    except pd.errors.EmptyDataError:
        return pd.DataFrame()


def _atomic_write_csv(frame: pd.DataFrame, path: Path) -> None:
    tmp = path.with_name(path.name + ".tmp")
    frame.to_csv(tmp, index=False)
    os.replace(tmp, path)


# ─────────────────────────────────────────────────────────────
# 이벤트 로딩 / 가격 데이터
# ─────────────────────────────────────────────────────────────
def load_channel_events(events_path: Path = EVENTS_PATH, source: str = "channel") -> pd.DataFrame:
    df = pd.read_parquet(events_path)
    df = df[(df["fit_mode"] == "rolling") & (df["source"] == source)].copy()
    df["date"] = pd.to_datetime(df["date"])
    return df


def get_price_history(ticker: str) -> pd.DataFrame | None:
    cfg = replace(BACKTEST_DATA_CONFIG, ticker=ticker)
    try:
        df = fetch_price_data_cached(cfg, max_age_hours=CACHE_MAX_AGE_HOURS)
        return df.dropna(subset=["Open", "High", "Low", "Close"])
    except Exception:
        return None


def locate_event_bar(
    df: pd.DataFrame, event_date, event_bar_idx: int, event_close: float
) -> dict:
    """date로 원본 OHLCV 위치를 찾는다. bar_idx는 참고용 대조에만 쓴다."""
    matches = df.index.get_indexer([event_date])
    pos = int(matches[0]) if matches[0] != -1 else None
    if pos is None:
        return {"pos": None, "bar_idx_mismatch": None, "close_mismatch_pct": None}

    ref_close = float(df["Close"].iloc[pos])
    close_mismatch_pct = (
        abs(ref_close / event_close - 1.0) * 100.0 if event_close else float("nan")
    )
    return {
        "pos": pos,
        "bar_idx_mismatch": int(event_bar_idx) != pos,
        "close_mismatch_pct": close_mismatch_pct,
    }


# ─────────────────────────────────────────────────────────────
# 트레이드 시뮬레이션
# ─────────────────────────────────────────────────────────────
def simulate_below_trade(
    df: pd.DataFrame,
    pos: int,
    bars_to_reversion,
    horizon: int = HORIZON,
    atr: np.ndarray | None = None,
    stop_mult: float | None = None,
) -> dict:
    """stop_mult가 주어지면 진입가 - stop_mult*ATR(신호 시점 고정, 트레일링 아님)를
    손절가로 두고, 채널복귀/60봉 강제청산보다 먼저 저가가 그 아래로 떨어지면
    그 봉에서 청산한다(above의 트레일링과 달리 반등 실패를 그대로 인정하고
    빠져나오는 고정 손절 — below의 전제 자체가 "곧 되돌아온다"라서 트레일링할
    이유가 없다).
    """
    n = len(df)
    entry_pos = pos + 1
    if entry_pos >= n:
        return {"skip_reason": "no_next_bar_for_entry"}

    entry_price = float(df["Open"].iloc[entry_pos])
    entry_date = df.index[entry_pos]

    if pd.notna(bars_to_reversion):
        signal_pos = pos + int(bars_to_reversion)
        natural_pos = signal_pos + 1
        if natural_pos < n:
            natural_reason = "reversion"
        else:
            natural_pos = min(signal_pos, n - 1)
            natural_reason = "reversion_data_end"
    else:
        natural_pos = pos + horizon
        if natural_pos >= n:
            natural_pos = n - 1
            natural_reason = "horizon_forced_data_end"
        else:
            natural_reason = "horizon_forced"

    if stop_mult is not None:
        atr_at_signal = atr[pos] if atr is not None else np.nan
        if np.isnan(atr_at_signal):
            return {"skip_reason": "atr_nan_at_signal"}
        stop_price = entry_price - stop_mult * atr_at_signal

        low = df["Low"].to_numpy(float)
        open_ = df["Open"].to_numpy(float)
        for t in range(entry_pos, natural_pos + 1):
            if low[t] <= stop_price:
                fill = stop_price if open_[t] > stop_price else open_[t]
                return_pct = (fill / entry_price - 1.0) * 100.0
                return {
                    "entry_date": entry_date,
                    "entry_price": entry_price,
                    "exit_date": df.index[t],
                    "exit_price": float(fill),
                    "exit_reason": "atr_stop",
                    "holding_bars": t - entry_pos,
                    "return_pct": return_pct,
                    "data_truncated": False,
                }

    exit_price = float(
        (df["Open"] if natural_reason == "reversion" else df["Close"]).iloc[natural_pos]
    )
    exit_date = df.index[natural_pos]
    return_pct = (exit_price / entry_price - 1.0) * 100.0
    return {
        "entry_date": entry_date,
        "entry_price": entry_price,
        "exit_date": exit_date,
        "exit_price": exit_price,
        "exit_reason": natural_reason,
        "holding_bars": natural_pos - entry_pos,
        "return_pct": return_pct,
        "data_truncated": natural_reason.endswith("_data_end"),
    }


def simulate_above_trade(
    df: pd.DataFrame,
    atr: np.ndarray,
    pos: int,
    horizon: int = HORIZON,
    trail_mult: float = ATR_TRAIL_MULT,
    take_profit_mult: float | None = None,
) -> dict:
    """take_profit_mult가 주어지면 진입가 + take_profit_mult*ATR(신호 시점 고정,
    트레일링 스톱과 별개)에 도달하면 즉시 익절한다. 같은 봉에서 손절/익절 조건이
    동시에 성립하면(고가는 익절가를, 저가는 손절가를 모두 건드린 경우) 봉 내
    순서를 알 수 없으므로 **손절을 우선**한다(보수적 가정).
    """
    n = len(df)
    entry_pos = pos + 1
    if entry_pos >= n:
        return {"skip_reason": "no_next_bar_for_entry"}

    atr_at_signal = atr[pos]
    if np.isnan(atr_at_signal):
        return {"skip_reason": "atr_nan_at_signal"}

    open_ = df["Open"].to_numpy(float)
    high = df["High"].to_numpy(float)
    low = df["Low"].to_numpy(float)
    close = df["Close"].to_numpy(float)
    dates = df.index

    entry_price = float(open_[entry_pos])
    entry_date = dates[entry_pos]
    peak_close = entry_price
    stop_price = entry_price - trail_mult * atr_at_signal
    take_profit_price = (
        entry_price + take_profit_mult * atr_at_signal if take_profit_mult is not None else None
    )

    horizon_pos = min(pos + horizon, n - 1)
    exit_pos, exit_price = horizon_pos, float(close[horizon_pos])
    exit_date = dates[horizon_pos]
    reason = "horizon_forced" if pos + horizon < n else "horizon_forced_data_end"
    stop_at_exit, peak_at_exit = stop_price, peak_close

    # 룩어헤드 방지: 그 봉이 시작되기 전까지 확정된 스톱/목표가로 저가·고가부터
    # 체크하고, 통과한 봉에 한해서만 그 봉 종가로 신고가/스톱을 갱신한다(다음 봉부터 적용).
    for t in range(entry_pos, horizon_pos + 1):
        if low[t] <= stop_price:
            fill = stop_price if open_[t] > stop_price else open_[t]
            exit_pos, exit_price, exit_date, reason = t, float(fill), dates[t], "atr_trail_stop"
            stop_at_exit, peak_at_exit = stop_price, peak_close
            break
        if take_profit_price is not None and high[t] >= take_profit_price:
            fill = take_profit_price if open_[t] < take_profit_price else open_[t]
            exit_pos, exit_price, exit_date, reason = t, float(fill), dates[t], "atr_take_profit"
            stop_at_exit, peak_at_exit = stop_price, peak_close
            break
        close_t, atr_t = close[t], atr[t]
        if close_t > peak_close and not np.isnan(atr_t):
            peak_close = close_t
            stop_price = peak_close - trail_mult * atr_t

    return_pct = (exit_price / entry_price - 1.0) * 100.0
    return {
        "entry_date": entry_date,
        "entry_price": entry_price,
        "exit_date": exit_date,
        "exit_price": exit_price,
        "exit_reason": reason,
        "holding_bars": exit_pos - entry_pos,
        "return_pct": return_pct,
        "data_truncated": reason.endswith("_data_end"),
        "exit_stop_price": stop_at_exit,
        "peak_close_at_exit": peak_at_exit,
    }


# ─────────────────────────────────────────────────────────────
# 종목 단위 배치 실행
# ─────────────────────────────────────────────────────────────
def _skip_row(ev: pd.Series, reason: str) -> dict:
    return {
        "ticker": ev["ticker"],
        "event_date": ev["date"],
        "side": ev["side"],
        "channel": ev["channel"],
        "mult": ev["mult"],
        "bar_idx": ev["bar_idx"],
        "reason": reason,
    }


def run_side(
    events: pd.DataFrame,
    side: str,
    below_stop_mult: float | None = None,
    above_tp_mult: float | None = None,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    sub = events[events["side"] == side]
    trades: list[dict] = []
    skipped: list[dict] = []

    need_atr = side == "above" or (side == "below" and below_stop_mult is not None)

    for ticker, grp in sub.groupby("ticker", sort=False):
        df = get_price_history(ticker)
        if df is None:
            for _, ev in grp.iterrows():
                skipped.append(_skip_row(ev, "price_fetch_failed"))
            continue

        atr = compute_atr(df, ATR_LENGTH).to_numpy(float) if need_atr else None

        for _, ev in grp.iterrows():
            loc = locate_event_bar(df, ev["date"], ev["bar_idx"], ev["close"])
            if loc["pos"] is None:
                skipped.append(_skip_row(ev, "date_not_in_price_history"))
                continue

            if side == "below":
                result = simulate_below_trade(
                    df, loc["pos"], ev["bars_to_reversion"], atr=atr, stop_mult=below_stop_mult
                )
            else:
                result = simulate_above_trade(
                    df, atr, loc["pos"], take_profit_mult=above_tp_mult
                )

            if "skip_reason" in result:
                skipped.append(_skip_row(ev, result["skip_reason"]))
                continue

            row = {
                "ticker": ticker,
                "event_date": ev["date"],
                "side": side,
                "channel": ev["channel"],
                "mult": ev["mult"],
                "dev_pct": ev["dev_pct"],
                "bar_idx": ev["bar_idx"],
                "bar_idx_mismatch": loc["bar_idx_mismatch"],
                "close_mismatch_pct": loc["close_mismatch_pct"],
                **result,
            }
            if side == "below":
                row["bars_to_reversion"] = ev["bars_to_reversion"]
                row["reverted"] = bool(pd.notna(ev["bars_to_reversion"]))
            trades.append(row)

    return pd.DataFrame(trades), pd.DataFrame(skipped)


# ─────────────────────────────────────────────────────────────
# 집계
# ─────────────────────────────────────────────────────────────
def _agg_group(g: pd.DataFrame) -> pd.Series:
    forced = g["exit_reason"].str.startswith("horizon_forced")
    return pd.Series(
        {
            "n_trades": len(g),
            "win_rate_pct": (g["return_pct"] > 0).mean() * 100.0,
            "avg_return_pct": g["return_pct"].mean(),
            "median_return_pct": g["return_pct"].median(),
            "q1_return_pct": g["return_pct"].quantile(0.25),
            "q3_return_pct": g["return_pct"].quantile(0.75),
            "avg_holding_bars": g["holding_bars"].mean(),
            "median_holding_bars": g["holding_bars"].median(),
            "pct_forced_exit": forced.mean() * 100.0,
            "pct_data_truncated": g["data_truncated"].mean() * 100.0,
        }
    )


def summarize_trades(trades: pd.DataFrame, group_cols: tuple[str, ...] = ("channel", "mult")) -> pd.DataFrame:
    if trades.empty:
        return pd.DataFrame()

    by_group = trades.groupby(list(group_cols)).apply(_agg_group, include_groups=False).reset_index()
    all_row = {**{c: "ALL" for c in group_cols}, **_agg_group(trades).to_dict()}
    return pd.concat([by_group, pd.DataFrame([all_row])], ignore_index=True)


# ─────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────
def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--events-path", type=Path, default=EVENTS_PATH,
                   help="이벤트 parquet 경로 (기본: results/events_1d.parquet)")
    p.add_argument("--source", default="channel",
                   help="이벤트 테이블의 source 컬럼 필터 (예: channel | bollinger)")
    p.add_argument("--out-prefix", default="channel",
                   help="결과 파일명 접두사 (예: 'bollinger' → bollinger_backtest_below.csv)")
    p.add_argument("--below-stop-mult", type=float, default=None,
                   help="below에 고정 ATR 손절 추가 (진입가 - mult*ATR(14), 신호 시점 고정). "
                        "기본 None이면 기존처럼 손절 없이 채널복귀/60봉 강제청산만 적용")
    p.add_argument("--above-tp-mult", type=float, default=None,
                   help="above에 고정 ATR 익절 추가 (진입가 + mult*ATR(14), 신호 시점 고정, "
                        "트레일링 스톱과 별개). 기본 None이면 기존처럼 트레일링 스톱만 적용")
    p.add_argument("--incremental-from", default=None,
                   help="기존 거래 결과를 보존하고 마지막 성공 거래일 주변만 재실행")
    p.add_argument("--overlap-bars", type=int, default=61,
                   help="증분 모드에서 다시 시뮬레이션할 기존 거래 봉 수")
    args = p.parse_args()

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    events = load_channel_events(args.events_path, args.source)
    incremental_cutoff = None
    if args.incremental_from:
        reference_ticker = str(events["ticker"].iloc[0]) if not events.empty else None
        reference = get_price_history(reference_ticker) if reference_ticker else None
        if reference is None or reference.empty:
            raise SystemExit("Cannot resolve incremental cutoff from cached event price history")
        dates = pd.DatetimeIndex(reference.index).tz_localize(None).normalize()
        prior = dates.get_indexer([pd.Timestamp(args.incremental_from).normalize()], method="pad")[0]
        if prior < 0:
            raise SystemExit("Incremental baseline is older than SPY price history")
        cutoff_idx = max(0, int(prior) - args.overlap_bars + 1)
        incremental_cutoff = pd.Timestamp(dates[cutoff_idx])
        print(f"[incremental] trades from {incremental_cutoff.date()} are refreshed", flush=True)

    for side in ("below", "above"):
        side_events = events[events["side"] == side]
        events_to_run = side_events
        if incremental_cutoff is not None:
            events_to_run = side_events[pd.to_datetime(side_events["date"]) >= incremental_cutoff]
        n_candidates = len(events_to_run)
        print(f"\n{'=' * 70}")
        print(f"[{args.out_prefix}] {side} 트레이드 시뮬레이션 시작 ({n_candidates}건 후보)")
        print(f"{'=' * 70}")

        trades, skipped = run_side(
            events_to_run, side,
            below_stop_mult=args.below_stop_mult, above_tp_mult=args.above_tp_mult,
        )

        trades_path = RESULTS_DIR / f"{args.out_prefix}_backtest_{side}.csv"
        skipped_path = RESULTS_DIR / f"{args.out_prefix}_backtest_{side}_skipped.csv"
        if incremental_cutoff is not None:
            if not trades_path.exists() or not skipped_path.exists():
                raise SystemExit(f"Incremental backtest output is missing for {side}")
            old_trades = _read_csv_allow_empty(trades_path)
            old_skipped = _read_csv_allow_empty(skipped_path)
            if not old_trades.empty:
                old_trades = old_trades[
                    pd.to_datetime(old_trades["event_date"]) < incremental_cutoff
                ]
                trades = pd.concat([old_trades, trades], ignore_index=True)
            if not old_skipped.empty:
                old_skipped = old_skipped[
                    pd.to_datetime(old_skipped["event_date"]) < incremental_cutoff
                ]
                skipped = pd.concat([old_skipped, skipped], ignore_index=True)

        key = ["ticker", "event_date", "side", "channel", "mult", "bar_idx"]
        for label, frame in (("trades", trades), ("skipped", skipped)):
            for date_col in ("event_date", "entry_date", "exit_date"):
                if not frame.empty and date_col in frame:
                    parsed = pd.to_datetime(frame[date_col], errors="coerce")
                    frame[date_col] = parsed.dt.strftime("%Y-%m-%d").where(parsed.notna(), frame[date_col])
            if not frame.empty and frame.duplicated(key).any():
                raise SystemExit(f"Incremental {label} merge produced duplicate event keys ({side})")

        _atomic_write_csv(trades, trades_path)
        _atomic_write_csv(skipped, skipped_path)
        print(f"트레이드 {len(trades)}건 저장: {trades_path}")
        print(f"스킵 {len(skipped)}건 저장: {skipped_path}")

        summary = summarize_trades(trades)
        summary_path = RESULTS_DIR / f"{args.out_prefix}_backtest_{side}_summary.csv"
        _atomic_write_csv(summary, summary_path)
        if not summary.empty:
            print(summary.to_string(index=False))

    print("\n※ 거래비용/슬리피지 미반영(0%) - 위 수치는 순수 신호 성과(gross)입니다.")


if __name__ == "__main__":
    main()
