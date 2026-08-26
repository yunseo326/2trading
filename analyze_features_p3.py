"""
analyze_features_p3.py
=======================
P3: 수평 지지/저항·피보나치·더블바텀/탑·실적발표 근접도·시가총액(참고용) 조건부 분석.

`analyze_features_p2.py`와 같은 조인·평가 방식(부호조정 평균 + 부트스트랩 CI,
`analysis_common.py` 공유)을 쓴다.

주의: `mcap_current`는 **현재** 시가총액이라 과거 이벤트 시점 실제 시총이 아니다
(yfinance에 과거 시점별 시가총액 API가 없음) — "지금 기준 이 정도 규모 종목군에서
과거에 어떤 패턴이 있었나"로만 해석할 것.

실행:
    python analyze_features_p3.py --timeframe 1d
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

from analysis_common import boot_ci, signed
from config import RSI_CONFIG

RESULTS_DIR = Path(__file__).parent / "results"


def section(title: str) -> None:
    print(f"\n{'─' * 72}\n{title}\n{'─' * 72}")


def bucket_report(df: pd.DataFrame, group_cols: list[str], main_col: str) -> pd.DataFrame:
    rows = []
    for key, g in df.groupby(group_cols, observed=True):
        s = pd.Series(signed(g, main_col)).dropna()
        lo, hi = boot_ci(s.to_numpy())
        key_tuple = key if isinstance(key, tuple) else (key,)
        row = dict(zip(group_cols, key_tuple))
        row.update({
            "n": len(g),
            "평균%": s.mean(),
            "승률%": (s > 0).mean() * 100,
            "CI_low": lo,
            "CI_high": hi,
        })
        rows.append(row)
    return pd.DataFrame(rows).round(2)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--timeframe", default="1d", choices=["1d"])
    p.add_argument("--horizon-col", default=None)
    args = p.parse_args()

    events = pd.read_parquet(RESULTS_DIR / f"events_{args.timeframe}.parquet")
    features = pd.read_parquet(RESULTS_DIR / f"features_{args.timeframe}.parquet")

    fwd_cols = sorted([c for c in events.columns if c.startswith("fwd_ret_")],
                      key=lambda c: int(c.split("_")[-1]))
    main_col = args.horizon_col or fwd_cols[-1]

    merged = pd.merge(
        events, features, on=["ticker", "bar_idx"], how="left",
        suffixes=("", "_feat"), validate="many_to_one",
    )
    assert len(merged) == len(events), "조인 후 행 수가 달라짐 — 조인 키 확인 필요"

    matched = merged["date_feat"].notna()
    mismatch = matched & (
        merged["date"].to_numpy("datetime64[D]")
        != merged["date_feat"].to_numpy("datetime64[D]")
    )
    assert not mismatch.any(), (
        f"date 불일치 {mismatch.sum()}건 — bar_idx 정렬이 깨졌을 가능성. "
        f"features_1d.parquet를 events_1d.parquet과 같은 캐시로 재생성했는지 확인할 것."
    )

    section("1. 조인 진단")
    print(f"이벤트 {len(events):,}건, 매칭 {matched.sum():,}건 "
          f"({matched.mean()*100:.1f}%), date 불일치 0건 확인됨")
    for col in ["dist_to_support_pct", "dist_to_resistance_pct", "fib_pct",
                "near_double_bottom", "near_double_top", "days_since_earnings", "mcap_current"]:
        na_pct = merged[col].isna().mean() * 100
        print(f"  {col} NaN율: {na_pct:.2f}%")

    r = merged[merged["fit_mode"].isin(["rolling", "realtime"])].copy()

    section("2. 수평 지지/저항 — 하단 이탈 시 지지선과의 거리")
    below = r[r["side"] == "below"].dropna(subset=["dist_to_support_pct"]).copy()
    below["support_dist_q"] = pd.qcut(
        below["dist_to_support_pct"], 5,
        labels=["Q1(지지선 바로 위)", "Q2", "Q3", "Q4", "Q5(지지선에서 멀리)"],
    )
    print(bucket_report(below, ["support_dist_q"], main_col).to_string(index=False))
    print("\n2-2. 상단 이탈 시 저항선과의 거리")
    above = r[r["side"] == "above"].dropna(subset=["dist_to_resistance_pct"]).copy()
    above["resistance_dist_q"] = pd.qcut(
        above["dist_to_resistance_pct"], 5,
        labels=["Q1(저항선 바로 아래)", "Q2", "Q3", "Q4", "Q5(저항선에서 멀리)"],
    )
    print(bucket_report(above, ["resistance_dist_q"], main_col).to_string(index=False))

    section("3. 피보나치 되돌림 구간 × side")
    fib = r.dropna(subset=["fib_zone"])
    print(bucket_report(fib, ["side", "fib_zone"], main_col).to_string(index=False))

    section("4. 더블바텀/더블탑 — 패턴이 최근 확정된 상태였는가")
    db = r[r["side"] == "below"].copy()
    db["더블바텀_최근확정"] = db["near_double_bottom"].map({True: "예", False: "아니오"})
    print(bucket_report(db, ["더블바텀_최근확정"], main_col).to_string(index=False))
    dt = r[r["side"] == "above"].copy()
    dt["더블탑_최근확정"] = dt["near_double_top"].map({True: "예", False: "아니오"})
    print("\n" + bucket_report(dt, ["더블탑_최근확정"], main_col).to_string(index=False))

    section("5. 실적발표 근접도 — 최근 실적발표 후 며칠 지났나 × side")
    er = r.dropna(subset=["days_since_earnings"]).copy()
    er["earnings_bucket"] = pd.cut(
        er["days_since_earnings"], bins=[-0.01, 5, 20, 60, 100000],
        labels=["<=5일(발표 직후)", "6-20일", "21-60일", ">60일(오래됨)"],
    )
    print(bucket_report(er, ["side", "earnings_bucket"], main_col).to_string(index=False))

    section("6. 시가총액(참고용, 현재 기준 코호트) 5분위 × side")
    mc = r.dropna(subset=["mcap_current"]).copy()
    mc["mcap_q"] = pd.qcut(
        mc["mcap_current"], 5,
        labels=["Q1(소형)", "Q2", "Q3", "Q4", "Q5(초대형)"],
    )
    print(bucket_report(mc, ["side", "mcap_q"], main_col).to_string(index=False))
    print("\n※ mcap_current는 2026년 현재 시가총액 기준 — 과거 이벤트 시점의 실제")
    print("  시가총액이 아니라 '지금 이 정도 규모인 종목이 과거에 보인 패턴'으로 해석할 것.")

    section("7. 기준선(무조건부, rolling/realtime) — 위 구간들과 비교용")
    print(bucket_report(r, ["side"], main_col).to_string(index=False))
    print("\n※ 2~6번 각 구간의 '평균%'를 이 값과 비교해서 유의한 개선이 있는지 판단.")


if __name__ == "__main__":
    main()
