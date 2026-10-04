"""Build the deterministic strategy-specific exit registry for the pilot."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


ROOT = Path(__file__).resolve().parent.parent
SOURCE_RUN = "20260918T171424_66921a6fe530"
CUSTOM = {
    "C1_mean_reversion": "C1b_mean_reversion_custom_exit",
    "C2_support_resistance": "C2b_support_resistance_custom_exit",
    "S10_turtle_soup_reversal": "S10b_turtle_soup_custom_exit",
    "S15_week52_low_reversal": "S15b_week52_low_reversal_custom_exit",
    "S17_fibonacci_retracement_bounce": "S17b_fibonacci_bounce_custom_exit",
    "S20_inverse_head_and_shoulders": "S20b_inverse_head_and_shoulders_custom_exit",
}


def build() -> dict:
    run = ROOT / "experiments/signal_atoms" / SOURCE_RUN
    manifest = json.loads((run / "manifest.json").read_text(encoding="utf-8"))
    definitions = json.loads((run / "external_strategy_definitions.json").read_text(encoding="utf-8"))
    by_name = {item["strategy"]: item for item in definitions}
    rows = []
    for strategy in manifest["single_external"]:
        definition = by_name[strategy]
        rows.append({
            "strategy": strategy,
            "entry_atom": f"external__{strategy}",
            "source_run_id": SOURCE_RUN,
            "signal_function": CUSTOM.get(strategy, strategy),
            "entry_parity_function": CUSTOM.get(strategy, strategy),
            "custom_exit": strategy in CUSTOM or strategy in {
                "S21_rsi2_sma200_connors_exit", "S22_rsi_adx_ibs",
                "S25_macd_rsi_sma200", "S26_rsi14_sma200_dip",
            },
            "component_atoms": [component["atom"] for component in definition["components"]],
            "stop": "SOURCE_STOP_PRICE",
            "targets_r": [1.0, 2.0, 3.0],
            "rule_exit": "SOURCE_EXIT_SIGNAL" if strategy in CUSTOM or strategy in {
                "S21_rsi2_sma200_connors_exit", "S22_rsi_adx_ibs",
                "S25_macd_rsi_sma200", "S26_rsi14_sma200_dip",
            } else None,
            "max_holding_sessions": 5 if strategy == "S21_rsi2_sma200_connors_exit" else None,
            "same_bar_priority": ["STOP", "TARGET", "RULE_EXIT", "MAX_HOLD"],
            "entry_execution": "STORED_SIGNAL_DAY_CLOSE",
            "exit_execution": "INTRADAY_STOP_OR_TARGET_LEVEL_GAP_AWARE_ELSE_SESSION_CLOSE",
        })
    return {
        "contract": "STRATEGY_EXIT_REGISTRY_V1",
        "version": 1,
        "source_run_id": SOURCE_RUN,
        "strategies": rows,
        "resolved_assumptions": [
            {"code": "CUSTOM_EXIT_PRIORITY", "strategies": sorted(CUSTOM),
             "resolution": "Use the custom-exit variant while preserving its entry parity."},
            {"code": "S22_NO_TIME_CAP", "strategies": ["S22_rsi_adx_ibs"],
             "resolution": "No arbitrary fixed holding cap; IBS exit, stop, target, or end-of-period open."},
            {"code": "S10_APPROXIMATE_CAP_OMITTED", "strategies": ["S10_turtle_soup_reversal"],
             "resolution": "The custom source note suggests an approximate 10-session safety cap, not a published rule. Omit it under the no-arbitrary-fixed-hold contract; use stop, 1/2/3R, and range-mid rule exit."},
            {"code": "CROSS_SECTIONAL_EXCLUDED", "strategies": manifest["panel_external"],
             "resolution": "Excluded from the single-name 1R/2R/3R pilot."},
            {"code": "SAME_BAR_COLLISION", "strategies": manifest["single_external"],
             "resolution": "Conservative STOP before TARGET; intraday levels before close-only rule exits."},
        ],
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--write", type=Path)
    args = parser.parse_args()
    rendered = json.dumps(build(), ensure_ascii=False, indent=2) + "\n"
    if args.write:
        args.write.write_text(rendered, encoding="utf-8")
        print(args.write.resolve())
    else:
        print(rendered, end="")
