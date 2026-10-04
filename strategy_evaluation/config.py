from __future__ import annotations

from dataclasses import asdict, dataclass
from datetime import date


@dataclass(frozen=True)
class BacktestConfig:
    start_date: date
    end_date: date
    max_concurrent_positions: int | None = 10
    reference_capital: float = 20_000.0
    reference_position_size: float = 2_000.0
    max_attempts: int = 3
    market: str = "US Equities"
    timezone: str = "America/New_York"
    benchmark: str = "SPY"
    regime_required_lookback_sessions: int = 220
    execution_model: str = "SAME_DAY_CLOSE_RESEARCH_ONLY"
    round_trip_cost_rate: float = 0.0
    spec_version: str = "Core Spec v6 (frozen)"

    def __post_init__(self) -> None:
        if self.end_date < self.start_date:
            raise ValueError("end_date must be on or after start_date")
        if self.max_concurrent_positions is not None and self.max_concurrent_positions < 0:
            raise ValueError("max_concurrent_positions must be non-negative or None")
        if self.max_attempts != 3:
            raise ValueError("Core Spec v6 fixes max_attempts at 3")
        if self.execution_model != "SAME_DAY_CLOSE_RESEARCH_ONLY":
            raise ValueError("Only same-day close execution is supported")
        if isinstance(self.round_trip_cost_rate, bool) or not 0 <= self.round_trip_cost_rate < 1:
            raise ValueError("round_trip_cost_rate must be a fraction in [0, 1)")
        if self.reference_capital != 20_000 or self.reference_position_size != 2_000:
            raise ValueError("Core v6 requires fixed 20000/2000 notional capital")
        if self.market != "US Equities" or self.timezone != "America/New_York":
            raise ValueError("Core v6 supports US regular sessions only")
        if self.regime_required_lookback_sessions != 220 or self.benchmark != "SPY":
            raise ValueError("Core v6 regime requires SPY and 220 sessions")
        if self.max_concurrent_positions is not None and (
            isinstance(self.max_concurrent_positions, bool)
            or not isinstance(self.max_concurrent_positions, int)
        ):
            raise ValueError("position limit must be an integer or None")

    def to_dict(self) -> dict:
        result = asdict(self)
        result["start_date"] = self.start_date.isoformat()
        result["end_date"] = self.end_date.isoformat()
        return result
