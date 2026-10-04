"""62개 조합과 16개 원자가 실제로 값을 하는지, 오염 구간을 분리해 평가한다.

오염 구조
    조합의 원자 임계값은 `analyze_feature_combinations.py`가 **2016-01-01~
    2022-12-31 train**에서 적합했다. 그런데 `fair_strategy_ranking.py`는 그 고정
    임계값을 2010~2026 전체에 적용한다. 실측하면 조합 계열 표본의 49.8%가 그
    적합구간 안에 있다. 그래서 조합은 표준 A/B 분할 대신 3구간으로 본다:

        C0 2010-2015  적합 이전 — 깨끗하지만 '과거' 검증
        C1 2016-2022  적합구간 — 참고만 하고 근거로 쓰지 않는다
        C2 2023-2026  적합 이후 — 유일한 전방 표본 밖 구간

    판정: 조합은 **같은 side의 기준선을 C0와 C2 둘 다에서** 이겨야 값을 한다고 본다.

절대 CAGR을 구간 간에 비교하지 않는다
    구간 길이와 시장국면이 달라서, 성과는 항상 **같은 구간·같은 조건으로 재생한
    기준선 대비 차이(uplift)**로 본다.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from analyze_feature_combinations import atom_mask
from fast_portfolio import fast_sim

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).parent
R = ROOT / "results"

WINDOWS = {"C0(10-15)": ("2010-01-01", "2015-12-31"),
           "C1(16-22)": ("2016-01-01", "2022-12-31"),
           "C2(23-26)": ("2023-01-01", "2026-08-10")}
CLEAN = ["C0(10-15)", "C2(23-26)"]
CONDITIONS = [(5, .20, "fifo"), (5, .20, "score_desc"), (10, .10, "fifo"), (10, .10, "score_desc")]
MIN_CANDIDATES, MIN_ACCEPTED = 150, 40


def load() -> tuple[pd.DataFrame, pd.DataFrame]:
    pool = pd.read_parquet(R / "catalog78_pool.parquet")
    mem = pd.read_parquet(R / "catalog78_membership.parquet")
    return pool, mem


def best_cagr(trades: pd.DataFrame, start: str, end: str) -> float:
    """4개 조건 중 최대 CAGR. 표본 부족이면 NaN."""
    w = trades[(trades.entry_date >= start) & (trades.entry_date <= end)]
    if len(w) < MIN_CANDIDATES:
        return np.nan
    best = np.nan
    for cap, pct, priority in CONDITIONS:
        r = fast_sim(w, cap, pct, priority)
        if r["accepted"] >= MIN_ACCEPTED and np.isfinite(r["cagr_pct"]):
            best = r["cagr_pct"] if not np.isfinite(best) else max(best, r["cagr_pct"])
    return best


def combo_uplift(pool: pd.DataFrame, mem: pd.DataFrame) -> pd.DataFrame:
    """조합 62개를 같은 side 기준선 대비 uplift로 평가한다."""
    analysis = pd.read_csv(R / "feature_combinations_oos.csv")
    cols = ["pool_id", "ticker", "entry_date", "exit_date", "return_pct"]
    p = pool[cols]
    trades = {k: g.merge(p, on="pool_id", how="left")
              for k, g in mem.groupby("strategy", sort=False)}

    base = {side: {w: best_cagr(trades[f"baseline_{side}"], *WINDOWS[w]) for w in WINDOWS}
            for side in ("below", "above")}

    rows = []
    for key, t in trades.items():
        if not key.startswith("combo_"):
            continue
        idx = int(key.split("_")[1])
        side = t.side.iloc[0]
        row = {"strategy": key, "side": side,
               "combination": analysis.loc[idx, "combination"],
               "size": int(analysis.loc[idx, "size"]),
               "oos_robust": bool(analysis.loc[idx, "oos_robust"])}
        for w, (a, b) in WINDOWS.items():
            c = best_cagr(t, a, b)
            row[f"{w} CAGR"] = round(c, 2) if np.isfinite(c) else np.nan
            row[f"{w} uplift"] = round(c - base[side][w], 2) if np.isfinite(c) else np.nan
            row[f"{w} n"] = int(((t.entry_date >= a) & (t.entry_date <= b)).sum())
        u0, u2 = row[f"{CLEAN[0]} uplift"], row[f"{CLEAN[1]} uplift"]
        row["클린 2구간 모두 개선"] = bool(np.isfinite(u0) and np.isfinite(u2) and u0 > 0 and u2 > 0)
        c1 = row["C1(16-22) uplift"]
        row["오염 프리미엄"] = (round(c1 - np.nanmean([u0, u2]), 2)
                          if np.isfinite(c1) and np.isfinite(np.nanmean([u0, u2])) else np.nan)
        rows.append(row)
    return pd.DataFrame(rows), base


def atom_attribution(pool: pd.DataFrame, mem: pd.DataFrame) -> pd.DataFrame:
    """원자 8개(side당)를 기준선에 하나씩 걸어 직접 기여를 잰다.

    조합 안에서의 기여가 아니라 '기준선 ∧ 원자' vs '기준선', 그리고 여집합
    '기준선 ∧ ¬원자'까지 같이 본다. 여집합이 똑같이 좋으면 그 원자는 일을 안 한다.
    """
    meta = json.loads((R / "feature_combinations_metadata.json").read_text(encoding="utf-8"))
    cols = ["pool_id", "ticker", "entry_date", "exit_date", "return_pct"]
    feat_cols = sorted({a["col"] for side in ("below", "above") for a in meta[side]["atoms"]})
    p = pool[cols + [c for c in feat_cols if c in pool.columns]]

    rows = []
    for side in ("below", "above"):
        base_t = mem[mem.strategy == f"baseline_{side}"].merge(p, on="pool_id", how="left")
        base_w = {w: best_cagr(base_t, *WINDOWS[w]) for w in WINDOWS}
        for atom in meta[side]["atoms"]:
            if atom["col"] not in base_t.columns:
                continue
            m = atom_mask(base_t, atom)
            row = {"side": side, "atom": atom["name"], "desc": atom.get("desc", ""),
                   "적중 후보수": int(m.sum()), "적중률%": round(100 * m.mean(), 1)}
            for w, (a, b) in WINDOWS.items():
                hit = best_cagr(base_t[m], a, b)
                miss = best_cagr(base_t[~m], a, b)
                row[f"{w} 원자"] = round(hit, 2) if np.isfinite(hit) else np.nan
                row[f"{w} uplift"] = round(hit - base_w[w], 2) if np.isfinite(hit) else np.nan
                row[f"{w} 여집합"] = round(miss, 2) if np.isfinite(miss) else np.nan
            u = [row[f"{w} uplift"] for w in CLEAN]
            row["클린 2구간 모두 개선"] = bool(all(np.isfinite(x) and x > 0 for x in u))
            rows.append(row)
    return pd.DataFrame(rows)


def main() -> None:
    print("풀 로딩...", flush=True)
    pool, mem = load()

    print("\n" + "=" * 78)
    print("S2a. 조합 62개 — 같은 side 기준선 대비 uplift (오염 구간 분리)")
    print("=" * 78)
    combos, base = combo_uplift(pool, mem)
    combos.to_csv(R / "catalog78_combo_uplift.csv", index=False, encoding="utf-8-sig")

    print("\n기준선 CAGR:")
    print(pd.DataFrame(base).round(2).to_string())

    n_clean = int(combos["클린 2구간 모두 개선"].sum())
    print(f"\n클린 두 구간(C0·C2)에서 모두 기준선을 이긴 조합: **{n_clean} / {len(combos)}**")
    print(f"C1(적합구간)에서만 이긴 조합: "
          f"{int(((combos['C1(16-22) uplift'] > 0) & ~combos['클린 2구간 모두 개선']).sum())}")
    print(f"\n오염 프리미엄(C1 uplift − 클린 평균 uplift) 분포:")
    print(combos["오염 프리미엄"].describe().round(2).to_string())

    show = ["strategy", "side", "combination", "oos_robust",
            "C0(10-15) uplift", "C1(16-22) uplift", "C2(23-26) uplift",
            "오염 프리미엄", "클린 2구간 모두 개선"]
    print("\n클린 두 구간 모두 개선한 조합:")
    win = combos[combos["클린 2구간 모두 개선"]]
    print(win[show].to_string(index=False) if len(win) else "  (없음)")

    print("\nOOS 부트스트랩을 통과했던 4개 조합의 이번 결과:")
    print(combos[combos.oos_robust][show].to_string(index=False))

    print("\n배포된 TKFIB(combo_45_below):")
    print(combos[combos.strategy == "combo_45_below"][show].to_string(index=False))

    print("\n" + "=" * 78)
    print("S2b. 원자 16개 — 기준선에 하나씩 걸었을 때의 직접 기여")
    print("=" * 78)
    atoms = atom_attribution(pool, mem)
    atoms.to_csv(R / "catalog78_atom_attribution.csv", index=False, encoding="utf-8-sig")
    acols = ["side", "atom", "적중률%", "C0(10-15) uplift", "C1(16-22) uplift",
             "C2(23-26) uplift", "클린 2구간 모두 개선"]
    print(atoms[acols].to_string(index=False))
    print(f"\n클린 두 구간 모두 개선한 원자: "
          f"**{int(atoms['클린 2구간 모두 개선'].sum())} / {len(atoms)}**")


if __name__ == "__main__":
    main()
