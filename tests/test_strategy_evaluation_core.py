from copy import deepcopy
from datetime import date
import json

import numpy as np
import pandas as pd
import pytest

from strategy_evaluation import BacktestConfig, BacktestEngine, EntryCandidate, ExitDecision, StrategyOutput
from strategy_evaluation.data_provider import InMemoryDataProvider
from strategy_evaluation.interfaces import SecurityMetadata
from strategy_evaluation.combinations import FeatureCombinationStrategy
from strategy_evaluation.metrics import trade_metrics
from strategy_evaluation.storage import run_experiment
from strategy_evaluation.validation import purged_split


def provider_for(dates, prices=None, tickers=("AAA", "BBB")):
    idx = pd.to_datetime(dates)
    frames = {}
    for ticker in tickers:
        values = (prices or {}).get(ticker, [100.0] * len(idx))
        f = pd.DataFrame({f"{p}_{s}": values for p in ("raw", "split_adj") for s in ("open", "high", "low", "close")}, index=idx)
        f["split_factor"], f["split_event"] = 1.0, False
        frames[ticker] = f
    ds = [d.date() for d in idx]
    p = InMemoryDataProvider(frames, ds, {t: SecurityMetadata(t, ds[0]) for t in tickers}, "SYNTHETIC")
    p.session_closes = {d: pd.Timestamp(str(d) + " 20:00:00Z") for d in ds}
    return p


class Scripted:
    required_lookback_sessions = 1
    name = "scripted"
    parameters = {}

    def __init__(self, callback):
        self.callback, self.calls = callback, []

    def evaluate(self, day, market, positions, params, regime):
        self.calls.append((day, deepcopy(positions)))
        return self.callback(day, market, positions)


def engine(p, limit=10):
    ds = p._sessions
    return BacktestEngine(BacktestConfig(ds[0], ds[-1], max_concurrent_positions=limit), p, list(p.frames))


def candidate(t="AAA", signal="s", score=1):
    return EntryCandidate(t, signal, score, {"atr": 2})


def test_top_5pct_positive_profit_share_uses_profitable_trades_only():
    trades = pd.DataFrame({"trade_return": [.10, .05, .03, -.90],
                           "holding_day_return": [.01, .01, .01, -.01],
                           "holding_days": [1, 1, 1, 1]})
    result = trade_metrics(trades, date(2020, 1, 1), date(2021, 1, 1))
    assert result["top_5pct_definition"] == "TOP_5PCT_POSITIVE_PROFIT_SHARE_V1"
    assert result["top_5pct_contribution"] == pytest.approx(.10 / .18)


def test_top_5pct_positive_profit_share_is_null_without_profit():
    trades = pd.DataFrame({"trade_return": [0., -.02],
                           "holding_day_return": [0., -.01], "holding_days": [1, 1]})
    assert trade_metrics(trades, date(2020, 1, 1), date(2021, 1, 1))["top_5pct_contribution"] is None


def test_exit_failure_holds_slot_and_session_distance_counts_missing_day():
    p = provider_for(["2026-09-08", "2026-09-09", "2026-09-10"], {"AAA": [100, np.nan, 110]})
    def cb(d, v, positions):
        exits = [ExitDecision("HOLD", position_id=x.position_id) for x in positions]
        return StrategyOutput([candidate("AAA" if d == p._sessions[0] else "BBB", str(d))], exits)
    strategy = Scripted(cb)
    r = engine(p, 1).run(strategy)
    assert len(strategy.calls) == 3 and len(strategy.calls[1][1]) == 1
    assert len(r.rejected) == 1 and r.rejected.date.iloc[0] == p._sessions[1]
    closed = r.positions[r.positions.status.eq("COMPLETED")].iloc[0]
    assert closed.holding_days == 2 and closed.trade_return == pytest.approx(.1)
    assert r.data_exceptions.attempt_count.iloc[0] == 3
    assert r.daily.open_positions_count.tolist() == [1, 1, 1]
    assert r.score["open_positions_at_end"] == 1


def test_open_at_end_never_removed_from_candidate_selection():
    p = provider_for(["2026-09-08", "2026-09-09"])
    r = engine(p, 1).run(Scripted(lambda d, v, pos: StrategyOutput([candidate(signal=str(d))])))
    assert r.score["trade_count"] == 0
    assert r.score["mean_trade_return"] is None
    assert r.score["average_used_capital"] == 2000
    assert len(r.rejected) == 1
    assert r.positions.status.tolist() == ["OPEN_AT_END"]


@pytest.mark.parametrize("limit,expected", [(10, 10), (None, 12), (0, 0)])
def test_same_ticker_lots_and_unconstrained(limit, expected):
    p = provider_for(["2026-09-08"])
    r = engine(p, limit).run(Scripted(lambda d, v, pos: StrategyOutput([candidate(signal=str(i)) for i in range(12)])))
    assert len(r.positions) == expected
    assert len(r.rejected) == 12 - expected
    assert r.score["peak_used_capital"] == expected * 2000


def test_ticker_all_exit_and_same_day_reentry():
    p = provider_for(["2026-09-08", "2026-09-09"])
    r = engine(p).run(Scripted(lambda d, v, pos: StrategyOutput(
        [candidate(signal=f"{d}:1"), candidate(signal=f"{d}:2")],
        [ExitDecision("ALL", "TICKER_ALL", ticker="AAA")] if pos else [])))
    assert r.positions.status.tolist() == ["COMPLETED", "COMPLETED", "OPEN_AT_END", "OPEN_AT_END"]
    assert r.positions.holding_days.dropna().tolist() == [1, 1]


def test_invalid_and_duplicate_candidates_not_position_limit_events():
    p = provider_for(["2026-09-08"])
    r = engine(p).run(Scripted(lambda d, v, pos: StrategyOutput([
        candidate(signal="dup"), candidate(signal="dup"), candidate(signal="nan", score=np.nan),
        candidate("BBB", "b"), candidate("AAA", "z"), candidate("AAA", "a")])) )
    assert len(r.engine_exceptions) == 3 and r.rejected.empty
    assert r.positions.entry_signal.tolist() == ["a", "z", "b"]


def test_same_persistent_signal_rejection_count_is_per_day():
    p = provider_for(["2026-09-08", "2026-09-09", "2026-09-10"])
    r = engine(p, 0).run(Scripted(lambda d, v, pos: StrategyOutput([candidate()])))
    assert r.score["rejected_entry_candidate_events"] == 3


def test_split_prices_not_raw_ratio_determine_return():
    p = provider_for(["2026-09-08", "2026-09-09"], {"AAA": [50, 55]})
    p.frames["AAA"].loc[pd.Timestamp("2026-09-08"), "raw_close"] = 100
    p.frames["AAA"].loc[pd.Timestamp("2026-09-09"), "split_event"] = True
    r = engine(p).run(Scripted(lambda d, v, pos: StrategyOutput(
        [] if pos else [candidate()], [ExitDecision("EXIT", position_id=x.position_id) for x in pos])))
    assert r.positions.trade_return.iloc[0] == pytest.approx(.1)
    assert r.positions.corporate_action_flag.iloc[0] == "SPLIT"


def test_legacy_adjusted_cache_rejected_and_calendar_mandatory():
    f = pd.DataFrame({c: [100] for c in ("Open", "High", "Low", "Close")}, index=pd.to_datetime(["2026-09-08"]))
    p = InMemoryDataProvider({"AAA": f})
    with pytest.raises(ValueError, match="unverified"):
        engine(p)
    p = provider_for(["2026-09-08"])
    p.calendar_source = None
    with pytest.raises(ValueError, match="calendar"):
        engine(p)


def test_listing_history_and_future_view():
    p = provider_for(["2026-09-08", "2026-09-09", "2026-09-10"])
    p._metadata["AAA"] = SecurityMetadata("AAA", date(2026, 9, 9))
    def cb(d, v, pos):
        assert v.history("BBB").index.max().date() <= d
        return StrategyOutput([candidate()])
    s = Scripted(cb)
    s.required_lookback_sessions = 3
    r = engine(p).run(s)
    assert set(r.data_exceptions.exception_type) == {"NOT_YET_LISTED", "INSUFFICIENT_HISTORY"}
    assert r.score["data_missing_events"] == 0
    assert r.positions.empty  # pre-listing cached rows cannot satisfy the required lookback


def test_strategy_cannot_mutate_engine_positions():
    p = provider_for(["2026-09-08", "2026-09-09"])
    def cb(d, v, positions):
        if positions:
            positions[0].entry_price_split_adj = .001
            return StrategyOutput([], [ExitDecision("EXIT", position_id=positions[0].position_id)])
        return StrategyOutput([candidate()])
    r = engine(p).run(Scripted(cb))
    assert r.positions.trade_return.iloc[0] == 0


def test_unknown_regime_does_not_block_entry():
    p = provider_for(["2026-09-08"])
    r = engine(p).run(Scripted(lambda d, v, positions: StrategyOutput([candidate()])))
    assert r.positions.entry_regime.tolist() == ["UNKNOWN"]


def test_unknown_execution_mode_is_rejected():
    with pytest.raises(ValueError, match="same-day close"):
        BacktestConfig(date(2026, 9, 8), date(2026, 9, 9), execution_model="NEXT_OPEN")


def test_same_close_uses_close_prices_and_net_round_trip_cost():
    dates = ["2026-09-08", "2026-09-09"]
    p = provider_for(dates, {"AAA": [100, 110]})
    p.frames["AAA"]["raw_open"] = p.frames["AAA"]["split_adj_open"] = [90, 105]
    def cb(d, v, positions):
        if positions:
            return StrategyOutput([], [ExitDecision("EXIT", position_id=positions[0].position_id)])
        return StrategyOutput([candidate()] if d == p._sessions[0] else [])
    cfg = BacktestConfig(p._sessions[0], p._sessions[-1], round_trip_cost_rate=.002)
    close = BacktestEngine(cfg, p, list(p.frames)).run(Scripted(cb), "close")
    a = close.positions.iloc[0]
    assert (a.entry_price_raw, a.exit_price_raw) == (100, 110)
    assert a.gross_trade_return == pytest.approx(.1)
    assert a.trade_return == pytest.approx(110 * .999 / (100 * 1.001) - 1)
    assert close.fills.fee_rate.tolist() == [.001, .001]
    assert close.fills.side.tolist() == ["ENTRY", "EXIT"]


def test_missing_session_is_not_silently_turned_into_holiday():
    p = provider_for(["2026-09-08", "2026-09-09", "2026-09-10"])
    for ticker in p.frames:
        p.frames[ticker] = p.frames[ticker].drop(pd.Timestamp("2026-09-09"))
    r = engine(p).run(Scripted(lambda d, v, positions: StrategyOutput()))
    assert len(r.daily) == 3
    assert r.score["data_missing_events"] == 2


def test_past_decisions_do_not_change_when_future_exit_data_changes():
    dates = ["2026-09-08", "2026-09-09", "2026-09-10"]
    p = provider_for(dates)
    q = provider_for(dates, {"AAA": [100, 100, np.nan]})
    def cb(d, v, positions):
        return StrategyOutput([candidate(signal=str(d))],
            [ExitDecision("HOLD", position_id=x.position_id) for x in positions
             if v.holding_sessions(x.entry_date) >= 2])
    a = engine(p, 1).run(Scripted(cb))
    b = engine(q, 1).run(Scripted(cb))
    assert a.signals.iloc[:2].decision.tolist() == b.signals.iloc[:2].decision.tolist()


def test_not_missing_feature_does_not_become_positive_signal():
    from strategy_evaluation.combinations import matches
    assert not matches({"not": {"feature": "missing", "op": "eq", "value": 1}}, {})


def definition():
    return dict(source_project="2trading", source_family="test", strategy_code="RMSE_DOUBLE", strategy_name="RMSE combination",
        version="v1", experiment_id="test_combo", hypothesis="Confluence improves signal quality", changes="Baseline",
        validation_plan="Compare fixed conditions", stage="BASELINE", required_lookback_sessions=1,
        parameters={"entry": {"all": [{"feature": "rmse", "op": "ge", "value": 2}, {"feature": "double", "op": "eq", "value": 1}]},
                    "max_holding_sessions": 1, "rank_feature": "rmse", "feature_max_age_sessions": 1},
        backtest={"start_date": "2026-09-08", "end_date": "2026-09-10"})


def feature_rows():
    return pd.DataFrame([
        dict(ticker="AAA", date="2026-09-08", feature="rmse", value=2.5, available_at="2026-09-08T20:00:00Z", feature_version="v1", source_event_id="r1"),
        dict(ticker="AAA", date="2026-09-08", feature="double", value=1, available_at="2026-09-08T21:00:00Z", feature_version="v1", source_event_id="d1"),
        dict(ticker="AAA", date="2026-09-09", feature="rmse", value=3, available_at="2026-09-09T20:00:00Z", feature_version="v1", source_event_id="r2"),
    ])


def test_after_close_news_not_used_until_available_and_threshold_reuses_data():
    p = provider_for(["2026-09-08", "2026-09-09", "2026-09-10"])
    s = FeatureCombinationStrategy(definition(), feature_rows(), p.session_closes, ["AAA"])
    r = engine(p).run(s)
    assert r.positions.entry_date.tolist() == [date(2026, 9, 9)]
    assert r.positions.exit_date.tolist() == [date(2026, 9, 10)]
    changed = definition()
    changed["parameters"]["entry"]["all"][0]["value"] = 4
    r2 = engine(p).run(FeatureCombinationStrategy(changed, feature_rows(), p.session_closes, ["AAA"]))
    assert r2.positions.empty


def test_feature_strategy_can_limit_repeated_signals_to_one_lot_per_ticker():
    p = provider_for(["2026-09-08", "2026-09-09", "2026-09-10"])
    d = definition()
    d["parameters"] = {"entry": {"feature": "entry", "op": "gt", "value": 0},
                       "max_holding_sessions": 10, "rank_feature": "entry",
                       "feature_max_age_sessions": 0, "allow_multiple_lots_per_ticker": False}
    rows = pd.DataFrame([{"ticker": "AAA", "date": day, "feature": "entry", "value": 1,
                          "available_at": f"{day}T20:00:00Z", "feature_version": "v1",
                          "source_event_id": f"AAA:{day}"}
                         for day in ("2026-09-08", "2026-09-09", "2026-09-10")])
    result = engine(p).run(FeatureCombinationStrategy(d, rows, p.session_closes, ["AAA"]))
    assert len(result.positions) == 1


def test_future_feature_prefix_invariance():
    p = provider_for(["2026-09-08", "2026-09-09", "2026-09-10"])
    rows = feature_rows()
    changed = rows.iloc[0].to_dict() | {"available_at": "2026-09-10T22:00:00Z", "value": 999}
    full = FeatureCombinationStrategy(definition(), pd.concat([rows, pd.DataFrame([changed])]), p.session_closes, ["AAA"])
    short = FeatureCombinationStrategy(definition(), rows, p.session_closes, ["AAA"])
    for day in p._sessions:
        assert full.values_at("AAA", day) == short.values_at("AAA", day)


def test_trades_per_year_uses_evaluation_span():
    trades = pd.DataFrame([dict(trade_return=.1, holding_day_return=.01, holding_days=10)])
    r = trade_metrics(trades, date(2020, 1, 1), date(2022, 1, 1))
    assert r["trades_per_year"] == pytest.approx(365.25 / 731)
    assert r["top_5pct_contribution"] == pytest.approx(1.0)


def test_training_labels_crossing_boundary_are_excluded():
    rows = pd.DataFrame(dict(signal_date=["2022-10-01", "2022-12-15", "2023-01-02"],
                             label_end_date=["2022-12-01", "2023-02-01", "2023-03-01"]))
    train, test, excluded = purged_split(rows, "2023-01-01")
    assert train.index.tolist() == [0] and test.index.tolist() == [2] and excluded.index.tolist() == [1]


def write_fixture(path):
    path.mkdir()
    p = provider_for(["2026-09-08", "2026-09-09", "2026-09-10"])
    (path / "manifest.json").write_text(json.dumps(dict(provider="synthetic", synthetic=True,
        calendar_source="SYNTHETIC", price_basis="RAW_AND_SPLIT_ONLY", universe_name="TEST",
        universe_as_of_date="2026-09-08", universe_symbols=["AAA"])), encoding="utf-8")
    pd.DataFrame([dict(date=d, close_at=t.isoformat()) for d, t in p.session_closes.items()]).to_csv(path / "sessions.csv", index=False)
    pd.DataFrame([dict(ticker="AAA", listing_date="2026-09-08", listing_date_source="PROVIDER")]).to_csv(path / "securities.csv", index=False)
    p.frames["AAA"].rename_axis("date").reset_index().assign(ticker="AAA").to_csv(path / "prices.csv", index=False)
    feature_rows().to_csv(path / "features.csv", index=False)


def test_run_bundle_replay_outputs_and_failure_preservation(tmp_path):
    snap = tmp_path / "input"
    write_fixture(snap)
    output = tmp_path / "experiments"
    one = run_experiment(definition(), snap, output)
    two = run_experiment(definition(), snap, output)
    assert one != two
    a, b = [pd.read_csv(p / "actual_trade_records.csv") for p in (one, two)]
    assert a.trade_return.tolist() == b.trade_return.tolist()
    assert not set(a.trade_instance_id) & set(b.trade_instance_id)
    assert pd.read_csv(output / "registry.csv").shape[0] == 2
    assert pd.read_csv(output / "strategy_results.csv").shape[0] == 2
    assert len(pd.read_csv(one / "actual_trade_records.csv")) == len(pd.read_parquet(one / "trades.parquet"))
    assert pd.read_csv(one / "rejected_entry_candidates.csv").empty
    bad = definition()
    bad["parameters"]["max_holding_sessions"] = 0
    with pytest.raises(ValueError):
        run_experiment(bad, snap, output)
    registry = pd.read_csv(output / "registry.csv")
    assert len(registry) == 3 and "FAILED" in registry.run_status.values
    assert len(pd.read_csv(output / "strategy_results.csv")) == 2
