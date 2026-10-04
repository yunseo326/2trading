"""S8 변동성 돌파 전용 — 목표가 도달 확률 모델.

무엇을 예측하는가
    S8 신호는 진입과 동시에 손절가·목표가가 정해진다(진입가 ± ATR 배수,
    `backtest_top5_channel_combinations.py`). 그래서 결과는 항상 셋 중 하나다:

        target   손절 전에 목표가 도달 (승률 100%, 정의상)
        stop     목표 전에 손절가 도달 (승률 0%, 정의상)
        horizon  60거래일 안에 둘 다 안 닿아 종가 청산 (승률 89.4%, 사실상 대부분 이김)

    "상승확률"은 사용자 정의대로 **P(target)** — 손절 전에 목표가에 먼저 닿을
    확률 — 을 1차 지표로 쓴다. horizon은 대부분 이기는 결과라 P(target)만으로
    "질 확률"을 재는 건 아니므로, P(stop)도 항상 같이 보여준다.

신호 시점에 알 수 있는 것만 쓴다
    entry_price·exit_price·return_pct·exit_reason·holding_bars·exit_date는
    전부 결과이므로 입력에서 제외한다. `stop_price`/`stop_distance_pct`는
    진입 즉시 확정되는 **거래 설계값**이라 입력에 포함해도 룩어헤드가 아니다.

검증 — 시간순으로만 나눈다
    Train 2010–2019 → Val 2020–2021(모델 선택) → Test 2022–2026(최종, 한 번만 본다).
    무작위 섞기 CV를 쓰지 않는다 — 같은 티커의 겹치는 거래는 시간적으로 상관돼
    있어서, 무작위 분할은 미래 정보가 과거 검증에 새는 것과 같은 효과를 낸다.

성공 판정은 포트폴리오로도 확인한다
    모델의 P(target)을 같은 날 후보 랭킹 점수로 써서 `fast_portfolio.fast_sim`으로
    재생하고, 이미 검증된 ATR%·자연강도 랭킹과 CAGR을 직접 비교한다. 개별 거래
    정확도가 좋아도 포트폴리오 성과로 안 이어지면 그 사실을 그대로 보고한다.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.calibration import calibration_curve
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import brier_score_loss, log_loss
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from fast_portfolio import day_rank, fast_sim

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).parent
R = ROOT / "results"
CANDIDATES = R / "best5_candidates_enriched.parquet"

TRAIN_END, VAL_END = "2019-12-31", "2021-12-31"
CLASSES = ["stop", "horizon", "target"]  # 낮은→높은 결과 순으로 고정

NUMERIC = ["atr_pct", "selection_score", "stop_distance_pct", "vs_ma50_pct", "vs_ma200_pct",
           "ret_20d", "ret_60d", "ret_252d", "vol_ratio", "dollar_vol_20d", "dist_52w_high_pct",
           "breadth_ma200", "mkt_ret_20d", "mkt_ret_60d", "breadth_ma200_chg20", "rsi_14",
           "days_since_earnings", "cloud_pos_pct", "tenkan_kijun_diff_pct",
           "dist_to_resistance_pct", "dist_to_support_pct", "fib_pct", "month", "day_of_week"]
BOOLEAN = ["near_double_bottom", "near_double_top", "above_ma200"]
CATEGORICAL = ["sector", "price_vs_cloud", "tenkan_kijun_state"]
FEATURES = NUMERIC + BOOLEAN + CATEGORICAL

# 결과 정보라 절대 입력에 못 쓰는 열 + 확인된 룩어헤드 열(denylist).
EXCLUDED = ["entry_price", "exit_price", "return_pct", "exit_reason", "holding_bars",
            "exit_date", "bar_idx", "event_date", "mcap_current"]


def load() -> pd.DataFrame:
    d = pd.read_parquet(CANDIDATES)
    s8 = d[d.code == "S8"].copy()
    s8[BOOLEAN] = s8[BOOLEAN].fillna(False).astype(float)
    s8["label"] = pd.Categorical(s8.exit_reason, categories=CLASSES, ordered=True)
    assert s8.label.notna().all(), "S8은 stop/horizon/target 세 결과만 있어야 한다"
    return s8


def split(d: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    train = d[d.entry_date <= TRAIN_END]
    val = d[(d.entry_date > TRAIN_END) & (d.entry_date <= VAL_END)]
    test = d[d.entry_date > VAL_END]
    return train, val, test


def make_pipelines(numeric: list[str]) -> dict[str, Pipeline]:
    pre_scaled = ColumnTransformer([
        ("num", Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())]), numeric),
        ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL),
    ])
    logit = Pipeline([("pre", pre_scaled),
                      ("clf", LogisticRegression(max_iter=2000, C=1.0))])

    pre_gb = ColumnTransformer([
        ("num", SimpleImputer(strategy="median"), numeric),
        ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL),
    ])
    gb = Pipeline([("pre", pre_gb),
                  ("clf", HistGradientBoostingClassifier(
                      max_iter=300, learning_rate=0.06, max_depth=4,
                      early_stopping=True, validation_fraction=0.15,
                      random_state=20260901))])
    return {"로지스틱회귀": logit, "그래디언트부스팅": gb}


def evaluate(name: str, model: Pipeline, X: pd.DataFrame, y: pd.Series, class_order: list[str]) -> dict:
    proba = model.predict_proba(X)
    order = [list(model.classes_).index(c) for c in class_order]
    proba = proba[:, order]
    y_idx = y.map({c: i for i, c in enumerate(class_order)}).to_numpy()
    ll = log_loss(y_idx, proba, labels=list(range(len(class_order))))
    p_target = proba[:, class_order.index("target")]
    y_target = (y == "target").astype(int).to_numpy()
    brier = brier_score_loss(y_target, p_target)
    return {"모델": name, "로그손실": round(ll, 4), "브라이어(target)": round(brier, 4),
            "n": len(y), "P(target) 예측평균": round(p_target.mean(), 4),
            "P(target) 실제평균": round(y_target.mean(), 4)}


def calibration_table(y_true_target: np.ndarray, p_target: np.ndarray, n_bins: int = 10) -> pd.DataFrame:
    frac_pos, mean_pred = calibration_curve(y_true_target, p_target, n_bins=n_bins, strategy="quantile")
    edges = np.quantile(p_target, np.linspace(0, 1, n_bins + 1))
    counts = np.histogram(p_target, bins=edges)[0]
    return pd.DataFrame({"예측확률구간": [f"{edges[i]:.3f}~{edges[i+1]:.3f}" for i in range(len(mean_pred))],
                         "예측평균": mean_pred.round(4), "실제빈도": frac_pos.round(4),
                         "표본수": counts[:len(mean_pred)]})


def portfolio_check(d: pd.DataFrame, test: pd.DataFrame, p_target_test: np.ndarray) -> pd.DataFrame:
    """P(target) 랭킹이 이미 검증된 ATR%·자연강도 랭킹보다 실전(CAGR)에서 나은지 확인."""
    full = d.copy()
    full["p_target"] = np.nan
    full.loc[test.index, "p_target"] = p_target_test
    periods = {"2022-2026(모델 test)": ("2022-01-01", "2026-08-10")}
    rows = []
    for pn, (a, b) in periods.items():
        w = full[(full.entry_date >= a) & (full.entry_date <= b)].copy()
        for name, score in [("현행 자연강도", w.selection_score),
                            ("ATR%순(이미 검증됨)", day_rank(w, "atr_pct")),
                            ("모델 P(target)순", w.p_target.fillna(-1))]:
            s = w.assign(selection_score=score)
            r = fast_sim(s, 10, .10, "score_desc")
            rows.append({"기간": pn, "랭킹규칙": name, "CAGR": round(r["cagr_pct"], 2),
                        "MDD": round(r["max_dd_pct"], 1), "체결": r["accepted"]})
    return pd.DataFrame(rows)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--exclude", default="", help="쉼표로 구분한 제외 특징 (예: stop_distance_pct)")
    p.add_argument("--suffix", default="", help="출력 파일명 접미사 (예: '_nostop')")
    args = p.parse_args()
    exclude = {c.strip() for c in args.exclude.split(",") if c.strip()}
    features = [c for c in FEATURES if c not in exclude]
    numeric = [c for c in NUMERIC + BOOLEAN if c not in exclude]
    suffix = args.suffix

    d = load()
    train, val, test = split(d)
    print(f"train {len(train):,} · val {len(val):,} · test {len(test):,}")
    print(f"클래스 비율(train): {train.label.value_counts(normalize=True).round(3).to_dict()}")
    if exclude:
        print(f"제외한 특징: {sorted(exclude)}")

    # train만으로 학습한다. val·test 어느 쪽도 이 시점에 모델이 보지 않는다 —
    # 그래야 val 점수로 모델을 고르고 test는 마지막에 한 번만 확인하는 게 의미가 있다.
    models = make_pipelines(numeric)
    fitted, rows = {}, []
    for name, pipe in models.items():
        pipe.fit(train[features], train.label.astype(str))
        fitted[name] = pipe
        for split_name, dd in [("train", train), ("val", val), ("test", test)]:
            m = evaluate(name, pipe, dd[features], dd.label.astype(str), CLASSES)
            m["구간"] = split_name
            rows.append(m)

    # 베이스라인: 특징 없이 train 클래스 비율만 예측(성능 하한)
    prior = train.label.value_counts(normalize=True).reindex(CLASSES).to_numpy()
    for split_name, dd in [("train", train), ("val", val), ("test", test)]:
        y_idx = dd.label.astype(str).map({c: i for i, c in enumerate(CLASSES)}).to_numpy()
        proba = np.tile(prior, (len(dd), 1))
        ll = log_loss(y_idx, proba, labels=list(range(len(CLASSES))))
        brier = brier_score_loss((dd.label == "target").astype(int), proba[:, CLASSES.index("target")])
        rows.append({"모델": "베이스라인(비율만)", "구간": split_name, "로그손실": round(ll, 4),
                    "브라이어(target)": round(brier, 4), "n": len(dd),
                    "P(target) 예측평균": round(prior[CLASSES.index("target")], 4),
                    "P(target) 실제평균": round((dd.label == "target").mean(), 4)})

    metrics = pd.DataFrame(rows)[["모델", "구간", "n", "로그손실", "브라이어(target)",
                                  "P(target) 예측평균", "P(target) 실제평균"]]
    metrics.to_csv(R / f"s8_model_metrics{suffix}.csv", index=False, encoding="utf-8-sig")
    print("\n=== 구간별 성능 (로그손실·브라이어는 낮을수록 좋음) ===")
    print(metrics.to_string(index=False))

    # 모델 선택은 val 로그손실로만 한다 — test는 아직 한 번도 안 봤다.
    val_scores = metrics[metrics.구간 == "val"].set_index("모델").로그손실
    candidate_names = [n for n in fitted]
    best_name = val_scores.loc[candidate_names].idxmin()
    print(f"\nval 로그손실 기준 선택 모델: {best_name} "
          f"({dict(val_scores.loc[candidate_names].round(4))})")
    if val_scores[best_name] >= val_scores.get("베이스라인(비율만)", np.inf):
        print("경고: 선택된 모델이 특징 없는 베이스라인(비율만)보다 val에서 낫지 않다.")
    best = fitted[best_name]
    p_target_test = best.predict_proba(test[features])[:, list(best.classes_).index("target")]
    p_stop_test = best.predict_proba(test[features])[:, list(best.classes_).index("stop")]

    cal = calibration_table((test.label == "target").to_numpy(), p_target_test)
    cal.to_csv(R / f"s8_model_calibration{suffix}.csv", index=False, encoding="utf-8-sig")
    print(f"\n=== {best_name} 보정 곡선 (test, P(target)) ===")
    print(cal.to_string(index=False))

    # 순열 중요도 — 어떤 특징이 실제로 예측력에 기여하는지 (test에서, 과적합 걱정 없이).
    # 표본을 2만 건으로 줄이고 n_jobs=1로 돌린다 — 전체 12만행 × 8회 반복을
    # 프로세스 병렬로 돌리면 파이프라인 복제 오버헤드가 계산량보다 커진다.
    imp_sample = test.sample(n=min(20000, len(test)), random_state=20260901)
    perm = permutation_importance(best, imp_sample[features], imp_sample.label.astype(str),
                                  n_repeats=5, random_state=20260901,
                                  scoring="neg_log_loss", n_jobs=1)
    imp = pd.DataFrame({"특징": features, "중요도평균": perm.importances_mean,
                        "중요도표준편차": perm.importances_std}).sort_values("중요도평균", ascending=False)
    imp.to_csv(R / f"s8_model_importance{suffix}.csv", index=False, encoding="utf-8-sig")
    print(f"\n=== {best_name} 순열 중요도 상위 12 (test) ===")
    print(imp.head(12).round(5).to_string(index=False))

    port = portfolio_check(d, test, p_target_test)
    port.to_csv(R / f"s8_model_portfolio_check{suffix}.csv", index=False, encoding="utf-8-sig")
    print("\n=== 포트폴리오 재생 대조 (test 기간) ===")
    print(port.to_string(index=False))

    # 예측확률 구간별 실제 수익률 — "이런 움직임이면 상승확률이 얼마다"의 표 형태 답
    test = test.copy()
    test["p_target"] = p_target_test
    test["p_stop"] = p_stop_test
    test["p_bucket"] = pd.qcut(test.p_target, 10, labels=False, duplicates="drop")
    lookup = test.groupby("p_bucket").agg(
        예측P_target평균=("p_target", "mean"), 예측P_stop평균=("p_stop", "mean"),
        실제target비율=("label", lambda s: (s == "target").mean()),
        실제stop비율=("label", lambda s: (s == "stop").mean()),
        실제승률=("return_pct", lambda s: (s > 0).mean()),
        평균수익률=("return_pct", "mean"), 표본수=("label", "size")).round(4)
    lookup.to_csv(R / f"s8_model_lookup_table{suffix}.csv", encoding="utf-8-sig")
    print("\n=== 예측확률 10분위별 실제 성과 (test) ===")
    print(lookup.to_string())

    meta = {"train_end": TRAIN_END, "val_end": VAL_END, "classes": CLASSES, "features": features,
            "excluded_columns": EXCLUDED, "manually_excluded": sorted(exclude), "best_model": best_name,
            "n_train": len(train), "n_val": len(val), "n_test": len(test)}
    (R / f"s8_model_meta{suffix}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"\nwrote s8_model_*{suffix}.csv, s8_model_meta{suffix}.json")


if __name__ == "__main__":
    main()
