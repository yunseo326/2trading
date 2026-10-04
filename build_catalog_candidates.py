"""78개 전략 카탈로그의 후보 신호 전수를 상태변수와 결합해 캐싱한다.

`fair_strategy_ranking.datasets()`가 만드는 78개 전략(후보 약 132만건)을 받아
`analyze_best5_journal.py`가 쓰는 것과 같은 상태변수를 붙인다. 사후평가의
모든 단계가 이 결과를 재사용한다.

저장 구조 — 비정규화하지 않는다
    78개 키는 후보를 크게 공유한다(below 조합 54개는 전부 같은 26,572행의
    부분집합이다). 132만×50열 테이블을 만드는 대신 두 파일로 나눈다:

    catalog78_pool.parquet        고유 후보 + 상태변수 (pool_id로 식별)
    catalog78_membership.parquet  (strategy, pool_id) 롱 테이블

패리티 게이트
    `--parity` 옵션은 `fast_portfolio.fast_sim`이 기존
    `results/fair_strategy_policy_results.csv`의 312행을 재현하는지 대조한다.
    이후 모든 분석이 이 엔진을 쓰므로 여기서 어긋나면 진행하지 않는다.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd

from fair_strategy_ranking import datasets
from fast_portfolio import fast_sim
from universe import load_sp500_universe

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).parent
R = ROOT / "results"
POOL = R / "catalog78_pool.parquet"
MEMBERSHIP = R / "catalog78_membership.parquet"
PARITY = R / "catalog78_parity_check.csv"

# 원자 임계값이 2016-2022 train에서 적합됐다(analyze_feature_combinations.py).
# 그 구간은 조합 전략에 대해 사실상 표본 내부라 별도 표시가 필요하다.
ATOM_FIT_START, ATOM_FIT_END = pd.Timestamp("2016-01-01"), pd.Timestamp("2022-12-31")

# 룩어헤드가 확인된 열은 랭킹·필터에 절대 쓰지 않는다.
# mcap_current는 '현재' 시가총액이라 과거 시점에 알 수 없다(build_features.py 주석).
DENYLIST = ("mcap_current",)

KEY_COLUMNS = ["ticker", "event_date", "entry_date", "exit_date", "return_pct"]
CARRY_COLUMNS = ["dev_pct", "selection_score", "exit_reason", "holding_bars",
                 "entry_price", "exit_price", "bar_idx"]


def family_of(key: str) -> str:
    if key.startswith("baseline_"):
        return "baseline"
    if key.startswith("combo_"):
        return "combo"
    if key.startswith("touch"):
        return "touch"
    if key.startswith("top5_"):
        return "top5"
    if key.startswith("channel_and_"):
        return "channel_and"
    return "other"


def side_of(key: str, label: str) -> str:
    if key.endswith("_below") or key.startswith("touch"):
        return "below"
    if key.endswith("_above"):
        return "above"
    if "below" in label:
        return "below"
    if "above" in label:
        return "above"
    return "n/a"


def build(ds: dict) -> tuple[pd.DataFrame, pd.DataFrame]:
    """78개 전략을 고유 후보 풀과 소속 테이블로 나눈다."""
    frames = []
    for key, (label, trades) in ds.items():
        t = trades.copy()
        if "selection_score" not in t:
            t["selection_score"] = t.dev_pct.abs()
        t["selection_score"] = t.selection_score.fillna(t.dev_pct.abs())
        keep = KEY_COLUMNS + [c for c in CARRY_COLUMNS if c in t.columns]
        t = t[keep].copy()
        t["strategy"] = key
        t["family"] = family_of(key)
        t["side"] = side_of(key, label)
        frames.append(t)
    allrows = pd.concat(frames, ignore_index=True)

    # 고유 후보 식별: 같은 (ticker, event_date, entry_date, exit_date)라도 전략별로
    # selection_score가 다를 수 있어(top5는 자연강도, 채널은 |dev_pct|) 점수는
    # 소속 테이블 쪽에 남긴다.
    id_cols = ["ticker", "event_date", "entry_date", "exit_date", "return_pct"]
    pool = allrows.drop_duplicates(id_cols)[id_cols + [c for c in CARRY_COLUMNS if c in allrows.columns]].copy()
    pool = pool.drop(columns=["selection_score"]).reset_index(drop=True)
    pool["pool_id"] = np.arange(len(pool), dtype=np.int32)

    membership = allrows.merge(pool[id_cols + ["pool_id"]], on=id_cols, how="left")
    assert membership.pool_id.notna().all(), "풀에 매칭되지 않은 후보가 있다"
    membership = membership[["strategy", "family", "side", "pool_id", "selection_score"]]
    membership["pool_id"] = membership.pool_id.astype(np.int32)
    return pool, membership


def enrich(pool: pd.DataFrame) -> pd.DataFrame:
    """가격 상태변수·피처·거래대금·섹터를 붙인다."""
    ctx = pd.read_parquet(R / "price_context_long.parquet")
    dv = pd.read_parquet(R / "dollar_volume_long.parquet")
    fcols = ["ticker", "date", "rsi_14", "days_since_earnings", "price_vs_cloud",
             "cloud_pos_pct", "tenkan_kijun_state", "tenkan_kijun_diff_pct",
             "dist_to_resistance_pct", "dist_to_support_pct", "fib_pct", "fib_zone",
             "near_double_bottom", "near_double_top", "month", "quarter", "day_of_week"]
    feat = pd.read_parquet(R / "features_1d_long_2010_2026.parquet")[fcols]
    feat["date"] = pd.to_datetime(feat.date)
    u = load_sp500_universe(prefer_cache=True)[["ticker", "name", "sector", "sub_industry"]]

    out = (pool
           .merge(ctx, left_on=["ticker", "event_date"], right_on=["ticker", "date"], how="left").drop(columns=["date"])
           .merge(dv, left_on=["ticker", "event_date"], right_on=["ticker", "date"], how="left").drop(columns=["date"])
           .merge(feat, left_on=["ticker", "event_date"], right_on=["ticker", "date"], how="left").drop(columns=["date"])
           .merge(u, on="ticker", how="left"))

    out["year"] = out.entry_date.dt.year
    out["hold_days"] = (out.exit_date - out.entry_date).dt.days
    out["win"] = out.return_pct > 0
    out["in_atom_fit_window"] = out.entry_date.between(ATOM_FIT_START, ATOM_FIT_END)
    return out.drop(columns=[c for c in DENYLIST if c in out.columns])


def parity_check(ds: dict) -> pd.DataFrame:
    """고속 엔진이 기존 312행 결과를 재현하는지 대조한다."""
    ref = pd.read_csv(R / "fair_strategy_policy_results.csv")
    rows = []
    for key, (label, trades) in ds.items():
        t = trades.copy()
        if "selection_score" not in t:
            t["selection_score"] = t.dev_pct.abs()
        t["selection_score"] = t.selection_score.fillna(t.dev_pct.abs())
        for cap, pct in ((5, .20), (10, .10)):
            for priority in ("fifo", "score_desc"):
                r = fast_sim(t, cap, pct, priority)
                rows.append({"strategy": key, "cap": cap,
                             "priority": "natural_strength" if priority == "score_desc" else priority,
                             "fast_cagr": r["cagr_pct"], "fast_accepted": r["accepted"],
                             "fast_mdd": r["max_dd_pct"]})
    fast = pd.DataFrame(rows)
    m = ref.merge(fast, on=["strategy", "cap", "priority"], how="outer", indicator=True)
    m["d_cagr"] = m.fast_cagr - m.cagr_pct
    m["d_accepted"] = m.fast_accepted - m.n_accepted
    m.to_csv(PARITY, index=False, encoding="utf-8-sig")

    ok = m._merge.eq("both").all()
    print(f"\n대조 행수 {len(m)} (기존 {len(ref)}) · 양쪽 매칭 {ok}")
    print(f"CAGR 차이  : 최대 {m.d_cagr.abs().max():.4f}%p · 중앙 {m.d_cagr.abs().median():.6f}%p")
    print(f"체결수 차이: 최대 {int(m.d_accepted.abs().max())}건 · 0건인 셀 {int((m.d_accepted==0).sum())}/{len(m)}")
    worst = m.reindex(m.d_cagr.abs().sort_values(ascending=False).index).head(5)
    print("\n가장 크게 어긋난 5개:")
    print(worst[["strategy", "cap", "priority", "cagr_pct", "fast_cagr", "d_cagr", "d_accepted"]]
          .to_string(index=False))
    return m


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--parity", action="store_true", help="312행 재현 대조만 수행")
    p.add_argument("--skip-parity", action="store_true", help="풀 생성만 하고 대조는 건너뛴다")
    args = p.parse_args()

    print("datasets() 로딩 중...", flush=True)
    ds = datasets()
    print(f"전략 {len(ds)}개")

    if not args.skip_parity:
        parity_check(ds)
    if args.parity:
        return

    pool, membership = build(ds)
    print(f"\n고유 후보 {len(pool):,} · 소속행 {len(membership):,} "
          f"(비정규화 대비 {100*len(pool)/len(membership):.1f}%)")

    enriched = enrich(pool)
    for col, name in [("close", "가격상태"), ("rsi_14", "피처"), ("dollar_vol_20d", "거래대금")]:
        rate = enriched[col].notna().mean()
        print(f"  {name:8s} 결합률 {rate:.4f}")
        assert rate > 0.97, f"{name} 결합률이 너무 낮다: {rate:.4f}"

    enriched.to_parquet(POOL, index=False)
    membership.to_parquet(MEMBERSHIP, index=False)
    print(f"\nwrote {POOL.name} {enriched.shape} · {MEMBERSHIP.name} {membership.shape}")
    print("\n계열별 소속행:")
    print(membership.groupby("family").agg(전략수=("strategy", "nunique"),
                                           소속행=("pool_id", "size")).to_string())


if __name__ == "__main__":
    main()
