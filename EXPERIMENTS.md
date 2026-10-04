# EXPERIMENTS — 중복 실험을 피하기 위한 입구 (2026-09-14)

## 공식 신규 실행 목록 (2026-09-19)

신규 전략 연구 상세는 문서에 반복 기재하지 않고 `experiments/pipeline_registry.csv`에서 찾는다. 각 행은 pipeline ID, 거래대상 500종목 스냅샷(별도 SPY 벤치마크), 재사용/생성 atom run, Core backtest run, 명시 기준 run과 최종 상태를 연결한다. 개별 조건과 거래·보유기간 결과는 해당 `pipeline_manifest.json` 및 `analysis/` 산출물이 기준이다. 대표 설정은 `experiments/pipelines/a1_donchian20_baseline.json`이다. 아래 기록은 과거 실행 근거와 대표 결과 설명으로 유지한다.

최초 공식 완료 run은 단일 atom `20260919T073847_92fdf4ba7d4a`와 AND/청산/max-hold `20260919T075355_2918e72dfc7e`다. 둘 다 canonical basic atom을 정확 일치 재사용했고, 명시한 기존 기준선과 비교 가능한 상태에서 경제적 거래·체결·Scorecard가 일치했다.

후속 공통 계약 S8 pipeline `20260919T103511_792e31bc2ca7`도 canonical basic atom을
재사용해 완료됐고 A1 기준 run과 `COMPARABLE`이다. 완료 거래 1,380건, 평균 순수익률
3.1082%, 중앙값 1.5799%, 승률 55.9420%, 보유기간 20세션이다. 이는 S8의 과거 ATR
stop/rotation 전략 재현이 아니라 A1과 동일한 보유·체결·비용 계약에서 진입 atom을 비교한
결과다. 나머지 공통 계약 실행 정의는 `experiments/pipelines/common_contract_backlog.txt`에
고정했다.

## A1 Donchian20 단일 atom Core 통합 기준선 (2026-09-19)

정의는 `experiments/profiles/a1_donchian20_core_2015_2025.json`, 실제 run은
`experiments/a1_donchian20_core_integration/20260919T030758_64f162b3b012`이다.
Core snapshot `6e377cef...eb22f`와 basic atom run `20260918T171457_ba5c9a201918`의
`donchian20_breakout` 105,337건을 연결했다. 저장 score 내림차순, 최대 20세션,
동일 티커 중복 진입 금지, 10 lot, 신호일 종가, 왕복 0.2% 비용 기준이다.
완료 거래 1,370건, 미청산 6건, 포지션 한도 거절 100,710건, 엔진 예외 0건이다.
모든 완료 거래의 보유기간은 20세션이며 SPY 거래와 신호일/진입일 불일치는 0건이다.
이는 단일 atom → Core 전체 배관 검증 기준선이며 A1의 최종 전략 승격이나 포트폴리오
성과 확정을 뜻하지 않는다. 반복 실행 동일성은 아래 후속 run에서 확인했다.

반복 run `20260919T033335_956e423a0508`은 실행별 ID를 제외한 모든 경제적 원장과
Scorecard가 최초 run과 동일했다. 후속 교집합 run
`a1_bollinger_confirmation_core/20260919T035227_f06558e11141`은 Donchian20 AND
Bollinger 상단 진입과 Bollinger 하단 OR 20세션 청산을 검증했다. 완료 1,433건 중
atom 청산 247건/20세션 청산 1,186건이며 엔진 예외 0건이다. 평균 수익 1.4964%로
A1 단독 2.1051%보다 낮아 EXPLORATION 상태를 유지한다. 상세 비교는
`reports/a1-atom-stage5-comparison-20260919.md`다.

## Core 공통 500종목 원자 입력 (2026-09-19)

새 Core 연구의 기본 원자 bundle은 `experiments/signal_atoms/20260918T174625_core_universe_bundle`이다.
프로필 `experiments/profiles/atom_universe_v1.json`, 고정 snapshot e2be552e, 거래대상 500종목과
별도 벤치마크 SPY,
2015~2025. basic `20260918T171457_ba5c9a201918` 553,071행,
expanded `20260918T171424_66921a6fe530` 1,569,718행(복합 감사 진입 포함),
panel `20260918T174531_3860fcd4a165` 278,509행을 재생성하고 원자 registry에 등록했다.
catalog의 181개 항목은 sparse 50개와 연속/범주/boolean wide 131개이며 독립 전략 수가 아니다.
외부 원본 함수 비교 14,000건 불일치 0, 저장 재조합 진입 키 32/32 exact.
이는 새 입력의 신호 확인이며 과거 501종목과의 패리티나 청산/체결/성과 검증이 아니다.
원천 예외 3건과 2014년 PCA 준비 구간 예외 3건을 보존했다. 이후 위 A1 단일 atom
Core 통합 백테스트를 실행했으며, 이 절의 원자 bundle 생성 자체에는 매매 성과가 포함되지 않는다.

## 원자 신호 재실행 (2026-09-18)

2026-09-19 외부 원자 생성 canonical은 `20260918T165543_e1bca133f937`이다.
텍스트 라벨 55개를 전략별 상태 전이 의미로 분리한 실제 ID는 63개이며 단일종목 boolean
59컬럼과 패널 선택 4개를 저장했다. 이전 외부 canonical과 동일 staging 입력에서 진입 키
패리티 32/32 exact, 불일치 0건이다. 감사는 `atomic_parity/`, 함수 비교는
`external_component_parity.csv`, Core용 선택 정의는 `atomic_parity/external_strategy_definitions.json`이다.
Core 500종목 입력 실행 `20260918T164132_f07d1aa8815d`는 501종목 과거 입력과 비동등하게 보존한다.

과거 전략의 복합 조건을 그대로 복제하지 않고 진입 신호를 독립 원자로 저장하기 시작했다.
우선순위와 보류 목록은 `experiments/signal_atoms/core_signal_catalog.csv`, 실행 인덱스는
`experiments/signal_atoms/registry.csv`를 사용한다. 첫 canonical run
`20260918T101327_b30de61011d5`는 현재 구성종목 2015~2025의 6개 원자 554,205행이다.
`overlap_summary.csv`는 `(ticker,date)` 교집합 설명 자료일 뿐 조합 백테스트가 아니다.
동일 원자 버전·스냅샷 해시·기간의 재실행은 manifest와 registry를 먼저 비교한다.

우선순위 3 원자와 내재화한 가격 기반 외부 전략 32개의 expanded run은
`20260918T141913_dbf528dd773c`이다. wide 일별 원자 피처 1,337,031행과 sparse/외부
신호 1,542,978행을 분리 저장했다. 외부 전략은 28개 단일종목 + A3/C3/S23/S24
패널 전략이며 `external_strategy_expressions.csv`에 원자 표현을 기록했다. 보존 원본과
동일 입력의 신호 키는 32/32 완전 일치하고 외부 런타임 의존성은 없다. 이 실행은
진입 신호 재생이고 과거 청산·체결·수익률을 재현한 백테스트는 아니다.

패널 잔차·PCA·섹터 원자 run은 `20260918T131623_177d4e208f3d`이다. 7개 전략군의
19개 버전을 현재 유니버스에서 생성했고 `panel_signal_parity.csv`로 과거 후보 원장과
공통 기간 키를 비교했다. 전체 가중 legacy recall은 66.53%이며 PCA/RMSE 계열은
입력 가격 계약과 재적합 격자 차이에 민감해 패리티 실패로 취급한다. 패리티가 낮은
원자를 과거 전략과 동일 버전으로 승격하지 않는다.

새 실험을 시작하기 전에 전략명뿐 아니라 source_project/family, code, version, 파라미터,
기간·유니버스·가격·체결 모델과 원장 근거를 비교한다. 같은 이름이 같은 실험을 뜻하지 않는다.

- 기존 결과표 401행 + 신규 잔차/추세선/모멘텀 31행 = 결과 기록 432행.
- 432행 중 거래가 있는 기록 429행, PEAD DATA_BLOCKED 기록 3행. 432개 독립 전략이 아니다.
- 결과표 미포함 목록 62행 = 미포함 50 + 사용자 제외 12. 이 중 TESTED 48, PARTIALLY_TESTED 4,
  PLANNED_ONLY 10은 원본 목록의 상태다. 전부 미시험 전략이 아니다.
- 구 계획 목록의 모멘텀/잔차 평균회귀/잔차 RMSE/PCA RMSE는 후속 시험 기록이 있어 IDEAS로 다시 넣지 않는다.
- 전체 494행의 원본 연결은 `experiments/legacy_catalog.csv`; 현재 상태 보충은 `reports/research-structure-assets/strategy-catalog.csv`.
- 실제 완료 원장의 정확한 전략·버전별 필터/행 수/해시: `experiments/legacy_ledger_index.csv` (94묶음).
- 새 Core 실행: `experiments/registry.csv`. 현재 17건 중 합성 검증 7건, 실제 데이터 10건이다.
  실제 데이터 중 SMA20은 기술 배관 기준선이다. TRENDBREAK는 초기 close proxy 1건과
  동일 신호의 close/next-open·왕복 0.2% 비용 비교 및 metrics-version 정합 재실행 4건이다.
  next-open 실행은 후속 사용자 결정으로 비활성 과거 이력이며 활성 프로필은 close만 남긴다.
  next-open 코드 제거 후 canonical close run은 `20260916T112016_d6b1676f5d95`다.
  장중 ATR stop을 제외했으므로
  전략 승격이나 기존 stop 포함 성과 재현으로 간주하지 않는다.

## 결과가 기록된 전략 식별자

아래는 원본 표기를 유지한 탐색 목록이다. 버전·기간·선택정책은 CSV에서 확인한다.
동일 code라도 프로젝트가 다르면 병합하지 않는다. 다른 이름/버전의 실제 동등성도 자동 추정하지 않는다.

| 프로젝트 | 코드 | 전략명 | 결과 행 |
| --- | --- | --- | --- |
| 2trading |  | Above Continuation + ATR Target | 1 |
| 2trading |  | Below Mean Reversion + ATR Fixed Stop | 1 |
| 2trading |  | Bollinger Above Continuation | 1 |
| 2trading |  | Bollinger Below Mean Reversion | 1 |
| 2trading |  | Channel AND Bollinger | 4 |
| 2trading |  | RANSAC/ATR Channel Above Continuation | 1 |
| 2trading |  | RANSAC/ATR Channel Below Mean Reversion | 1 |
| 2trading |  | RMSE Touch / Pullback / Double Pattern | 6 |
| 2trading |  | RMSE×2 + leading indicators | 4 |
| 2trading |  | Top5 × Channel AND/OR | 6 |
| 2trading | PCA_MR | PCA Residual Mean Reversion | 3 |
| 2trading | PCA_RMSE2 | PCA Residual RMSE2 | 3 |
| 2trading | PEAD_REV | PEAD + Estimate Revision | 3 |
| 2trading | RES_MOM | Residual Momentum | 3 |
| 2trading | RMSE2 | RMSE×2 하단 평균회귀 | 63 |
| 2trading | S13 | S13 NR7 돌파 | 81 |
| 2trading | S3 | S3 Darvas Box 돌파 | 72 |
| 2trading | S8 | S8 Larry Williams 변동성 돌파 | 73 |
| 2trading | S8 | S8 continuous exit walk-forward | 1 |
| 2trading | SN_MOM | 12-1 Sector-neutral Momentum | 3 |
| 2trading | SR_MR | Sector-factor Residual Mean Reversion | 2 |
| 2trading | SR_REV | Sector Residual Reversal Ranking | 3 |
| 2trading | SR_RMSE2 | Sector Residual RMSE2 | 2 |
| 2trading | TKFIB | 전환선·기준선 + 피보나치 (TKFIB) | 51 |
| 2trading | TRENDBREAK_REVERSE | Trendlines with Breaks 역추세 | 1 |
| 2trading | TRENDBREAK_TREND | Trendlines with Breaks 정추세 | 1 |
| 2trading | TREND_RET | Multiple-low Trend Retouch | 6 |
| 2trading | XS_MOM | Short Cross-sectional Momentum | 3 |
| imported_trading_project | A1 | A1_volatility_breakout | 1 |
| imported_trading_project | A2 | A2_timeseries_momentum | 1 |
| imported_trading_project | A3 | A3_cross_sectional_momentum | 1 |
| imported_trading_project | C1 | C1_mean_reversion | 1 |
| imported_trading_project | C2 | C2_support_resistance | 1 |
| imported_trading_project | C3 | C3_low_volatility | 1 |
| imported_trading_project | S1 | S1_gap_and_go | 1 |
| imported_trading_project | S10 | S10_turtle_soup_reversal | 1 |
| imported_trading_project | S11 | S11_golden_cross | 1 |
| imported_trading_project | S12 | S12_episodic_pivot | 1 |
| imported_trading_project | S13 | S13_nr7_breakout | 1 |
| imported_trading_project | S14 | S14_adx_trend_breakout | 1 |
| imported_trading_project | S15 | S15_week52_low_reversal | 1 |
| imported_trading_project | S16 | S16_turn_of_month | 1 |
| imported_trading_project | S17 | S17_fibonacci_retracement_bounce | 1 |
| imported_trading_project | S18 | S18_pre_holiday_effect | 1 |
| imported_trading_project | S19 | S19_double_bottom_breakout | 1 |
| imported_trading_project | S2 | S2_vcp_breakout | 1 |
| imported_trading_project | S20 | S20_inverse_head_and_shoulders | 1 |
| imported_trading_project | S21 | S21_rsi2_sma200_connors_exit | 1 |
| imported_trading_project | S22 | S22_rsi_adx_ibs | 1 |
| imported_trading_project | S23 | S23_momentum_12_1 | 1 |
| imported_trading_project | S24 | S24_week52_high_proximity | 1 |
| imported_trading_project | S25 | S25_macd_rsi_sma200 | 1 |
| imported_trading_project | S26 | S26_rsi14_sma200_dip | 1 |
| imported_trading_project | S3 | S3_darvas_box | 1 |
| imported_trading_project | S4 | S4_rsi2_reversion | 1 |
| imported_trading_project | S5 | S5_high_tight_flag | 1 |
| imported_trading_project | S6 | S6_new_high_momentum | 1 |
| imported_trading_project | S7 | S7_ttm_squeeze | 1 |
| imported_trading_project | S8 | S8_lw_volatility_breakout | 1 |
| imported_trading_project | S9 | S9_ema_pullback_continuation | 1 |
