"""Print the deterministic ATOM_POSTHOC_V2 mapping registry JSON."""
from __future__ import annotations

from collections import Counter
from hashlib import sha256
from pathlib import Path
import argparse
import json

from strategy_evaluation.atom_posthoc_v2_native import EXTERNAL_FEATURES_BY_STRATEGY


ROOT = Path(__file__).resolve().parent.parent
_DIGEST_CACHE = {}


def digest(path: Path) -> str:
    path = path.resolve()
    if path in _DIGEST_CACHE:
        return _DIGEST_CACHE[path]
    value = sha256()
    with path.open("rb") as handle:
        for block in iter(lambda: handle.read(1024 * 1024), b""):
            value.update(block)
    _DIGEST_CACHE[path] = value.hexdigest()
    return _DIGEST_CACHE[path]


def build() -> dict:
    catalog = json.loads((ROOT / "experiments/signal_atoms/20260918T174625_core_universe_bundle/atom_catalog.json").read_text(encoding="utf-8"))
    v1 = json.loads((ROOT / "experiments/profiles/atom_posthoc_v1.json").read_text(encoding="utf-8"))
    excluded = set(v1.get("core_feature_profiles", {}))
    counts = Counter(item["id"] for item in catalog)
    entries = []
    for item in catalog:
        atom_id = item["id"]
        if atom_id in excluded:
            continue
        selector = atom_id if counts[atom_id] == 1 else f"{atom_id}@{item['storage']}"
        storage = item["storage"]
        source = ROOT / "experiments/signal_atoms" / item["run_id"] / storage
        features = []

        def add(name, source_type, column=None, transform="numeric"):
            features.append({"name": name, "source_type": source_type,
                             "source_column": column, "transform": transform})

        kind = item["kind"]
        if kind == "SPARSE_EVENT_OR_SELECTION":
            add("native_signal_score", "SIGNAL_FIELD", "score")
            add("native_reference_value", "SIGNAL_FIELD", "reference_value")
            add("native_distance_pct", "SIGNAL_FIELD", "distance_pct")
        else:
            transform = ("boolean" if kind == "bool" else
                         "categorical" if kind in {"string", "large_string"} or atom_id in {"month", "quarter", "day_of_week"}
                         else "numeric")
            add("native_value", "ATOM_VALUE", atom_id, transform)
            companions = []
            if storage == "external_atom_features.parquet":
                prefix = "__".join(atom_id.split("__")[:2]) + "__"
                companions = [other["id"] for other in catalog
                              if other["storage"] == storage and other["id"].startswith(prefix) and other["id"] != atom_id]
            elif storage == "atom_features.parquet":
                groups = [
                    (("rsi_14", "rsi_bucket"), ["rsi_14", "rsi_bucket"]),
                    (("cloud_state", "tenkan_kijun_state"), ["cloud_state", "tenkan_kijun_state"]),
                    (("month", "quarter", "day_of_week"), ["month", "quarter", "day_of_week"]),
                    (("support_level", "resistance_level", "dist_to_support_pct", "dist_to_resistance_pct"),
                     ["support_level", "resistance_level", "dist_to_support_pct", "dist_to_resistance_pct"]),
                    (("fib_pct_120", "fib_zone_120", "fib_pullback_38_2_61_8"),
                     ["fib_pct_120", "fib_zone_120", "fib_pullback_38_2_61_8"]),
                    (("near_double_bottom", "near_double_top"), ["near_double_bottom", "near_double_top"]),
                    (("trendbreak_up", "trendbreak_down"), ["trendbreak_up", "trendbreak_down"]),
                    (("multiple_low_retouch_ols", "multiple_low_retouch_robust"),
                     ["multiple_low_retouch_ols", "multiple_low_retouch_robust"]),
                ]
                for members, columns in groups:
                    if atom_id in members:
                        companions = [column for column in columns if column != atom_id]
                if atom_id.startswith("channel_"):
                    prefix = "_".join(atom_id.split("_")[:4]) + "_"
                    all_channel = [f"channel_{family}_{key}_{suffix}"
                                   for family in ("rmse", "atr") for key in ("1_5", "2_0")
                                   for suffix in ("state", "lower", "upper")]
                    companions = [column for column in all_channel if column.startswith(prefix) and column != atom_id]
            elif storage == "panel_atom_features.parquet":
                for prefix in ("sector_ols60", "sector_ols120", "pca60_k3", "pca120_k3", "pca60_k5"):
                    if atom_id.startswith(prefix + "_"):
                        companions = [prefix + suffix for suffix in
                                      ("_residual", "_level", "_trend", "_rmse", "_below_rmse2", "_z60")
                                      if prefix + suffix != atom_id]
                if atom_id.startswith("sector_relative_"):
                    companions = [x for x in ("sector_relative_5d", "sector_relative_20d", "sector_relative_blend_rank", "sector") if x != atom_id]
                if atom_id.startswith("sector_neutral_momentum_"):
                    companions = [x for x in ("sector_neutral_momentum_12_1", "sector_neutral_momentum_9_1", "sector_neutral_momentum_12_2", "sector") if x != atom_id]
                if atom_id.startswith("residual_momentum_"):
                    companions = [x for x in ("residual_momentum_21d", "residual_momentum_63d", "residual_momentum_126d", "sector_ols60_residual", "sector") if x != atom_id]
            for column in companions:
                if column.startswith("external_component__") or column.endswith("_below_rmse2") or column.startswith(("trendbreak_", "multiple_low_retouch_", "fib_pullback_", "near_double_")):
                    transform = "boolean"
                elif column.endswith("state") or "zone" in column or column == "sector" or column in {"month", "quarter", "day_of_week", "rsi_bucket"}:
                    transform = "categorical"
                elif column in {"support_level", "resistance_level"} or (column.startswith("channel_") and column.endswith(("_lower", "_upper"))):
                    transform = "relative_to_close"
                else:
                    transform = "numeric"
                add("native__" + column, "WIDE_COLUMN", column, transform)
            if storage == "external_atom_features.parquet":
                strategy = atom_id.split("__", 2)[1]
                for column in EXTERNAL_FEATURES_BY_STRATEGY[strategy]:
                    add("native_raw__" + column, "RECOMPUTED_COLUMN", column, "numeric")
        entries.append({
            "selector": selector, "atom_id": atom_id, "family": item["family"], "kind": kind,
            "source_run_id": item["run_id"], "source_storage": storage,
            "source_sha256": digest(source), "parameters": item.get("parameters", []),
            "available_at": item.get("available_at"), "features": features,
            "confidence": "MEDIUM" if storage == "external_atom_features.parquet" else "HIGH", "failure_code": None, "failure_reason": None,
            "evidence": ("ORIGINAL_INDICATOR_FUNCTION_RECOMPUTATION_AND_EXACT_BOOLEAN_PARITY" if storage == "external_atom_features.parquet" else "DIRECT_CANONICAL_ATOM_OUTPUT_AND_SAME_RUN_COMPANION_VALUES"),
            "causal_basis": "CANONICAL_SOURCE_AVAILABLE_AT_NYSE_SESSION_CLOSE_NO_FORWARD_FILL",
            "rule_source": item.get("rule_source"),
            "mapping_reason": "Reuse original stored atom calculation, signal diagnostics, and same-family companion values.",
        })
    return {"contract": "ATOM_POSTHOC_FEATURE_MAP_V2", "version": 1,
            "mapping_count": len(entries), "mappings": entries}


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
