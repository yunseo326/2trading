from __future__ import annotations

from datetime import date
from typing import Sequence

import numpy as np

from .interfaces import EntryCandidate, ExitDecision, MarketDataView, Position, StrategyOutput


class MovingAverageHoldStrategy:
    """Transparent pilot strategy; deliberately not optimized."""

    name = "close_above_sma_fixed_hold"

    def __init__(self, universe: Sequence[str], sma_sessions: int = 20, hold_sessions: int = 5):
        self.universe = tuple(universe)
        self.required_lookback_sessions = sma_sessions
        self.parameters = {"sma_sessions": sma_sessions, "hold_sessions": hold_sessions}
        self.sma_sessions = sma_sessions
        self.hold_sessions = hold_sessions

    def evaluate(self, date, market_data, open_positions, strategy_parameters, regime):
        exits = []
        for position in open_positions:
            history = market_data.history(position.ticker)
            if market_data.bar(position.ticker) is not None:
                held = market_data.holding_sessions(position.entry_date)
                if held >= self.hold_sessions:
                    exits.append(ExitDecision(position_id=position.position_id,
                                              exit_reason=f"HOLD_{self.hold_sessions}", exit_scope="LOT"))
        candidates = []
        for ticker in self.universe:
            if market_data.status(ticker) != "ELIGIBLE":
                continue
            history = market_data.history(ticker, self.sma_sessions)
            closes = history["split_adj_close"].astype(float)
            if len(closes) < self.sma_sessions:
                continue
            sma = float(closes.mean())
            close = float(closes.iloc[-1])
            if np.isfinite(sma) and sma > 0 and close > sma:
                score = close / sma - 1.0
                candidates.append(EntryCandidate(
                    ticker=ticker,
                    signal_id=f"{ticker}:{date.isoformat()}:CLOSE_GT_SMA",
                    rank_score=score,
                    signal_context={"close": close, "sma": sma},
                ))
        return StrategyOutput(candidates, exits)
