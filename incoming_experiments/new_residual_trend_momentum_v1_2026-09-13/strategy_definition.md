# 전략 정의 — 신규 잔차·추세선·모멘텀 v1

## 실험 식별

- source_project: `2trading`
- source_family: `new_residual_trend_momentum`
- 실험 버전: `v1`
- 유니버스: 실행일(2026-09-13) 현재 S&P 500 구성종목 고정 스냅샷
- 백테스트 요청 기간: 2016-01-01 ~ 2026-09-11(최신 완결 거래일)
- 시장: 미국 주식(US), 비교·시장요인 SPY, GICS 섹터 ETF 11종
- 가격: 조정 OHLC, gross 기준(거래비용 0, 슬리피지 0)
- 주의: 현재 구성종목 고정이므로 생존편향이 있다. 상장폐지·과거 구성종목·티커 연결은 복원하지 않았다.

## 공통 거래·포트폴리오 규칙

- `signal_date`: 종가 확정 후 신호가 발생한 거래일이다.
- `entry_date`: 신호 다음 거래일 시가에서 실제 체결된 날이다. 신호일과 진입일을 합치지 않는다.
- 청산 신호도 종가 확정 후 다음 거래일 시가에서 체결한다. 최대 보유기간 청산도 해당 전략의 거래일 규칙을 따른다.
- 전략 버전별 독립 자본, 최대 동시 보유 10 lot, lot당 진입 시점 NAV의 10%, 무레버리지다.
- 동일 티커 중복 보유를 허용하며, 각 lot은 슬롯 하나를 차지하고 독립적인 진입일·청산일·사유를 가진다.
- 후보가 빈 슬롯보다 많으면 포트폴리오용 `selection_score` 내림차순, 동점은 티커 오름차순으로 결정한다. 반전 순위는 원 점수가 낮을수록 높은 `selection_score`가 되도록 변환한다. 만석이면 교체하지 않고 청산으로 생긴 슬롯만 채운다.
- 모멘텀 3종은 월말 종가 순위 확정 → 다음 거래일 시가에 기존 lot 청산 → 상위 10종 재매수 순서다.
- 수익률 산식: `trade_return = exit_price / entry_price - 1`.
- 보유기간: `holding_days = trading session distance(entry_date, exit_date)`. 진입일 다음 세션부터 청산일까지 세며 다음 거래일 청산은 1이다.
- 일평균 복리수익률: `holding_day_return = (1 + trade_return)^(1 / holding_days) - 1`.

## 전략별 신호·진입·청산

| 코드 | 전략 | 신호 | 청산 |
|---|---|---|---|
| SR_RMSE2 | Sector Residual RMSE2 | SPY+섹터 ETF OLS 잔차의 누적 로그수익이 rolling RANSAC 채널의 RMSE 2배 하단을 이탈 | 채널 복귀 또는 최대 60거래일 |
| SR_MR | Sector-factor Residual Mean Reversion | 같은 누적 잔차 수준의 60일 z-score < -2 | z-score >= 0 또는 최대 60거래일 |
| SR_REV | Sector Residual Reversal Ranking | stock return-sector ETF return의 5일, 20일 또는 50:50 혼합 점수를 매일 낮은 순으로 선택 | lot별 5거래일 보유 |
| PCA_RMSE2 | PCA Residual RMSE2 | rolling correlation-PCA 잔차 누적 로그수익이 RANSAC RMSE 2배 하단 이탈 | 채널 복귀 또는 최대 60거래일 |
| PCA_MR | PCA Residual Mean Reversion | rolling correlation-PCA 누적 잔차의 60일 z-score < -2 | z-score >= 0 또는 최대 60거래일 |
| TREND_RET | Multiple-low Trend Retouch | 확정 저점 3~5개, 최근 3개 상승, 양의 OLS 기울기, R²>=0.6; 가격이 추세선 위 ATR(14) 0~0.5 구간에 처음 진입 | 종가가 추세선 아래 또는 최대 60거래일 |
| SN_MOM | 12-1 Sector-neutral Momentum | 월말에 섹터 내 표준화한 장기 모멘텀 전체 상위 10개 | 다음 월 리밸런싱 시가 |
| XS_MOM | Short Cross-sectional Momentum | 월말에 21/63/126일 횡단면 모멘텀 상위 10개 | 다음 월 리밸런싱 시가 |
| RES_MOM | Residual Momentum | 과거 60일 SPY+섹터 OLS 일별 잔차의 21/63/126일 누적값 상위 10개 | 다음 월 리밸런싱 시가 |
| PEAD_REV | PEAD + Estimate Revision | point-in-time 실적 컨센서스·리비전 데이터 부재로 미생성 | `DATA_BLOCKED`; proxy 미사용 |

Trend Robust 버전은 최초 회귀 후 잔차가 3×MAD 이상인 저점을 제거하며 MAD=0이면 제거하지 않는다. 저점은 오른쪽 확인기간(5/12/45 거래일)이 지난 뒤에만 노출한다.

## 버전·파라미터·상태

| 코드 | 전략명 | 버전 | 상태 | 파라미터 |
|---|---|---|---|---|
| PCA_MR | PCA Residual Mean Reversion | PCA120_K3 | COMPLETED | `{"components": 3, "entry_z": -2.0, "exit_z": 0.0, "max_hold": 60, "min_universe": 100, "pca_window": 120, "refit_every": 21, "z_window": 60}` |
| PCA_MR | PCA Residual Mean Reversion | PCA60_K3 | COMPLETED | `{"components": 3, "entry_z": -2.0, "exit_z": 0.0, "max_hold": 60, "min_universe": 100, "pca_window": 60, "refit_every": 21, "z_window": 60}` |
| PCA_MR | PCA Residual Mean Reversion | PCA60_K5 | COMPLETED | `{"components": 5, "entry_z": -2.0, "exit_z": 0.0, "max_hold": 60, "min_universe": 100, "pca_window": 60, "refit_every": 21, "z_window": 60}` |
| PCA_RMSE2 | PCA Residual RMSE2 | PCA120_K3 | COMPLETED | `{"channel_window": 250, "components": 3, "max_hold": 60, "min_universe": 100, "pca_window": 120, "refit_every": 21, "rmse_mult": 2.0}` |
| PCA_RMSE2 | PCA Residual RMSE2 | PCA60_K3 | COMPLETED | `{"channel_window": 250, "components": 3, "max_hold": 60, "min_universe": 100, "pca_window": 60, "refit_every": 21, "rmse_mult": 2.0}` |
| PCA_RMSE2 | PCA Residual RMSE2 | PCA60_K5 | COMPLETED | `{"channel_window": 250, "components": 5, "max_hold": 60, "min_universe": 100, "pca_window": 60, "refit_every": 21, "rmse_mult": 2.0}` |
| PEAD_REV | PEAD + Estimate Revision | PEAD_Only | DATA_BLOCKED | `{"status_reason": "POINT_IN_TIME_ESTIMATE_DATA_UNAVAILABLE"}` |
| PEAD_REV | PEAD + Estimate Revision | PEAD_Plus_Revision | DATA_BLOCKED | `{"status_reason": "POINT_IN_TIME_ESTIMATE_DATA_UNAVAILABLE"}` |
| PEAD_REV | PEAD + Estimate Revision | Revision_Only | DATA_BLOCKED | `{"status_reason": "POINT_IN_TIME_ESTIMATE_DATA_UNAVAILABLE"}` |
| RES_MOM | Residual Momentum | RESMOM126 | COMPLETED | `{"factor_window": 60, "lookback": 126, "rebalance": "monthly", "top_n": 10}` |
| RES_MOM | Residual Momentum | RESMOM21 | COMPLETED | `{"factor_window": 60, "lookback": 21, "rebalance": "monthly", "top_n": 10}` |
| RES_MOM | Residual Momentum | RESMOM63 | COMPLETED | `{"factor_window": 60, "lookback": 63, "rebalance": "monthly", "top_n": 10}` |
| SN_MOM | 12-1 Sector-neutral Momentum | 12-1 | COMPLETED | `{"lookback": 252, "rebalance": "monthly", "skip": 21, "top_n": 10}` |
| SN_MOM | 12-1 Sector-neutral Momentum | 12-2 | COMPLETED | `{"lookback": 252, "rebalance": "monthly", "skip": 42, "top_n": 10}` |
| SN_MOM | 12-1 Sector-neutral Momentum | 9-1 | COMPLETED | `{"lookback": 189, "rebalance": "monthly", "skip": 21, "top_n": 10}` |
| SR_MR | Sector-factor Residual Mean Reversion | OLS120 | COMPLETED | `{"entry_z": -2.0, "exit_z": 0.0, "factor_window": 120, "max_hold": 60, "z_window": 60}` |
| SR_MR | Sector-factor Residual Mean Reversion | OLS60 | COMPLETED | `{"entry_z": -2.0, "exit_z": 0.0, "factor_window": 60, "max_hold": 60, "z_window": 60}` |
| SR_REV | Sector Residual Reversal Ranking | 20D | COMPLETED | `{"hold_sessions": 5, "lookback": 20, "rebalance": "daily"}` |
| SR_REV | Sector Residual Reversal Ranking | 5D | COMPLETED | `{"hold_sessions": 5, "lookback": 5, "rebalance": "daily"}` |
| SR_REV | Sector Residual Reversal Ranking | Blend5D20D | COMPLETED | `{"hold_sessions": 5, "lookbacks": [5, 20], "rebalance": "daily", "weights": [0.5, 0.5]}` |
| SR_RMSE2 | Sector Residual RMSE2 | OLS120 | COMPLETED | `{"channel_window": 250, "factor_window": 120, "max_hold": 60, "refit_every": 21, "rmse_mult": 2.0}` |
| SR_RMSE2 | Sector Residual RMSE2 | OLS60 | COMPLETED | `{"channel_window": 250, "factor_window": 60, "max_hold": 60, "refit_every": 21, "rmse_mult": 2.0}` |
| TREND_RET | Multiple-low Trend Retouch | Trend_Long_Raw | COMPLETED | `{"atr_length": 14, "confirmation_right": 45, "distance_atr": [0.0, 0.5], "max_hold": 60, "max_points": 5, "min_points": 3, "min_r2": 0.6, "robust": false}` |
| TREND_RET | Multiple-low Trend Retouch | Trend_Long_Robust | COMPLETED | `{"atr_length": 14, "confirmation_right": 45, "distance_atr": [0.0, 0.5], "max_hold": 60, "max_points": 5, "min_points": 3, "min_r2": 0.6, "robust": true}` |
| TREND_RET | Multiple-low Trend Retouch | Trend_Monthly_Raw | COMPLETED | `{"atr_length": 14, "confirmation_right": 12, "distance_atr": [0.0, 0.5], "max_hold": 60, "max_points": 5, "min_points": 3, "min_r2": 0.6, "robust": false}` |
| TREND_RET | Multiple-low Trend Retouch | Trend_Monthly_Robust | COMPLETED | `{"atr_length": 14, "confirmation_right": 12, "distance_atr": [0.0, 0.5], "max_hold": 60, "max_points": 5, "min_points": 3, "min_r2": 0.6, "robust": true}` |
| TREND_RET | Multiple-low Trend Retouch | Trend_Weekly_Raw | COMPLETED | `{"atr_length": 14, "confirmation_right": 5, "distance_atr": [0.0, 0.5], "max_hold": 60, "max_points": 5, "min_points": 3, "min_r2": 0.6, "robust": false}` |
| TREND_RET | Multiple-low Trend Retouch | Trend_Weekly_Robust | COMPLETED | `{"atr_length": 14, "confirmation_right": 5, "distance_atr": [0.0, 0.5], "max_hold": 60, "max_points": 5, "min_points": 3, "min_r2": 0.6, "robust": true}` |
| XS_MOM | Short Cross-sectional Momentum | MOM126 | COMPLETED | `{"lookback": 126, "rebalance": "monthly", "top_n": 10}` |
| XS_MOM | Short Cross-sectional Momentum | MOM21 | COMPLETED | `{"lookback": 21, "rebalance": "monthly", "top_n": 10}` |
| XS_MOM | Short Cross-sectional Momentum | MOM63 | COMPLETED | `{"lookback": 63, "rebalance": "monthly", "top_n": 10}` |

## 룩어헤드·누수 방지

- 회귀와 PCA의 학습창은 항상 `t-1`에서 끝나며, 그 계수로 `t` 수익률의 잔차를 계산한다.
- PCA는 전체 기간에 fit하지 않고 과거 rolling window만 사용하며 21거래일마다 재적합한다. 완전한 학습 데이터가 100종목 미만이면 예외다.
- swing low는 오른쪽 확인기간 경과 전에는 신호 계산에 사용할 수 없다.
- 종가 기반 신호는 다음 거래일 시가에만 주문한다.
- 발표시각 기준 데이터가 없는 PEAD/리비전은 proxy로 대체하지 않고 `DATA_BLOCKED`로 남긴다.

## 산출물 해석

- `actual_trade_records.csv`: 포트폴리오가 실제 선택했고 청산까지 완료된 왕복 거래만 포함한다.
- `strategy_results.csv`: 전략·버전별 완료 거래 통계다. `top_5pct_contribution`은 상위 `ceil(거래수×5%)` 거래 수익률 합을 전체 거래 수익률 합으로 나눈 값이다.
- `unclosed_trades.csv`: 원본 엔진이 `OPEN_AT_DATA_END`로 기록한 미해결 후보다. 포트폴리오 실제 채택 여부를 원본으로 입증할 수 없어 `record_scope`에 명시했으며 완료 거래 통계에서 제외했다.
- `rejected_signals.csv`: 후보 원장에는 있으나 실제 선택 거래 원장에는 없는 신호다. 가상 경로 수익률은 실제 거래 성과에 포함하지 않는다.
- `data_exceptions.csv`: 미청산 이외의 데이터 예외와 `DATA_BLOCKED` 상태다.
