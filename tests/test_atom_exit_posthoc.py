from __future__ import annotations

import json

import pandas as pd
import pytest

from strategy_evaluation.atom_exit_posthoc import _load_exit_registry, _signal_frame
from tools.build_atom_exit_registry import build


def test_registry_enumerates_all_catalog_selectors_once():
    registry = build()
    rows = registry["mappings"]
    selectors = [row["selector"] for row in rows]
    assert len(rows) == len(set(selectors)) == 181
    assert sum(row["mapping_status"] == "EXECUTABLE" for row in rows) == 18
    assert all(row.get("failure_code") and row.get("failure_reason")
               for row in rows if row["mapping_status"] == "MAPPING_BLOCKED")


def test_registry_maps_natural_paired_exit_events():
    rows = {row["selector"]: row for row in build()["mappings"]}
    assert rows["bollinger_lower_break"]["rule_exit_atom"] == "bollinger_upper_break"
    assert rows["channel_atr_1_5_above_break"]["rule_exit_atom"] == "channel_atr_1_5_above_return_inside"
    assert rows["trendbreak_up@signals.parquet"]["rule_exit_atom"] == "trendbreak_down"
    assert rows["donchian20_breakout"]["rule_exit_atom"] is None


def test_states_components_panel_and_sell_events_are_not_fabricated_as_entries():
    rows = {row["selector"]: row for row in build()["mappings"]}
    assert rows["rsi_bucket"]["failure_code"] == "FEATURE_STATE_NOT_ENTRY_EVENT"
    component = next(row for row in rows.values() if row["atom_id"].startswith("external_component__") and row["storage"] == "external_atom_features.parquet")
    assert component["failure_code"] == "FEATURE_STATE_NOT_ENTRY_EVENT"
    assert rows["sector_ols60_z60_below_neg2"]["failure_code"] == "CROSS_SECTIONAL_NOT_SINGLE_NAME_R"
    assert rows["trendbreak_down@signals.parquet"]["failure_code"] == "EXIT_EVENT_NOT_LONG_ENTRY"


def test_atr_risk_stop_and_rule_exit_are_causal():
    dates = pd.date_range("2024-01-02", periods=20, freq="B")
    price = pd.DataFrame({"open": 100.0, "high": 102.0, "low": 98.0, "close": 100.0, "volume": 1_000_000.0}, index=dates)
    signal = _signal_frame(price, [dates[14]], {dates[17]})
    assert signal.loc[dates[14], "entry"] == 1
    assert signal.loc[dates[14], "stop_price"] == pytest.approx(92.0)
    assert signal.loc[dates[17], "exit_signal"]
    assert not signal.loc[:dates[16], "exit_signal"].any()


def test_full_profile_is_exact_one_third_and_registry_loader_rejects_unexplained_block(tmp_path):
    profile = json.loads(open("experiments/profiles/atom_exit_posthoc_v1.json", encoding="utf-8").read())
    remaining = json.loads(open("experiments/profiles/atom_exit_posthoc_remaining_v1.json", encoding="utf-8").read())
    assert profile["all_catalog"] is True
    assert profile["universe_count"] == 167
    assert profile["r_multiples"] == [1, 2, 3]
    assert remaining["all_catalog"] is False
    assert len(remaining["atoms"]) == len(set(remaining["atoms"])) == 118
    assert not any(atom.startswith("external_component__") for atom in remaining["atoms"])
    bad = build(); blocked = next(row for row in bad["mappings"] if row["mapping_status"] == "MAPPING_BLOCKED")
    blocked["failure_reason"] = None
    path = tmp_path / "bad.json"; path.write_text(json.dumps(bad), encoding="utf-8")
    with pytest.raises(ValueError, match="unexplained mapping block"):
        _load_exit_registry(path)
