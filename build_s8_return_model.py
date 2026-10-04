"""S8 변동성 돌파 — 승률(이진) 모델과 수익률(회귀) 모델.

`build_s8_probability_model.py`가 "손절 전 목표가 도달 확률"을 예측했는데
포트폴리오 랭킹으로 쓰면 이미 검증된 ATR%순보다 훨씬 나빴다(라벨 정의 자체가
손익비 큰 좋은 거래를 낮게 매기는 구조였다). 이번엔 라벨을 바꿔 같은 프로토콜로
다시 검증한다.

    승률 모델   y = return_pct > 0            (이진분류, "이길 확률")
    수익률 모델 y = return_pct                 (회귀, "몇 % 벌지")

방법론은 그대로 승계한다 — 신호 시점에 아는 특징만 사용(`build_s8_probability_model`
의 FEATURES/EXCLUDED), 시간순 분할(train 2010–2019 → val 2020–2021 모델선택 →
test 2022–2026 최종 1회), val 지표로만 모델을 고르고, 최종 판정은 포트폴리오
재생 CAGR로 한다. "예측값이 높은 쪽이 실제로도 좋은가"를 반드시 방향까지 확인한다
— 지난 모델에서 그 방향이 뒤집혀 있었다.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import HistGradientBoostingClassifier, HistGradientBoostingRegressor
from sklearn.impute import SimpleImputer
from sklearn.inspection import permutation_importance
from sklearn.linear_model import LogisticRegression, Ridge
from sklearn.metrics import brier_score_loss, log_loss, mean_absolute_error, mean_squared_error, roc_auc_score
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

from build_s8_probability_model import BOOLEAN, CATEGORICAL, CANDIDATES, EXCLUDED, FEATURES, NUMERIC, TRAIN_END, VAL_END
from fast_portfolio import day_rank, fast_sim

sys.stdout.reconfigure(encoding="utf-8")

ROOT = Path(__file__).parent
R = ROOT / "results"


def load() -> pd.DataFrame:
    d = pd.read_parquet(CANDIDATES)
    s8 = d[d.code == "S8"].copy()
    s8[BOOLEAN] = s8[BOOLEAN].fillna(False).astype(float)
    s8["win"] = (s8.return_pct > 0).astype(int)
    return s8


def split(d: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    train = d[d.entry_date <= TRAIN_END]
    val = d[(d.entry_date > TRAIN_END) & (d.entry_date <= VAL_END)]
    test = d[d.entry_date > VAL_END]
    return train, val, test


def preprocessors(numeric: list[str]) -> tuple[ColumnTransformer, ColumnTransformer]:
    scaled = ColumnTransformer([
        ("num", Pipeline([("impute", SimpleImputer(strategy="median")), ("scale", StandardScaler())]), numeric),
        ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL),
    ])
    native = ColumnTransformer([
        ("num", SimpleImputer(strategy="median"), numeric),
        ("cat", OneHotEncoder(handle_unknown="ignore"), CATEGORICAL),
    ])
    return scaled, native


# ─────────────────────────────────────────────────────────────
# 승률(이진) 모델
# ─────────────────────────────────────────────────────────────
def win_pipelines(numeric: list[str]) -> dict[str, Pipeline]:
    scaled, native = preprocessors(numeric)
    logit = Pipeline([("pre", scaled), ("clf", LogisticRegression(max_iter=2000, C=1.0))])
    gb = Pipeline([("pre", native), ("clf", HistGradientBoostingClassifier(
        max_iter=300, learning_rate=0.06, max_depth=4,
        early_stopping=True, validation_fraction=0.15, random_state=20260901))])
    return {"로지스틱회귀": logit, "그래디언트부스팅": gb}


def eval_win(name: str, model: Pipeline, X: pd.DataFrame, y: pd.Series) -> dict:
    p = model.predict_proba(X)[:, list(model.classes_).index(1)]
    ll = log_loss(y, p, labels=[0, 1])
    brier = brier_score_loss(y, p)
    auc = roc_auc_score(y, p) if y.nunique() > 1 else np.nan
    return {"모델": name, "로그손실": round(ll, 4), "브라이어": round(brier, 4), "AUC": round(auc, 4),
            "n": len(y), "예측승률평균": round(p.mean(), 4), "실제승률": round(y.mean(), 4)}


def run_win_model(train, val, test, features, numeric, suffix) -> np.ndarray:
    models = win_pipelines(numeric)
    fitted, rows = {}, []
    for name, pipe in models.items():
        pipe.fit(train[features], train.win)
        fitted[name] = pipe
        for sn, dd in [("train", train), ("val", val), ("test", test)]:
            m = eval_win(name, pipe, dd[features], dd.win)
            m["구간"] = sn
            rows.append(m)
    prior = train.win.mean()
    for sn, dd in [("train", train), ("val", val), ("test", test)]:
        p = np.full(len(dd), prior)
        rows.append({"모델": "베이스라인(비율만)", "구간": sn,
                    "로그손실": round(log_loss(dd.win, p, labels=[0, 1]), 4),
                    "브라이어": round(brier_score_loss(dd.win, p), 4), "AUC": 0.5,
                    "n": len(dd), "예측승률평균": round(prior, 4), "실제승률": round(dd.win.mean(), 4)})

    metrics = pd.DataFrame(rows)[["모델", "구간", "n", "로그손실", "브라이어", "AUC", "예측승률평균", "실제승률"]]
    metrics.to_csv(R / f"s8_win_model_metrics{suffix}.csv", index=False, encoding="utf-8-sig")
    print("\n=== [승률모델] 구간별 성능 ===")
    print(metrics.to_string(index=False))

    val_ll = metrics[metrics.구간 == "val"].set_index("모델").로그손실
    best_name = val_ll.loc[list(fitted)].idxmin()
    print(f"\n[승률모델] val 로그손실 기준 선택: {best_name} ({dict(val_ll.loc[list(fitted)].round(4))})")
    best = fitted[best_name]
    p_test = best.predict_proba(test[features])[:, list(best.classes_).index(1)]

    imp_sample = test.sample(n=min(20000, len(test)), random_state=20260901)
    perm = permutation_importance(best, imp_sample[features], imp_sample.win,
                                  n_repeats=5, random_state=20260901, scoring="neg_log_loss", n_jobs=1)
    imp = pd.DataFrame({"특징": features, "중요도평균": perm.importances_mean,
                        "중요도표준편차": perm.importances_std}).sort_values("중요도평균", ascending=False)
    imp.to_csv(R / f"s8_win_model_importance{suffix}.csv", index=False, encoding="utf-8-sig")
    print(f"\n=== [승률모델] {best_name} 순열 중요도 상위 10 ===")
    print(imp.head(10).round(5).to_string(index=False))

    port = portfolio_check(pd.concat([train, val, test]), test, p_test, "p_win")
    port.to_csv(R / f"s8_win_model_portfolio_check{suffix}.csv", index=False, encoding="utf-8-sig")
    print("\n=== [승률모델] 포트폴리오 재생 대조 (test) ===")
    print(port.to_string(index=False))

    lk = lookup_table(test, p_test, "p_win")
    lk.to_csv(R / f"s8_win_model_lookup_table{suffix}.csv", encoding="utf-8-sig")
    print("\n=== [승률모델] 예측승률 10분위별 실제 성과 (test) ===")
    print(lk.to_string())

    meta = {"label": "return_pct>0", "train_end": TRAIN_END, "val_end": VAL_END,
            "features": features, "best_model": best_name,
            "n_train": len(train), "n_val": len(val), "n_test": len(test)}
    (R / f"s8_win_model_meta{suffix}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return p_test


# ─────────────────────────────────────────────────────────────
# 수익률(회귀) 모델
# ─────────────────────────────────────────────────────────────
def return_pipelines(numeric: list[str]) -> dict[str, Pipeline]:
    scaled, native = preprocessors(numeric)
    ridge = Pipeline([("pre", scaled), ("reg", Ridge(alpha=10.0))])
    gb = Pipeline([("pre", native), ("reg", HistGradientBoostingRegressor(
        max_iter=300, learning_rate=0.06, max_depth=4,
        early_stopping=True, validation_fraction=0.15, random_state=20260901))])
    return {"릿지회귀": ridge, "그래디언트부스팅": gb}


def eval_return(name: str, model: Pipeline, X: pd.DataFrame, y: pd.Series) -> dict:
    pred = model.predict(X)
    rmse = float(np.sqrt(mean_squared_error(y, pred)))
    mae = float(mean_absolute_error(y, pred))
    ss_res = float(((y - pred) ** 2).sum())
    ss_tot = float(((y - y.mean()) ** 2).sum())
    r2 = 1 - ss_res / ss_tot if ss_tot > 0 else np.nan
    corr = float(np.corrcoef(pred, y)[0, 1]) if len(y) > 1 else np.nan
    return {"모델": name, "n": len(y), "RMSE": round(rmse, 3), "MAE": round(mae, 3),
            "R2": round(r2, 4), "예측vs실제상관": round(corr, 4),
            "예측평균": round(pred.mean(), 3), "실제평균": round(y.mean(), 3)}


def run_return_model(train, val, test, features, numeric, suffix) -> np.ndarray:
    models = return_pipelines(numeric)
    fitted, rows = {}, []
    for name, pipe in models.items():
        pipe.fit(train[features], train.return_pct)
        fitted[name] = pipe
        for sn, dd in [("train", train), ("val", val), ("test", test)]:
            m = eval_return(name, pipe, dd[features], dd.return_pct)
            m["구간"] = sn
            rows.append(m)
    mean_pred = train.return_pct.mean()
    for sn, dd in [("train", train), ("val", val), ("test", test)]:
        pred = np.full(len(dd), mean_pred)
        rmse = float(np.sqrt(mean_squared_error(dd.return_pct, pred)))
        rows.append({"모델": "베이스라인(평균만)", "구간": sn, "n": len(dd), "RMSE": round(rmse, 3),
                    "MAE": round(float(mean_absolute_error(dd.return_pct, pred)), 3), "R2": 0.0,
                    "예측vs실제상관": np.nan, "예측평균": round(mean_pred, 3),
                    "실제평균": round(dd.return_pct.mean(), 3)})

    metrics = pd.DataFrame(rows)[["모델", "구간", "n", "RMSE", "MAE", "R2", "예측vs실제상관", "예측평균", "실제평균"]]
    metrics.to_csv(R / f"s8_return_model_metrics{suffix}.csv", index=False, encoding="utf-8-sig")
    print("\n=== [수익률모델] 구간별 성능 ===")
    print(metrics.to_string(index=False))

    val_rmse = metrics[metrics.구간 == "val"].set_index("모델").RMSE
    best_name = val_rmse.loc[list(fitted)].idxmin()
    print(f"\n[수익률모델] val RMSE 기준 선택: {best_name} ({dict(val_rmse.loc[list(fitted)].round(3))})")
    best = fitted[best_name]
    pred_test = best.predict(test[features])

    imp_sample = test.sample(n=min(20000, len(test)), random_state=20260901)
    perm = permutation_importance(best, imp_sample[features], imp_sample.return_pct,
                                  n_repeats=5, random_state=20260901, scoring="neg_root_mean_squared_error", n_jobs=1)
    imp = pd.DataFrame({"특징": features, "중요도평균": perm.importances_mean,
                        "중요도표준편차": perm.importances_std}).sort_values("중요도평균", ascending=False)
    imp.to_csv(R / f"s8_return_model_importance{suffix}.csv", index=False, encoding="utf-8-sig")
    print(f"\n=== [수익률모델] {best_name} 순열 중요도 상위 10 ===")
    print(imp.head(10).round(5).to_string(index=False))

    port = portfolio_check(pd.concat([train, val, test]), test, pred_test, "p_return")
    port.to_csv(R / f"s8_return_model_portfolio_check{suffix}.csv", index=False, encoding="utf-8-sig")
    print("\n=== [수익률모델] 포트폴리오 재생 대조 (test) ===")
    print(port.to_string(index=False))

    lk = lookup_table(test, pred_test, "p_return")
    lk.to_csv(R / f"s8_return_model_lookup_table{suffix}.csv", encoding="utf-8-sig")
    print("\n=== [수익률모델] 예측수익률 10분위별 실제 성과 (test) ===")
    print(lk.to_string())

    meta = {"label": "return_pct", "train_end": TRAIN_END, "val_end": VAL_END,
            "features": features, "best_model": best_name,
            "n_train": len(train), "n_val": len(val), "n_test": len(test)}
    (R / f"s8_return_model_meta{suffix}.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return pred_test


# ─────────────────────────────────────────────────────────────
# 공용 — 포트폴리오 대조·조회표
# ─────────────────────────────────────────────────────────────
def portfolio_check(full: pd.DataFrame, test: pd.DataFrame, pred_test: np.ndarray, col: str) -> pd.DataFrame:
    """예측값 랭킹이 이미 검증된 ATR%·자연강도 랭킹보다 CAGR로 나은지 확인."""
    full = full.copy()
    full[col] = np.nan
    full.loc[test.index, col] = pred_test
    rows = []
    a, b = "2022-01-01", "2026-08-10"
    w = full[(full.entry_date >= a) & (full.entry_date <= b)].copy()
    for name, score in [("현행 자연강도", w.selection_score),
                        ("ATR%순(이미 검증됨)", day_rank(w, "atr_pct")),
                        (f"모델 {col}순", w[col].fillna(w[col].min() - 1 if w[col].notna().any() else -1))]:
        s = w.assign(selection_score=score)
        r = fast_sim(s, 10, .10, "score_desc")
        rows.append({"기간": "2022-2026(모델 test)", "랭킹규칙": name, "CAGR": round(r["cagr_pct"], 2),
                    "MDD": round(r["max_dd_pct"], 1), "체결": r["accepted"]})
    return pd.DataFrame(rows)


def lookup_table(test: pd.DataFrame, pred: np.ndarray, col: str) -> pd.DataFrame:
    t = test.copy()
    t[col] = pred
    t["bucket"] = pd.qcut(t[col], 10, labels=False, duplicates="drop")
    return t.groupby("bucket").agg(
        예측값평균=(col, "mean"), 실제승률=("return_pct", lambda s: (s > 0).mean()),
        실제평균수익률=("return_pct", "mean"), 실제target비율=("exit_reason", lambda s: (s == "target").mean()),
        실제stop비율=("exit_reason", lambda s: (s == "stop").mean()), 표본수=(col, "size")).round(4)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--only", choices=["win", "return", "both"], default="both")
    args = p.parse_args()

    d = load()
    train, val, test = split(d)
    features, numeric = FEATURES, NUMERIC + BOOLEAN
    print(f"train {len(train):,} · val {len(val):,} · test {len(test):,}")
    print(f"train 승률(기저): {train.win.mean():.4f} · train 평균수익률: {train.return_pct.mean():.4f}%")

    if args.only in ("win", "both"):
        run_win_model(train, val, test, features, numeric, "")
    if args.only in ("return", "both"):
        run_return_model(train, val, test, features, numeric, "")


if __name__ == "__main__":
    main()
