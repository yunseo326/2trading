"""Declarative feature combinations: thresholds/AND/OR/ablation without new .py files."""
from __future__ import annotations

import hashlib
import json
import operator
import math
from bisect import bisect_right
import pandas as pd

from .interfaces import EntryCandidate, ExitDecision, StrategyOutput
from .atom_inputs import atom_feature_name, atom_score_feature_name

OPS = {"gt": operator.gt, "ge": operator.ge, "lt": operator.lt, "le": operator.le,
       "eq": operator.eq, "ne": operator.ne}
def validate_rule(rule):
    if not isinstance(rule, dict) or len(rule) == 0:
        raise ValueError("A nonempty condition is required")
    if set(rule) == {"atom"}:
        if not isinstance(rule["atom"], str) or not rule["atom"]:
            raise ValueError("atom requires a nonempty name")
    elif set(rule) in ({"all"}, {"any"}):
        children = next(iter(rule.values()))
        if not isinstance(children, list) or not children:
            raise ValueError("all/any requires nonempty conditions")
        for child in children:
            validate_rule(child)
    elif set(rule) == {"not"}:
        validate_rule(rule["not"])
    elif set(rule) != {"feature", "op", "value"} or rule["op"] not in OPS:
        raise ValueError(f"Invalid condition: {rule}")


def rule_features(rule):
    if "atom" in rule:
        return {atom_feature_name(rule["atom"])}
    if "feature" in rule:
        return {rule["feature"]}
    if "not" in rule:
        return rule_features(rule["not"])
    return set().union(*(rule_features(r) for r in next(iter(rule.values()))))


def matches(rule, values):
    if "atom" in rule:
        return values.get(atom_feature_name(rule["atom"])) == 1
    if "all" in rule:
        return all(matches(r, values) for r in rule["all"])
    if "any" in rule:
        return any(matches(r, values) for r in rule["any"])
    if "not" in rule:
        # Missing is unknown, never an affirmative NOT signal.
        return rule_features(rule).issubset(values) and not matches(rule["not"], values)
    if rule["feature"] not in values:
        return False
    value = values[rule["feature"]]
    return bool(OPS[rule["op"]](value, rule["value"]))


class FeatureCombinationStrategy:
    def __init__(self, definition, feature_rows, session_closes, universe):
        self.name = definition["strategy_name"]
        self.parameters = definition["parameters"]
        self.required_lookback_sessions = definition["required_lookback_sessions"]
        self.universe = tuple(sorted(universe))
        self.entry_rule = self.parameters["entry"]
        self.exit_rule = self.parameters.get("exit")
        validate_rule(self.entry_rule)
        if self.exit_rule is not None:
            validate_rule(self.exit_rule)
        self.hold = self.parameters["max_holding_sessions"]
        self.max_age = self.parameters.get("feature_max_age_sessions", 0)
        if not isinstance(self.hold, int) or self.hold < 1 or not isinstance(self.max_age, int) or self.max_age < 0:
            raise ValueError("Holding sessions >=1 and feature age >=0 are required")
        rank_feature = self.parameters.get("rank_feature")
        rank_atom = self.parameters.get("rank_atom")
        if rank_feature and rank_atom:
            raise ValueError("Use rank_feature or rank_atom, not both")
        self.rank_feature = atom_score_feature_name(rank_atom) if rank_atom else rank_feature
        self.allow_multiple_lots = self.parameters.get("allow_multiple_lots_per_ticker", True)
        if not isinstance(self.allow_multiple_lots, bool):
            raise ValueError("allow_multiple_lots_per_ticker must be boolean")
        self.rank_sign = self.parameters.get("rank_sign", 1)
        if self.rank_sign not in (-1, 1):
            raise ValueError("rank_sign must be -1 or 1")
        rows = feature_rows.copy()
        required = {"ticker", "date", "feature", "value", "available_at", "feature_version", "source_event_id"}
        if not required.issubset(rows):
            raise ValueError(f"Missing feature columns: {required - set(rows)}")
        if rows[list(required)].isna().any().any():
            raise ValueError("Feature identity, availability and values cannot be null")
        if not rows.available_at.astype(str).str.contains(r"(?:Z|[+-]\d{2}:\d{2})$", regex=True).all():
            raise ValueError("Feature available_at requires an explicit timezone")
        rows["available_at"] = pd.to_datetime(rows.available_at, utc=True)
        rows["date"] = pd.to_datetime(rows.date).dt.date
        if (rows.available_at.dt.tz_convert("America/New_York").dt.date < rows.date).any():
            raise ValueError("Feature cannot be available before its observation date")
        if rows.duplicated(["ticker", "feature", "available_at"]).any():
            raise ValueError("Ambiguous feature versions at the same availability timestamp")
        required_features = rule_features(self.entry_rule)
        if self.exit_rule is not None:
            required_features |= rule_features(self.exit_rule)
        if self.rank_feature is not None:
            required_features.add(self.rank_feature)
        missing_features = required_features - set(rows.feature.astype(str))
        if missing_features:
            raise ValueError(f"Strategy references unavailable inputs: {sorted(missing_features)}")
        self.rows = rows.sort_values("available_at", kind="stable")
        self.groups = {}
        for (ticker, feature), group in self.rows.groupby(["ticker", "feature"], sort=False):
            records = group.to_dict("records")
            self.groups.setdefault(ticker, {})[feature] = (
                [r["available_at"].value for r in records], records)
        self.closes = session_closes
        self.session_index = {d: i for i, d in enumerate(sorted(session_closes))}
        self.session_dates = sorted(session_closes)
        self.namespace = f"{definition['strategy_code']}:{definition['version']}"
        self.evaluations = []

    def values_at(self, ticker, today):
        values, origins = {}, {}
        selected = {}
        for scope in ("*", ticker):
            for feature, (times, records) in self.groups.get(scope, {}).items():
                index = bisect_right(times, self.closes[today].value) - 1
                if index >= 0:
                    row = records[index]
                    if feature not in selected or row["available_at"] >= selected[feature]["available_at"]:
                        selected[feature] = row
        for feature, record in selected.items():
            # The latest published revision available at this close is the only usable version.
            # ``record`` is already a normalized dict.  Constructing a pandas
            # Series here happens once per ticker/feature/session and dominated
            # full-universe runs without changing any strategy semantics.
            age = (bisect_right(self.session_dates, today)
                   - bisect_right(self.session_dates, record["date"]))
            if age > self.max_age:
                continue
            try:
                value = float(record["value"])
            except (ValueError, TypeError):
                continue
            if not math.isfinite(value):
                continue
            values[feature] = value
            origins[feature] = dict(
                source_event_id=str(record["source_event_id"]),
                feature_version=str(record["feature_version"]),
                available_at=record["available_at"].isoformat(),
                observation_date=str(record["date"]),
            )
        return values, origins

    def evaluate(self, date, market_data, open_positions, strategy_parameters, regime):
        values = {t: self.values_at(t, date) for t in self.universe}
        open_tickers = {p.ticker for p in open_positions}
        exits = []
        for p in open_positions:
            reason = None
            if market_data.holding_sessions(p.entry_date) >= self.hold:
                reason = f"MAX_HOLD_{self.hold}"
            elif self.exit_rule and matches(self.exit_rule, values[p.ticker][0]):
                reason = "FEATURE_EXIT"
            if reason:
                exits.append(ExitDecision(exit_reason=reason, position_id=p.position_id))
        candidates = []
        for ticker, (v, origins) in values.items():
            rank_available = self.rank_feature is None or self.rank_feature in v
            selected = (matches(self.entry_rule, v) and rank_available
                        and (self.allow_multiple_lots or ticker not in open_tickers))
            token = f"{self.namespace}:{ticker}:{date}"
            signal_id = hashlib.sha256(token.encode()).hexdigest()[:24]
            context = {"values": v, "origins": origins}
            self.evaluations.append(dict(date=date, ticker=ticker, signal_id=signal_id,
                condition_passed=selected, eligibility=market_data.status(ticker),
                signal_context=json.dumps(context, ensure_ascii=False)))
            if selected:
                rank_score = 0.0 if self.rank_feature is None else v[self.rank_feature] * self.rank_sign
                candidates.append(EntryCandidate(ticker, signal_id, rank_score,
                                                 context, signal_date=date))
        return StrategyOutput(candidates, exits)
