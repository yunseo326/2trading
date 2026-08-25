# Machine Learning Regression Trend (RANSAC, 로그 스케일) — 수식 정리

원본: LuxAlgo "Machine Learning Regression Trend" (Pine v5) → 로그 스케일 수정본을 기준으로 정리.
이 문서는 Python(`ml_regression_trend.py`)으로 옮길 때 참조하기 위한 수식/로직 명세입니다.

> **주의**: 아래 수식은 Pine Script 코드를 읽고 정리한 것이며, 제가 Pine Script 컴파일러로
> 직접 실행·검증한 것은 아닙니다. Python 구현 결과와 실제 TradingView 인디케이터 결과가
> 완전히 일치하는지는 같은 종목·기간으로 직접 비교해보시는 걸 권합니다.

---

## 1. 입력 데이터 전처리

```
y_i = log(price_i)          (use_log=True인 경우)
y_i = price_i                (use_log=False인 경우)
x_i = bar_index_i             (정수 인덱스, 0, 1, 2, ...)
```

최근 `length`개 봉만 사용합니다. 즉 전체 데이터가 N개라면, 마지막 `length`개
`(x_i, y_i)` 쌍만 회귀 대상입니다.

---

## 2. Threshold(허용오차) 계산

두 가지 모드:

**Auto 모드** (원본 가격 기준 봉당 평균 변동폭에 배율을 곱함):

```
threshold = mean(|log(close_i) - log(open_i)|  for i in 전체 히스토리) × min_error
```

- 로그 버전에서는 `close`, `open`도 로그 변환 후 차이를 구합니다.
- 원본(선형) 버전에서는 그냥 `|close_i - open_i|`의 평균입니다.
- 이 평균은 **회귀 계산 구간(length)이 아니라 전체 로드된 히스토리 기준**입니다.
  이는 원본 Pine 코드의 `ta.cum(...)/(n+1)` 로직을 그대로 따른 것입니다.

**Fixed 모드**:

```
threshold = min_error   (사용자가 직접 지정한 절대값)
```

---

## 3. RANSAC 반복

`max_iter`번 반복하면서 아래를 수행:

1. `x, y` 중 무작위로 2개 점 `(x1,y1), (x2,y2)`을 뽑는다.
2. 이 2점을 지나는 직선의 기울기/절편을 최소제곱법으로 구한다 (2점이므로 사실상
   두 점을 정확히 지나는 직선):

```
slope     = Cov(y, x) / Var(x)
intercept = mean(y) - slope × mean(x)
```

   (2점만 있을 때 이 공식은 두 점을 지나는 직선의 기울기·절편과 수학적으로 동일합니다.)

3. 이 직선으로 **전체 length 구간의 모든 점**에 대해 예측값을 계산하고,
   실제값과의 차이가 threshold 미만인 점들을 inlier로 센다:

```
inlier_i = |y_i − (slope × x_i + intercept)| < threshold
```

4. 이번 반복에서 얻은 inlier 개수가 지금까지의 최댓값 이상이면, 이 inlier 집합으로
   **다시 한 번** 최소제곱 회귀를 적합해서 최종 후보 모델로 저장한다.

5. `max_iter`번 반복 후, inlier 수가 가장 많았던 모델을 최종 모델로 채택한다.
   (단, 그 inlier 수가 `min_inliers` 미만이면 "적합한 모델을 찾지 못함" 처리)

> Python 구현 시 이 전체 과정은 `sklearn.linear_model.RANSACRegressor`가
> 대신해줍니다 (아래 4번 참고). 직접 반복문을 짤 필요는 없습니다만, 원본 로직과
> 1:1로 정확히 맞추고 싶다면 sklearn 파라미터를 다음처럼 매핑하시면 됩니다:
>
> | Pine 변수 | sklearn RANSACRegressor 파라미터 |
> |---|---|
> | `threshold` | `residual_threshold` |
> | `maxIter` | `max_trials` |
> | `inlineN` (최소 inlier 수) | 직접 검증 로직 필요 (sklearn엔 정확히 동일한 파라미터 없음. `stop_probability`, `stop_n_inliers`로 근사 가능) |

---

## 4. 최종 모델 산출물

```
y1_log = slope × x_first + intercept    (구간 시작점 예측값, 로그 스케일)
y2_log = slope × x_last  + intercept    (구간 끝점 예측값, 로그 스케일)

# 로그 버전이면 반드시 지수화해서 실제 가격으로 되돌림
y1 = exp(y1_log)
y2 = exp(y2_log)
```

## 5. 채널(오차 마진) 계산

```
RMSE = sqrt( mean( (y_i − predicted_i)^2 )  for 전체 length 구간의 모든 점 )
channel_width = RMSE × width_mult
```

- **Margin(허용오차 표시용, 좁음)**: `y1_log ± threshold`, `y2_log ± threshold`
- **Channel(전체 산포 표시용, 보통 더 넓음)**: `y1_log ± channel_width`, `y2_log ± channel_width`

로그 버전에서 상하단 라인을 그릴 때는 반드시:

```
upper = exp(y_log + width)     # (exp(y_log) + width 가 아님! 순서 주의)
lower = exp(y_log - width)
```

---

## 6. 파라미터 요약 (config.py의 `MLRegressionConfig`와 대응)

| 수식 기호 | config.py 필드 | Pine 원본 |
|---|---|---|
| length | `length` | `length` |
| width_mult | `width_mult` | `widthMult` |
| use_log | `use_log` | (로그 버전 수정 시 추가된 옵션) |
| min_inliers | `min_inliers` | `inlineN` |
| threshold 모드 | `error_type` | `errorType` |
| min_error | `min_error` | `minError` |
| max_iter | `max_iter` | `maxIter` |

---

## 7. 알려진 한계 (앞선 대화에서 논의된 내용 정리)

- 이 모델은 **직선 하나만** 적합시킵니다. W/U/N 자형처럼 방향 전환이 있는 구간에서는
  직선이 잘 맞지 않고, 채널 폭이 비정상적으로 넓어지거나 편향된 결과가 나올 수 있습니다.
- `length`를 너무 길게 잡으면 여러 추세 국면이 섞여 결과 신뢰도가 떨어집니다.
- Auto threshold는 전체 히스토리 평균 변동성을 쓰므로, 최근 구간(length)의 변동성과
  괴리가 있을 수 있습니다. 필요시 Fixed 모드로 직접 값을 지정하는 게 나을 수 있습니다.
