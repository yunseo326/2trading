"""Core Spec v6 strategy-evaluation engine."""

from .config import BacktestConfig
from .engine import BacktestEngine, BacktestResult
from .interfaces import EntryCandidate, ExitDecision, Position, StrategyOutput

__all__ = [
    "BacktestConfig",
    "BacktestEngine",
    "BacktestResult",
    "EntryCandidate",
    "ExitDecision",
    "Position",
    "StrategyOutput",
]
