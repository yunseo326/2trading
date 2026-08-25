# Trendlines with Breaks — 수식 정리

원본: LuxAlgo "Trendlines with Breaks" (Pine v5)

> **주의**: 아래 수식은 Pine Script 코드를 읽고 정리한 것이며, 제가 직접 실행·검증한 것은
> 아닙니다. Python 구현 결과와 실제 TradingView 결과를 같은 종목·기간으로 비교해보시길
> 권합니다.

---

## 1. 스윙(피벗) 포인트 감지

`length`개 봉을 좌우로 살펴서, 가운데 봉이 그 구간에서 가장 높으면 pivot high,
가장 낮으면 pivot low로 확정합니다.

```
ph_t = high_t   if high_t == max(high_{t-length : t+length})  else None
pl_t = low_t    if low_t  == min(low_{t-length : t+length})   else None
```

- 이 판정은 **좌우 대칭 확인이 필요**하므로, 시점 `t`의 피벗 여부는 `t+length` 시점이
  되어야 확정됩니다. 즉 실시간 계산에서는 `length`봉만큼의 지연(lag)이 발생합니다.
- Python(pandas)에서는 `rolling window의 중앙 위치가 최댓값/최솟값인지`로 벡터화해서
  구현 가능합니다 (`trendlines_with_breaks.py`의 `find_pivots()` 참고).

---

## 2. 기울기(slope) 계산 — 3가지 방식 중 선택

**ATR 방식**:
```
slope = ATR(length) / length × mult
```

**Stdev 방식**:
```
slope = Stdev(close, length) / length × mult
```

**Linreg 방식** (선형회귀 기울기 공식):
```
slope = |SMA(close × n, length) − SMA(close, length) × SMA(n, length)| / Var(n, length) / 2 × mult
```
여기서 `n`은 bar_index. 이 식은 `Cov(close, n) / Var(n)` 형태의 표준 회귀 기울기
공식과 구조적으로 동일합니다 (절댓값과 `/2`가 붙어있다는 점만 원본과 다름 —
원본 Pine 코드 그대로 옮긴 것이며, 이 `/2`의 정확한 의도는 LuxAlgo 원저자만 알 것 같습니다).

---

## 3. 추세선 갱신 (재귀적 직선)

새 피벗이 나올 때마다 그 지점 가격으로 라인을 리셋하고, 그 시점의 기울기를 고정합니다.
피벗이 없는 봉에서는 고정된 기울기만큼 매 봉 이동시킵니다.

```
상단선(upper):
  if 새 pivot high 발생:
      slope_ph := 그 시점의 slope
      upper    := ph (그 피벗 가격)
  else:
      upper := upper_이전값 − slope_ph      # 매 봉마다 slope_ph만큼 하락

하단선(lower):
  if 새 pivot low 발생:
      slope_pl := 그 시점의 slope
      lower    := pl (그 피벗 가격)
  else:
      lower := lower_이전값 + slope_pl      # 매 봉마다 slope_pl만큼 상승
```

이건 "마지막 피벗 지점에서 시작해서, 그때 고정된 기울기로 매 봉 이동하는" 재귀적
직선입니다. 순차적으로(시간 순서대로) 계산해야 하며, 벡터 연산으로 한 번에 계산하기
어렵습니다 — Python 구현에서도 for 루프로 순회합니다.

---

## 4. 실시간(non-backpaint) 값 환산

`upper`/`lower`는 피벗이 확정된 시점(과거) 기준으로 그려지므로, 이를 현재 시점
기준으로 환산하려면:

```
실시간 상단선 값 = upper − slope_ph × length
실시간 하단선 값 = lower + slope_pl × length
```

`length`만큼 시간을 "앞으로 당겨서" 실시간 신호로 쓸 수 있게 만든 것입니다.

---

## 5. 돌파(breakout) 판정

```
upos_t = 0                                          if 새 pivot high 발생
       = 1                                          if close_t > 실시간 상단선 값
       = upos_{t-1}                                 그 외

dnos_t = 0                                          if 새 pivot low 발생
       = 1                                          if close_t < 실시간 하단선 값
       = dnos_{t-1}                                 그 외
```

`upos`가 0→1로 바뀌는 순간이 "상단 돌파(상승 브레이크아웃)",
`dnos`가 0→1로 바뀌는 순간이 "하단 돌파(하락 브레이크아웃)"입니다.

---

## 6. Backpaint 옵션

- `backpaint=True`: 라인/돌파 표시를 피벗이 실제로 확정된 과거 시점에 그림
  (시각적으로 정확하지만 실시간 신호 아님)
- `backpaint=False`: 라인을 현재 봉 기준으로 당겨서 그림 (실시간 신호용,
  4번의 환산식과 동일한 로직)

---

## 7. 파라미터 요약 (config.py의 `TrendlinesConfig`와 대응)

| 수식 기호 | config.py 필드 | Pine 원본 |
|---|---|---|
| length | `length` | `length` |
| mult | `mult` | `mult` |
| slope 계산 방식 | `calc_method` | `calcMethod` |
| backpaint | `backpaint` | `backpaint` |

---

## 8. 알려진 한계

- W/U/N 자형처럼 방향이 여러 번 바뀌는 구간에서는, "마지막 피벗 기준 직선 연장"이라는
  방식 특성상 다음 피벗이 나오기 전까지 추세선이 실제 가격과 크게 괴리될 수 있습니다.
- 피벗 확정에 `length`봉의 지연이 있으므로, `backpaint=False`로 실시간 신호를 만들어도
  "피벗이 확정된 시점"은 여전히 과거이고, 그 이후로 라인을 연장하는 것일 뿐입니다.
- 로그 스케일 옵션(`use_log`)은 원본 Pine 스크립트에는 없는, Python 구현에서 추가한
  확장 기능입니다. 로그로 계산 시 ATR/Stdev 등도 로그 가격 기준으로 재계산되므로,
  원본과 수치가 달라집니다.
