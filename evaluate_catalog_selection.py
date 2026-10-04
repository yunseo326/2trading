"""78개 전략 카탈로그의 '선택 절차' 자체를 사후평가한다.

배포 중인 Best5는 78개 전략 × 4개 조건 = **312개 셀에서 전체표본 최대 CAGR**로
뽑았다. 312번 비교해서 1등을 고르는 절차는 그 자체가 과적합원이다. 이 모듈은
그 절차를 **선택구간과 평가구간을 분리해 그대로 재실행**해서, 순위가 표본 밖에서
얼마나 살아남는지 측정한다.

무엇을 비교하는가
    선택5     선택구간 최대 CAGR 상위 5개를 그대로 평가구간에서 굴린 결과
    사후최적5 평가구간을 미리 알았다면 골랐을 5개(도달 불가능한 상한)
    중앙값    평가구간 78개 전략의 중앙 성과
    무작위5   78개에서 무작위로 5개 뽑기 1,000회 분포 (선택에 기술이 없다면 여기 들어간다)

절대 CAGR을 구간 간에 직접 비교하지 않는 이유
    구간마다 길이와 시장국면이 달라 절대 CAGR은 비교가 안 된다. 그래서 성과는
    항상 **같은 구간 카탈로그 내 백분위 순위**로도 함께 보고한다. 선택에 기술이
    없다면 이 값이 50 근처에 머문다.

표본 게이트
    구간이 짧으면 후보가 몇 건 없는 전략이 나온다. 후보 150건·체결 40건 미만은
    수치를 내지 않고 제외한다(억지로 숫자를 만들면 그게 곧 잡음이다).
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from fast_portfolio import fast_sim

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).parent
R = ROOT / "results"

CONDITIONS = [(5, .20, "fifo"), (5, .20, "score_desc"),
              (10, .10, "fifo"), (10, .10, "score_desc")]

# (선택구간 시작, 선택구간 끝, 평가구간 시작, 평가구간 끝)
FOLDS = [
    ("2010-01-01", "2015-12-31", "2016-01-01", "2020-12-31"),
    ("2010-01-01", "2017-12-31", "2018-01-01", "2022-12-31"),
    ("2010-01-01", "2020-12-31", "2021-01-01", "2026-08-10"),
    ("2010-01-01", "2022-12-31", "2023-01-01", "2026-08-10"),
]

MIN_CANDIDATES, MIN_ACCEPTED = 150, 40
TOP_N = 5
RANDOM_DRAWS = 1000
SEED = 20260901

# 실제 배포된 Best5 (최대 CAGR 기준 상위 5개 전략)
DEPLOYED = ["top5_S8_solo", "baseline_below", "top5_S3_solo", "top5_S13_solo", "combo_45_below"]


def load_catalog() -> dict[str, pd.DataFrame]:
    """전략키 → 후보 트레이드 프레임."""
    pool = pd.read_parquet(R / "catalog78_pool.parquet",
                           columns=["pool_id", "ticker", "entry_date", "exit_date", "return_pct"])
    mem = pd.read_parquet(R / "catalog78_membership.parquet")
    joined = mem.merge(pool, on="pool_id", how="left")
    return {k: g for k, g in joined.groupby("strategy", sort=False)}


def cell_cagr(trades: pd.DataFrame, cap: int, pct: float, priority: str,
              start: str, end: str) -> dict:
    """한 셀을 한 구간에서 재생한다. 표본이 모자라면 NaN을 돌려준다."""
    w = trades[(trades.entry_date >= start) & (trades.entry_date <= end)]
    if len(w) < MIN_CANDIDATES:
        return {"cagr": np.nan, "mdd": np.nan, "accepted": len(w), "candidates": len(w)}
    r = fast_sim(w, cap, pct, priority)
    if r["accepted"] < MIN_ACCEPTED:
        return {"cagr": np.nan, "mdd": np.nan, "accepted": r["accepted"], "candidates": len(w)}
    return {"cagr": r["cagr_pct"], "mdd": r["max_dd_pct"],
            "accepted": r["accepted"], "candidates": len(w)}


def grid(catalog: dict, start: str, end: str) -> pd.DataFrame:
    """312개 셀을 한 구간에서 전부 재생한다."""
    rows = []
    for key, t in catalog.items():
        for cap, pct, priority in CONDITIONS:
            r = cell_cagr(t, cap, pct, priority, start, end)
            rows.append({"strategy": key, "cap": cap, "priority": priority,
                         "family": t.family.iloc[0], "side": t.side.iloc[0], **r})
    return pd.DataFrame(rows)


def best_per_strategy(g: pd.DataFrame) -> pd.DataFrame:
    """전략별 최대 CAGR 셀만 남긴다 — 실제 Best5 선택 절차와 같다."""
    ok = g.dropna(subset=["cagr"])
    if ok.empty:
        return ok
    return ok.loc[ok.groupby("strategy").cagr.idxmax()].copy()


def walk_forward(catalog: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    rng = np.random.default_rng(SEED)
    summary, picks = [], []

    for sel_a, sel_b, ev_a, ev_b in FOLDS:
        sel = best_per_strategy(grid(catalog, sel_a, sel_b))
        ev_all = grid(catalog, ev_a, ev_b)
        ev_best = best_per_strategy(ev_all).set_index("strategy")

        fold = f"{sel_a[:4]}-{sel_b[:4]} → {ev_a[:4]}-{ev_b[:4]}"
        if sel.empty or ev_best.empty:
            continue

        chosen = sel.nlargest(TOP_N, "cagr")
        # 선택한 셀 설정 그대로 평가구간에서 굴린다(평가구간 최적 셀이 아니다).
        ev_same_cell = []
        for r in chosen.itertuples():
            t = catalog[r.strategy]
            res = cell_cagr(t, r.cap, r.cap and (.20 if r.cap == 5 else .10), r.priority, ev_a, ev_b)
            ev_same_cell.append(res["cagr"])
            picks.append({"fold": fold, "strategy": r.strategy, "family": r.family,
                          "cap": r.cap, "priority": r.priority,
                          "select_cagr": round(r.cagr, 2),
                          "eval_cagr": round(res["cagr"], 2) if np.isfinite(res["cagr"]) else np.nan,
                          "eval_rank_of_78": int(ev_best.cagr.rank(ascending=False).get(r.strategy, np.nan))
                          if r.strategy in ev_best.index else np.nan})

        ev_pool = ev_best.cagr.dropna()
        selected_eval = np.nanmean(ev_same_cell)
        pct_rank = float(np.nanmean([
            (ev_pool < v).mean() * 100 for v in ev_same_cell if np.isfinite(v)])) if ev_pool.size else np.nan

        draws = [ev_pool.sample(TOP_N, random_state=int(s)).mean()
                 for s in rng.integers(0, 10**6, RANDOM_DRAWS)] if len(ev_pool) >= TOP_N else []
        draws = np.array(draws)

        summary.append({
            "폴드": fold,
            "선택구간 선택5 CAGR": round(chosen.cagr.mean(), 2),
            "평가구간 선택5 CAGR": round(selected_eval, 2),
            "수축(선택−평가)": round(chosen.cagr.mean() - selected_eval, 2),
            "평가구간 백분위": round(pct_rank, 1),
            "평가구간 사후최적5": round(ev_pool.nlargest(TOP_N).mean(), 2) if ev_pool.size else np.nan,
            "평가구간 중앙값": round(ev_pool.median(), 2) if ev_pool.size else np.nan,
            "무작위5 중앙": round(np.median(draws), 2) if draws.size else np.nan,
            "무작위5 상위5%": round(np.percentile(draws, 95), 2) if draws.size else np.nan,
            "선택5>무작위5 확률": round(float((draws < selected_eval).mean()) * 100, 1) if draws.size else np.nan,
            "유효전략수": int(ev_pool.size),
        })
    return pd.DataFrame(summary), pd.DataFrame(picks)


def rank_stability(catalog: dict) -> pd.DataFrame:
    """서로 겹치지 않는 구간 사이의 전략 순위 상관."""
    windows = {"A(10-17)": ("2010-01-01", "2017-12-31"),
               "B(18-26)": ("2018-01-01", "2026-08-10"),
               "C0(10-15)": ("2010-01-01", "2015-12-31"),
               "C1(16-22)": ("2016-01-01", "2022-12-31"),
               "C2(23-26)": ("2023-01-01", "2026-08-10")}
    best = {k: best_per_strategy(grid(catalog, a, b)).set_index("strategy").cagr
            for k, (a, b) in windows.items()}
    pairs = [("A(10-17)", "B(18-26)"), ("C0(10-15)", "C2(23-26)"),
             ("C0(10-15)", "C1(16-22)"), ("C1(16-22)", "C2(23-26)")]
    rows = []
    for x, y in pairs:
        m = pd.concat([best[x].rename("x"), best[y].rename("y")], axis=1).dropna()
        rows.append({"구간쌍": f"{x} vs {y}", "공통 전략수": len(m),
                     "스피어만": round(m.x.corr(m.y, method="spearman"), 3),
                     "피어슨": round(m.x.corr(m.y), 3),
                     "앞구간 상위10 → 뒷구간 평균순위":
                         round(m.y.rank(ascending=False)[m.x.nlargest(10).index].mean(), 1)})
    return pd.DataFrame(rows), pd.DataFrame(best)


def main() -> None:
    print("카탈로그 로딩...", flush=True)
    catalog = load_catalog()
    print(f"전략 {len(catalog)}개\n")

    print("=" * 78)
    print("S1a. 앵커드 워크포워드 — 선택 절차를 구간 분리해 재실행")
    print("=" * 78)
    summary, picks = walk_forward(catalog)
    print(summary.to_string(index=False))
    summary.to_csv(R / "catalog78_walkforward_summary.csv", index=False, encoding="utf-8-sig")
    picks.to_csv(R / "catalog78_walkforward_picks.csv", index=False, encoding="utf-8-sig")

    print("\n폴드별 선택된 전략과 평가구간 성적:")
    print(picks.to_string(index=False))

    print("\n" + "=" * 78)
    print("S1b. 순위 안정성")
    print("=" * 78)
    stab, best_by_window = rank_stability(catalog)
    print(stab.to_string(index=False))
    stab.to_csv(R / "catalog78_rank_stability.csv", index=False, encoding="utf-8-sig")
    best_by_window.to_csv(R / "catalog78_cagr_by_window.csv", encoding="utf-8-sig")

    print("\n배포된 Best5의 구간별 CAGR 순위(78개 중):")
    ranks = best_by_window.rank(ascending=False)
    print(ranks.loc[[s for s in DEPLOYED if s in ranks.index]].round(0).to_string())


if __name__ == "__main__":
    main()
