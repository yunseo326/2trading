import pandas as pd
import pytest
from strategy_evaluation.pilot_features import sma_distance_features
from strategy_evaluation.preflight import inspect_snapshot


def inputs():
    days = pd.bdate_range("2025-01-06", periods=8)
    sessions = pd.DataFrame(dict(date=days.strftime("%Y-%m-%d"), close_at=[d.strftime("%Y-%m-%dT21:00:00Z") for d in days]))
    prices = pd.DataFrame(dict(ticker="AAA", date=sessions.date, split_adj_close=range(100,108)))
    return prices,sessions


def test_feature_is_prefix_invariant_and_missing_session_breaks_window():
    prices,sessions=inputs()
    full=sma_distance_features(prices,sessions,3)
    prefix=sma_distance_features(prices.iloc[:5],sessions.iloc[:5],3)
    pd.testing.assert_frame_equal(full.iloc[:len(prefix)].reset_index(drop=True),prefix)
    changed=prices.copy()
    changed.loc[7,"split_adj_close"]=9999
    pd.testing.assert_frame_equal(full.iloc[:-1],sma_distance_features(changed,sessions,3).iloc[:-1])
    missing=sma_distance_features(prices.drop(index=3),sessions,3)
    assert not set(sessions.date.iloc[3:6]) & set(missing.date)
    assert full.value.iloc[0]==pytest.approx(102/101-1)


def test_invalid_calendar_rejected():
    prices,sessions=inputs()
    sessions.loc[0,"close_at"]="2025-01-06T21:00:00"
    with pytest.raises(ValueError,match="timezone"):
        sma_distance_features(prices,sessions,3)


def test_absent_input_is_blocked(tmp_path):
    report=inspect_snapshot(tmp_path,"2025-01-01","2025-02-01")
    assert report["status"]=="BLOCKED"
    assert report["findings"][0]["code"]=="INPUT_CONTRACT"


def test_preflight_rejects_price_family_ratio_not_equal_to_split_factor(tmp_path):
    import json
    import shutil
    from pathlib import Path
    source=Path(__file__).resolve().parents[1]/"experiments/examples/snapshot"
    snap=tmp_path/"ratio_mismatch"
    shutil.copytree(source,snap)
    manifest=json.loads((snap/"manifest.json").read_text(encoding="utf-8"))
    manifest.update(synthetic=False,calendar_source="NYSE")
    (snap/"manifest.json").write_text(json.dumps(manifest),encoding="utf-8")
    provenance={k:"TEST" for k in ("provider_source","extracted_at","raw_price_definition",
        "split_adjustment_method","calendar_source","calendar_version","verification_evidence")}
    provenance["review_status"]="VERIFIED"
    (snap/"provenance.json").write_text(json.dumps(provenance),encoding="utf-8")
    prices=pd.read_csv(snap/"prices.csv")
    prices.loc[0,"raw_close"]*=0.99
    prices.to_csv(snap/"prices.csv",index=False)
    report=inspect_snapshot(snap,"2025-01-01","2025-02-01",warmup=1)
    assert "PRICE_FAMILY_SPLIT_PARITY" in {row["code"] for row in report["findings"]}


def test_real_run_without_provenance_is_preserved_as_data_blocked(tmp_path):
    import json
    import shutil
    from pathlib import Path
    from strategy_evaluation.storage import run_experiment
    from strategy_evaluation.preflight import InputReadinessError
    source=Path(__file__).resolve().parents[1]/"experiments/examples/snapshot"
    snap=tmp_path/"input"
    shutil.copytree(source,snap)
    manifest=json.loads((snap/"manifest.json").read_text())
    manifest.update(synthetic=False,calendar_source="NYSE")
    (snap/"manifest.json").write_text(json.dumps(manifest))
    definition=json.loads((source.parent/"rmse_double.json").read_text(encoding="utf-8"))
    with pytest.raises(InputReadinessError):
        run_experiment(definition,snap,tmp_path/"experiments")
    run=next((tmp_path/"experiments"/definition["experiment_id"]).iterdir())
    assert json.loads((run/"run_config.json").read_text(encoding="utf-8"))["run_status"]=="DATA_BLOCKED"
    findings=json.loads((run/"preflight.json").read_text(encoding="utf-8"))["findings"]
    assert "PROVENANCE_MISSING" in {r["code"] for r in findings}
    assert not (run/"scorecard.csv").exists()
