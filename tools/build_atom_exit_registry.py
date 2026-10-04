"""Build the complete canonical-atom exit-analysis registry."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from strategy_evaluation.atom_eda import catalog_selectors


ROOT = Path(__file__).resolve().parent.parent
CATALOG = ROOT / "experiments/signal_atoms/20260918T174625_core_universe_bundle/atom_catalog.json"


def _paired_exit(atom_id: str) -> str | None:
    if atom_id == "bollinger_lower_break":
        return "bollinger_upper_break"
    if atom_id == "bollinger_upper_break":
        return "bollinger_lower_break"
    if atom_id.startswith("channel_") and atom_id.endswith("_break"):
        return atom_id.removesuffix("_break") + "_return_inside"
    if atom_id == "trendbreak_up":
        return "trendbreak_down"
    return None


def build() -> dict:
    catalog = json.loads(CATALOG.read_text(encoding="utf-8"))
    selectors = catalog_selectors(catalog)
    rows = []
    for selector, item in zip(selectors, catalog):
        atom_id = item["id"]
        blocked = None
        if item["storage"] != "signals.parquet":
            blocked = "FEATURE_STATE_NOT_ENTRY_EVENT"
        elif atom_id.startswith("external_component__"):
            blocked = "COMPONENT_NOT_COMPOSITE_ENTRY"
        elif item["family"] == "panel":
            blocked = "CROSS_SECTIONAL_NOT_SINGLE_NAME_R"
        elif atom_id.endswith("_return_inside") or atom_id == "trendbreak_down":
            blocked = "EXIT_EVENT_NOT_LONG_ENTRY"
        rows.append({
            "selector": selector,
            "atom_id": atom_id,
            "family": item["family"],
            "storage": item["storage"],
            "source_run_id": item["run_id"],
            "mapping_status": "MAPPING_BLOCKED" if blocked else "EXECUTABLE",
            "failure_code": blocked,
            "failure_reason": ({
                "FEATURE_STATE_NOT_ENTRY_EVENT": "Continuous/categorical/boolean state is explanatory input, not an independent buy event.",
                "COMPONENT_NOT_COMPOSITE_ENTRY": "A component condition alone is not the owning strategy's composite entry.",
                "CROSS_SECTIONAL_NOT_SINGLE_NAME_R": "Panel selection requires portfolio/rebalance accounting rather than single-name R exits.",
                "EXIT_EVENT_NOT_LONG_ENTRY": "This atom is the paired sell/return-inside event, not a long entry.",
            }.get(blocked)),
            "entry_execution": "STORED_SIGNAL_DAY_CLOSE" if not blocked else None,
            "stop_rule": "ATR14_X2_BELOW_SIGNAL_CLOSE" if not blocked else None,
            "stop_confidence": "DERIVED_FALLBACK_NO_NATIVE_ATOM_STOP" if not blocked else None,
            "targets_r": [1.0, 2.0, 3.0] if not blocked else [],
            "rule_exit_atom": _paired_exit(atom_id) if not blocked else None,
            "same_bar_priority": ["STOP", "TARGET", "RULE_EXIT"] if not blocked else [],
            "direction": "LONG_AS_IN_V1_FORWARD_RETURN_CONTRACT" if not blocked else None,
            "evidence": item.get("rule_source"),
            "available_at": item.get("available_at"),
        })
    return {
        "contract": "ATOM_EXIT_REGISTRY_V1",
        "version": 1,
        "catalog": str(CATALOG.relative_to(ROOT)).replace("\\", "/"),
        "catalog_count": len(catalog),
        "mappings": rows,
        "assumptions": [
            "Only stored sparse long-entry events are executable.",
            "Atoms have no native price stop; executable atoms use an explicit 2x ATR(14) fallback risk unit.",
            "Paired return-inside/opposite-break atoms are close-only rule exits where available.",
            "Feature states, component conditions, exit-only events, and panel selections are retained as explicit mapping blocks.",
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
