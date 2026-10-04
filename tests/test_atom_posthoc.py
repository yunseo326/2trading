import json
from pathlib import Path

import numpy as np
import pandas as pd

from strategy_evaluation.atom_posthoc import (
    CONTRACT, _date_folds, _event_rows, _metrics, _outcomes, _predicate_mask,
    _regime_series, _rule_search, _semantic_kind, rebuild_registry, run_posthoc,
    status_run, verify_run,
)
from strategy_evaluation.regime import RegimeClassifier
from strategy_evaluation.storage import file_hash


def test_semantic_population_and_unknown_not_contract():
    source = pd.DataFrame({"ticker": ["A", "A", "A"], "date": pd.to_datetime(["2020-01-01", "2020-01-02", "2020-01-03"]),
                           "value": [True, False, True]})
    assert len(_event_rows(source, "bool")) == 2
    assert len(_event_rows(source.assign(value=[1.0, np.nan, 2.0]), "double")) == 2
    frame = pd.DataFrame({"x": [1.0, 2.0, np.nan]})
    assert _predicate_mask(frame, {"feature": "x", "op": "!=", "value": 1.0}).tolist() == [False, True, False]
    assert _semantic_kind({"id": "month", "kind": "int8"}) == "DERIVED_STATE_CATEGORICAL"


def test_session_returns_benchmarks_and_close_entry_excursion():
    dates = pd.bdate_range("2020-01-01", periods=4)
    rows = []
    for ticker, closes in {"A": [10, 11, 12, 13], "B": [20, 20, 22, 22], "SPY": [100, 101, 102, 103]}.items():
        for date, close in zip(dates, closes):
            rows.append({"ticker": ticker, "date": date, "split_adj_close": close,
                         "split_adj_high": close * 1.1, "split_adj_low": close * .9})
    prices = pd.DataFrame(rows)
    events = pd.DataFrame({"ticker": ["A", "A"], "date": [dates[0], dates[1]], "value": [True, True]})
    out = _outcomes(events, prices, prices[prices.ticker.eq("SPY")].set_index("date").split_adj_close, dates, 1)
    assert np.isclose(out.iloc[0].raw_return, .1)
    assert np.isclose(out.iloc[0].spy_excess_return, .09)
    assert out.iloc[0].mae == pytest.approx(-.01)  # next-day low 9.9 / signal close 10
    assert out.iloc[0].mfe == pytest.approx(.21)
    # The two dates for the same ticker remain two independent events.
    assert len(out) == 2


def test_date_folds_and_purge_metadata():
    frame = pd.DataFrame({"date": pd.to_datetime(np.repeat(pd.bdate_range("2020-01-01", periods=10), 2))})
    folds, rows = _date_folds(frame, 5)
    assert folds.groupby(frame.date).nunique().max() == 1
    assert set(folds.dropna().unique()) == set(range(5))
    assert {row["purge_sessions"] for row in rows} == {5}


def test_rule_minimum_tie_break_and_no_improvement():
    frame = pd.DataFrame({"x": np.arange(100, dtype=float), "raw_return": np.linspace(-.1, .1, 100)})
    audit, winner, status = _rule_search(frame, ["x"], "SPARSE_EVENT", 50, 100)
    assert winner["count"] >= 50 and status == "SELECTED"
    flat = frame.assign(raw_return=0.0)
    _, winner, status = _rule_search(flat, ["x"], "SPARSE_EVENT", 50, 100)
    assert winner is not None and status == "NO_IMPROVEMENT"


class _Provider:
    def __init__(self, frame): self.frame = frame
    def history(self, ticker, on_date): return self.frame.loc[:pd.Timestamp(on_date)]


def test_vector_regime_matches_core_known_answer():
    dates = pd.bdate_range("2020-01-01", periods=240)
    spy = pd.DataFrame({"split_adj_close": np.arange(100.0, 340.0)}, index=dates)
    vector = _regime_series(spy)
    core = RegimeClassifier().classify(_Provider(spy), dates[-1].date())
    assert vector.iloc[-1] == core == "BULL"
    assert (vector.iloc[:219] == "UNKNOWN").all()


def _fixture(tmp_path: Path):
    sessions = pd.bdate_range("2019-01-01", periods=270)
    snap = tmp_path / "snapshot"; snap.mkdir()
    rows = []
    for ticker, offset in (("A", 0), ("B", 5), ("SPY", 20)):
        for i, date in enumerate(sessions):
            close = 100 + offset + i * .1
            rows.append({"ticker": ticker, "date": date, "split_adj_open": close-.1,
                         "split_adj_high": close+1, "split_adj_low": close-1,
                         "split_adj_close": close, "volume": 1000+i})
    pd.DataFrame(rows).to_csv(snap / "prices.csv", index=False)
    pd.DataFrame({"date": sessions}).to_csv(snap / "sessions.csv", index=False)
    (snap / "manifest.json").write_text('{}', encoding="utf-8")
    profile = tmp_path / "universe.json"
    profile.write_text(json.dumps({"snapshot": str(snap), "snapshot_manifest_sha256": file_hash(snap/"manifest.json")}), encoding="utf-8")
    atom_root = tmp_path / "atoms"; run = atom_root / "r1"; run.mkdir(parents=True)
    wide = pd.DataFrame([(t,d, i % 2 == 0, i % 12 + 1) for t in ("A","B") for i,d in enumerate(sessions)],
                        columns=["ticker","date","flag","month"])
    wide.to_parquet(run / "wide.parquet", index=False)
    catalog = tmp_path / "catalog.json"
    catalog.write_text(json.dumps([
        {"id":"flag","family":"x","storage":"wide.parquet","run_id":"r1","kind":"bool"},
        {"id":"month","family":"x","storage":"wide.parquet","run_id":"r1","kind":"int8"},
    ]), encoding="utf-8")
    output = tmp_path / "runs"
    definition = tmp_path / "definition.json"
    definition.write_text(json.dumps({"contract":CONTRACT,"catalog":str(catalog),"atom_universe_profile":str(profile),
        "atom_root":str(atom_root),"output_root":str(output),"start_date":"2019-10-01","end_date":"2020-01-13",
        "horizons_sessions":[1],"seed":20260920,"minimum_candidate_count":2,"minimum_candidate_fraction":.05,
        "model_max_rows":1,"maximum_rules_per_unit":50,"core_feature_profiles":{},"atoms":["flag","month"]}), encoding="utf-8")
    return definition, output


def test_end_to_end_status_verify_hash_and_registry(tmp_path):
    definition, output = _fixture(tmp_path)
    run = run_posthoc(definition)
    assert status_run(run)["status"] == "COMPLETED"
    verified = verify_run(run)
    assert verified["verification_status"] == "PASS"
    assert verified["processing_units"] == 2
    assert len(pd.read_csv(run / "summary.csv")) == 2
    assert (run / "analysis_report.html").exists() and list((run / "atoms").glob("*.html"))
    registry = rebuild_registry(output)
    assert pd.read_csv(registry).iloc[0].status == "COMPLETED"
    with (run / "summary.csv").open("a", encoding="utf-8") as handle: handle.write("corrupt\n")
    assert verify_run(run)["verification_status"] == "FAIL"


def test_verify_running_is_not_ready(tmp_path):
    run = tmp_path / "run"; run.mkdir()
    (run / "manifest.json").write_text(json.dumps({"posthoc_contract": CONTRACT, "run_id": "x", "status": "RUNNING"}), encoding="utf-8")
    assert verify_run(run)["verification_status"] == "NOT_READY"


import pytest
