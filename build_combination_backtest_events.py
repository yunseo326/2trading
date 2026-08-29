"""표본 밖 검증을 통과한 상단 이탈 지표 조합을 백테스트 이벤트로 만든다."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pandas as pd

from analyze_feature_combinations import SPLIT_DATE, atom_mask

ROOT = Path(__file__).parent
RESULTS = ROOT / "results"


def slugify(index: int, combination: str) -> str:
    labels = {
        "계절성": "season",
        "실적거리": "earnings",
        "전환선기준선": "tenkan",
        "일목구름": "cloud",
        "수평SR": "sr",
    }
    parts = [labels.get(x.strip(), re.sub(r"\W+", "", x).lower())
             for x in combination.split("+")]
    return f"combo{index}_{'_'.join(parts)}"


def main() -> None:
    events = pd.read_parquet(RESULTS / "events_1d.parquet")
    events = events[
        (events["source"] == "channel")
        & (events["fit_mode"] == "rolling")
        & (events["channel"] == "rmse")
        & (events["mult"] == 2.0)
        & (events["date"] >= SPLIT_DATE)
    ].copy()
    above_events = events[events["side"] == "above"].copy()
    features = pd.read_parquet(RESULTS / "features_1d.parquet")
    merged = pd.merge(
        above_events, features, on=["ticker", "bar_idx"], how="left",
        suffixes=("", "_feat"), validate="many_to_one",
    )
    assert len(merged) == len(above_events) and merged["date_feat"].notna().all()

    metadata = json.loads((RESULTS / "feature_combinations_metadata.json").read_text(encoding="utf-8"))
    atoms = {a["name"]: a for a in metadata["above"]["atoms"]}
    analysis = pd.read_csv(RESULTS / "feature_combinations_oos.csv")
    passed = analysis[(analysis["side"] == "above") & analysis["oos_robust"].fillna(False)].copy()
    assert len(passed) == 4, f"예상한 통과 조합 4개가 아님: {len(passed)}"

    original_cols = events.columns.tolist()
    manifest = []
    baseline = events.copy()
    baseline_source = "combo_baseline_rmse2_above"
    baseline["source"] = baseline_source
    baseline_path = RESULTS / "events_combo_baseline_rmse2_above.parquet"
    baseline.to_parquet(baseline_path, index=False)
    manifest.append({
        "prefix": "combo_baseline", "source": baseline_source,
        "combination": "필터 없음 (RMSE×2.0 above+below)", "n_events": len(baseline),
        "events_path": baseline_path.name,
    })

    for index, (_, row) in enumerate(passed.iterrows(), 1):
        combination = row["combination"]
        names = [x.strip() for x in combination.split("+")]
        mask = pd.Series(True, index=merged.index)
        for name in names:
            mask &= atom_mask(merged, atoms[name])
        selected = merged.loc[mask, original_cols].copy()
        prefix = slugify(index, combination)
        source = f"{prefix}_above"
        selected["source"] = source
        path = RESULTS / f"events_{prefix}.parquet"
        selected.to_parquet(path, index=False)
        manifest.append({
            "prefix": prefix, "source": source, "combination": combination,
            "n_events": len(selected), "events_path": path.name,
        })

    manifest_df = pd.DataFrame(manifest)
    manifest_df.to_csv(RESULTS / "combination_backtest_manifest.csv", index=False)
    print(manifest_df.to_string(index=False))


if __name__ == "__main__":
    main()
