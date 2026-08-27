"""
analyze_window_grid.py
=======================
P1 기준선(채널 창 250봉=1년, 재적합 21봉=1개월)이 창 길이/재적합 주기에
강건한지 확인한다. `run_window_grid.py`가 만든 `events_1d_w{750,1250,1750}_r{21,63,126}
.parquet`(3/5/7년 창 × 1/3/6개월 재적합)를 `events_1d.parquet`(1년×1개월 기준선)과
같은 방식(analysis_common.signed/boot_ci)으로 비교한다.

그리드가 아직 다 안 끝났으면(9개 중 일부만) 있는 파일만 쓰고 나머지는
"진행중/예정"으로 표시한다 — 멱등, 그리드가 마저 끝나면 재실행만 하면 됨.

실행:
    python analyze_window_grid.py
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

from analysis_common import boot_ci, signed

sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

RESULTS_DIR = Path(__file__).parent / "results"
MAIN_COL = "fwd_ret_60"

# (window_years, refit_months) -> 파일 경로. 1년/1개월은 기준선 파일에서
# fit_mode=='rolling' & source=='channel'로 걸러서 얻는다(창=250봉=1년,
# 재적합=21봉=1개월이 build_events.py 기본값이므로 정확히 같은 정의).
GRID = {
    (1, 1): RESULTS_DIR / "events_1d.parquet",
    (3, 1): RESULTS_DIR / "events_1d_w750_r21.parquet",
    (3, 3): RESULTS_DIR / "events_1d_w750_r63.parquet",
    (3, 6): RESULTS_DIR / "events_1d_w750_r126.parquet",
    (5, 1): RESULTS_DIR / "events_1d_w1250_r21.parquet",
    (5, 3): RESULTS_DIR / "events_1d_w1250_r63.parquet",
    (5, 6): RESULTS_DIR / "events_1d_w1250_r126.parquet",
    (7, 1): RESULTS_DIR / "events_1d_w1750_r21.parquet",
    (7, 3): RESULTS_DIR / "events_1d_w1750_r63.parquet",
    (7, 6): RESULTS_DIR / "events_1d_w1750_r126.parquet",
}


def section(title: str) -> None:
    print(f"\n{'─' * 78}\n{title}\n{'─' * 78}")


def load(window_years: int, refit_months: int) -> pd.DataFrame | None:
    path = GRID[(window_years, refit_months)]
    if not path.is_file():
        return None
    df = pd.read_parquet(path)
    df = df[(df["fit_mode"] == "rolling") & (df["source"] == "channel")].copy()
    df["window_years"] = window_years
    df["refit_months"] = refit_months
    return df


def summarize(df: pd.DataFrame) -> dict:
    s = pd.Series(signed(df, MAIN_COL)).dropna()
    lo, hi = boot_ci(s.to_numpy())
    return {
        "n": len(df),
        "종목수": df["ticker"].nunique(),
        f"방향맞춤_{MAIN_COL}_평균%": round(s.mean(), 2),
        "CI_low": round(lo, 2) if not np.isnan(lo) else np.nan,
        "CI_high": round(hi, 2) if not np.isnan(hi) else np.nan,
        "reversion%": round((df["outcome"] == "reversion").mean() * 100, 1),
        "승률%": round((s > 0).mean() * 100, 1),
    }


def main() -> None:
    section("0. 사용 가능한 그리드 조합")
    frames: dict[tuple[int, int], pd.DataFrame] = {}
    for key in GRID:
        df = load(*key)
        status = f"{len(df):,}건" if df is not None else "없음(진행중/예정)"
        print(f"  창{key[0]}년 × 재적합{key[1]}개월: {status}")
        if df is not None:
            frames[key] = df

    # ── 1. 창×재적합 그리드 — 방향맞춤 fwd_ret_60 평균 ──
    section(f"1. 창(년) × 재적합(개월) 그리드 — 방향맞춤 {MAIN_COL} 평균 + 95% CI")
    rows = []
    for (wy, rm), df in sorted(frames.items()):
        row = {"창(년)": wy, "재적합(개월)": rm, **summarize(df)}
        rows.append(row)
    grid_df = pd.DataFrame(rows)
    print(grid_df.to_string(index=False))

    # ── 2. 이탈 방향별(above/below) 비대칭이 창 길이에 걸쳐 유지되는지 ──
    section("2. 이탈 방향별(above=지속 기대/below=반전 기대) — 창 길이별")
    rows = []
    for (wy, rm), df in sorted(frames.items()):
        for side, g in df.groupby("side"):
            row = {"창(년)": wy, "재적합(개월)": rm, "side": side}
            row.update(summarize(g))
            rows.append(row)
    print(pd.DataFrame(rows).to_string(index=False))

    # ── 3. 채널×배수 설정별 — 창 길이에 걸쳐 순위가 뒤집히는지 ──
    section("3. 설정(채널×배수)별 — 창 길이별 (재적합 6개월 고정, 전 창 완료분)")
    rows = []
    for (wy, rm), df in sorted(frames.items()):
        if rm != 6:
            continue
        for (ch, mult), g in df.groupby(["channel", "mult"]):
            row = {"창(년)": wy, "채널": ch, "배수": mult}
            row.update(summarize(g))
            rows.append(row)
    print(pd.DataFrame(rows).to_string(index=False))

    grid_df.to_csv(RESULTS_DIR / "window_grid_summary.csv", index=False)
    print(f"\n[저장] {RESULTS_DIR / 'window_grid_summary.csv'}")


if __name__ == "__main__":
    main()
