"""Audit-only preserved next-open/ATR simulator; not the active Core engine."""
import pandas as pd

def simulate_long_only(
    result: pd.DataFrame,
    atr: pd.Series,
    entry_col: str,
    exit_col: str,
    atr_stop_mult: float = 2.0,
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


