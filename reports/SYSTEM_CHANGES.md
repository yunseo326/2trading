# System Changes

핵심 pipeline의 구조, 계산 의미, 파일 계약 또는 사용법이 바뀌면 기록한다. 단순 실행 결과는 `progress.md`와 registry에 남긴다.

## 2026-09-23 — strategy-exit 후보 고정 후속분석 경로

- 500종목 사후분석에서 선택된 조건과 복합신호를 조건 발견 167종목과 별도 333종목으로
  나누어 재검사하는 `strategy_candidate_followup.py`와 versioned profile을 추가했다.
- 원 완료 run은 수정하지 않는다. 왕복비용 0.2% 차감 후 기하 보유세션당 수익률,
  하위 꼬리, 연도·청산사유와 신호 중복을 새 run에 기록한다.
- Core engine, pipeline metric, 기존 posthoc 산출물과 일일 운영은 변경하지 않는다.
  고정 사후조건 재검사이며 Core/CAGR/독립 시간 OOS 결과로 승격하지 않는다.
- 신규 metric 테스트와 기존 strategy-exit 테스트 합계 6개가 통과했다.

## 2026-09-22 — 두 사후 청산분석의 전체 500종목 보완·병합 경로

- 기존 두 167종목 완료 run을 수정하지 않고 동일 여집합 333종목만 별도 child run으로
  계산하는 `POSTHOC_ALL_UNIVERSE_V1`을 추가했다.
- 합집합·중복 ticker·거래 shard 소속을 검증하고 거래 원장, 500종목 기준 기술통계와
  유니버스 초과수익률을 다시 계산한다. 진입 parity와 atom mapping 차단을 보존한다.
- 모델 중요도·후보 규칙은 각 shard 출처를 명시해 보존하며 500종목 통합 재학습이나 OOS
  결과라고 주장하지 않는다. AI 해석 가이드를 함께 생성한다.
- 기존 V1/V2/Core/pipeline, 부모 run, 일일 운영에는 영향이 없다. 사전검증 PASS와 결합
  핵심 테스트 5개 통과를 확인했다. 전체 333종목 보완 계산은 아직 실행하지 않았다.

## 2026-09-22 — Canonical atom 전체 청산분석 registry 추가

- catalog 181개 selector를 정확히 한 번 열거하는 별도 atom-exit 경로를 추가했다.
- 독립 sparse long-entry 18개는 ATR(14) 2배 fallback stop, 1·2·3R, 저장 paired exit로
  분석한다. atom에 원 stop이 없다는 한계를 registry와 보고서에 표시한다.
- 상태/구성조건 131개, panel 19개, 매도전용 9개, composite component 4개는 원인 없는
  임의 거래로 바꾸지 않고 명시 차단한다.
- 기존 atom, V1/V2, strategy-exit 결과와 Core/pipeline은 변경하지 않는다. smoke
  `20260922T062543_84ccd56cca37`은 15/15 및 verify PASS, 관련 핵심 테스트는 5/5다.

## 2026-09-22 — 저장 매수 신호의 전략별 청산 사후분석 경로 추가

### 변경 이유

기존 1·5·20세션 고정 선행수익률 대신 각 single-name 전략의 원 손절과 고유 매도조건을
사용하고, 일반 종목은 1·2·3R별 결과를 비교할 독립 경로가 필요했다.

### 변경 내용

- canonical external 저장 매수 사건을 그대로 읽고 source 함수 재계산 진입과 exact parity를
  요구하는 `STRATEGY_EXIT_POSTHOC_V1`과 PowerShell 진입점을 추가했다.
- 같은 봉 충돌은 STOP → TARGET → 종가 rule exit → max hold 순서로 처리하고 gap 체결을
  반영한다. C1/C2/S10/S15/S17/S20의 맞춤청산과 S21의 5세션 상한을 registry에 고정했다.
- 500개 중 결정적으로 고른 167개 pilot profile과 3개 대표 smoke profile을 추가했다.
  SPY는 비거래 벤치마크이며 횡단면 네 전략은 이 single-name R pilot에서 제외한다.
- V1 common/시장 feature와 V2 source-native feature를 함께 모델·규칙 탐색에 사용한다.

### 계산·호환성 영향

V1/V2 코드·정의·완료 run과 기존 Core/pipeline 결과는 수정하지 않는다. 이 분석은 저장 진입
사건별 청산 사후 비교이며 슬롯·현금·비용이 있는 포트폴리오 성과나 OOS 증거가 아니다.
S10 맞춤 함수 설명의 10세션 상한은 원문 규칙이 아닌 근사 안전장치이므로 고정 보유기간을
제거한다는 계약에 맞춰 생략했다. S22에도 임의 시간 상한을 두지 않는다.

### 확인 방법

`tests/test_strategy_exit_posthoc.py`의 핵심 5개 테스트와 smoke run
`20260922T011827_e918ca24efc5`를 사용한다. smoke는 9/9 처리 단위, 진입 parity 불일치 0,
완료검증 PASS이며 시장/common 및 native 후보 감사행을 모두 생성했다.

## 2026-09-20 — ATOM_POSTHOC_V1 사후분석 경로 추가

### 변경 이유

기존 `ATOM_EDA_V1`을 보존하면서 canonical 181개 항목의 horizon별 특성·위험·설명 가능한
후보를 동일한 입력·통계·모델·검증 계약으로 생성할 경로가 필요했다.

### 변경 내용

- `atom-posthoc` 최초분석/상태확인/완료검증/재개/registry 재생성 인터페이스를 추가했다.
- 공통 causal feature, Core와 같은 SPY 200DMA 국면, 1/5/20세션 수익률·SPY/유니버스 대비,
  MAE/MFE·집중도·상하위 사례·시간순 purge fold와 고정 모델 진단을 구현했다.
- 최소 표본·후보 tie-break·NO_IMPROVEMENT·결측 NOT 차단·위험 경고·민감도·paired calendar-block
  bootstrap을 manifest와 감사 산출물로 보존한다.
- atom/horizon 체크포인트, 시도 로그, 실행 잠금, 입력/코드/환경 일치 재개, 출력 해시 검증과
  manifest 기반 registry를 추가했다.

### 계산·호환성 영향

기존 atom, `ATOM_EDA_V1`, Core/pipeline 결과와 일일 운영은 변경하지 않는다. 결과는 비용·배당·
포지션 제한 없는 전체기간 사후 가격수익률이며 독립 OOS 또는 신규 atom 승격이 아니다.

### 확인 방법

`tests/test_atom_posthoc.py`와 기존 EDA/Core 회귀 테스트를 실행한다. 실제 smoke run
`20260920T084917_274a2c1d7809`는 6개×3 horizon 18/18, 완료검증 PASS이며 재개 완료 run
`20260920T085810_ef2c154ab94d`와 실행 메타데이터 외 분석 파일 15종의 SHA-256이 모두 같다.

## 2026-09-20 — Atom EDA를 experiments 연구 기록으로 승격

### 변경 이유

Atom EDA는 단순 파생 보고서가 아니라 이후 atom 선택·조건 분석의 재현 가능한 근거이므로,
`results/`가 아닌 공식 연구 기록 계층과 검색 색인이 필요했다.

### 변경 내용

- 기본 결과 경로를 `experiments/atom_eda_runs/<eda_run_id>/`로 변경했다.
- `registry.csv`를 manifest에서 재생성하며, atom 목록, horizon, snapshot/catalog/profile hash와
  run 경로를 검색할 수 있다. `./run_research.ps1 atom-eda-index`로 수동 재생성할 수 있다.
- 기존 EDA 두 실행을 출력 해시 검증 후 새 경로로 이동했다. 이전 `results/atom_eda/`에는
  호환 안내만 남긴다.

### 계산·호환성 영향

EDA의 계산, 원자 생성물, Core run, pipeline run은 변경하지 않았다. 기존 결과의 파일 내용과
manifest에 기록된 출력 해시는 이동 전후 모두 일치한다.

### 확인 방법

`experiments/atom_eda_runs/registry.csv`의 두 완료 실행과 각 manifest의 output hash를 확인한다.

## 2026-09-20 — S8 Core 사후분석 번들 추가

### 변경 이유

S8 공통계약의 수익이 소수 성공에 의존하는지와 큰 성공의 신호일 조건을 실제 Core 거래
원장에서 분리해 감사할 필요가 있었다.

### 변경 내용

- `analyze_s8_posthoc.py`가 완료된 S8 Core 거래·신호 원장과 같은 snapshot 가격을 읽어
  수익 집중도, 상위 거래 제거 민감도, 신호일 조건, 조건 분위수·조합과 연도별 안정성을 쓴다.
- 결과는 `results/s8_posthoc_analysis/<analysis_run_id>/`에 입력·코드·출력 해시와 함께
  versioned 저장한다.
- 상위 성공은 완료 거래 전체 중 순수익률 상위 5%로 정의하고, 조건 조합은 최소 100거래로
  제한한다.

### 계산·호환성 영향

기존 atom, Core, pipeline 결과는 바꾸지 않는다. 기존 same-day-close 연구 계약을 그대로
읽는 사후 설명 분석이며 새 전략, EDA, 독립 OOS 검증 또는 자동 승격이 아니다.

### 확인 방법

`tests/test_s8_posthoc.py`의 집중도와 prior-range 계약 테스트 및 실제 실행
`results/s8_posthoc_analysis/20260920T062557_545c851b0876/`을 확인한다.

## 2026-09-20 — versioned atom EDA 경로 추가

### 변경 이유

완료된 atom run을 소급 수정하지 않고 catalog의 sparse, boolean, 숫자/상태 atom을 같은
기준으로 먼저 탐색할 수 있는 재현 경로가 필요했다.

### 변경 내용

- `./run_research.ps1 atom-eda` 명령과 `strategy_evaluation/atom_eda.py`를 추가했다.
- 결과는 `experiments/atom_eda_runs/<eda_run_id>/`에 저장하고 catalog, profile, snapshot, 원본 atom,
  분석 코드와 출력 해시를 manifest에 기록한다.
- 빈도·기간/종목 커버리지·연도별 분포·값 분포·종목 집중도와 1/5/20 고정 시장 세션 뒤
  split-adjusted 종가 선행수익률을 출력한다.
- catalog에서 같은 ID가 sparse 사건과 wide 상태로 함께 존재하면 `ID@storage`로 구분한다.

### 계산·호환성 영향

기존 atom, Core, pipeline 산출물은 변경하지 않는다. 선행수익률은 비용·포지션 제한·랭킹·
겹치는 사건 제거가 없는 EDA이므로 전략 성과, 독립 OOS 또는 pipeline 비교 결과가 아니다.

### 확인 방법

`tests/test_atom_eda.py`의 합성 sparse/boolean/numeric 검증과 실제 대표 3개 atom 실행
`experiments/atom_eda_runs/20260920T061151_c35d840a2aa8/`을 확인한다.

## 2026-09-19 — 단일 연구 시스템 문서 기준화

### 변경 이유

신규 전략 주문법, 단일·조합 전략 사용법, 결과표 구성과 보고서/원장 열람 기준을 현재 실제 pipeline 구조에 맞춰 한 체계로 고정하기 위해 변경했다. [Notion 프로젝트 시스템 템플릿](https://app.notion.com/p/3db0dd81f24d801a91dcef2cfa4fd0d6)은 역할 대응 참고 자료로만 사용했다.

### 변경 내용

- `AGENTS.md`를 단일 pipeline 중심 규칙과 Source of Truth로 재작성했다.
- 루트 `README.md`에 자연어 주문 예시, 실행법, 결과 열람 순서와 핵심 구조를 추가했다.
- `docs/strategy_evaluation/SYSTEM_GUIDE.md`에 상세 사용 설명서와 Notion 역할 대응표를 추가했다.
- `strategy_evaluation`, `src`, `experiments` 하위 핵심 폴더, `data`, `tests`, `reports`에 책임별 README를 추가했다.
- pipeline 실행 보고서와 `reports/`의 교차 실행 보고서를 구분했다.

### 계산·호환성 영향

문서와 작업 규칙만 변경했다. atom 계산, Core 체결, 거래 지표, 기존 run 산출물과 일일 운영은 변경하지 않았다.

### 확인 방법

루트 `README.md`의 문서 지도에서 목적별 기준 문서를 찾고, 공식 pipeline 명령과 기존 완료 manifest가 그대로 유지되는지 확인한다.
## 2026-09-19 — wide-only atom pipeline 입력 수정

- 원인: 외부 A2처럼 요청 atom이 모두 `external_atom_features.parquet`의 wide boolean인
  pipeline에서도 effective definition에 빈 `atoms: []`가 생성됐고, Core의 명시적
  allow-list 검증이 이를 거부했다.
- 변경: `strategy_evaluation/pipeline.py`가 sparse atom이 하나 이상일 때만 `atoms` 키를
  주입하도록 수정했다. wide-only family는 `wide` 입력만 전달한다.
- 영향: 기존 sparse/mixed pipeline 의미는 바뀌지 않는다. 실패 run
  `20260919T113925_a55c2bcd4ae5`는 감사 이력으로 보존하며 같은 정의의 후속 실행은 새
  run ID를 사용한다.
- 확인: wide-only 회귀 테스트를 추가했고 `test_research_pipeline.py`와
  `test_atom_core_integration.py` 합계 12개가 통과했다.
# 2026-09-21 — ATOM_POSTHOC_V2 native feature 매핑

## 변경 이유

V1 전체 run의 181개 중 175개 selector는 atom 고유값 없이 공통 feature만 분석했다. V1의
코드·정의·입력 해시와 완료 산출물을 보존하면서 canonical 원계산값을 후보 진단에 연결할
별도 version 계약이 필요했다.

## 변경 내용

- 독립 모듈 `strategy_evaluation/atom_posthoc_v2.py`와 PowerShell 진입점
  `run_atom_posthoc_v2.ps1`을 추가했다.
- 175개 selector를 `id@storage`까지 포함해 한 번씩 열거하는 정적 mapping registry와
  생성기를 추가했다. 원 run·파일·열·SHA-256·파라미터·변환·가용시각·근거·신뢰도를 기록한다.
- HIGH/MEDIUM만 모델과 후보에 허용하고 LOW proxy·common-only fallback은 금지했다.
  차단은 `MAPPING_BLOCKED` 코드와 이유를 의무화했다.
- native feature를 후보 탐색 합집합에 강제 포함하고 V1 outcome 완전일치 표와 HTML을
  완료 산출물에 추가했다.
- 범주형·boolean, 절대가격 상대거리, 비유한값과 all-missing native를 명시 처리하고
  checkpoint 기반 상태·검증·재개·registry 재생성을 제공한다.

## 계산·호환성 영향

V1 해시에 포함된 `atom_posthoc.py`, `__main__.py`, `regime.py`와 V1 run은 수정하지 않았다.
V2의 feature·모델·후보만 달라질 수 있으며 사건 모집단과 outcome은 같은 selector/horizon의
V1 값과 정확히 일치해야 한다. 결과는 전체기간 사후 내부 진단이며 OOS 증거가 아니다.

## 확인 방법

`tests/test_atom_posthoc_v2.py`, 12 selector × 3 horizon 실제 smoke의 `--verify-run`,
`v1_comparison.csv`, 반복 실행 산출물 해시 비교와 기존 V1 전체 run의 `--verify-run`을 확인한다.

최종 smoke `20260921T032037_bec58472b1f2`와 반복 run
`20260921T034159_9e68356b6393`은 각각 36/36 `PASS`다. external 대표 두 selector의
1,334,265행 boolean parity 불일치 0, V1 비교 36/36 일치, 메타데이터·HTML 제외 분석
파일 20/20 SHA-256 동일이다. 실행시간 1,253.0/1,361.2초, 관측 peak working set
3,735.0 MiB다. V2 11개와 기존 관련 64개 테스트가 통과했다.
## 2026-09-24 — XS_MOM MOM126 canonical panel atom 추가

### 변경 이유

레거시 `Short Cross-sectional Momentum/MOM126`은 실제 거래와 gross CAGR 기록은 있었지만,
같은 126세션·월말 Top-10 규칙의 canonical atom과 공식 pipeline 기록이 없었다. 유사한
A3 90세션 Top-5를 동일 전략으로 오인하지 않고 공식 연구 경로로 평가하기 위해 추가했다.

### 변경 내용

- `panel_replay.py`에 126세션 절대 가격수익률과 월말 횡단면 Top-10 selection atom
  `cross_sectional_momentum_top10_126d`를 추가했다.
- 전략 정의 `panel_xs_mom_126d_core_2015_2025.json`과 공식 pipeline 정의
  `panel_xs_mom_126d_core.json`을 추가했다.
- panel family 설명과 126세션 수익률 known-answer 테스트를 갱신했다.

### 계산·호환성 영향

기존 완료 atom과 pipeline 산출물은 수정하지 않는다. panel generator 코드 해시가 바뀌므로
새 코드는 과거 panel run을 exact match로 재사용하지 않으며, 새 panel run과 bundle을 별도
생성했다. 새 Core 결과는 신호일 종가·20세션·고정 notional·왕복 0.2% 계약이므로 과거
다음 시가·무비용·NAV 비례 CAGR과 비동등하다.

### 확인 방법

새 atom run `20260924T052726_40fc950a0e13`, bundle
`20260924T052923_core_universe_bundle`, pipeline `20260924T054431_d03d1a8497b1`을 확인한다.
관련 테스트 44개 통과, 신호 1,320개와 월말당 10개, Scorecard `MATCH`, 엔진 예외 0,
SPY 거래 0을 확인했다.
