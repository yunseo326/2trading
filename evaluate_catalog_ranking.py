"""Best5에서 찾은 'ATR% 우선 선택' 결과가 78개 전략 전체에서 성립하는지 본다.

직전 사후평가에서 S8·S3는 같은 날 후보를 ATR% 내림차순으로 고르면 크게
개선됐지만 S13은 아니었다. 개별 전략의 우연인지, 손익 비대칭 구조에서 오는
성질인지를 카탈로그 전체로 확인한다.

무작위 랭킹 잡음바닥
    후보 대비 채택 비율이 매우 낮아(기준선 below는 26,572건 중 1,642건) 랭킹
    규칙은 성과를 크게 흔든다. 그래서 **무작위 순서 20회**를 같이 돌려, 어떤
    규칙의 개선폭이 그 잡음 분포의 상위 10%를 넘는지로 판정한다. 이게 없으면
    "ATR%가 현행보다 19%p 좋다"를 해석할 수 없다.

판정 규칙 (실행 전에 고정)
    A구간과 B구간에서 모두 현행보다 CAGR이 높고, 그 개선폭이 해당 셀 무작위
    분포의 90분위를 넘어야 채택 후보로 본다.
"""
from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from fast_portfolio import day_rank, fast_sim

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).parent
R = ROOT / "results"

WINDOWS = {"A(10-17)": ("2010-01-01", "2017-12-31"),
           "B(18-26)": ("2018-01-01", "2026-08-10")}
MIN_CANDIDATES, MIN_ACCEPTED = 150, 40
CAP, PCT = 10, .10
N_RANDOM = 20
SEED = 20260901


def load() -> dict[str, pd.DataFrame]:
    keep = ["pool_id", "ticker", "entry_date", "exit_date", "return_pct",
            "atr_pct", "dist_to_resistance_pct", "rsi_14", "dist_52w_high_pct"]
    pool = pd.read_parquet(R / "catalog78_pool.parquet", columns=keep)
    mem = pd.read_parquet(R / "catalog78_membership.parquet")
    j = mem.merge(pool, on="pool_id", how="left")
    return {k: g for k, g in j.groupby("strategy", sort=False)}


def run(t: pd.DataFrame, score: pd.Series | None, start: str, end: str,
        priority: str = "score_desc") -> float:
    s = t if score is None else t.assign(selection_score=score)
    w = s[(s.entry_date >= start) & (s.entry_date <= end)]
    if len(w) < MIN_CANDIDATES:
        return np.nan
    r = fast_sim(w, CAP, PCT, priority)
    return r["cagr_pct"] if r["accepted"] >= MIN_ACCEPTED else np.nan


def main() -> None:
    print("카탈로그 로딩...", flush=True)
    catalog = load()
    rng = np.random.default_rng(SEED)
    rows = []

    for key, t in catalog.items():
        t = t.copy()
        family = t.family.iloc[0]
        rules = {
            "현행(자연강도)": t.selection_score,
            "ATR%순": day_rank(t, "atr_pct"),
            "ATR%역순": day_rank(t, "atr_pct", higher_is_better=False),
            "저항여유순": day_rank(t, "dist_to_resistance_pct"),
            "ATR%+강도": (day_rank(t, "atr_pct") + day_rank(t, "selection_score")) / 2,
        }
        row = {"strategy": key, "family": family, "side": t.side.iloc[0], "n": len(t)}
        for name, score in rules.items():
            for w, (a, b) in WINDOWS.items():
                row[f"{name}|{w}"] = run(t, score, a, b)

        # 무작위 잡음바닥
        for w, (a, b) in WINDOWS.items():
            draws = [run(t, pd.Series(rng.random(len(t)), index=t.index), a, b)
                     for _ in range(N_RANDOM)]
            draws = np.array([d for d in draws if np.isfinite(d)])
            row[f"무작위중앙|{w}"] = np.median(draws) if draws.size else np.nan
            row[f"무작위90분위|{w}"] = np.percentile(draws, 90) if draws.size else np.nan
        rows.append(row)

    d = pd.DataFrame(rows)
    for w in WINDOWS:
        d[f"ATR개선|{w}"] = d[f"ATR%순|{w}"] - d[f"현행(자연강도)|{w}"]
        d[f"ATR>잡음90|{w}"] = d[f"ATR%순|{w}"] > d[f"무작위90분위|{w}"]
    d["ATR 두구간 개선"] = (d["ATR개선|A(10-17)"] > 0) & (d["ATR개선|B(18-26)"] > 0)
    d["ATR 두구간 잡음초과"] = d["ATR>잡음90|A(10-17)"] & d["ATR>잡음90|B(18-26)"]
    d["ATR 채택"] = d["ATR 두구간 개선"] & d["ATR 두구간 잡음초과"]
    d.round(3).to_csv(R / "catalog78_ranking_rules.csv", index=False, encoding="utf-8-sig")

    valid = d.dropna(subset=["ATR개선|A(10-17)", "ATR개선|B(18-26)"])
    print("\n" + "=" * 78)
    print("S3. ATR% 우선 선택이 78개 전략에서 일반화되는가")
    print("=" * 78)
    print(f"평가 가능한 전략 {len(valid)} / {len(d)}  (cap{CAP}/{PCT:.0%})")
    print(f"두 구간 모두 현행보다 개선          : {int(valid['ATR 두구간 개선'].sum())} / {len(valid)}")
    print(f"두 구간 모두 무작위 90분위 초과      : {int(valid['ATR 두구간 잡음초과'].sum())} / {len(valid)}")
    print(f"둘 다 만족(채택)                    : {int(valid['ATR 채택'].sum())} / {len(valid)}")

    print("\n계열별 채택률:")
    fam = valid.groupby("family").agg(전략수=("strategy", "size"),
                                      두구간개선=("ATR 두구간 개선", "sum"),
                                      채택=("ATR 채택", "sum"),
                                      A평균개선=("ATR개선|A(10-17)", "mean"),
                                      B평균개선=("ATR개선|B(18-26)", "mean"))
    print(fam.round(2).to_string())

    print("\n무작위 대비 현행 랭킹의 위치 (현행이 잡음보다 나은가):")
    for w in WINDOWS:
        better = (valid[f"현행(자연강도)|{w}"] > valid[f"무작위중앙|{w}"]).sum()
        print(f"  {w}: 현행 > 무작위중앙 인 전략 {better} / {len(valid)}")

    print("\nATR% 채택된 전략:")
    cols = ["strategy", "family", "ATR개선|A(10-17)", "ATR개선|B(18-26)",
            "현행(자연강도)|B(18-26)", "ATR%순|B(18-26)"]
    print(valid[valid["ATR 채택"]][cols].round(2).to_string(index=False))

    print("\n대조군 — ATR%역순(반대 방향)이 두 구간 모두 개선한 전략 수:")
    inv = ((valid["ATR%역순|A(10-17)"] > valid["현행(자연강도)|A(10-17)"]) &
           (valid["ATR%역순|B(18-26)"] > valid["현행(자연강도)|B(18-26)"])).sum()
    print(f"  {int(inv)} / {len(valid)}  (ATR%순이 진짜 신호라면 이 값은 훨씬 작아야 한다)")


if __name__ == "__main__":
    main()
