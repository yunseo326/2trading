"""
analyze_features_p2.py
=======================
P2 1차: 선행지표(RSI/일목균형표/계절성) 조건부 이탈 이벤트 분석.

`events_1d.parquet`(P1)과 `features_1d.parquet`(P2)을 (ticker, bar_idx)로 조인해서,
각 지표 값별로 이벤트 결과가 P1 기준선보다 유의하게 나은 구간이 있는지 본다.
평가 방식은 `analyze_events_baseline.py`와 동일(부호조정 평균 + 부트스트랩 CI) —
두 결과가 바로 비교 가능해야 하므로 `analysis_common.py`의 헬퍼를 그대로 쓴다.

실행:
    python analyze_features_p2.py --timeframe 1d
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
    p.add_argument("--horizon-col", default=None,
                   help="주 분석에 쓸 전방수익률 컬럼 (기본: 가장 긴 것)")
    args = p.parse_args()

    events = pd.read_parquet(RESULTS_DIR / f"events_{args.timeframe}.parquet")
    features = pd.read_parquet(RESULTS_DIR / f"features_{args.timeframe}.parquet")

    fwd_cols = sorted([c for c in events.columns if c.startswith("fwd_ret_")],
                      key=lambda c: int(c.split("_")[-1]))
    main_col = args.horizon_col or fwd_cols[-1]
    rsi_col = f"rsi_{RSI_CONFIG.period}"

    # ── 조인: (ticker, bar_idx). features 쪽은 이 키로 unique해야 한다. ──
    merged = pd.merge(
        events, features, on=["ticker", "bar_idx"], how="left",
        suffixes=("", "_feat"), validate="many_to_one",
    )
    assert len(merged) == len(events), "조인 후 행 수가 달라짐 — 조인 키 확인 필요"

    matched = merged["date_feat"].notna()
    # ms/ns 단위 차이를 피하려고 day 정밀도로 통일해서 비교한다.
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
    for col in [rsi_col, "cloud_top", "price_vs_cloud", "month"]:
        na_pct = merged[col].isna().mean() * 100
        print(f"  {col} NaN율: {na_pct:.2f}%")

    r = merged[merged["fit_mode"].isin(["rolling", "realtime"])].copy()

    section("2. RSI 구간별 (<30 / 30-50 / 50-70 / ≥70) × side")
    r["rsi_bucket"] = pd.cut(
        r[rsi_col], bins=[-0.01, 30, 50, 70, 100.01],
        labels=["<30(과매도)", "30-50", "50-70", "≥70(과매수)"],
    )
    print(bucket_report(r.dropna(subset=["rsi_bucket"]), ["side", "rsi_bucket"], main_col)
          .to_string(index=False))

    section("3. 일목균형표 — 구름 위치 × side")
    print(bucket_report(r.dropna(subset=["price_vs_cloud"]), ["side", "price_vs_cloud"], main_col)
          .to_string(index=False))

    section("3-2. 일목균형표 — 전환선/기준선 상태 × side")
    print(bucket_report(r.dropna(subset=["tenkan_kijun_state"]),
                        ["side", "tenkan_kijun_state"], main_col).to_string(index=False))

    section("4. 계절성 — 월별 × side")
    print(bucket_report(r, ["side", "month"], main_col).to_string(index=False))

    section("5. 기준선(무조건부, rolling/realtime) — 위 구간들과 비교용")
    print(bucket_report(r, ["side"], main_col).to_string(index=False))
    print("\n※ 2~4번 각 구간의 '평균%'를 이 값과 비교해서 유의한 개선이 있는지 판단.")


if __name__ == "__main__":
    main()
