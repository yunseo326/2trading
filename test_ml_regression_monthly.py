"""
test_ml_regression_monthly.py
===============================
테스트용 단독 스크립트.

요구사항:
1. ML Regression Trend(RANSAC)를 "월봉"만으로 계산 (멀티 타임프레임 계산 없음)
2. 기간은 5~10년 (config.py의 TIMEFRAME_PERIOD_MAP처럼 'max'를 쓰지 않고,
   직접 연 단위로 자를 수 있게 함)
3. 회색 채널(마진) 폭을 RMSE 기반 자동 계산이 아니라, "가격 대비 ±N%" 고정 폭으로
   지정하고, 그 채널 밖에 있는 점을 outlier로 표시

기존 config.py / data_fetch.py / ml_regression_trend.py는 건드리지 않고,
이 파일 안에서만 별도 설정을 씁니다.
"""

from __future__ import annotations

from dataclasses import replace

import numpy as np
import pandas as pd

from config import ML_REGRESSION_CONFIG, DATA_CONFIG
from data_fetch import fetch_price_data


# ─────────────────────────────────────────────────────────────
# 이 테스트 스크립트 전용 설정 (여기 숫자만 바꾸면 됩니다)
# ─────────────────────────────────────────────────────────────
YEARS = 7                  # 5~10 사이로 원하는 값 지정 (5, 7, 10 등)
CHANNEL_PCT = 0.10         # 채널(회색 영역) 폭 = 추세선 값 대비 ±10%
                            # 즉 이 범위 밖에 있는 점이 outlier로 표시됩니다.

TEST_DATA_CONFIG = replace(
    DATA_CONFIG,
    interval="1mo",
    period=f"{YEARS}y",    # 예: "7y" → yfinance가 최근 7년치 월봉을 반환
)

TEST_ML_CONFIG = replace(
    ML_REGRESSION_CONFIG,
    use_full_range=True,   # length 무시, 받아온 기간 전체(5~10년치 월봉)를 다 사용
)


# ─────────────────────────────────────────────────────────────
# 퍼센트 기반 채널로 outlier 판정
# ─────────────────────────────────────────────────────────────
def fit_ransac_trend_pct_channel(df: pd.DataFrame, cfg, channel_pct: float) -> dict:
    """
    fit_ransac_trend()과 유사하지만, 채널(마진) 폭을 RMSE 기반이 아니라
    "추세선 값 대비 ±channel_pct" 고정 비율로 계산합니다.

    RANSAC 자체의 inlier/outlier(빨간 점 vs 파란 점, threshold 기준)는 원본 로직
    그대로 유지하고, 여기서는 그와 별개로 "퍼센트 채널 밖에 있는지"를 새로운
    기준으로 다시 판정해서 outlier_pct_mask로 추가 제공합니다.

    반환 딕셔너리에 추가되는 키:
        - channel_pct           : 사용한 퍼센트 (예: 0.10)
        - outlier_pct_mask      : 퍼센트 채널을 벗어난 점들의 bool mask
        - n_outliers_pct        : 퍼센트 채널 밖 점 개수
        - channel_pct_upper_*   : 퍼센트 채널 상단 좌표 (시작/끝)
        - channel_pct_lower_*   : 퍼센트 채널 하단 좌표 (시작/끝)
    """
    from sklearn.linear_model import RANSACRegressor, LinearRegression

    window = df.copy() if cfg.use_full_range else df.tail(cfg.length).copy()
    if len(window) < 5:
        raise ValueError(f"데이터가 {len(window)}개뿐입니다. 기간을 늘려주세요.")

    prices = window[cfg.source_col].values.astype(float)
    y = np.log(prices) if cfg.use_log else prices
    x = np.arange(len(window)).reshape(-1, 1)

    # threshold는 기존 로직 그대로 (RANSAC 내부 inlier/outlier 판정용)
    if cfg.error_type == "fixed":
        threshold = cfg.min_error
    else:
        if cfg.use_log:
            diffs = np.abs(np.log(df["Close"]) - np.log(df["Open"]))
        else:
            diffs = np.abs(df["Close"] - df["Open"])
        threshold = float(diffs.mean() * cfg.min_error)

    ransac = RANSACRegressor(
        estimator=LinearRegression(),
        residual_threshold=threshold,
        max_trials=cfg.max_iter,
        random_state=cfg.random_seed,
    )
    ransac.fit(x, y)

    inlier_mask = ransac.inlier_mask_
    n_inliers = int(inlier_mask.sum())
    if n_inliers < cfg.min_inliers:
        raise RuntimeError(
            f"적합한 모델을 찾지 못했습니다 (inlier {n_inliers}개 < "
            f"min_inliers {cfg.min_inliers}개)."
        )

    slope = float(ransac.estimator_.coef_[0])
    intercept = float(ransac.estimator_.intercept_)

    x_first, x_last = 0, len(window) - 1
    y1_log = slope * x_first + intercept
    y2_log = slope * x_last + intercept

    def to_price(v):
        return float(np.exp(v)) if cfg.use_log else float(v)

    # ── 퍼센트 채널로 outlier 재판정 ──
    # 각 시점 x_i에서의 추세선 예측값(가격 스케일)을 구하고,
    # 실제 가격이 [예측값*(1-pct), 예측값*(1+pct)] 범위를 벗어나면 outlier로 표시.
    y_pred_log = slope * x.flatten() + intercept
    y_pred_price = np.exp(y_pred_log) if cfg.use_log else y_pred_log
    actual_price = prices  # 항상 실제 가격(원래 스케일)과 비교

    upper_bound = y_pred_price * (1 + channel_pct)
    lower_bound = y_pred_price * (1 - channel_pct)
    outlier_pct_mask = (actual_price > upper_bound) | (actual_price < lower_bound)

    result = {
        "dates": window.index.tolist(),
        "slope": slope,
        "intercept": intercept,
        "threshold": threshold,
        "n_inliers": n_inliers,
        "n_outliers": len(window) - n_inliers,
        "inlier_mask": inlier_mask,
        "line_start_price": to_price(y1_log),
        "line_end_price": to_price(y2_log),
        # ── 퍼센트 채널 관련 ──
        "channel_pct": channel_pct,
        "outlier_pct_mask": outlier_pct_mask,
        "n_outliers_pct": int(outlier_pct_mask.sum()),
        "channel_pct_upper_start": float(y_pred_price[0] * (1 + channel_pct)),
        "channel_pct_lower_start": float(y_pred_price[0] * (1 - channel_pct)),
        "channel_pct_upper_end": float(y_pred_price[-1] * (1 + channel_pct)),
        "channel_pct_lower_end": float(y_pred_price[-1] * (1 - channel_pct)),
        "predicted_price": y_pred_price,   # 각 시점별 추세선 예측 가격 (배열)
        "actual_price": actual_price,      # 각 시점별 실제 가격 (배열)
    }
    return result


# ─────────────────────────────────────────────────────────────
# 실행
# ─────────────────────────────────────────────────────────────
if __name__ == "__main__":
    df = fetch_price_data(TEST_DATA_CONFIG)
    result = fit_ransac_trend_pct_channel(df, TEST_ML_CONFIG, CHANNEL_PCT)

    print(f"[테스트: 월봉 {YEARS}년 / 채널 ±{CHANNEL_PCT*100:.0f}%] 티커: {TEST_DATA_CONFIG.ticker}")
    print(f"interval: {TEST_DATA_CONFIG.interval} | period: {TEST_DATA_CONFIG.period}")
    print(f"회귀 구간: {result['dates'][0].date()} ~ {result['dates'][-1].date()} "
          f"(총 {len(result['dates'])}개월)")
    print(f"기울기(slope): {result['slope']:.6f}")
    print(f"RANSAC threshold: {result['threshold']:.6f}")
    print(f"RANSAC 기준 inliers/outliers: {result['n_inliers']} / {result['n_outliers']}")
    print()
    print(f"[퍼센트 채널(±{CHANNEL_PCT*100:.0f}%) 기준]")
    print(f"채널 밖 outlier 개수: {result['n_outliers_pct']}개 / 총 {len(result['dates'])}개월")
    print(f"추세선 시작 가격: {result['line_start_price']:.2f}")
    print(f"추세선 끝 가격:   {result['line_end_price']:.2f}")
    print(f"채널 상단(끝점):  {result['channel_pct_upper_end']:.2f}")
    print(f"채널 하단(끝점):  {result['channel_pct_lower_end']:.2f}")

    # 어떤 날짜들이 outlier로 잡혔는지 출력
    dates = result["dates"]
    mask = result["outlier_pct_mask"]
    outlier_dates = [d.date() for d, m in zip(dates, mask) if m]
    print(f"\nOutlier로 표시된 월 ({len(outlier_dates)}개):")
    for d in outlier_dates:
        print(f"  - {d}")
