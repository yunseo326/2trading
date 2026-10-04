"""Core v6 daily engine. Selection never depends on a future exit or return."""
from __future__ import annotations

from collections import Counter
from bisect import bisect_right
from copy import deepcopy
from dataclasses import asdict, dataclass, fields
from datetime import date
import json
import math

import pandas as pd

from .config import BacktestConfig
from .interfaces import EntryCandidate, Position
from .metrics import scorecard, diagnostics
from .regime import RegimeClassifier

DATA_COLUMNS = ["date", "ticker", "exception_type", "attempt_count", "listing_date",
                "listing_date_source", "action_taken", "note"]
ERROR_COLUMNS = ["date", "ticker", "signal_id", "position_id", "exception_type", "details", "action_taken"]
SIGNAL_COLUMNS = ["date", "signal_date", "ticker", "signal_id", "rank_score", "entry_rank",
                  "signal_context", "decision", "position_id"]
REJECT_COLUMNS = SIGNAL_COLUMNS + ["available_slots", "open_positions_count", "rejection_reason"]
FILL_COLUMNS = ["date", "ticker", "position_id", "signal_id", "side", "price_raw", "price_split_adj",
                "fee_rate", "execution_model", "reason"]
DAILY_COLUMNS = ["date", "open_positions_count", "used_capital", "peak_same_ticker_positions", "peak_ticker_concentration"]


class DailyView:
    def __init__(self, on_date, provider, bars, states, sessions):
        self.date = on_date
        self._provider, self._bars, self._states, self._sessions = provider, bars, states, sessions

    def bar(self, ticker):
        return self._bars.get(ticker)

    def history(self, ticker, sessions=None):
        frame = self._provider.history(ticker, self.date).copy()
        frame = frame[frame.index.date <= self.date]
        return frame.tail(sessions) if sessions is not None else frame

    def status(self, ticker):
        return self._states.get(ticker, "OUTSIDE_UNIVERSE")

    def holding_sessions(self, entry_date):
        return bisect_right(self._sessions, self.date) - bisect_right(self._sessions, entry_date)


@dataclass
class BacktestResult:
    positions: pd.DataFrame
    signals: pd.DataFrame
    fills: pd.DataFrame
    rejected: pd.DataFrame
    data_exceptions: pd.DataFrame
    engine_exceptions: pd.DataFrame
    daily: pd.DataFrame
    score: dict
    regime_metrics: pd.DataFrame
    annual_metrics: pd.DataFrame


def valid_bar(bar):
    if bar is None:
        return False
    return all(math.isfinite(float(getattr(bar, f"{prefix}_{side}")))
               and float(getattr(bar, f"{prefix}_{side}")) > 0
               for prefix in ("raw", "split_adj") for side in ("open", "high", "low", "close"))


class BacktestEngine:
    def __init__(self, config: BacktestConfig, provider, universe):
        self.config, self.provider = config, provider
        self.universe = tuple(sorted(set(universe)))
        if not self.universe:
            raise ValueError("universe cannot be empty")
        if not getattr(provider, "price_contract_verified", False):
            raise ValueError("Raw and split-only price contract is unverified; legacy adjusted cache is not eligible")
        if not getattr(provider, "calendar_source", None):
            raise ValueError("Independent trading calendar provenance is required")

    def run(self, strategy, run_id="local"):
        cfg, provider = self.config, self.provider
        sessions = provider.sessions(cfg.start_date, cfg.end_date)
        if not sessions or sessions != sorted(set(sessions)):
            raise ValueError("Evaluation requires a nonempty sorted unique session calendar")
        if any(not cfg.start_date <= d <= cfg.end_date for d in sessions):
            raise ValueError("Provider returned sessions outside requested evaluation")
        lookback = strategy.required_lookback_sessions
        if isinstance(lookback, bool) or not isinstance(lookback, int) or lookback < 1:
            raise ValueError("required_lookback_sessions must be a positive integer")
        if hasattr(provider, "prepare_history_counts"):
            provider.prepare_history_counts()
        positions, active = [], []
        position_seq = 0
        signals, fills, rejected, data_errors, errors, daily = [], [], [], [], [], []
        side_cost = cfg.round_trip_cost_rate / 2

        def error(day, kind, details, ticker=None, signal_id=None, position_id=None):
            errors.append(dict(date=day, ticker=ticker, signal_id=signal_id, position_id=position_id,
                               exception_type=kind, details=str(details), action_taken="SKIP_INVALID"))

        def fill_exit(p, today, bar, held, reason):
            raw_price = bar.raw_close
            split_price = bar.split_adj_close
            p.exit_date, p.exit_price_raw, p.exit_price_split_adj = today, raw_price, split_price
            p.holding_days = held
            p.gross_trade_return = split_price / p.entry_price_split_adj - 1
            p.exit_cost_rate = side_cost
            p.trade_return = split_price * (1 - side_cost) / (
                p.entry_price_split_adj * (1 + p.entry_cost_rate)) - 1
            p.transaction_cost_return = p.gross_trade_return - p.trade_return
            p.holding_day_return = (1 + p.trade_return) ** (1 / held) - 1
            p.exit_reason = p.exit_rule = reason
            p.exit_state, p.status, p.exit_pending_reason = "FILLED", "COMPLETED", None
            fills.append(dict(date=today, ticker=p.ticker, position_id=p.position_id,
                signal_id=p.entry_signal, side="EXIT", price_raw=raw_price,
                price_split_adj=split_price, fee_rate=side_cost,
                execution_model=cfg.execution_model, reason=reason))
            active.remove(p)

        for today in sessions:
            bars, states = {}, {}
            for ticker in sorted(set(self.universe) | {p.ticker for p in active}):
                meta = provider.metadata(ticker)
                state, attempts, note = "ELIGIBLE", 0, ""
                if meta.delisting_date is not None and today >= meta.delisting_date:
                    state, note = "EXCLUDED_SECURITY", "Delisting handling is outside v1; no reconstruction"
                elif meta.listing_date is not None and today < meta.listing_date:
                    state = "NOT_YET_LISTED"
                else:
                    bar = None
                    for attempts in range(1, cfg.max_attempts + 1):
                        try:
                            bar = provider.bar(ticker, today, max_attempts=1)
                        except Exception as exc:
                            note = f"{type(exc).__name__}: {exc}"
                        if valid_bar(bar):
                            break
                    if not valid_bar(bar):
                        state = "DATA_MISSING"
                    else:
                        bars[ticker] = bar
                        if hasattr(provider, "valid_history_count"):
                            history_count = provider.valid_history_count(ticker, today, meta.listing_date)
                        else:
                            history = provider.history(ticker, today)
                            history = history[(history.index.date <= today) & (history.index.date >= (meta.listing_date or date.min))]
                            columns = [f"{prefix}_{side}" for prefix in ("raw", "split_adj") for side in ("open", "high", "low", "close")]
                            history_count = int(history[columns].apply(lambda col: col.map(lambda v: math.isfinite(float(v)) and float(v) > 0)).all(axis=1).sum())
                        if history_count < lookback:
                            state = "INSUFFICIENT_HISTORY"
                states[ticker] = state
                if state != "ELIGIBLE":
                    data_errors.append(dict(date=today, ticker=ticker, exception_type=state,
                        attempt_count=attempts, listing_date=meta.listing_date,
                        listing_date_source=meta.listing_date_source, action_taken="NO_ENTRY_KEEP_EXISTING",
                        note=note))
            view = DailyView(today, provider, bars, states, sessions)
            regime = RegimeClassifier().classify(provider, today, cfg.benchmark)
            for p in active:
                if p.ticker in bars and bars[p.ticker].split_event:
                    p.corporate_action_flag = "SPLIT"

            output = strategy.evaluate(today, view, deepcopy(active), deepcopy(strategy.parameters), regime)
            exited = set()
            for decision in output.exit_decisions:
                if decision.exit_scope == "LOT" and decision.position_id:
                    targets = [p for p in active if p.position_id == decision.position_id]
                elif decision.exit_scope == "TICKER_ALL" and decision.ticker:
                    targets = [p for p in active if p.ticker == decision.ticker]
                else:
                    error(today, "INVALID_EXIT_DECISION", decision)
                    continue
                if not targets:
                    if decision.position_id not in exited:
                        error(today, "UNKNOWN_EXIT_TARGET", decision)
                    continue
                for p in targets:
                    if p.position_id in exited:
                        continue
                    if p.ticker not in bars:
                        p.exit_pending_reason = decision.exit_reason
                        continue
                    held = view.holding_sessions(p.entry_date)
                    if held < 1:
                        error(today, "HOLDING_DAYS_ZERO", held, p.ticker, position_id=p.position_id)
                        continue
                    bar = bars[p.ticker]
                    fill_exit(p, today, bar, held, decision.exit_reason)
                    exited.add(p.position_id)

            candidates = list(output.entry_candidates)
            counts = Counter(c.signal_id for c in candidates)
            valid_candidates = []
            for c in candidates:
                reason = None
                try:
                    score_valid = math.isfinite(float(c.rank_score))
                except (TypeError, ValueError):
                    score_valid = False
                if not c.signal_id or counts[c.signal_id] > 1:
                    reason = "DUPLICATE_OR_EMPTY_SIGNAL_ID"
                elif not isinstance(c.signal_context, dict) or not score_valid:
                    reason = "INVALID_CANDIDATE"
                elif c.ticker not in self.universe:
                    reason = "OUTSIDE_UNIVERSE"
                elif c.signal_date is not None and c.signal_date > today:
                    reason = "FUTURE_SIGNAL_DATE"
                if reason:
                    error(today, reason, c, c.ticker, c.signal_id)
                    signals.append(dict(date=today, signal_date=c.signal_date or today, ticker=c.ticker,
                        signal_id=c.signal_id, rank_score=c.rank_score, entry_rank=None,
                        signal_context=json.dumps(c.signal_context, default=str, ensure_ascii=False),
                        decision="INVALID", position_id=None))
                else:
                    valid_candidates.append(c)
            try:
                valid_candidates.sort(key=lambda c: (-float(c.rank_score), c.tie_break, c.ticker, c.signal_id))
            except TypeError as exc:
                raise ValueError("Strategy tie-break values must be mutually orderable") from exc
            for rank, c in enumerate(valid_candidates, 1):
                row = dict(date=today, signal_date=c.signal_date or today, ticker=c.ticker,
                    signal_id=c.signal_id, rank_score=c.rank_score, entry_rank=rank,
                    signal_context=json.dumps(c.signal_context, default=str, ensure_ascii=False),
                    decision="FILLED", position_id=None)
                if states[c.ticker] != "ELIGIBLE":
                    row["decision"] = states[c.ticker]
                elif cfg.max_concurrent_positions is not None and len(active) >= cfg.max_concurrent_positions:
                    row["decision"] = "POSITION_LIMIT"
                    rejected.append(dict(**row, available_slots=0, open_positions_count=len(active),
                                         rejection_reason="POSITION_LIMIT"))
                else:
                    position_seq += 1
                    position_id = f"{run_id}:P{position_seq:08d}"
                    row["position_id"] = position_id
                    bar = bars[c.ticker]
                    p = Position(position_id=position_id, ticker=c.ticker,
                        entry_date=today, signal_date=c.signal_date or today,
                        entry_price_raw=bar.raw_close, entry_price_split_adj=bar.split_adj_close,
                        entry_signal=c.signal_id, entry_rank=rank, entry_rank_score=c.rank_score,
                        entry_context=deepcopy(c.signal_context), entry_regime=regime,
                        entry_cost_rate=side_cost,
                        corporate_action_flag="SPLIT" if bar.split_event else "NONE")
                    positions.append(p)
                    active.append(p)
                    fills.append(dict(date=today, ticker=c.ticker, position_id=p.position_id,
                        signal_id=c.signal_id, side="ENTRY", price_raw=bar.raw_close,
                        price_split_adj=bar.split_adj_close, fee_rate=side_cost,
                        execution_model=cfg.execution_model, reason="SELECTED_CLOSE"))
                signals.append(row)
            concentration = Counter(p.ticker for p in active)
            peak = max(concentration.values(), default=0)
            daily.append(dict(date=today, open_positions_count=len(active),
                used_capital=len(active) * cfg.reference_position_size, peak_same_ticker_positions=peak,
                peak_ticker_concentration=peak / len(active) if active else 0.0))
        for p in active:
            p.status = "OPEN_AT_END"
        rows = []
        for p in positions:
            row = asdict(p)
            row["entry_context"] = json.dumps(row["entry_context"], ensure_ascii=False, default=str)
            rows.append(row)
        pos = pd.DataFrame(rows, columns=[f.name for f in fields(Position)])
        d = pd.DataFrame(daily, columns=DAILY_COLUMNS)
        rej = pd.DataFrame(rejected, columns=REJECT_COLUMNS)
        de = pd.DataFrame(data_errors, columns=DATA_COLUMNS)
        sc = scorecard(pos, d, rej, de, cfg.start_date, cfg.end_date)
        regimes, annual = diagnostics(pos, cfg.start_date, cfg.end_date)
        return BacktestResult(pos, pd.DataFrame(signals, columns=SIGNAL_COLUMNS),
            pd.DataFrame(fills, columns=FILL_COLUMNS), rej, de,
            pd.DataFrame(errors, columns=ERROR_COLUMNS), d, sc, regimes, annual)
