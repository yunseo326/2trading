from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date
from typing import Any, Protocol, Sequence

import pandas as pd


@dataclass(frozen=True)
class SecurityMetadata:
    ticker: str
    listing_date: date | None
    delisting_date: date | None = None
    listing_date_source: str = "PROVIDER"


@dataclass(frozen=True)
class PriceBar:
    raw_open: float
    raw_high: float
    raw_low: float
    raw_close: float
    split_adj_open: float
    split_adj_high: float
    split_adj_low: float
    split_adj_close: float
    split_factor: float = 1.0
    split_event: bool = False


@dataclass(frozen=True)
class EntryCandidate:
    ticker: str
    signal_id: str
    rank_score: float
    signal_context: dict[str, Any]
    tie_break: tuple[Any, ...] = ()
    signal_date: date | None = None


@dataclass(frozen=True)
class ExitDecision:
    exit_reason: str
    exit_scope: str = "LOT"
    position_id: str | None = None
    ticker: str | None = None


@dataclass
class Position:
    position_id: str
    ticker: str
    entry_date: date
    entry_price_raw: float
    entry_price_split_adj: float
    entry_signal: str
    entry_rank: float
    entry_context: dict[str, Any]
    entry_regime: str
    exit_rule: str | None = None
    exit_state: str | None = None
    exit_date: date | None = None
    exit_price_raw: float | None = None
    exit_price_split_adj: float | None = None
    holding_days: int | None = None
    gross_trade_return: float | None = None
    transaction_cost_return: float | None = None
    trade_return: float | None = None
    entry_cost_rate: float = 0.0
    exit_cost_rate: float | None = None
    corporate_action_flag: str = "NONE"
    status: str = "OPEN"
    signal_date: date | None = None
    entry_rank_score: float | None = None
    holding_day_return: float | None = None
    exit_reason: str | None = None
    exit_pending_reason: str | None = None


@dataclass(frozen=True)
class StrategyOutput:
    entry_candidates: Sequence[EntryCandidate] = field(default_factory=tuple)
    exit_decisions: Sequence[ExitDecision] = field(default_factory=tuple)


class MarketDataView(Protocol):
    date: date

    def bar(self, ticker: str) -> PriceBar | None: ...
    def history(self, ticker: str, sessions: int | None = None) -> pd.DataFrame: ...
    def status(self, ticker: str) -> str: ...
    def holding_sessions(self, entry_date: date) -> int: ...


class Strategy(Protocol):
    name: str
    required_lookback_sessions: int
    parameters: dict[str, Any]

    def evaluate(
        self,
        date: date,
        market_data: MarketDataView,
        open_positions: Sequence[Position],
        strategy_parameters: dict[str, Any],
        regime: str,
    ) -> StrategyOutput: ...


class DataProvider(Protocol):
    name: str
    warnings: list[dict[str, Any]]

    def sessions(self, start: date, end: date) -> list[date]: ...
    def bar(self, ticker: str, on_date: date, max_attempts: int = 3) -> PriceBar | None: ...
    def history(self, ticker: str, through: date) -> pd.DataFrame: ...
    def metadata(self, ticker: str) -> SecurityMetadata: ...
