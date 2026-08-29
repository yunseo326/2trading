"""P2/P3 선행지표의 2개·3개 조합을 시간 분리 표본에서 검증한다.

2016~2022년은 조건 선택(train), 2023년 이후는 고정 조건 검증(test)에 쓴다.
대상은 룩어헤드가 제거된 channel/rolling 이벤트뿐이며, 두 side 모두 다음 60봉
롱 수익률(fwd_ret_60)을 평가한다. 현재 시가총액은 과거 시점 값이 아니므로 제외한다.
"""

from __future__ import annotations

import itertools
import json
from pathlib import Path

import numpy as np
import pandas as pd

RESULTS_DIR = Path(__file__).parent / "results"
REPORTS_DIR = Path(__file__).parent / "reports"
SPLIT_DATE = pd.Timestamp("2023-01-01")
MIN_TRAIN = 300
MIN_TEST = 150
N_BOOT = 1_000
SEED = 20260829


def load_data() -> pd.DataFrame:
    events = pd.read_parquet(RESULTS_DIR / "events_1d.parquet")
    events = events[
        (events["source"] == "channel")
        & (events["fit_mode"] == "rolling")
        & (events["channel"] == "rmse")
        & (events["mult"] == 2.0)
    ]
    features = pd.read_parquet(RESULTS_DIR / "features_1d.parquet")
    merged = pd.merge(
        events, features, on=["ticker", "bar_idx"], how="left",
        suffixes=("", "_feat"), validate="many_to_one",
    )
    assert len(merged) == len(events)
    matched = merged["date_feat"].notna()
    mismatch = matched & (
        merged["date"].to_numpy("datetime64[D]")
        != merged["date_feat"].to_numpy("datetime64[D]")
    )
    assert matched.all() and not mismatch.any()
    return merged


def best_category(train: pd.DataFrame, col: str) -> tuple[object, str]:
    grouped = train.dropna(subset=[col]).groupby(col, observed=True)["fwd_ret_60"]
    means = grouped.mean()[grouped.size() >= max(200, int(len(train) * .02))]
    value = means.idxmax()
    return value, f"{col}={value}"


def best_bucket(
    train: pd.DataFrame, col: str, bins: list[float], labels: list[str]
) -> tuple[tuple[float, float], str]:
    bucket = pd.cut(train[col], bins=bins, labels=labels, include_lowest=True)
    grouped = train.assign(_bucket=bucket).groupby("_bucket", observed=True)["fwd_ret_60"]
    means = grouped.mean()[grouped.size() >= max(200, int(len(train) * .02))]
    label = means.idxmax()
    idx = labels.index(str(label))
    return (bins[idx], bins[idx + 1]), f"{col}:{label}"


def best_quantile(train: pd.DataFrame, col: str) -> tuple[tuple[float, float], str]:
    values = train[col].dropna()
    edges = np.unique(values.quantile([0, .2, .4, .6, .8, 1]).to_numpy(float))
    if len(edges) < 3:
        return (-np.inf, np.inf), f"{col}:전체"
    bucket = pd.cut(train[col], bins=edges, include_lowest=True, duplicates="drop")
    means = train.assign(_bucket=bucket).groupby("_bucket", observed=True)["fwd_ret_60"].mean()
    interval = means.idxmax()
    return (float(interval.left), float(interval.right)), f"{col}:train 최우수 5분위"


def build_atoms(train: pd.DataFrame) -> list[dict]:
    atoms: list[dict] = []

    (lo, hi), desc = best_bucket(
        train, "rsi_14", [-np.inf, 30, 50, 70, np.inf], ["<30", "30-50", "50-70", ">=70"]
    )
    atoms.append({"name": "RSI", "desc": desc, "kind": "range", "col": "rsi_14", "lo": lo, "hi": hi})

    for name, col in [("일목구름", "price_vs_cloud"), ("전환선기준선", "tenkan_kijun_state")]:
        value, desc = best_category(train, col)
        atoms.append({"name": name, "desc": desc, "kind": "eq", "col": col, "value": value})

    month_mean = train.groupby("month")["fwd_ret_60"].mean().nlargest(3)
    months = sorted(int(x) for x in month_mean.index)
    atoms.append({"name": "계절성", "desc": f"month in {months}", "kind": "in", "col": "month", "values": months})

    distance_col = "dist_to_support_pct" if train["side"].iat[0] == "below" else "dist_to_resistance_pct"
    (lo, hi), desc = best_quantile(train, distance_col)
    atoms.append({"name": "수평SR", "desc": desc, "kind": "range", "col": distance_col, "lo": lo, "hi": hi})

    value, desc = best_category(train, "fib_zone")
    atoms.append({"name": "피보나치", "desc": desc, "kind": "eq", "col": "fib_zone", "value": value})

    pattern_col = "near_double_bottom" if train["side"].iat[0] == "below" else "near_double_top"
    atoms.append({"name": "이중패턴", "desc": f"{pattern_col}=True", "kind": "eq", "col": pattern_col, "value": True})

    (lo, hi), desc = best_bucket(
        train, "days_since_earnings", [-np.inf, 5, 20, 60, np.inf],
        ["<=5일", "6-20일", "21-60일", ">60일"],
    )
    atoms.append({"name": "실적거리", "desc": desc, "kind": "range", "col": "days_since_earnings", "lo": lo, "hi": hi})
    return atoms


def atom_mask(df: pd.DataFrame, atom: dict) -> np.ndarray:
    s = df[atom["col"]]
    if atom["kind"] == "eq":
        return s.eq(atom["value"]).fillna(False).to_numpy()
    if atom["kind"] == "in":
        return s.isin(atom["values"]).to_numpy()
    return (s.gt(atom["lo"]) & s.le(atom["hi"])).fillna(False).to_numpy()


def metrics(values: np.ndarray) -> dict:
    values = values[np.isfinite(values)]
    return {
        "n": int(len(values)),
        "mean_pct": float(values.mean()) if len(values) else np.nan,
        "win_rate_pct": float((values > 0).mean() * 100) if len(values) else np.nan,
        "median_pct": float(np.median(values)) if len(values) else np.nan,
    }


def bootstrap_ci(test: pd.DataFrame, mask: np.ndarray) -> tuple[float, float, float, float]:
    """종목을 재표집하는 cluster bootstrap.

    같은 종목의 반복·중첩 이벤트를 독립 표본으로 과대평가하지 않도록 행이 아니라
    ticker 단위로 복원추출한다.
    """
    work = test[["ticker", "fwd_ret_60"]].copy()
    work["selected"] = mask
    work = work[np.isfinite(work["fwd_ret_60"])]
    grouped = []
    for _, g in work.groupby("ticker", sort=False):
        chosen = g["selected"].to_numpy(bool)
        values = g["fwd_ret_60"].to_numpy(float)
        grouped.append((values.sum(), len(values), values[chosen].sum(), int(chosen.sum())))
    stats = np.asarray(grouped, dtype=float)
    rng = np.random.default_rng(SEED)
    means, uplifts = [], []
    for _ in range(N_BOOT):
        idx = rng.integers(0, len(stats), len(stats))
        sampled = stats[idx].sum(axis=0)
        if sampled[3] == 0:
            continue
        selected_mean = sampled[2] / sampled[3]
        baseline_mean = sampled[0] / sampled[1]
        means.append(selected_mean)
        uplifts.append(selected_mean - baseline_mean)
    return (*np.percentile(means, [2.5, 97.5]), *np.percentile(uplifts, [2.5, 97.5]))


def analyze_side(df: pd.DataFrame, side: str) -> tuple[pd.DataFrame, list[dict], dict]:
    side_df = df[df["side"] == side].copy()
    train = side_df[side_df["date"] < SPLIT_DATE]
    test = side_df[side_df["date"] >= SPLIT_DATE]
    atoms = build_atoms(train)
    train_masks = {a["name"]: atom_mask(train, a) for a in atoms}
    test_masks = {a["name"]: atom_mask(test, a) for a in atoms}
    train_values = train["fwd_ret_60"].to_numpy(float)
    test_values = test["fwd_ret_60"].to_numpy(float)
    baseline = {"train": metrics(train_values), "test": metrics(test_values)}

    rows = []
    for size in (2, 3):
        for combo_atoms in itertools.combinations(atoms, size):
            names = [a["name"] for a in combo_atoms]
            tm = np.logical_and.reduce([train_masks[n] for n in names])
            vm = np.logical_and.reduce([test_masks[n] for n in names])
            tr, te = metrics(train_values[tm]), metrics(test_values[vm])
            if tr["n"] < MIN_TRAIN or te["n"] < MIN_TEST:
                continue
            rows.append({
                "side": side, "size": size, "combination": " + ".join(names),
                "train_n": tr["n"], "train_mean_pct": tr["mean_pct"],
                "train_uplift_pct": tr["mean_pct"] - baseline["train"]["mean_pct"],
                "test_n": te["n"], "test_mean_pct": te["mean_pct"],
                "test_win_rate_pct": te["win_rate_pct"],
                "test_median_pct": te["median_pct"],
                "test_uplift_pct": te["mean_pct"] - baseline["test"]["mean_pct"],
                "_test_mask": vm,
            })
    result = pd.DataFrame(rows).sort_values(
        ["train_uplift_pct", "train_n"], ascending=[False, False]
    ).reset_index(drop=True)
    # 훈련 성과로만 뽑은 상위 10개에 대해 test CI를 계산한다.
    for idx in result.head(10).index:
        lo, hi, ulo, uhi = bootstrap_ci(test, result.at[idx, "_test_mask"])
        result.loc[idx, ["test_ci_low", "test_ci_high", "uplift_ci_low", "uplift_ci_high"]] = [lo, hi, ulo, uhi]
    result["oos_robust"] = result["uplift_ci_low"].gt(0)
    result = result.drop(columns="_test_mask")
    return result, atoms, baseline


def fmt(v: float, digits: int = 2) -> str:
    return "–" if pd.isna(v) else f"{v:.{digits}f}"


def render_report(results: pd.DataFrame, metadata: dict) -> str:
    sections = []
    for side, label in [("below", "하단 이탈 → 반등"), ("above", "상단 이탈 → 상승 지속")]:
        sub = results[results.side == side].head(10)
        base = metadata[side]["baseline"]["test"]
        rows = "".join(
            f"<tr class=\"{'good' if bool(r.oos_robust) else ''}\"><td>{r.combination}</td>"
            f"<td>{int(r.train_n):,}</td><td>{fmt(r.train_uplift_pct)}</td><td>{int(r.test_n):,}</td>"
            f"<td>{fmt(r.test_mean_pct)}</td><td>{fmt(r.test_uplift_pct)}</td>"
            f"<td>{fmt(r.test_win_rate_pct,1)}</td><td>[{fmt(r.uplift_ci_low)}, {fmt(r.uplift_ci_high)}]</td>"
            f"<td>{'통과' if bool(r.oos_robust) else '미통과'}</td></tr>" for _, r in sub.iterrows()
        )
        atom_items = "".join(f"<li><b>{a['name']}</b>: {a['desc']}</li>" for a in metadata[side]["atoms"])
        sections.append(f"""
        <section><h2>{label}</h2>
        <p>검증 기준선: 평균 <b>{base['mean_pct']:.2f}%</b>, 승률 <b>{base['win_rate_pct']:.1f}%</b>, n={base['n']:,}.</p>
        <details><summary>훈련 구간에서 고정한 원자 조건</summary><ul>{atom_items}</ul></details>
        <div class="scroll"><table><thead><tr><th>조합</th><th>훈련 n</th><th>훈련 개선%p</th><th>검증 n</th><th>검증 평균%</th><th>검증 개선%p</th><th>검증 승률%</th><th>개선 95% CI</th><th>판정</th></tr></thead><tbody>{rows}</tbody></table></div>
        </section>""")
    robust = results[results.oos_robust.fillna(False)]
    below_robust = robust[robust.side == "below"]
    above_robust = robust[robust.side == "above"]
    conclusion = (
        f"하단 이탈은 훈련 상위 조합 중 표본 밖 개선 CI를 통과한 조합이 "
        f"<b>{len(below_robust)}개</b>였다. 단일 RMSE×2.0 하단 이탈 기준선 자체가 검증 구간에서 "
        f"평균 {metadata['below']['baseline']['test']['mean_pct']:.2f}%로 강해, 조건을 더 붙이면 "
        "대부분 표본만 줄고 개선이 재현되지 않았다. "
        f"상단 이탈은 <b>{len(above_robust)}개</b>가 통과했으며, "
        + (" · ".join(above_robust.combination.tolist()) if len(above_robust) else "통과 조합 없음")
        + "이 표본 밖에서도 기준선을 웃돌았다."
    )
    return f"""<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>선행지표 결합, 표본 밖에서도 통할까</title>
<style>:root{{--bg:#fff;--fg:#171a1f;--muted:#626b76;--surface:#f5f7f9;--line:#d8dde4;--good:#e7f5eb;--accent:#1769d2}}@media(prefers-color-scheme:dark){{:root{{--bg:#101318;--fg:#e8ebef;--muted:#9ba5b2;--surface:#181d24;--line:#303842;--good:#15351f;--accent:#68a7ff}}}}*{{box-sizing:border-box}}body{{margin:0;background:var(--bg);color:var(--fg);font:15px/1.65 system-ui,"Noto Sans KR",sans-serif}}main{{max-width:1180px;margin:auto;padding:44px 20px 72px}}h1{{font-size:30px;margin:.3em 0}}h2{{margin-top:42px;border-top:1px solid var(--line);padding-top:26px}}.sub,.note{{color:var(--muted)}}.callout{{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:16px 18px}}.scroll{{overflow:auto}}table{{border-collapse:collapse;width:100%;min-width:1000px;font-size:13px}}th,td{{padding:9px;border-bottom:1px solid var(--line);text-align:right;white-space:nowrap}}th:first-child,td:first-child{{text-align:left}}tr.good{{background:var(--good)}}details{{margin:14px 0;background:var(--surface);padding:10px 14px;border-radius:8px}}a{{color:var(--accent)}}</style></head><body><main>
<a href="../index.html">← 리포트 목록</a><h1>선행지표 결합, 표본 밖에서도 통할까</h1><p class="sub">P2/P3의 RSI·일목·계절성·수평 S/R·피보나치·이중패턴·실적거리 2개·3개 조합 검증</p>
<div class="callout"><b>시간 분리 검증:</b> 중복 없는 RMSE×2.0 rolling 이벤트만 사용했다. 2016–2022년에 각 지표의 유리한 상태와 조합 순위를 정하고, 2023–2026년에는 조건을 고정했다. 총 {len(results)}개가 최소 표본 기준(train {MIN_TRAIN:,}, test {MIN_TEST:,})을 통과했고, 훈련 상위 조합 중 검증 개선 CI가 0보다 큰 조합은 {len(robust)}개다.</div>
{''.join(sections)}
<h2>결론</h2><div class="callout">{conclusion}</div>
<h2>해석 주의</h2><ul><li>신뢰구간은 같은 종목의 반복 이벤트를 고려한 ticker-cluster bootstrap이다. 다만 서로 겹치는 60봉 보유기간의 시간 의존성까지 완전히 제거하지는 못한다.</li><li>거래비용·슬리피지·동시보유 제약 전의 60봉 전방수익률 분석이다.</li><li>현재 시가총액은 과거 시점 룩어헤드가 있어 주 분석에서 제외했다.</li><li>강조 행은 검증 개선 95% 부트스트랩 CI가 0을 넘은 경우다. 미래 성과를 보장하지 않는다.</li></ul>
</main></body></html>"""


def main() -> None:
    df = load_data()
    all_results, metadata = [], {}
    for side in ("below", "above"):
        result, atoms, baseline = analyze_side(df, side)
        all_results.append(result)
        metadata[side] = {"atoms": atoms, "baseline": baseline}
    results = pd.concat(all_results, ignore_index=True)
    RESULTS_DIR.mkdir(exist_ok=True)
    REPORTS_DIR.mkdir(exist_ok=True)
    results.to_csv(RESULTS_DIR / "feature_combinations_oos.csv", index=False)
    serializable = json.loads(json.dumps(metadata, default=str))
    (RESULTS_DIR / "feature_combinations_metadata.json").write_text(
        json.dumps(serializable, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    (REPORTS_DIR / "feature_combinations.html").write_text(
        render_report(results, metadata), encoding="utf-8"
    )
    print(results.groupby(["side", "size"]).size())
    print("\nOOS robust (훈련 상위 10 중 uplift CI > 0):")
    cols = ["side", "combination", "test_n", "test_mean_pct", "test_uplift_pct", "test_win_rate_pct", "uplift_ci_low", "uplift_ci_high"]
    print(results[results.oos_robust.fillna(False)][cols].to_string(index=False))


if __name__ == "__main__":
    main()
