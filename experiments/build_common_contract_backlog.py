"""Build explicit strategy/pipeline JSON files for the common-contract backlog.

This builder does not run research.  Every generated pipeline remains executable
only through ``run_research.ps1 pipeline --definition ...``.  Existing files are
never overwritten, so reviewed definitions cannot change silently.
"""
from __future__ import annotations

import json
import re
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
STRATEGIES = ROOT / "experiments" / "strategies"
PIPELINES = ROOT / "experiments" / "pipelines"
EXTERNAL_DEFINITIONS = (
    ROOT
    / "experiments"
    / "signal_atoms"
    / "20260918T174625_core_universe_bundle"
    / "external_strategy_definitions.json"
)
BASELINE_RUN_ID = "20260919T030758_64f162b3b012"
SKIP_EXTERNAL = {
    "A1_volatility_breakout",  # official A1 pipeline already completed
    "S3_darvas_box",  # same entry key as A1; downstream Darvas exit is not atomized
    "S8_lw_volatility_breakout",  # dedicated basic-atom common-contract pipeline
    "S13_nr7_breakout",  # dedicated basic-atom common-contract pipeline
}


def slug(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", value.lower()).strip("_")


def write_new(path: Path, value: dict) -> bool:
    if path.exists():
        return False
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return True


def strategy_document(
    *,
    strategy_code: str,
    strategy_name: str,
    experiment_id: str,
    version: str,
    entry: dict,
    max_hold: int,
    required_lookback: int,
    exit_rule: dict | None = None,
    rank_atom: str | None = None,
    rank_feature: str | None = None,
    rank_sign: int = 1,
    source_family: str,
    changes: str,
) -> dict:
    parameters = {
        "entry": entry,
        "max_holding_sessions": max_hold,
        "feature_max_age_sessions": 0,
        "allow_multiple_lots_per_ticker": False,
        "rank_sign": rank_sign,
    }
    if exit_rule is not None:
        parameters["exit"] = exit_rule
    if rank_atom is not None:
        parameters["rank_atom"] = rank_atom
    if rank_feature is not None:
        parameters["rank_feature"] = rank_feature
    return {
        "source_project": "2trading",
        "source_family": source_family,
        "strategy_code": strategy_code,
        "strategy_name": strategy_name,
        "version": version,
        "experiment_id": experiment_id,
        "stage": "EXPLORATION",
        "hypothesis": "Evaluate the frozen causal entry under the active Core snapshot, execution and cost contract",
        "changes": changes,
        "validation_plan": "Resolve exact atoms, execute the frozen 2015-2025 Core snapshot, and compare trade and holding metrics with the explicit A1 baseline",
        "required_lookback_sessions": required_lookback,
        "parameters": parameters,
        "backtest": {
            "start_date": "2015-01-02",
            "end_date": "2025-12-31",
            "max_concurrent_positions": 10,
            "reference_capital": 20000.0,
            "reference_position_size": 2000.0,
            "execution_model": "SAME_DAY_CLOSE_RESEARCH_ONLY",
            "round_trip_cost_rate": 0.002,
        },
    }


def pipeline_document(pipeline_id: str, strategy_file: str, family: str, atoms: list[str]) -> dict:
    return {
        "pipeline_id": pipeline_id,
        "snapshot_profile": "experiments/profiles/atom_universe_v1.json",
        "atom_requirements": [{"family": family, "atoms": sorted(set(atoms))}],
        "strategy_definition": f"experiments/strategies/{strategy_file}",
        "analysis": {"mode": "compare", "baseline_run_id": BASELINE_RUN_ID},
        "output_root": "experiments/pipeline_runs",
    }


def build_external() -> list[str]:
    generated = []
    definitions = json.loads(EXTERNAL_DEFINITIONS.read_text(encoding="utf-8"))
    for item in definitions:
        name = item["strategy"]
        if name in SKIP_EXTERNAL:
            continue
        key = f"external_{slug(name)}_common_contract"
        strategy_file = f"{key}_core_2015_2025.json"
        pipeline_file = f"{key}.json"
        atoms = [component["atom"] for component in item["components"]]
        strategy = strategy_document(
            strategy_code=f"{name.upper()}_COMMON_CONTRACT_CORE",
            strategy_name=f"{name} — common 20-session Core entry contract",
            experiment_id=f"{key}_core",
            version="v1_close_fee002_hold20",
            entry=item["entry_rule"],
            max_hold=20,
            required_lookback=220,
            source_family="Internalized external price-strategy entries",
            changes="Exact-parity component entry; deterministic Core tie-break; maximum hold 20 sessions; no duplicate ticker; 10 positions; same-day close; 0.2% round-trip cost; legacy ATR stop/target intentionally excluded",
        )
        write_new(STRATEGIES / strategy_file, strategy)
        write_new(PIPELINES / pipeline_file, pipeline_document(key, strategy_file, "expanded", atoms))
        generated.append(f"experiments/pipelines/{pipeline_file}")
    return generated


PANEL_SPECS = [
    # code, version, entry atom, exit wide feature, maximum hold, ranking atom
    ("SR_RMSE2", "OLS60", "sector_ols60_rmse2_lower_break", "wide::sector_ols60_below_rmse2", 60),
    ("SR_RMSE2", "OLS120", "sector_ols120_rmse2_lower_break", "wide::sector_ols120_below_rmse2", 60),
    ("PCA_RMSE2", "PCA60_K3", "pca60_k3_rmse2_lower_break", "wide::pca60_k3_below_rmse2", 60),
    ("PCA_RMSE2", "PCA120_K3", "pca120_k3_rmse2_lower_break", "wide::pca120_k3_below_rmse2", 60),
    ("PCA_RMSE2", "PCA60_K5", "pca60_k5_rmse2_lower_break", "wide::pca60_k5_below_rmse2", 60),
    ("SR_MR", "OLS60", "sector_ols60_z60_below_neg2", "wide::sector_ols60_z60", 60),
    ("SR_MR", "OLS120", "sector_ols120_z60_below_neg2", "wide::sector_ols120_z60", 60),
    ("PCA_MR", "PCA60_K3", "pca60_k3_z60_below_neg2", "wide::pca60_k3_z60", 60),
    ("PCA_MR", "PCA120_K3", "pca120_k3_z60_below_neg2", "wide::pca120_k3_z60", 60),
    ("PCA_MR", "PCA60_K5", "pca60_k5_z60_below_neg2", "wide::pca60_k5_z60", 60),
    ("SR_REV", "5D", "sector_reversal_bottom10_5d", None, 5),
    ("SR_REV", "20D", "sector_reversal_bottom10_20d", None, 5),
    ("SR_REV", "Blend5D20D", "sector_reversal_bottom10_blend5d20d", None, 5),
    ("SN_MOM", "12_1", "sector_neutral_momentum_top10_12_1", None, 20),
    ("SN_MOM", "9_1", "sector_neutral_momentum_top10_9_1", None, 20),
    ("SN_MOM", "12_2", "sector_neutral_momentum_top10_12_2", None, 20),
    ("RES_MOM", "21D", "sector_residual_momentum_top10_21d", None, 20),
    ("RES_MOM", "63D", "sector_residual_momentum_top10_63d", None, 20),
    ("RES_MOM", "126D", "sector_residual_momentum_top10_126d", None, 20),
]


def build_panel() -> list[str]:
    generated = []
    for code, version, entry_atom, exit_feature, max_hold in PANEL_SPECS:
        key = f"panel_{slug(code)}_{slug(version)}_core"
        strategy_file = f"{key}_2015_2025.json"
        pipeline_file = f"{key}.json"
        atoms = [entry_atom]
        exit_rule = None
        if exit_feature:
            wide_id = exit_feature.removeprefix("wide::")
            atoms.append(wide_id)
            exit_rule = {
                "feature": exit_feature,
                "op": "ge" if code.endswith("_MR") else "le",
                "value": 0.0 if code.endswith("_MR") else 0.5,
            }
        strategy = strategy_document(
            strategy_code=f"{code}_{version}_CORE",
            strategy_name=f"{code} {version} — Core pipeline",
            experiment_id=key,
            version="v1_close_fee002",
            entry={"atom": entry_atom},
            exit_rule=exit_rule,
            max_hold=max_hold,
            required_lookback=220,
            rank_atom=entry_atom,
            source_family="Causal residual, PCA and momentum panel atoms",
            changes="Exact frozen panel entry and score; documented state exit where available; fixed holding approximation for rebalance selections; no duplicate ticker; 10 positions; same-day close; 0.2% round-trip cost",
        )
        write_new(STRATEGIES / strategy_file, strategy)
        write_new(PIPELINES / pipeline_file, pipeline_document(key, strategy_file, "panel", atoms))
        generated.append(f"experiments/pipelines/{pipeline_file}")
    return generated


def build_retouch() -> list[str]:
    generated = []
    for variant, atom in (("ols", "multiple_low_retouch_ols"), ("robust", "multiple_low_retouch_robust")):
        key = f"multiple_low_retouch_{variant}_common_contract"
        strategy_file = f"{key}_core_2015_2025.json"
        pipeline_file = f"{key}.json"
        strategy = strategy_document(
            strategy_code=f"TREND_RET_{variant.upper()}_COMMON_CONTRACT_CORE",
            strategy_name=f"Multiple-low trend retouch {variant} — 60-session Core entry contract",
            experiment_id=f"{key}_core",
            version="v1_close_fee002_hold60",
            entry={"atom": atom},
            max_hold=60,
            required_lookback=220,
            rank_atom=atom,
            source_family="Multiple-low trend retouch atoms",
            changes="Exact frozen weekly-confirmation retouch entry; maximum hold 60 sessions; trendline-cross exit unavailable as an atom; no duplicate ticker; 10 positions; same-day close; 0.2% round-trip cost",
        )
        write_new(STRATEGIES / strategy_file, strategy)
        write_new(PIPELINES / pipeline_file, pipeline_document(key, strategy_file, "expanded", [atom]))
        generated.append(f"experiments/pipelines/{pipeline_file}")
    return generated


def main() -> None:
    paths = [
        "experiments/pipelines/s13_common_contract.json",
        "experiments/pipelines/rmse2_common_contract.json",
        "experiments/pipelines/trendbreak_full_universe.json",
    ] + build_external() + build_panel() + build_retouch()
    manifest = ROOT / "experiments" / "pipelines" / "common_contract_backlog.txt"
    manifest.write_text("\n".join(paths) + "\n", encoding="utf-8")
    print(f"prepared {len(paths)} pipeline definitions")
    print(manifest)


if __name__ == "__main__":
    main()
