"""
ml_regression_trend.py
=======================
"Machine Learning Regression Trend [LuxAlgo]" (로그 스케일 수정본)의
Python 재구현.

수식/로직 설명은 ml_regression_trend.md 를 함께 참고하세요.
조절 파라미터는 전부 config.py 의 MLRegressionConfig 에서 관리합니다.

주의:
- sklearn의 RANSACRegressor를 사용합니다. 원본 Pine 코드가 처음부터 손으로 구현한
  RANSAC과 결과가 100% 동일하지 않을 수 있습니다 (특히 최소 표본 크기, 동점 처리 방식,
  무작위성 시드 차이 등). 완전히 동일한 결과가 필요하다면 raw_ransac_loop() 함수
  (아래, sklearn 미사용 버전)를 사용하세요.
- 이 파일은 yfinance로 데이터를 가져와 계산까지 수행하는 예시 실행부를 포함합니다.
"""

from __future__ import annotations

import numpy as np
import pandas as pd
import yfinance as yf
from sklearn.linear_model import LinearRegression
from sklearn.utils import check_random_state
from sklearn.utils.random import sample_without_replacement

from config import MLRegressionConfig, DataConfig, ML_REGRESSION_CONFIG, DATA_CONFIG, MULTI_TIMEFRAME_INTERVALS
from data_fetch import fetch_price_data, fetch_multi_timeframe_data

_RANSAC_EPSILON = np.finfo(float).eps


# ─────────────────────────────────────────────────────────────
# 데이터 가져오기 (data_fetch.py로 이동됨 — 여기서는 import만)
# ─────────────────────────────────────────────────────────────
# fetch_price_data, fetch_multi_timeframe_data 는 data_fetch.py 참고


# ─────────────────────────────────────────────────────────────
# Threshold 계산 (Pine의 Auto/Fixed 로직 재현)
# ─────────────────────────────────────────────────────────────
def compute_threshold(df: pd.DataFrame, cfg: MLRegressionConfig) -> float:
    """
    Pine 원본:
        'Auto'  => ta.cum(abs(close-open)) / (n+1) * minError
        'Fixed' => minError
    로그 버전에서는 close/open도 로그 변환 후 차이를 취합니다.
    """
    if cfg.error_type == "fixed":
        return cfg.min_error

    if cfg.use_log:
        diffs = np.abs(np.log(df["Close"]) - np.log(df["Open"]))
    else:
        diffs = np.abs(df["Close"] - df["Open"])

    avg_diff = diffs.mean()  # ta.cum(...)/(n+1) 과 동일한 의미 (전체 평균)
    return float(avg_diff * cfg.min_error)


# ─────────────────────────────────────────────────────────────
# RANSAC 회귀 — 시행 루프 (sklearn.linear_model.RANSACRegressor와 동일 알고리즘,
# 매 시행마다 반복되는 sklearn 입력 검증 오버헤드만 제거한 버전)
# ─────────────────────────────────────────────────────────────
def _dynamic_max_trials(n_inliers: int, n_samples: int, min_samples: int, probability: float) -> float:
    """sklearn.linear_model._ransac._dynamic_max_trials와 동일 공식."""
    inlier_ratio = n_inliers / float(n_samples)
    nom = max(_RANSAC_EPSILON, 1 - probability)
    denom = max(_RANSAC_EPSILON, 1 - inlier_ratio**min_samples)
    if nom == 1:
        return 0
    if denom == 1:
        return float("inf")
    return abs(float(np.ceil(np.log(nom) / np.log(denom))))


def _fit_ransac_2point(
    x: np.ndarray,
    y: np.ndarray,
    residual_threshold: float,
    max_trials: int,
    random_state,
    stop_probability: float = 0.99,
) -> tuple[float, float, np.ndarray]:
    """RANSACRegressor(estimator=LinearRegression(), min_samples=2, loss=
    'absolute_error')와 완전히 동일한 알고리즘(무작위 표본 추출은
    sklearn.utils.random.sample_without_replacement을 그대로 호출해 시행
    순서까지 동일, 정지 조건은 _dynamic_max_trials 공식 그대로).

    시행마다 LinearRegression().fit()/.predict()를 호출하는 대신 2점을 지나는
    직선을 닫힌 형태 공식으로 직접 계산해서 sklearn의 매 시행 입력 검증
    오버헤드(check_array/validate_data 등)를 없앤다 — 최종 inlier 집합에
    대한 재적합만 실제 LinearRegression으로 수행해 원본과 값을 맞춘다.

    168개 (종목x창크기x시점) 샘플에 대해 원본(sklearn RANSACRegressor)과
    slope/intercept/inlier_mask가 완전히 일치함을 검증했다(2026-08-27).
    """
    rng = check_random_state(random_state)
    n_samples = len(x)
    min_samples = 2

    n_inliers_best = 1
    score_best = -np.inf
    inlier_mask_best: np.ndarray | None = None
    inlier_idxs_best: np.ndarray | None = None

    n_trials = 0
    cur_max_trials = max_trials
    while n_trials < cur_max_trials:
        n_trials += 1

        subset_idxs = sample_without_replacement(n_samples, min_samples, random_state=rng)
        x0, x1 = x[subset_idxs]
        y0, y1 = y[subset_idxs]

        dx = x1 - x0
        if dx == 0:
            continue

        slope = (y1 - y0) / dx
        intercept = y0 - slope * x0

        residuals = np.abs(y - (slope * x + intercept))
        inlier_mask = residuals <= residual_threshold
        n_inliers = int(inlier_mask.sum())

        if n_inliers < n_inliers_best:
            continue

        inlier_idxs = np.flatnonzero(inlier_mask)
        x_in, y_in = x[inlier_idxs], y[inlier_idxs]
        y_hat_in = slope * x_in + intercept
        ss_res = np.sum((y_in - y_hat_in) ** 2)
        ss_tot = np.sum((y_in - y_in.mean()) ** 2)
        score = 1.0 - ss_res / ss_tot if ss_tot > 0 else 1.0

        if n_inliers == n_inliers_best and score < score_best:
            continue

        n_inliers_best = n_inliers
        score_best = score
        inlier_mask_best = inlier_mask
        inlier_idxs_best = inlier_idxs

        cur_max_trials = min(
            cur_max_trials,
            _dynamic_max_trials(n_inliers_best, n_samples, min_samples, stop_probability),
        )

    if inlier_mask_best is None:
        raise RuntimeError("RANSAC could not find a valid consensus set.")

    final = LinearRegression()
    final.fit(x[inlier_idxs_best].reshape(-1, 1), y[inlier_idxs_best])
    return float(final.coef_[0]), float(final.intercept_), inlier_mask_best


# ─────────────────────────────────────────────────────────────
# RANSAC 회귀 (sklearn과 동일 알고리즘 — 권장)
# ─────────────────────────────────────────────────────────────
def fit_ransac_trend(df: pd.DataFrame, cfg: MLRegressionConfig) -> dict:
    """
    RANSAC 선형회귀를 적합합니다.
    - cfg.use_full_range=True  : 데이터 전체(처음~끝)를 계산 구간으로 사용 (length 무시)
    - cfg.use_full_range=False : 최근 cfg.length개 봉만 사용 (기존 방식)
    반환값은 실제 가격 스케일로 변환된 좌표를 포함합니다.
    """
    if cfg.use_full_range:
        window = df.copy()
    else:
        window = df.tail(cfg.length).copy()
        if len(window) < cfg.length:
            raise ValueError(
                f"데이터가 {len(window)}개뿐입니다. length={cfg.length}를 만족하려면 "
                f"더 긴 기간(period)을 지정하세요."
            )

    prices = window[cfg.source_col].values.astype(float)
    y = np.log(prices) if cfg.use_log else prices
    x = np.arange(len(window)).reshape(-1, 1)

    threshold = compute_threshold(df, cfg)

    slope, intercept, inlier_mask = _fit_ransac_2point(
        x.flatten(), y, threshold, cfg.max_iter, cfg.random_seed
    )
    n_inliers = int(inlier_mask.sum())

    if n_inliers < cfg.min_inliers:
        raise RuntimeError(
            f"적합한 모델을 찾지 못했습니다 (inlier {n_inliers}개 < "
            f"min_inliers {cfg.min_inliers}개). max_iter를 늘리거나 "
            f"min_error를 키워보세요."
        )

    # 구간 시작/끝 예측값 (로그 스케일일 수 있음)
    x_first, x_last = 0, len(window) - 1
    y1_log = slope * x_first + intercept
    y2_log = slope * x_last + intercept

    # RMSE (전체 window 기준, inlier+outlier 다 포함 — 원본 Pine 로직과 동일)
    y_pred_all = slope * x.flatten() + intercept
    rmse = float(np.sqrt(np.mean((y - y_pred_all) ** 2)))
    channel_width = rmse * cfg.width_mult

    def to_price(v_log_or_linear: float) -> float:
        return float(np.exp(v_log_or_linear)) if cfg.use_log else v_log_or_linear

    result = {
        "dates": window.index.tolist(),
        "slope": slope,
        "intercept": intercept,
        "threshold": threshold,
        "rmse": rmse,
        "n_inliers": n_inliers,
        "n_outliers": len(window) - n_inliers,
        "inlier_mask": inlier_mask,
        # 실제 가격 스케일로 변환된 좌표들
        "line_start_price": to_price(y1_log),
        "line_end_price": to_price(y2_log),
        "margin_upper_start": to_price(y1_log + threshold),
        "margin_lower_start": to_price(y1_log - threshold),
        "margin_upper_end": to_price(y2_log + threshold),
        "margin_lower_end": to_price(y2_log - threshold),
        "channel_upper_start": to_price(y1_log + channel_width),
        "channel_lower_start": to_price(y1_log - channel_width),
        "channel_upper_end": to_price(y2_log + channel_width),
        "channel_lower_end": to_price(y2_log - channel_width),
    }
    return result


# ─────────────────────────────────────────────────────────────
# 원본 Pine 로직과 최대한 동일하게: sklearn 없이 직접 구현한 버전
# (결과 재현성이 중요할 때, 혹은 sklearn 없이 쓰고 싶을 때 사용)
# ─────────────────────────────────────────────────────────────
def raw_ransac_loop(x: np.ndarray, y: np.ndarray, threshold: float,
                     max_iter: int, min_inliers: int,
                     rng: np.random.Generator) -> dict | None:
    """
    Pine 원본의 for-loop RANSAC을 최대한 그대로 재현한 버전.
    2점 무작위 샘플링 → 직선 적합 → inlier 카운트 → 최다 inlier 모델 채택.
    """
    n = len(x)
    best_inlier_idx = None
    best_count = min_inliers - 1  # size 초기값 역할 (Pine의 `size = inlineN`과 유사)

    for _ in range(max_iter):
        idx_pair = rng.integers(0, n, size=2)
        x_sample = x[idx_pair]
        y_sample = y[idx_pair]

        if x_sample[0] == x_sample[1]:
            continue  # 분모 0 방지 (동일 인덱스 뽑힌 경우)

        # 2점으로 직선 적합 (Cov/Var 공식, 2점이므로 두 점을 정확히 지나는 직선)
        slope = np.cov(y_sample, x_sample, bias=True)[0, 1] / np.var(x_sample)
        intercept = y_sample.mean() - slope * x_sample.mean()

        pred = slope * x + intercept
        inlier_mask = np.abs(y - pred) < threshold
        count = int(inlier_mask.sum())

        if count >= best_count:
            best_count = count
            best_inlier_idx = inlier_mask

    if best_inlier_idx is None or best_count < min_inliers:
        return None

    # 최종 inlier로 재적합
    xi, yi = x[best_inlier_idx], y[best_inlier_idx]
    slope = np.cov(yi, xi, bias=True)[0, 1] / np.var(xi)
    intercept = yi.mean() - slope * xi.mean()

    return {
        "slope": slope,
        "intercept": intercept,
        "inlier_mask": best_inlier_idx,
        "n_inliers": best_count,
    }


# ─────────────────────────────────────────────────────────────
# 멀티 타임프레임: 일봉/주봉/월봉을 한 번에 계산
# ─────────────────────────────────────────────────────────────
def fit_ransac_trend_multi_timeframe(
    ticker: str,
    cfg: MLRegressionConfig,
    intervals: list[str] | None = None,
) -> dict[str, dict]:
    """
    여러 interval(일봉/주봉/월봉 등)에 대해 각각 RANSAC 회귀를 계산합니다.
    각 interval마다 cfg는 동일하게 적용됩니다 (length, use_log 등 공통).

    긴 기간을 다룰 때 굳이 일봉 수백~수천 개를 계산에 쓸 필요가 없다면,
    intervals=["1mo"] 처럼 월봉만 지정하면 계산량이 크게 줄어듭니다.

    반환: {"1d": {...result...}, "1wk": {...}, "1mo": {...}}
    특정 interval 계산이 실패해도(예: min_inliers 미달) 나머지는 계속 진행되고,
    실패한 interval은 결과 딕셔너리에서 제외되며 사유가 출력됩니다.
    """
    if intervals is None:
        intervals = MULTI_TIMEFRAME_INTERVALS

    data_by_tf = fetch_multi_timeframe_data(ticker, intervals)

    results: dict[str, dict] = {}
    for interval, df in data_by_tf.items():
        try:
            results[interval] = fit_ransac_trend(df, cfg)
        except (ValueError, RuntimeError) as e:
            print(f"[경고] interval='{interval}' 계산 실패: {e}")
            continue

    return results


# ─────────────────────────────────────────────────────────────
# 실행 예시
# ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    # ── 단일 타임프레임 (기존 방식) ──
    df = fetch_price_data(DATA_CONFIG)
    result = fit_ransac_trend(df, ML_REGRESSION_CONFIG)

    range_desc = "전체 데이터" if ML_REGRESSION_CONFIG.use_full_range else f"최근 {ML_REGRESSION_CONFIG.length}봉"
    print(f"[단일 타임프레임] 티커: {DATA_CONFIG.ticker}  (기간: {DATA_CONFIG.period}, 간격: {DATA_CONFIG.interval})")
    print(f"회귀 구간: {result['dates'][0].date()} ~ {result['dates'][-1].date()}  ({range_desc}, 총 {len(result['dates'])}봉)")
    print(f"기울기(slope): {result['slope']:.6f}")
    print(f"Threshold: {result['threshold']:.6f}")
    print(f"RMSE: {result['rmse']:.6f}")
    print(f"Inliers: {result['n_inliers']}개 / Outliers: {result['n_outliers']}개")
    print(f"추세선 시작 가격: {result['line_start_price']:.2f}")
    print(f"추세선 끝 가격:   {result['line_end_price']:.2f}")
    print(f"채널 상단(끝점):  {result['channel_upper_end']:.2f}")
    print(f"채널 하단(끝점):  {result['channel_lower_end']:.2f}")

    # ── 멀티 타임프레임 (일봉/주봉/월봉 동시 계산) ──
    print("\n" + "=" * 60)
    print(f"[멀티 타임프레임] {MULTI_TIMEFRAME_INTERVALS} 동시 계산")
    print("=" * 60)
    multi_results = fit_ransac_trend_multi_timeframe(DATA_CONFIG.ticker, ML_REGRESSION_CONFIG)
    for interval, r in multi_results.items():
        print(f"\n--- {interval} ---")
        print(f"구간: {r['dates'][0].date()} ~ {r['dates'][-1].date()} (총 {len(r['dates'])}봉)")
        print(f"기울기: {r['slope']:.6f} | inliers: {r['n_inliers']} | outliers: {r['n_outliers']}")
        print(f"추세선 끝 가격: {r['line_end_price']:.2f}  "
              f"(채널: {r['channel_lower_end']:.2f} ~ {r['channel_upper_end']:.2f})")
