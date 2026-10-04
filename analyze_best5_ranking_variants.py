"""Best5 선택규칙 변형의 기간분할 백테스트.

같은 날 슬롯을 누구에게 줄 것인가(랭킹 규칙)만 바꿔가며 전체 포트폴리오를
재생한다. 후보 신호 집합과 청산 규칙은 건드리지 않는다.

`reports/best5-journal-analysis.html`의 4·5절이 이 스크립트의 출력을 쓴다.

주의 — 임계값은 반드시 인과적으로
    "거래량 급증 상위 10% 제외" 같은 규칙에서 임계값을 전체 프레임의
    `quantile(.9)`로 잡으면 미래 데이터를 참조하게 된다. 실측하면 CAGR이
    +6.80%p 부풀려졌다. 여기서는 **같은 진입일 후보 안에서의 백분위**로만
    판정한다(실시간에도 동일하게 계산된다).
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
CANDIDATES = R / "best5_candidates_enriched.parquet"

SPEC = {"S8": (10, .10), "S3": (10, .10), "S13": (10, .10),
        "RMSE2": (5, .20), "TKFIB": (5, .20)}
BASE_PRIORITY = {"S8": "score_desc", "S3": "score_desc", "S13": "score_desc",
                 "RMSE2": "fifo", "TKFIB": "fifo"}
PERIODS = {"P1(10-15)": ("2010-01-01", "2015-12-31"),
           "P2(16-20)": ("2016-01-01", "2020-12-31"),
           "P3(21-26)": ("2021-01-01", "2026-08-10"),
           "전체": ("2010-01-01", "2026-08-10")}


def volume_spike_excluded(d: pd.DataFrame, top_pct: float = 0.9) -> pd.Series:
    """같은 진입일 후보 중 거래량 급증 상위 (1-top_pct)를 걸러내는 불리언."""
    return d.groupby("entry_date").vol_ratio.rank(pct=True, ascending=True).fillna(0.0) < top_pct


def variants(sub: pd.DataFrame, code: str) -> dict[str, tuple[pd.Series, str]]:
    """전략별로 비교할 랭킹 규칙. 값은 (selection_score, priority)."""
    strength = sub.selection_score.copy()
    atr = day_rank(sub, "atr_pct")
    v: dict[str, tuple[pd.Series, str]] = {"현행": (strength, BASE_PRIORITY[code])}

    if code in ("S8", "S3", "S13"):
        v["ATR%순"] = (atr, "score_desc")
        v["ATR%+강도"] = ((atr + day_rank(sub, "selection_score")) / 2, "score_desc")
        v["ATR%순+MA200위만"] = (atr.where(sub.above_ma200.fillna(False), -1), "score_desc")
    else:
        keep = volume_spike_excluded(sub)
        v["강도순"] = (strength, "score_desc")
        v["강도+거래량급증제외"] = (strength.where(keep, -1.0), "score_desc")
        v["강도+저항여유"] = ((day_rank(sub, "selection_score")
                          + day_rank(sub, "dist_to_resistance_pct")) / 2, "score_desc")
        v["강도+저항여유+거래량급증제외"] = (
            ((day_rank(sub, "selection_score") + day_rank(sub, "dist_to_resistance_pct")) / 2
             ).where(keep, -1.0), "score_desc")
    return v


def main() -> None:
    a = pd.read_parquet(CANDIDATES)
    rows = []
    for code, sub in a.groupby("code"):
        sub = sub.copy()
        cap, pct = SPEC[code]
        for name, (score, priority) in variants(sub, code).items():
            s = sub.copy()
            s["selection_score"] = score
            for pn, (start, end) in PERIODS.items():
                p = s[(s.entry_date >= start) & (s.entry_date <= end)]
                r = fast_sim(p, cap, pct, priority)
                rows.append({"code": code, "variant": name, "period": pn,
                             "n": r["accepted"], "CAGR": round(r["cagr_pct"], 2),
                             "MDD": round(r["max_dd_pct"], 1),
                             "calmar": round(r["calmar"], 2)})

    res = pd.DataFrame(rows)
    res.to_csv(R / "best5_regime_variants.csv", index=False, encoding="utf-8-sig")

    for code in ["S8", "S3", "S13", "RMSE2", "TKFIB"]:
        t = res[res.code == code].pivot(index="variant", columns="period", values="CAGR")
        sub = res[(res.code == code) & (res.period == "전체")].set_index("variant")
        t["MDD전체"] = sub.MDD
        t["체결수"] = sub.n
        print(f"\n===== {code} =====")
        print(t[["P1(10-15)", "P2(16-20)", "P3(21-26)", "전체", "MDD전체", "체결수"]].to_string())
    print(f"\nwrote {R / 'best5_regime_variants.csv'} ({len(res)} rows)")


if __name__ == "__main__":
    main()
