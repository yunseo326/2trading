"""
analyze_events_baseline.py
==========================
이벤트 테이블의 **기준선(base rate)**을 뽑는다.

앞으로 붙일 선행 지표(RSI, 일목균형표, 피보나치 …)는 전부 "이 기준선보다
얼마나 나은가"로 평가된다. 그러니 지표를 붙이기 전에 기준선부터 확정해 둔다.

같이 확인하는 것들
    - 롤링 vs static 적합의 차이 (static은 룩어헤드가 있으므로 결과가 좋게 나오는
      게 정상이다. 그 차이가 곧 "룩어헤드가 만들어낸 착시"의 크기다)
    - 설정(채널×배수)별 이벤트 수와 전방수익률
    - 이탈 방향별 비대칭
    - 연도별 안정성 (특정 시기에만 통하는 것인지)

실행:
    python analyze_events_baseline.py --timeframe 1d
"""

from __future__ import annotations

import argparse
from pathlib import Path

import numpy as np
import pandas as pd

RESULTS_DIR = Path(__file__).parent / "results"

# 부트스트랩 반복. 표본이 수만 건이라 2000이면 충분히 안정적이다.
N_BOOT = 2000
RNG = np.random.default_rng(42)


def boot_ci(x: np.ndarray, stat=np.mean, alpha: float = 0.05) -> tuple[float, float]:
    """평균의 부트스트랩 신뢰구간. 표본이 적으면 (nan, nan)."""
    x = x[~np.isnan(x)]
    if len(x) < 30:
        return (np.nan, np.nan)
    idx = RNG.integers(0, len(x), size=(N_BOOT, len(x)))
    stats = stat(x[idx], axis=1)
    return (float(np.quantile(stats, alpha / 2)), float(np.quantile(stats, 1 - alpha / 2)))


def signed(df: pd.DataFrame, col: str) -> pd.Series:
    """전방수익률을 '이탈 방향이 맞았으면 +'가 되도록 부호를 맞춘다."""
    return np.where(df["side"] == "above", df[col], -df[col])


def section(title: str) -> None:
    print(f"\n{'─' * 72}\n{title}\n{'─' * 72}")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--timeframe", default="1d")
    p.add_argument("--horizon-col", default=None,
                   help="주 분석에 쓸 전방수익률 컬럼 (기본: 가장 긴 것)")
    args = p.parse_args()

    path = RESULTS_DIR / f"events_{args.timeframe}.parquet"
    df = pd.read_parquet(path)
    fwd_cols = sorted([c for c in df.columns if c.startswith("fwd_ret_")],
                      key=lambda c: int(c.split("_")[-1]))
    main_col = args.horizon_col or fwd_cols[-1]

    print(f"{path.name}: {len(df):,}건, 종목 {df['ticker'].nunique()}개")
    print(f"기간 {df['date'].min().date()} ~ {df['date'].max().date()}")
    print(f"주 분석 지평: {main_col}")

    # ── 1. 적합 모드 비교 = 룩어헤드 착시의 크기 ──
    section("1. 적합 모드별 — static의 우위가 곧 룩어헤드가 만든 착시")
    rows = []
    for (mode, src), g in df.groupby(["fit_mode", "source"]):
        s = pd.Series(signed(g, main_col)).dropna()
        lo, hi = boot_ci(s.to_numpy())
        rows.append({
            "fit_mode": mode, "source": src, "n": len(g),
            "reversion%": (g["outcome"] == "reversion").mean() * 100,
            "continuation%": (g["outcome"] == "continuation").mean() * 100,
            f"방향맞춤_{main_col}_평균": s.mean(),
            "CI_low": lo, "CI_high": hi,
            "밖에머문봉_중앙": g["bars_outside"].median(),
        })
    print(pd.DataFrame(rows).round(2).to_string(index=False))

    # 이후 분석은 롤링(룩어헤드 없음)만 본다.
    r = df[df["fit_mode"].isin(["rolling", "realtime"])].copy()

    # ── 2. 설정별 ──
    section("2. 설정(소스×채널×배수)별 — 롤링/실시간만")
    rows = []
    for (src, ch, mult), g in r.groupby(["source", "channel", "mult"]):
        s = pd.Series(signed(g, main_col)).dropna()
        lo, hi = boot_ci(s.to_numpy())
        rows.append({
            "source": src, "channel": ch or "-", "mult": mult, "n": len(g),
            "평균%": s.mean(), "중앙%": s.median(),
            "승률%": (s > 0).mean() * 100, "CI_low": lo, "CI_high": hi,
        })
    print(pd.DataFrame(rows).round(2).to_string(index=False))

    # ── 3. 방향별 비대칭 ──
    section("3. 이탈 방향별 — 원가격 기준 전방수익률(부호 그대로)")
    rows = []
    for (src, side), g in r.groupby(["source", "side"]):
        row = {"source": src, "side": side, "n": len(g)}
        for c in fwd_cols:
            row[c] = g[c].mean()
        rows.append(row)
    print(pd.DataFrame(rows).round(2).to_string(index=False))
    print("\n※ 'below'(하단 이탈) 뒤 수익률이 양수면 = 눌림목 매수가 통했다는 뜻.")

    # ── 4. 연도별 안정성 ──
    section("4. 연도별 — 특정 시기에만 통하는 것인지 확인")
    r["year"] = r["date"].dt.year
    piv = r.pivot_table(index="year", columns="side", values=main_col,
                        aggfunc=["mean", "count"])
    print(piv.round(2).to_string())

    # ── 5. 이탈 강도와 수익률의 관계 ──
    section("5. 이탈 강도(dev_pct) 5분위별 — 많이 벗어날수록 더 되돌아오나")
    ch = r[r["source"] == "channel"].copy()
    ch["dev_q"] = pd.qcut(ch["dev_pct"], 5, labels=["Q1(약)", "Q2", "Q3", "Q4", "Q5(강)"])
    out = ch.groupby(["side", "dev_q"], observed=True).agg(
        n=("dev_pct", "size"),
        dev평균=("dev_pct", "mean"),
        수익평균=(main_col, "mean"),
        밖에머문봉=("bars_outside", "median"),
    )
    print(out.round(2).to_string())


if __name__ == "__main__":
    main()
