from __future__ import annotations

from datetime import date

import numpy as np

from .interfaces import DataProvider


class RegimeClassifier:
    required_lookback_sessions = 220

    def classify(self, provider: DataProvider, on_date: date, benchmark: str = "SPY") -> str:
        history = provider.history(benchmark, on_date)
        if (len(history) < self.required_lookback_sessions
                or history.index[-1].date() != on_date):
            return "UNKNOWN"
        closes = history["split_adj_close"].astype(float)
        dma = closes.rolling(200, min_periods=200).mean()
        current_close, current_dma, prior_dma = closes.iloc[-1], dma.iloc[-1], dma.iloc[-21]
        if not all(np.isfinite([current_close, current_dma, prior_dma])):
            return "UNKNOWN"
        if current_close > current_dma and current_dma > prior_dma:
            return "BULL"
        if current_close < current_dma and current_dma < prior_dma:
            return "BEAR"
        return "SIDEWAYS"
