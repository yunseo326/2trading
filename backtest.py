"""
backtest.py
=============
trendlines_with_breaks(룩어헤드 제거 버전, build_trendlines_realtime)의 break_up/
break_down 신호를 이용한 롱온리 백테스트. claude.md 3번 항목(일봉 백테스트 수익률).

- 체결: 신호가 뜬 다음 거래일 시가 (같은 봉 종가로 판정된 신호를 같은 봉에 체결하면
  또 다른 룩어헤드가 되므로 다음 봉 시가로 보수적으로 잡음).
- 정추세(entry=break_up, exit=break_down)와 역추세(entry=break_down, exit=break_up)
  둘 다 계산 — 롱온리인 건 동일, 어느 신호에서 사고 파는지만 반대.
- ATR(14) × 2.0 손절을 진입가 기준으로 고정(트레일링 아님). 손절이 신호 청산보다 우선.
- 거래비용/슬리피지는 0으로 가정 (미반영, 결과에 명시).
"""

from __future__ import annotations

import numpy as np
import pandas as pd
from dataclasses import replace
from datetime import date
from pathlib import Path

from config import TRENDLINES_CONFIG, DATA_CONFIG
from data_fetch import fetch_price_data_cached
from strategy.trendlines_with_breaks import build_trendlines_realtime, compute_atr

BACKTEST_TICKERS = ["AAPL", "NVDA"]
BACKTEST_YEARS = 5
BACKTEST_DATA_CONFIG = replace(DATA_CONFIG, interval="1d", period=f"{BACKTEST_YEARS}y")
ATR_LENGTH = TRENDLINES_CONFIG.length  # 14, 원본 지표와 동일 스케일
ATR_STOP_MULT = 2.0

RESULTS_DIR = Path(__file__).parent / "results"

DIRECTIONS = {
    "trend": {"entry_col": "break_up", "exit_col": "break_down", "label": "정추세(break_up 매수/break_down 매도)"},
    "reverse": {"entry_col": "break_down", "exit_col": "break_up", "label": "역추세(break_down 매수/break_up 매도)"},
}


def simulate_long_only(
    result: pd.DataFrame,
    atr: pd.Series,
    entry_col: str,
    exit_col: str,
    atr_stop_mult: float = ATR_STOP_MULT,
) -> list[dict]:
    """
    entry_col 신호(flat 상태) -> 다음 봉 시가 진입, 진입가 - atr_stop_mult*ATR로 손절 고정.
    매 봉마다 저가가 손절가 이하면 그 봉에서 손절 체결(시가가 이미 손절가 밑이면 시가로),
    아니면 exit_col 신호 -> 다음 봉 시가 청산. 손절이 신호 청산보다 우선 처리됨.
    마지막 봉까지 포지션이 남아있으면 종가로 마감하고 status="open"으로 표시(체결 불가한
    마지막 봉의 진입/청산 신호는 건너뜀).
    """
    dates = result.index
    open_ = result["Open"].values
    low = result["Low"].values
    close = result["Close"].values
    entry_sig = result[entry_col].values
    exit_sig = result[exit_col].values
    atr_vals = atr.reindex(result.index).values

    n = len(result)
    trades: list[dict] = []

    in_position = False
    pending_entry_idx = None
    pending_entry_atr = None
    pending_exit_idx = None
    entry_price = entry_date = stop_price = None

    for t in range(n):
        if pending_entry_idx == t:
            in_position = True
            entry_price = open_[t]
            entry_date = dates[t]
            stop_price = entry_price - atr_stop_mult * pending_entry_atr
            pending_entry_idx = None
            pending_entry_atr = None

        if pending_exit_idx == t:
            trades.append(dict(entry_date=entry_date, entry_price=entry_price,
                                exit_date=dates[t], exit_price=open_[t],
                                reason="signal", status="closed"))
            in_position = False
            pending_exit_idx = None
            entry_price = entry_date = stop_price = None

        if in_position and low[t] <= stop_price:
            fill = stop_price if open_[t] > stop_price else open_[t]
            trades.append(dict(entry_date=entry_date, entry_price=entry_price,
                                exit_date=dates[t], exit_price=fill,
                                reason="stop", status="closed"))
            in_position = False
            pending_exit_idx = None
            entry_price = entry_date = stop_price = None

        if in_position and exit_sig[t] and pending_exit_idx is None and t + 1 < n:
            pending_exit_idx = t + 1

        if not in_position and pending_entry_idx is None and entry_sig[t] and t + 1 < n:
            pending_entry_idx = t + 1
            pending_entry_atr = atr_vals[t]

    if in_position:
        trades.append(dict(entry_date=entry_date, entry_price=entry_price,
                            exit_date=dates[-1], exit_price=close[-1],
                            reason="end_of_data", status="open"))

    return trades


def annualize(equity: float, start_date, end_date) -> float:
    years = (end_date - start_date).days / 365.25
    if years <= 0 or equity <= 0:
        return float("nan")
    return (equity ** (1 / years) - 1) * 100


def compute_performance(trades: list[dict], first_date, last_date) -> dict:
    equity_curve = [1.0]
    for t in trades:
        t["return_pct"] = (t["exit_price"] / t["entry_price"] - 1) * 100
        equity_curve.append(equity_curve[-1] * (t["exit_price"] / t["entry_price"]))
    equity_curve = np.array(equity_curve)

    equity = float(equity_curve[-1])
    closed = [t for t in trades if t["status"] == "closed"]
    wins = [t for t in closed if t["return_pct"] > 0]
    losses = [t for t in closed if t["return_pct"] <= 0]

    running_max = np.maximum.accumulate(equity_curve)
    drawdown = (equity_curve - running_max) / running_max
    max_dd_pct = float(drawdown.min() * 100) if len(equity_curve) > 1 else 0.0

    trade_start = trades[0]["entry_date"] if trades else first_date
    return dict(
        equity=equity,
        cagr_pct=annualize(equity, trade_start, last_date) if trades else 0.0,
        n_total=len(trades),
        n_closed=len(closed),
        n_open=len(trades) - len(closed),
        win_rate=(len(wins) / len(closed) * 100) if closed else float("nan"),
        avg_win_pct=(sum(t["return_pct"] for t in wins) / len(wins)) if wins else float("nan"),
        avg_loss_pct=(sum(t["return_pct"] for t in losses) / len(losses)) if losses else float("nan"),
        max_dd_pct=max_dd_pct,
    )


def run_one(ticker: str, direction: str) -> None:
    cfg = replace(BACKTEST_DATA_CONFIG, ticker=ticker)
    df = fetch_price_data_cached(cfg)
    result = build_trendlines_realtime(df, TRENDLINES_CONFIG)
    atr = compute_atr(df, ATR_LENGTH)

    d = DIRECTIONS[direction]
    trades = simulate_long_only(result, atr, d["entry_col"], d["exit_col"])
    perf = compute_performance(trades, df.index[0], df.index[-1])

    bh_equity = float(df["Close"].iloc[-1] / df["Close"].iloc[0])
    bh_cagr = annualize(bh_equity, df.index[0], df.index[-1])

    print(f"\n{'='*70}")
    print(f"{ticker} — {d['label']}")
    print(f"기간: {df.index[0].date()} ~ {df.index[-1].date()} ({len(df)}봉, {BACKTEST_YEARS}년)")
    print(f"체결: 신호 다음 거래일 시가 | 손절: ATR({ATR_LENGTH}) x {ATR_STOP_MULT} (진입가 기준 고정)")
    print("※ 거래비용/슬리피지 미반영(0%) — 아래 수치는 순수 신호 성과(gross)입니다.")
    print(f"{'-'*70}")
    print(f"총 배수: {perf['equity']:.2f}배 | CAGR: {perf['cagr_pct']:.1f}%")
    print(f"거래 수: 총 {perf['n_total']}건 (청산 {perf['n_closed']}건 / 미청산 {perf['n_open']}건)")
    print(f"승률: {perf['win_rate']:.1f}% | 평균승: {perf['avg_win_pct']:.1f}% | 평균패: {perf['avg_loss_pct']:.1f}%")
    print(f"최대낙폭(거래 단위, 봉 단위 아님): {perf['max_dd_pct']:.1f}%")
    print(f"[비교] Buy & Hold: {bh_equity:.2f}배 | CAGR {bh_cagr:.1f}%")

    if trades:
        trades_df = pd.DataFrame(trades)
        stamp = date.today().isoformat()
        RESULTS_DIR.mkdir(parents=True, exist_ok=True)
        out_path = RESULTS_DIR / f"backtest_trendlines_{ticker}_{direction}_{stamp}.csv"
        trades_df.to_csv(out_path, index=False)
        print(f"거래 내역 저장: {out_path}")
    else:
        print("거래 없음.")


if __name__ == "__main__":
    for ticker in BACKTEST_TICKERS:
        for direction in DIRECTIONS:
            run_one(ticker, direction)
