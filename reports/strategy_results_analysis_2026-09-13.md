# 전략 결과표 분석

## 범위

결과표 401행을 46개 전략 식별자로 정리했다. 이 분석은 개별 전략 결과의 분포와 근거를 검토한 것이며 전략 혼합 비중이나 통합 포트폴리오 최적화는 포함하지 않는다.

## 핵심 판독

- 단일 결과 버전 전략은 37개, 여러 실험 버전이 있는 전략군은 9개다.
- 평균과 중앙값이 모두 양수인 결과 버전은 177/401개다.
- 평균은 양수지만 중앙값이 0 이하인 버전은 224/401개다. 전형적인 거래가 이익이 아니라 일부 큰 거래가 평균을 끌어올릴 수 있다.
- Top 5% Contribution이 100%를 넘는 버전은 133/401개다. 상위 5%의 이익보다 나머지 95%의 합계가 음수라는 뜻이다.
- Rotation-stop 연구 그리드가 307/401행이므로, 결과 행 수를 독립 전략 수로 해석하면 안 된다.

## 단일 버전 전략 중 우선 검토 조건 충족

조건: 거래 100건 이상, 평균·중앙값 수익률 양수, Top 5% Contribution 80% 이하.

| 전략 | 거래 | 평균 | 중앙값 | Top 5% 기여 |
|---|---:|---:|---:|---:|
| S19 | 354 | 4.39% | 3.00% | 54.9% |
| C3 | 450 | 3.54% | 2.54% | 47.8% |
| RANSAC/ATR Channel Below Mean Reversion | 3,365 | 1.07% | 1.46% | 63.0% |

## 다중 버전 전략군의 최고 관측 중앙값

아래 행은 탐색 결과의 최고 관측치일 뿐이며, 버전 선택 편향 때문에 최종 대표 버전으로 확정할 수 없다.

| 전략 | 관측 버전 | 거래 | 평균 | 중앙값 | Top 5% 기여 |
|---|---|---:|---:|---:|---:|
| S3 Darvas Box breakout | Rotation-stop WF v1 / atr_h25_max1__natural_only / one-way cost 0.10% | 815 | 6.77% | 3.50% | 59.6% |
| RMSE Touch / Pullback / Double Pattern | S13P below_touch / B_equal20_strength | 1,129 | 1.30% | 1.95% | 58.4% |
| Channel AND Bollinger | S11 v1 below / C_uncapped_2pct | 6,019 | 1.19% | 1.81% | 71.2% |
| RMSE×2 lower mean reversion | Rotation-stop WF v1 / no_rotation__natural_only / one-way cost 0.10% | 1,432 | 1.45% | 1.76% | 53.5% |
| TKFIB | Rotation-stop WF v1 / composite_h25_max1_stale20__natural_only / one-way cost 0.10% | 1,313 | 1.14% | 1.65% | 69.0% |
| S8 Larry Williams volatility breakout | ATR replacement v1 / full_2010_2026 / dynamic_atr_t10 / net | 1,341 | 5.25% | 0.48% | 68.4% |

## 포함 전략

결과표에 포함된 전략 식별자는 46개다. 전체 목록은 `results/included_strategy_inventory_2026-09-13.csv`에 있다.

- A1: A1 (1개 버전, 1행)
- A2: A2 (1개 버전, 1행)
- A3: A3 (1개 버전, 1행)
- Above Continuation + ATR Target: Above Continuation + ATR Target (1개 버전, 1행)
- Below Mean Reversion + ATR Fixed Stop: Below Mean Reversion + ATR Fixed Stop (1개 버전, 1행)
- Bollinger Above Continuation: Bollinger Above Continuation (1개 버전, 1행)
- Bollinger Below Mean Reversion: Bollinger Below Mean Reversion (1개 버전, 1행)
- C1: C1 (1개 버전, 1행)
- C2: C2 (1개 버전, 1행)
- C3: C3 (1개 버전, 1행)
- Channel AND Bollinger: Channel AND Bollinger (4개 버전, 4행)
- RANSAC/ATR Channel Above Continuation: RANSAC/ATR Channel Above Continuation (1개 버전, 1행)
- RANSAC/ATR Channel Below Mean Reversion: RANSAC/ATR Channel Below Mean Reversion (1개 버전, 1행)
- RMSE Touch / Pullback / Double Pattern: RMSE Touch / Pullback / Double Pattern (6개 버전, 6행)
- RMSE2: RMSE×2 lower mean reversion (63개 버전, 63행)
- RMSE×2 + leading indicators: RMSE×2 + leading indicators (4개 버전, 4행)
- S1: S1 (1개 버전, 1행)
- S10: S10 (1개 버전, 1행)
- S11: S11 (1개 버전, 1행)
- S12: S12 (1개 버전, 1행)
- S13: S13 NR7 breakout (82개 버전, 82행)
- S14: S14 (1개 버전, 1행)
- S15: S15 (1개 버전, 1행)
- S16: S16 (1개 버전, 1행)
- S17: S17 (1개 버전, 1행)
- S18: S18 (1개 버전, 1행)
- S19: S19 (1개 버전, 1행)
- S2: S2 (1개 버전, 1행)
- S20: S20 (1개 버전, 1행)
- S21: S21 (1개 버전, 1행)
- S22: S22 (1개 버전, 1행)
- S23: S23 (1개 버전, 1행)
- S24: S24 (1개 버전, 1행)
- S25: S25 (1개 버전, 1행)
- S26: S26 (1개 버전, 1행)
- S3: S3 Darvas Box breakout (73개 버전, 73행)
- S4: S4 (1개 버전, 1행)
- S5: S5 (1개 버전, 1행)
- S6: S6 (1개 버전, 1행)
- S7: S7 (1개 버전, 1행)
- S8: S8 Larry Williams volatility breakout (75개 버전, 75행)
- S9: S9 (1개 버전, 1행)
- TKFIB: TKFIB (51개 버전, 51행)
- TRENDBREAK_REVERSE: Trendlines with Breaks reverse (1개 버전, 1행)
- TRENDBREAK_TREND: Trendlines with Breaks trend (1개 버전, 1행)
- Top5 × Channel AND/OR: Top5 × Channel AND/OR (6개 버전, 6행)

## 결과표에 없는 전략

미실행 목록은 50개다. 별도로 DCA·never-sell 12개는 사용자 요청에 따라 범위에서 제외됐다.

### NOT_A_FORMAL_ORDER_BACKTEST (4개)

- ML Regression Trend monthly
- Trendlines with Breaks backpaint
- rolling edge-decay meta allocator
- overnight-return anomaly

### REPLAYABLE_EXISTING_CANDIDATES (2개)

- S8 AI ranking overlays
- S8 + S3 diversification/overlap

### NO_HISTORICAL_EXECUTION (10개)

- 12-1 cross-sectional relative momentum / sector-neutral relative strength
- SPY/sector-factor residual mean reversion
- PEAD from earnings surprise and analyst-estimate changes
- Value + profitability + financial health + price momentum
- Sector residual RMSE2
- PCA residual RMSE2
- LETF strategy 3
- LETF strategy 76
- LETF strategy 78
- LETF strategy 79

### NOT_ELIGIBLE_FOR_REQUESTED_LEDGER (2개)

- S27_pairs
- LETF-S8 infinite buying

### REEXECUTION_NEEDS_INPUT_AUDIT (32개)

- C1b_mean_reversion_custom_exit
- C2b_support_resistance_custom_exit
- S10b_turtle_soup_custom_exit
- S15b_week52_low_reversal_custom_exit
- S17b_fibonacci_bounce_custom_exit
- S20b_inverse_head_and_shoulders_custom_exit
- Chandelier Exit overlay
- MOMENTUM_trend_template
- MOMENTUM_cup_handle
- MOMENTUM_vcp_surge
- MOMENTUM_vcp_buildup
- INSIDER_CLUSTER
- SHORT_SQUEEZE
- QUALITY
- PBR_FSCORE
- VALUE_MOMENTUM
- PBR_FSCORE_VALUE_MOMENTUM
- LETF-S1 buy-and-hold
- LETF-S2/S7 MA200 rotation
- LETF-S4 HFEA
- LETF-S5 9Sig
- LETF-S6 dual momentum GEM
- LETF-S9 valuation_drawdown_vix
- LETF-S10 Faber 10m SMA
- LETF-S11 vol targeted
- LETF-S13 Ichimoku rotation
- ENSEMBLE_majority_vote_15
- ENSEMBLE_cross_style_confirm
- ENSEMBLE_momentum_only_majority
- ENSEMBLE_reversion_only_majority
- ENSEMBLE_regime_switch
- pyramiding repeat-signal overlay

### EXCLUDED_BY_USER_SCOPE

- LETF-S12 DCA
- recurring plain DCA
- recurring 9Sig
- recurring MA200 rotation
- recurring dual momentum rotation
- recurring Ichimoku rotation
- recurring disparity rotation
- recurring infinite buying
- never-sell timing MA200
- never-sell timing disparity
- never-sell timing Ichimoku
- never-sell timing dual momentum