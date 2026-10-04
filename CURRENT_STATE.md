# CURRENT_STATE — 2026-09-24

## 2026-09-24 Short Cross-sectional Momentum MOM126 공식 pipeline 완료

- 과거 레거시 `XS_MOM/MOM126`은 CAGR 산출 기록만 있고 동일 규칙의 canonical atom과
  공식 Core pipeline이 없었다. 126세션 절대수익률을 월말 횡단면으로 정렬한 상위 10종목을
  `cross_sectional_momentum_top10_126d` atom으로 추가했다.
- Core 고정 스냅샷의 월말 132회마다 정확히 10개, 총 1,320개 신호이며 중복·가용시각
  누락은 0이다. 새 panel run은 `20260924T052726_40fc950a0e13`, bundle은
  `20260924T052923_core_universe_bundle`이다.
- 공식 pipeline `20260924T054431_d03d1a8497b1`은 atom을 재사용해 `COMPLETED`, A1과
  `COMPARABLE`, Scorecard 재계산 `MATCH`, 엔진 예외 0이다. 완료 거래 1,030건의 비용 후
  평균/중앙 거래수익률은 3.9893%/2.3992%, 승률 57.77%, 평균 보유세션당 수익률은
  0.1526%다. 종료 시 미청산은 10건이며 SPY 거래는 0건이다.
- 이는 2015~2025 신호일 종가·20세션·고정 notional·왕복 0.2% Core 결과다. 과거
  다음 시가·무비용·NAV 비례 레거시 CAGR 61.63%를 재현하거나 검증한 결과가 아니다.

## 2026-09-23 S22·S12·S9 조건과 S21∧S10 후속 연구 완료

- 500종목 strategy-exit posthoc run `20260922T124005_f7f0f168034c`에 사용자 지정
  조건을 고정한 후속 run `20260923T123622_e45f5f9279c5`를 실행했다. 왕복비용
  0.2%를 차감하고 보유세션당 기하수익률을 계산했다.
- S22 + `high20_distance<=-13.64%`, 1R은 2,411건에서 보유세션당 평균 순수익률
  0.6418%, 원 S22 대비 +0.3665%p였다. 167/333 종목군 모두 개선됐지만 p10은
  -2.872%p 악화됐다.
- S12 `gap>=15%`는 1R 114건에서 보유세션당 평균 0.9467%, 원 S12 대비
  +0.7565%p였다. 두 종목군 모두 개선됐지만 표본이 작고 CVaR10은 -5.340%p
  악화됐다. 2R·3R은 167종목에서 개선이 재현되지 않아 1R만 후보로 남긴다.
- S9 `ROC63>=40%`는 1R 1,024건에서 보유세션당 평균 0.2844%, 원 S9 대비
  +0.1300%p였고 167/333 개선폭도 +0.1229%p/+0.1304%p로 유사했다.
- S21∧S10 동시신호는 1,589건이다. S21 청산의 보유세션당 평균은 0.2303%, S10은
  0.2066%로 전체에서는 S21이 근소하게 높지만 167/333의 방향이 반대라 청산 우열은
  확정하지 않는다. 이는 고정 사후조건 횡단면 재검사이며 독립 시간 OOS/CAGR이 아니다.

## 2026-09-23 RMSE2 필터 전략의 2세션 시간상한 비교 완료

- `RMSE2 하단 이탈 + ATR14 4.5% 이상 + SPY 60세션 -7% 이하 + 1R`의 1,143건을
  같은 장중 stop/target/return-inside 우선순위로 다시 재생하고, 미청산 거래만 두 번째
  세션 종가에 강제 청산했다. 원래 1~2세션에 끝난 597건은 가격·날짜가 정확히 동일했다.
- 평균 보유기간은 4.312에서 1.618세션으로 줄었지만 핵심 지표인 평균 보유세션당 수익률은
  1.5823%에서 1.0915%, 편도 10bp 비용 후에는 1.4698%에서 0.9508%로 하락했다.
  승률도 76.47%에서 60.89%, 세션당 1% 초과 비율도 56.43%에서 47.51%로 낮아졌다.
- 영향을 받은 546건 중 거래수익이 개선된 것은 30.59%뿐이다. 향후 STOP으로 끝날 150건은
  모두 손실이 줄었지만, 향후 RULE_EXIT 330건과 TARGET_1R 66건의 회복·상승을 대부분 잘라
  전체 평균 거래수익률이 2.1806%에서 0.7415%로 낮아졌다.
- 평균 MAE는 -5.3944%에서 -3.7879%로 완화됐지만 P10 세션당 수익률은 -3.8841%에서
  -4.0786%로 소폭 악화했고 CVaR10은 거의 같았다. 따라서 2세션 고정 상한은 위험 노출
  단축에는 쓸 수 있어도 보유세션당 수익률 우선 기준에서는 채택하지 않는다.
- 결과는 `results/rmse2_atr45_spy60m7_1r_max_hold_2_comparison/20260923T123442Z/`에
  있다. 1,143건 1:1 원장·출력 해시 검증 PASS, 기존 post-hoc 엔진 테스트 5/5 통과다.
  이는 사후 사건 재시뮬레이션이며 Core portfolio 또는 독립 OOS가 아니다.

## 2026-09-23 RMSE2 1R 사후 필터 검증 완료

- 전체 500종목 post-hoc run `20260922T124005_f7f0f168034c`의
  `channel_rmse_2_0_below_break` 1R 완료 사건을 대상으로 ATR14 비율 4.5% 이상,
  신호일 SPY 60세션 수익률 -7% 이하를 함께 적용했다.
- 원본 18,026건 중 1,143건이 통과했고 평균 보유세션당 수익률은 비용 전 0.4153%에서
  1.5823%, 편도 10bp 비용 민감도 적용 후 0.3135%에서 1.4698%로 높아졌다.
- 필터군은 1세션 3.9007%, 2세션 0.4430%, 3~5세션 0.0260%, 6세션 이상 0.1026%였다.
  개선된 세션당 수익률 합의 94.25%가 1세션 거래에서 나왔고 2020년이 표본의 59.49%다.
- P10은 -1.8217%에서 -3.8841%, CVaR10은 -4.0078%에서 -7.3088%, 평균 MAE는
  -3.0367%에서 -5.3944%로 악화했다. 따라서 평균 효율 개선과 하방 위험 확대를 함께 본다.
- 결과는 `results/rmse2_atr45_spy60m7_1r_analysis/20260923T122123Z/`에 있다. 이는
  원본의 장중 ATR stop/1R/return-inside 계약을 보존한 사후 사건 필터이며 Core portfolio
  pipeline 또는 독립 OOS가 아니다. Core로 승격하려면 장중 stop/target 계약을 먼저 구현하거나
  다른 종가 계약임을 명시한 별도 전략으로 실행해야 한다.

## 2026-09-23 RMSE2 common-contract 청산 ablation 완료·원전략 검증 아님

- 공식 pipeline `20260923T075125_8896135be9eb`은 RMSE2 원전략이 아니라 A1과 진입
  atom을 맞춰 보기 위해 만든 별도 common-contract의 청산 ablation이다. lower break 진입 후
  return-inside 청산(최대 20세션)을 동일 스냅샷·비용·포지션 계약의 고정 20세션 기준
  Core run `20260919T112106_caf826d1ead6`과 비교했으며, 이 두 run 사이만 `COMPARABLE`이다.
- 원 RMSE2 기준선은 2×RMSE 하단 이탈, 다음 거래일 시가 진입, 중심선 복귀 또는 최대
  60봉 청산, 5슬롯·종목당 20%, 편도 10bp다. 따라서 아래 수치는 원전략이나 과거 CAGR
  결과와 직접 비교하면 안 되며, 원전략 질문에 대한 검증으로 사용하지 않는다.
- 보유세션당 평균 순수익률은 0.0276%에서 0.5799%로 개선됐고 평균 보유기간은
  20.0에서 9.33세션으로 줄었다. 거래당 평균 순수익률은 1.0568%에서 0.4534%로
  낮아졌지만 중앙값은 0.8936%에서 1.2835%, 승률은 54.70%에서 68.57%로 높아졌다.
- 거래의 72.33%는 return-inside로 평균 5.25세션에 청산됐으며 보유세션당 평균
  +0.8896%, 거래당 평균 +2.2197%였다. 20세션까지 복귀하지 않은 27.67%는
  보유세션당 평균 -0.2295%, 거래당 평균 -4.1632%였다. 따라서 개선은 단순히 긴
  보유기간 때문에 수익률이 0에 가까워진 산술 효과만이 아니라 신호의 상태 분리와 관련된다.
- 이는 common-contract 내부의 거래·보유기간 screening 결과이며 CAGR/NAV 결론이 아니다.
  다음 우선순위는 원 RMSE2 계약을 공식 pipeline으로 재현한 뒤 보유기간당 수익률과
  신호 중첩을 다시 측정하는 것이다.

## 2026-09-22 두 청산분석의 전체 500종목 확장 코드 준비

- 완료된 Strategy 28개 run `20260922T012441_f649f7c5df91`과 Atom 118개 run
  `20260922T065123_48fe6ae5b6d1`은 같은 167종목을 사용하며 각각 완료검증 PASS다.
- `POSTHOC_ALL_UNIVERSE_V1`은 부모의 167종목 결과를 보존·재사용하고 여집합 333종목만
  계산한 뒤 500종목 거래 원장과 요약을 병합한다. 동일 날짜쌍의 500종목 유니버스 대비
  수익률은 병합 후 재계산한다. shard-local 모델/후보를 전체 재학습 결과로 표시하지 않는다.
- 읽기 전용 `--preflight`는 PASS, 167+333=500, 28+118=146개 대상, 438단위를 확인했다.
  합성 핵심 테스트 5/5가 통과했다. 333종목 보완 전체 실행은 아직 하지 않았다.

## 2026-09-22 나머지 canonical atom 118개 청산분석 준비 완료

- canonical catalog 181개 중 앞선 28개 external composite 전략의 구성조건 63개를 제외한
  나머지 118개 전용 profile을 추가했다. 정확히 167개 종목과 1·2·3R을 사용한다.
- 독립 매수 event로 해석 가능한 18개는 실행하고, 원 stop이 없는 사실을 숨기지 않고
  신호일 ATR(14) 2배를 fallback risk 단위로 명시한다. Bollinger 반대 break, channel
  return-inside, trendbreak-down은 원 저장 atom을 rule exit로 재사용한다.
- 118개 중 실행 가능한 event는 18개이고 상태/feature 72, panel 19, 매도전용 9의
  100개는 거래를 조작하지 않고 원인과 함께 `MAPPING_BLOCKED`로 남긴다.
- 대표 smoke `20260922T062543_84ccd56cca37`는 5개 atom × 3R 15/15 완료 및 verify
  PASS다. 실행 atom 네 유형과 명시 차단 한 유형, V1 market/common + V2 native 후보
  경로를 확인했다. 핵심 테스트 5/5가 통과했다. 잘못 전달한 catalog 전체 profile run
  `20260922T064042_fb864db6fcac`은 사용자가 3/543에서 중단했으며 FAILED로 보존했다.

## 2026-09-22 전략별 청산 1/3 pilot 실행 준비 완료

- 기존 V1/V2와 저장 매수 신호를 변경하지 않고 external single-name 28개 전략의 원 stop,
  1·2·3R 목표와 고유 exit signal을 평가하는 `STRATEGY_EXIT_POSTHOC_V1`을 추가했다.
- 전체 profile은 SPY를 제외한 500개 중 seed/hash로 정확히 167개를 고정한다. 횡단면
  A3/C3/S23/S24는 single-name R 정의에서 제외했고, SPY는 벤치마크로만 사용한다.
- C1/C2/S10/S15/S17/S20은 진입 parity를 강제한 맞춤 `b` 청산, S21은 5세션 상한,
  S22는 임의 상한 없음으로 registry에 기록했다. S10 문서의 근사 10세션 안전상한은
  사용자의 고정 보유기간 제거 계약에 따라 적용하지 않은 명시적 가정이다.
- 실제 smoke `20260922T011827_e918ca24efc5`는 A1/C1/S21 × 1·2·3R 9/9 완료,
  `--verify-run PASS`, 저장/재계산 진입 3,175건의 parity 불일치 0이다. V1 common/시장과
  V2 native feature가 모델과 규칙 경로에 함께 사용됐다.
- 핵심 구현 테스트는 5/5 통과했다. 전체 28개 × 167종목 pilot은 실행하지 않았다.

## 2026-09-21 ATOM_POSTHOC_V2 전체 실행 준비 완료

- V1 전체 run `20260920T091357_2fd3e121b5d4`의 `COMMON_FEATURES_ONLY` 175개 selector를
  정확히 한 번씩 열거한 native feature mapping과 독립 실행 경로를 구현했다. V1 해시에
  포함된 코드·정의·입력·run은 수정하지 않았고 마지막 완료검증도 181/543 `PASS`다.
- 대표 12개 × 1·5·20세션 smoke run `20260921T032037_bec58472b1f2`는 36/36 완료,
  `--verify-run PASS`, mapping 차단·오류 0이다. V1과 사건/평가/결측/outcome 36/36이
  정확히 일치하고 native feature는 모델 중요도 864행, 규칙 탐색 5,445행에 사용됐다.
- external 58개 mapping은 원 indicator 함수와 파라미터로 RSI/ADX/DMI/IBS/RVOL/ROC/
  EMA/SMA/gap/range 계열 연속값을 재계산하고 저장 boolean exact parity를 요구하는
  `MEDIUM`이다. smoke의 두 external selector는 1,334,265행 parity 불일치 0이었다.
- 반복 run `20260921T034159_9e68356b6393`도 `PASS`이며 실행 메타데이터·HTML을 제외한
  분석 CSV/JSON 20종의 SHA-256이 20/20 동일하다. 실행시간은 1차 1,253.0초, 반복
  1,361.2초이고 관측 peak working set은 3,735.0 MiB다.
- 실제 프로세스 강제 종료 후 동일 run ID 재개에서 완료 checkpoint만 복원하고 다음 단위부터
  계속함을 확인했다. 구현 중 발견한 실패 run은 삭제하지 않았다.
- V2 11개와 기존 관련 64개, 총 75개 회귀 테스트가 통과했다. 전체 175개 × 3 horizon은
  아직 실행하지 않았으며 `experiments/profiles/atom_posthoc_v2.json`으로 실행 준비가 끝났다.

## 2026-09-21 ATOM_POSTHOC_V1 전체 181개 분석·완료검증 완료

- 전체 run `20260920T091357_2fd3e121b5d4`가 canonical 181개 atom × 1·5·20세션,
  총 543개 처리 단위를 완료했다. Codex가 완료검증을 다시 실행해 `PASS`, 성공 543,
  표본 부족·데이터 차단·구현 오류 0을 확인했다. 실행시간은 13,885.8초(약 3시간 51분)다.
- 543개 모두 전체기간 평균 개선 후보가 선택됐지만 542개에는 p10, CVaR10, MAE 또는
  종목 집중도 악화 경고가 하나 이상 있다. paired bootstrap 개선 CI가 0을 포함한 후보는
  122개이며, threshold ±5%p 민감도 중 최소 표본을 잃는 처리 단위는 466/543이다.
- 연도 하나 제외 시 개선폭이 음수가 된 처리 단위는 6개다. 종목 상위 5개를 하나씩 제외한
  경우 음수 전환은 없었다. 이는 사후 내부 안정성 정보이지 독립 OOS 증거가 아니다.
- atom별 핵심 feature 명시 매핑은 6/181이고 나머지 175개는 `COMMON_FEATURES_ONLY`다.
  따라서 전체 실행은 완료됐지만 개별 atom 의미에 특화된 feature 해석 범위는 제한적이다.
- 후보는 자동 승격하지 않는다. 사용할 후보는 별도 시간순 OOS pipeline을 사전 정의해
  검증해야 하며, 전체기간 사후 개선폭을 미래 성과로 해석하지 않는다.

## 2026-09-20 ATOM_POSTHOC_V1 시스템 구현 완료·전체 분석 미실행

- 기존 `ATOM_EDA_V1`을 보존하고 canonical atom 사후분석의 최초분석, 상태확인, 완료검증,
  중단 재개와 registry 재생성 경로를 구현했다. 전체 profile은 catalog 181개 고유 선택자와
  1·5·20세션, 총 543개 처리 단위를 정확히 지정한다.
- 최종 smoke run `20260920T084917_274a2c1d7809`는 지정 6개 유형의 18/18 단위를 완료했고
  완료검증 `PASS`, 오류 0이다. 반복 run `20260920T085810_ef2c154ab94d`는 17/18 뒤 Windows
  manifest 교체 오류를 보존하고 공식 `--resume`으로 완료했으며, 메타데이터를 제외한 분석
  파일 15종이 byte-for-byte 동일하다.
- 최종 smoke 소요시간은 516.9초이며 관측 최대 working set은 약 3.28 GiB다.
  전체 소요시간은 atom별 모집단과 모델 자원 gate 차이 때문에 smoke의 단순 181/6 배수가
  아닌 추정치로만 안내한다.
- 이 절은 전체 실행 전 상태 기록이다. 전체 완료 상태와 해석은 위 2026-09-21 절을 따른다.

## 2026-09-20 S8 공통계약 사후 성공조건 분석 완료

- 공식 S8 Core run `20260919T103518_2141df3e7607`의 완료 거래 1,380건을 대상으로
  수익 집중도와 신호일 조건을 재계산했다. 결과는
  `results/s8_posthoc_analysis/20260920T062557_545c851b0876/`에 있다.
- 상위 5% 거래 69건을 제거해도 고정 notional 거래수익률 합은 +12.66이지만 상위 10%
  138건을 제거하면 -4.38이다. 한두 성공만의 전략은 아니지만 상위 약 9%의 큰 승리 묶음이
  전체 순이익을 설명하는 우측 꼬리 의존 구조다.
- 상위 5% 성공(20세션 순수익률 최소 29.27%)은 높은 ATR%, 큰 전일 range, 강한 당일
  상승/돌파 초과폭, 높은 당일 후보 순위에서 집중됐다. 52주 고점에서 먼 종목과 높은 시장
  변동성에서도 비중이 높았고 단순 거래량 배수는 뚜렷하지 않았다.
- 같은 전체기간에서 찾은 사후 연관이며 연도별 편차가 크다. 신규 필터로 쓰려면 별도 시간순
  OOS pipeline을 사전 정의해야 한다. 관련 사후분석 회귀 테스트를 포함한 9개가 통과했다.

## 2026-09-20 atom EDA 첫 경로·대표 실행 완료

- 완료된 atom run을 바꾸지 않는 `./run_research.ps1 atom-eda` 경로를 추가했다. 결과는
  `experiments/atom_eda_runs/<eda_run_id>/`에 versioned manifest와 CSV·HTML로 저장한다.
- sparse/boolean/numeric atom의 커버리지, 분포, 연도별 빈도, 종목 집중도와 1/5/20 고정
  시장 세션 선행수익률을 계산한다. 이는 비용·포지션 계약이 없는 EDA이지 백테스트가 아니다.
- 대표 실행 `20260920T061151_c35d840a2aa8`에서 Donchian20, A2 rising edge, RSI14를
  분석했다. atom EDA와 기존 pipeline/Core 통합 회귀 테스트 15개가 통과했다.
- 전체 catalog는 `./run_research.ps1 atom-eda --all-atoms --horizons 1 5 20`으로 실행한다.
  동명 sparse/wide atom 4쌍은 `ID@storage` 선택자로 서로 보존한다.

## 2026-09-20 공통 계약 backlog 전체 검증·분석 완료

- backlog 52개와 참고 run A1/S8 2개, 총 54개 최신 완료 run을 코드로 검증해 54/54
  `PASS`했다. 스냅샷·atom·산출물 해시, Core 완료 상태, `COMPARABLE`, Scorecard 재계산,
  거래 원장 독립 지표 재계산, SPY 비거래, 엔진 예외 0을 확인했다.
- 결과는 `results/common_contract_analysis/20260919T230507Z/`의 HTML·CSV·JSON에 있다.
  최신 완료 run을 선택하므로 과거 A2 `FAILED`와 S13 중단 `RUNNING` 시도는 결과에서
  제외하고 `attempt_audit.csv`에 보존했다.
- 분석은 계약 그룹별 거래·보유기간 비교이며 NAV·CAGR·MDD·Sharpe·현금회계를 계산하지
  않는다. 다른 계약 그룹 간 수익률 순위를 전략 우열로 해석하지 않는다.

## 2026-09-19 공통 계약 재평가 착수

- 외부 A2 최초 pipeline `20260919T113925_a55c2bcd4ae5`는 wide-only 입력에 빈 sparse
  allow-list가 주입되는 결함으로 `FAILED` 보존됐다. sparse 항목이 없으면 `atoms` 키를
  생략하도록 pipeline을 수정하고 회귀 테스트를 추가했으며 관련 테스트 12개가 통과했다.
- S8 공통 계약 pipeline `20260919T103511_792e31bc2ca7`을 완료했다. Core 고정 스냅샷과
  canonical basic atom을 재사용했으며 A1 기준 run과 `COMPARABLE`이다.
- 공통 계약은 2015~2025, 거래대상 500종목, 신호일 종가, 최대 10종목, 동일 티커 중복
  금지, 왕복 비용 0.2%다. S8/S13/RMSE2 진입 비교는 최대 20세션 보유로 맞춘다.
- 후속 52개 pipeline 정의 목록은 `experiments/pipelines/common_contract_backlog.txt`다.
  S13·RMSE2·전체 유니버스 TRENDBREAK 3개, 외부 진입 28개, 패널 19개, 복수 저점
  retouch 2개다. 외부 진입과 retouch의 공통 계약 결과는 legacy ATR stop/목표가 또는
  추세선 이탈 청산을 재현한 결과가 아니다.
- 목록의 catalog/전략 입력 정적 검증은 52/52 통과했고 pipeline/atom 통합 테스트 11개가
  통과했다. 장시간 실행은 각 정의를 공식 pipeline 명령으로 순차 수행하면 된다.

## 단일 연구 파이프라인

- 공식 신규 연구 명령은 `./run_research.ps1 pipeline --definition experiments/pipelines/<연구명>.json`이다.
- 스냅샷 검증, atom 정확 일치 재사용/필요 family 생성, Core 실행, 거래·보유기간 분석, 명시 기준 비교, pipeline manifest/registry 연결을 구현했다.
- A1 기준 설정은 `experiments/pipelines/a1_donchian20_baseline.json`이다.
- 실제 단일 atom pipeline `20260919T073847_92fdf4ba7d4a`와 AND 진입·청산 atom·최대 보유기간 pipeline `20260919T075355_2918e72dfc7e`가 완료됐고, 각각의 기존 기준선과 경제적 거래·체결·Scorecard가 일치했다.
- Core·atom·pipeline 관련 테스트는 52개 통과 상태다.
- 거래대상은 고정 구성종목 500개이며 SPY는 별도 벤치마크다.
- NAV·CAGR·MDD·Sharpe·현금회계와 기존 일일 운영 전환은 현재 범위 밖이다.
- 남은 차단 사항은 개별 신규 전략에 필요한 데이터/atom이 catalog에 없을 때의 구현 또는 데이터 확보이며, pipeline 구조 자체의 legacy 정리는 차단 조건이 아니다.
- 사용자 시작점은 루트 `README.md`, 전체 사용 설명서는 `docs/strategy_evaluation/SYSTEM_GUIDE.md`, 폴더별 책임은 각 `README.md`로 기준화했다.

## 2026-09-19 단일 atom → Core 실제 통합 실행 완료 (통합 계획 3~4단계 대표 경로)

- 실행 정의 `experiments/profiles/a1_donchian20_core_2015_2025.json`을 추가했다. 진입은
  `donchian20_breakout` 단일 atom, 저장 score 내림차순, 최대 20세션 보유, 동일 티커 중복 진입
  금지, 10 lot, 신호일 종가 체결, 왕복 비용 0.2%다.
- 실제 실행 `a1_donchian20_core_integration/20260919T030758_64f162b3b012`은 Core snapshot
  `6e377cef...eb22f`와 basic atom run `20260918T171457_ba5c9a201918`을 연결해 COMPLETED다.
  선택 원본 신호 105,337건, 완료 거래 1,370건, 종료 시 미청산 6건, 포지션 한도 거절
  100,710건, 엔진 예외 0건이다.
- 완료 거래는 모두 신호일 종가 진입, 정확히 20세션 후 `MAX_HOLD_20` 청산이며 진입/청산
  비용 각 0.1%가 기록됐다. SPY 거래 0건, 신호일/진입일 불일치 0건이다.
- 데이터 예외는 FISV 2025-11-12의 가격 결측 1건이며 이전 가격으로 체결하지 않았다.
  실제 실행 후 원장 재검산과 관련 테스트 49개를 통과했다. 반복 실행 동일성은 아래 5단계에서
  확인했다.

## 2026-09-19 단계별 atom 검증 완료·legacy 이동 보류 (통합 계획 5단계/6단계 gate)

- A1 기준선 반복 run `20260919T033335_956e423a0508`은 최초 run과 실행별 ID를 제외한
  입력/코드/비교 키, 거래, 신호, 체결, 거절, 일별 포지션, 예외, Scorecard가 모두 동일하다.
- 교집합 run `a1_bollinger_confirmation_core/20260919T035227_f06558e11141`은
  Donchian20 AND Bollinger 상단 진입, Bollinger 하단 OR 20세션 청산, Donchian score 랭킹,
  10 lot/고정 2,000달러, 왕복 0.2% 비용으로 COMPLETED다.
- 조합 완료 거래 1,433건/미청산 9건, 평균 1.4964%, 중앙값 1.0463%, 승률 54.7802%,
  atom 청산 247건/20세션 청산 1,186건, 엔진 예외 0건이다. 모든 진입은 원본 교집합,
  모든 atom 청산은 원본 하단 이탈과 일치했다.
- 비교는 `results/a1_atom_stage5_comparison_20260919.csv`와
  `reports/a1-atom-stage5-comparison-20260919.md`에 기록했다. 조합은 평균 수익과 완료 거래
  고정금액 손익이 낮아 자동 승격하지 않는다.
- 6단계 감사 결과 기존 예약·일일 운영의 legacy 직접 의존성이 남아 파일 이동은 보류했다.
  `docs/strategy_evaluation/LEGACY_MIGRATION_AUDIT.md`의 gate와 사용자 승인 후 재개한다.

## 2026-09-19 공통 스냅샷 확정·원자 재생성 완료 (통합 계획 1~2단계)

- 새 원자 연구 기본값은 `experiments/profiles/atom_universe_v1.json`의 Core 고정
  거래대상 500종목과 별도 벤치마크 SPY, 2015~2025, manifest e2be552e다. 과거 거래대상
  501종목 자료는 감사용으로 보존한다.
- basic `20260918T171457_ba5c9a201918`: 6개 원자/553,071 신호.
- expanded `20260918T171424_66921a6fe530`: 21개 우선 이벤트 + 외부 패널 원자 4개,
  외부 boolean 59개와 기술/패턴 wide 값. 일별 피처 1,334,265행,
  sparse 신호 1,569,718행에는 외부 복합 감사 진입도 포함한다.
- panel `20260918T174531_3860fcd4a165`: 19개 원자/278,509 신호,
  일별 피처 1,334,265행. 2014년 PCA 준비 구간의 유효 유니버스 부족 3건은 예외로 보존한다.
- 공통 인덱스 `experiments/signal_atoms/20260918T174625_core_universe_bundle/`에
  manifest, atom_catalog.json, core_input_selection.json, exceptions.csv를 저장했다.
  catalog는 sparse 50개 + wide 131개 항목이며 연속값/상태도 포함하므로
  181개 독립 전략 또는 181개 단일 진입 predicate라는 뜻은 아니다.
- 세 실행의 snapshot hash/기간/종목/중복/NYSE 종가 가용시각 검증 완료,
  외부 32개 진입 재조합 exact/14,000 원본 함수 비교 불일치 0, 관련 테스트 59개 통과.
  실제 Core 어댑터로 basic/external/panel 입력을 읽었으며 중복 0건이다.
- FDXF/HONA/HUBB 원천 예외 3건 유지. ETF 보조 factor는 legacy auto-adjusted
  별도 입력이며 hash를 보존했다. 과거 PCA/RMSE 패리티 실패는 해제하지 않는다.
- 대표 단일 atom의 전략 설정과 Core 통합 백테스트는 완료했다. 교집합·청산 atom·포트폴리오
  확장과 과거 코드 이동은 아직 진행하지 않았다.

## 2026-09-19 원자 신호 → Core 통합 시작

- `strategy_evaluation/atom_inputs.py`를 추가해 보존된 원자 실행의 명시적 allow-list를
  Core point-in-time 피처 계약으로 변환한다. 원본 신호와 manifest 해시는 실행 메타데이터에 기록한다.
- 전략 진입 DSL은 `{"atom":"A"}` 단일 원자를 허용하며 `all/any/not` 조합도 같은 경로를 사용한다.
  두 개 이상의 원자를 요구하지 않고, ranking을 생략하면 Core 고정 tie-break를 사용한다.
- 1단계는 희소 `signals.parquet` 연결 범위였다. 일일 운영 전환은 아직 완료하지 않았다.
- 2단계에서 `atom_features.parquet`와 `panel_atom_features.parquet`의 명시적 컬럼 allow-list를
  Core 입력에 연결했다. 숫자·boolean·범주 상태를 구분하며 세션 종가 가용시각과 원본 해시를 보존한다.
- 2단계 당시 55개는 고유 텍스트 라벨 수였다. 3단계에서 전략별 상태 전이 의미를 분리해
  59개 단일종목 구성요소 + 4개 패널 선택, 총 63개 전략별 ID로 정정하고 실제 행을 생성했다.
- 원자 canonical `20260918T165543_e1bca133f937`: 501종목/2015~2025, 일별 행 1,337,031개,
  패널 신호 29,994개다. 저장된 원자 재조합과 이전 외부 canonical 진입 키 패리티는 32/32 exact,
  종목별 14,028개 원본 함수 비교도 불일치 0건이다. 청산/체결/성과 패리티가 아니다.
- 계산을 `src/trading_signals/primitives/`에 이식했으며 원자 replay와 Core의 루트
  strategy/events/features/config/data_fetch/backtest import를 제거했다. 기존 일일 운영과 파일은 유지했다.
- Core 고정 스냅샷은 HUBB 제외 500종목(e2be552e manifest), 과거 외부 canonical 입력은
  501종목 staging(e985a88c manifest)으로 다르다. Core는 원자 입력 snapshot hash 불일치를 차단한다.
  500종목 실행 `20260918T164132_f07d1aa8815d`는 동일 입력에서 함수 재조합 불일치 0건이지만
  501종목 과거 원장과 비동등하므로 해당 원장과 같은 버전으로 승격하지 않는다.

## 2026-09-18 원자 신호 재실행

- 과거 조합 전략을 독립 신호로 분해하는 `src/trading_signals/` 계층을 추가했다.
- 현재 우선 원자는 RMSE2 하단 이탈, 볼린저 상·하단 이탈, S8, S13, S3/A1 공통
  Donchian20 돌파다. 청산·랭킹·포트폴리오 조건은 신호 파일에 섞지 않는다.
- 고정 Primary 현재 S&P 500 스냅샷을 2015-01-01~2025-12-31로 재실행한 canonical run은
  `experiments/signal_atoms/20260918T101327_b30de61011d5`다. 501개 가격 가용 종목,
  신호 554,205행, 원천 데이터 예외 FDXF/HONA 2건이며 자동 보정하지 않았다.
- 원자별 `(atom,ticker,date)` 및 `signal_id` 중복과 `available_at` 결측은 0건이다.
  S8/S13/S3 레거시 후보 원장과의 진입 키 재현율은 각각 99.9996%/99.4965%/100%다.
  이는 청산·체결·성과 패리티가 아니다.
- 같은 종목·같은 날 교집합은 별도 `overlap_summary.csv`에 기록했지만 조합 전략 승인이나
  수익률 실험으로 간주하지 않는다. 과거 파일은 패리티 감사를 마치기 전 이동하지 않았다.
- 우선순위 3의 채널 변형·RMSE touch·추세선 돌파·multiple-low retouch와 기술/패턴
  상태 원자를 구현했다. 기술/패턴 상태는 `atom_features.parquet`, 희소 이벤트는
  `signals.parquet`에 분리한다.
- 가격 기반 외부 전략 32개(단일종목 28, 횡단면/월간 패널 4)를 `src` 내부에
  내재화했다. expanded canonical run은 `20260918T141913_dbf528dd773c`이며 현재
  501종목, 2015~2025, 피처 1,337,031행, 신호 1,542,978행, 신호 유형 53개다.
- 32개 외부 전략 누락, signal_id/`(atom,ticker,date)` 중복, available_at 결측은 모두
  0건이다. Q/SNDK의 짧은 이력은 채널만 unavailable로 두고 다른 원자는 보존했다.
  예외는 원천 데이터 FDXF/HONA 2건이다. 이는 진입 신호 재생이며 성과·청산 패리티가 아니다.
- 보존된 외부 원본과 동일 스냅샷·기간으로 비교한 코드 이식 신호 패리티는 32/32
  `exact_match`, 불일치 키 0건이다. 새 재생의 `external_runtime_dependency`는 null이다.
  이전 `20260918T121342_c07439f053a1`은 외부 의존성과 C3 격자 차이로 무효 표시했다.
- 패널 기반 SR_RMSE2/SR_MR/SR_REV/PCA_RMSE2/PCA_MR/RES_MOM/SN_MOM의 19개
  버전 원자를 구현했다. canonical run `20260918T131623_177d4e208f3d`는 501종목,
  피처 1,337,031행/43열, 신호 279,075행이며 키 중복·가용시각 결측은 0건이다.
- 과거 후보 원장과 공통 기간의 신호 패리티는 전체 가중 recall 66.53%다. 섹터 반전
  97.36%, 잔차 모멘텀 97.61%, 섹터중립 모멘텀 94.44%는 높지만 PCA 39.01%,
  섹터 OLS 전체 70.39%(RMSE2 37.05~42.66%)는 비동등하다. Primary split-only와
  과거 auto-adjusted 가격, 시작점 기반 21일 재적합 격자 차이를 보정하지 않았다.

## 현재 위치

- 새 연구 엔진: `strategy_evaluation/engine.py`; 실행: `./run_research.ps1 run ...`.
- JSON 조합/threshold/제거 실험, 원장 분리, 고유 run_id, 스냅샷/코드 해시 기록을 구현했다.
- 새 Core에 실데이터 SMA20 pilot과 TRENDBREAK 대표 실행을 추가했다. 활성 Core 체결 계약은 신호일 종가 단일 방식이다. TRENDBREAK AAPL/NVDA 2015~2025 종가 실행에는 왕복 수수료 0.2%를 적용했다.
- next-open 제거 후 canonical 종가 재실행은 `20260916T112016_d6b1676f5d95`다. 완료 47건, 미청산 1건, 엔진 예외 0건이다.
- 입력 준비 검사(preflight)를 실제 실행에 연결했다. 출처 검토·가격·캘린더·준비기간 부족은 DATA_BLOCKED로 보존한다.
- SMA20 기준 피처 생성 → 공통 조합 엔진 → 일지 저장을 합성 입력으로 확인했다. 완료 50건, 모두 5거래일 보유. RMSE2 이식 완료를 뜻하지 않는다.
- 현재 체결·Primary·준비검사 관련 테스트 37개 통과. 다음 시가 지연 체결, 마지막 날 미체결, 비용 순수익, 피처 미래값 변경 불변성, 결측 세션, 실데이터 준비 부족 차단을 포함한다.
- 이전 작업 기록상 관련 테스트 35개 통과. 이 문서 생성은 백테스트 재실행이 아니다.
- 실제 Primary 입력은 검증·고정했다. snapshot `6e377cef...eb22f`, 가격 1,451,980행, 거래대상 500종목과 별도 SPY 벤치마크, 명시적 예외 FDXF/HONA/HUBB다. 2025-03-03~08-29 전체 유니버스 SMA20 pilot과 2015~2025 AAPL/NVDA TRENDBREAK 대표 체결 비교를 완료했다. 전체 500종목의 2015~2025 전략 평가는 아직 실행하지 않았다.
- 기존 일일 운영은 `daily_one_click.py` → 기존 포트폴리오 경로다. 전체 운영 엔진 전환은 미완료.
- Top 5%는 양수 거래 이익 집중도(`TOP_5PCT_POSITIVE_PROFIT_SHARE_V1`)로 확정했다. 양수 거래가 없으면 null/N/A다. 기존 결과의 공식을 새 Core 공식으로 간주하지 않는다.
- 후보 판정은 `HUMAN_REVIEW_NO_AUTOMATIC_PROMOTION_V1`로 확정했다. 실행 성공과 후보 승격을 분리하고, 초기에는 비교표를 사람이 검토해 HOLD/REJECT/CANDIDATE를 기록한다.

## 어디서 무엇을 읽는가

- 파일 지도·일지 명세: `docs/strategy_evaluation/FILE_STRUCTURE.md`.
- 이미 시험한 것: `EXPERIMENTS.md` → `experiments/legacy_catalog.csv` / `registry.csv`.
- 미시험/차단 후보: `IDEAS.md`. 세부 결정 대기: `question.md`.
- 구현 계약: `docs/strategy_evaluation/WORKFLOW.md`. 시간순 이력: `progress.md`.

## 다음 작업의 조건

현재 S&P 500 및 2015~2025 탐색·재검증은 2026-09-15 사용자 확정.
같은 범위를 3년 묶음(마지막 2024~2025 포함)으로 나눠 각 묶음에서 연속 6개월 구간 하나를 추출한다. 선택 연도는 서로 연속되지 않는다. 독립 OOS가 아니며 고정 구간·seed는 experiments/profiles/random_revalidation_v2.json에 있다. 이전 연도 전체 평가 v1은 비활성 이력으로만 보존한다.
실데이터는 무료 공급자 우선 조사·검증, 요건 미충족 시 차단하고 사유 목록 보존으로 사용자 확정.
Yahoo 전체 현재 구성종목 수집과 raw/split-only·2014~2025 캘린더 검증을 완료했다. 현재 구성종목 사용에 따른 생존편향은 그대로 명시한다.
공급자별 상태: data/provider_audit/20260915/provider_status.csv, docs/strategy_evaluation/FREE_PROVIDER_AUDIT.md.
2015 이전/2025 이후 검증은 추후 별도 진행하며 기존 열람 여부를 확인한다.
후속 구현·명령: `docs/strategy_evaluation/READINESS.md`.
Primary 고정과 기술 기준 실행을 완료했다. 공통 엔진은 신호일 종가 체결만 지원하고 왕복 비용을 fill/거래 원장에 기록한다. next-open 비교 실행은 과거 연구 이력으로만 남기며 활성 프로필에서는 제거했다. 장중 ATR stop은 아직 구현하지 않았으므로 기존 stop 포함 원장과는 비동등한 별도 no-stop 버전이다.
`src/`에는 2026-09-18부터 새 원자 신호 계층만 만들었다. 기존 소스 전체와
`data/raw/`, `data/processed/`의 물리적 이동은 아직 하지 않았다.
재실행 전 EXPERIMENTS와 같은 설정/입력 해시를 확인한다. 과거 가설·실행시각을 소급 작성하지 않는다.

## 2026-09-23 RMSE2 × 다른 atom 동일일 AND 탐색

- 소스 `20260922T124005_f7f0f168034c`의 완료 1R RMSE2 사건 18,026건에 대해,
  같은 티커·같은 신호일의 다른 실행 가능 atom 16개를 교집합했다.
- 표본 100건·8개 연도 기준을 통과하면서 보유세션당 수익률을 높인 것은
  `s8_volatility_breakout` 하나였다. 392건(2.17%)에서 0.4153% → 0.5890%로
  +0.1738%p였고 비용 민감도 후에도 0.4963%였다.
- 기존 ATR≥4.5%·SPY60≤-7% 필터 위의 추가 AND는 모두 8개 연도 기준을 통과하지
  못했다. 사후 탐색이며 Core 포트폴리오/OOS 결과가 아니다.
- 결과: `results/rmse2_atom_and_analysis/20260923T130014Z/`.
