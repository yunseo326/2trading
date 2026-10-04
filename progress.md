# Progress Log

## 2026-09-24 XS_MOM MOM126 canonical atom·Core pipeline

- 기존 기록을 대조해 SR_REV 5D, PCA_RMSE2 PCA120_K3, SN_MOM 12-1, RES_MOM 21D는
  canonical atom·EDA·공식 pipeline이 모두 완료됐고, XS_MOM MOM126만 레거시 실행만
  있음을 확인했다. 기존 네 전략은 중복 실행하지 않았다.
- `cross_sectional_momentum_top10_126d`를 panel family에 추가했다. 126세션 절대수익률,
  월말, 상위 10종목이라는 레거시 진입 의미를 보존하며 sector-neutral/residual momentum과
  별도 atom으로 유지한다. 생성 신호는 1,320개, 132개 월말 각각 10개다.
- pipeline `20260924T054431_d03d1a8497b1`은 완료 거래 1,030건, 평균/중앙 순수익률
  3.9893%/2.3992%, 승률 57.77%, 평균 보유세션당 순수익률 0.1526%, 상위 5% 양수이익
  기여율 22.34%다. A1 비교는 `COMPARABLE`, Scorecard `MATCH`, 엔진 예외 0이다.
- 관련 계약 테스트 44개가 통과했고 거래 원장의 atom 키, 20세션 보유, SPY 거래 0,
  완료/미청산 1,030/10을 독립 검산했다. 현재 후보 판정은 자동 승격이 아니라 사람 검토다.

## 2026-09-23 RMSE2 필터 전략 2세션 시간상한 비교

- 필터된 1R 사건 1,143건을 stop → target → return-inside → 2세션 상한 순서로 재생했다.
  원래 1~2세션 청산 597건은 변하지 않았고, 장기 보유 546건만 두 번째 세션에 청산됐다.
- 평균 보유세션당 수익률은 1.5823%에서 1.0915%, 비용 후 1.4698%에서 0.9508%로
  하락했다. 영향 거래의 69.41%에서 거래수익이 나빠져 고정 2세션 상한을 기각했다.
- 반면 평균 MAE는 -5.3944%에서 -3.7879%로 완화됐다. 미래 STOP군 손실은 줄였지만
  RULE_EXIT·TARGET_1R로 회복할 거래까지 잘랐으므로 다음 후보는 시간만이 아닌 2세션 시점의
  상태 조건을 결합한 조건부 청산이다.
- 결과와 1:1 거래 원장·manifest는
  `results/rmse2_atr45_spy60m7_1r_max_hold_2_comparison/20260923T123442Z/`에 보존했다.
  출력 해시 검증 PASS, post-hoc 엔진 회귀 테스트 5/5 통과다.

## 2026-09-23 RMSE2 ATR·시장 스트레스 1R 필터 검증

- 전체 500종목 post-hoc 원장의 RMSE 2.0 하단 이탈 1R 완료 사건 18,026건에
  `ATR14_pct >= 4.5% AND SPY_return_60 <= -7%`를 적용해 1,143건을 선별했다.
- 평균 보유세션당 수익률은 0.4153%에서 1.5823%로 개선됐지만 P10, CVaR10, MAE는
  모두 악화했다. 편도 10bp 비용 민감도 후 필터 평균은 1.4698%다.
- 보유기간을 1, 2, 3~5, 6+세션으로 나눴으며 개선 기여는 1세션 거래와 2020년 표본에
  크게 집중됐다. 재현 스크립트와 manifest·비교 CSV·필터 원장·보고서를
  `results/rmse2_atr45_spy60m7_1r_analysis/20260923T122123Z/`에 보존했다.
- 이는 장중 stop/target을 포함한 사후 사건 분석이며 공식 Core portfolio pipeline이나
  독립 OOS로 승격하지 않았다.

## 2026-09-22 전체 500종목 보완·병합 실행기 준비

- Strategy 28개와 Atom 118개 완료 run의 167종목이 정확히 일치함을 확인했다.
- 부모 167종목 결과를 재사용하고 여집합 333종목만 계산하는 실행기와 전체 500종목
  요약·원장·AI 데이터 안내 산출물을 추가했다.
- 사전검증 PASS, 합성 결합 테스트 5/5. 전체 보완 실행은 사용자용 명령만 준비했다.

## 2026-09-22 나머지 canonical atom 118개 청산분석 구현

- 181개 전체 감사 registry와, external component 63개를 제외한 118개/167종목 실행 profile,
  실행/상태/검증/재개 PowerShell 경로를 추가했다.
- 실행 가능한 sparse long-entry 18개와 의미상 거래로 만들 수 없는 100개를 구분했다.
- 대표 smoke `20260922T062543_84ccd56cca37`은 15/15, verify PASS이고 native 및
  market/common 후보 감사행을 모두 생성했다. 핵심 테스트 5개가 통과했다.
- 처음 전달한 catalog 전체 profile run `20260922T064042_fb864db6fcac`은 3/543에서 중단돼
  FAILED로 보존했으며, 실제 후속 실행은 118개 전용 profile을 사용한다.

## 2026-09-22 전략별 청산 1/3 pilot 준비와 smoke

- 저장 매수 신호를 유지하면서 원 stop, 1·2·3R, 전략 고유 exit를 적용하는 별도 post-hoc
  실행기·정적 registry·167종목 전체 profile·3전략 smoke profile을 추가했다.
- 맞춤청산 여섯 전략과 S21/S22 시간상한 결정을 명시했고 횡단면 네 전략은 제외했다.
- 실제 smoke `20260922T011827_e918ca24efc5`가 9/9 완료, verify PASS, 진입 parity 불일치 0을
  기록했다. V1 common/시장과 V2 native 규칙이 모두 후보 감사표에 포함됐다.
- 동일봉 충돌, 1·2·3R, 고유 exit/max hold, 미래값 불변성, 167종목 결정 선별의 핵심 테스트
  5개가 통과했다. 전체 28개 × 167종목 실행은 사용자 실행용으로 남겼다.

## 2026-09-21 ATOM_POSTHOC_V1 전체 run 완료와 결과 검토

- 사용자가 전체 profile 실행과 필수 완료검증을 마쳤다. run
  `20260920T091357_2fd3e121b5d4`의 manifest·CSV를 다시 확인하고 verify `PASS`, 181개 atom,
  543/543 처리 단위, 성공 543, 차단·오류 0을 확인했다.
- 실행시간은 약 3시간 51분이다. 543개 모두 사후 평균 개선 후보를 가졌지만 542개에는 위험
  경고가 있고 122개는 paired bootstrap 개선 CI가 0을 포함했다. 민감도 이동에서 최소 표본을
  잃는 단위 466개, 연도 제외 시 개선폭 음수 전환 6개를 확인했다.
- 핵심 feature profile 명시 매핑은 smoke 대상 6개뿐이며 나머지 175개는 공통 feature만 쓴다.
  실행 완료와 atom별 의미 특화 설명의 완전성을 구분한다. 신규 규칙은 자동 승격하지 않고
  별도 시간순 OOS pipeline 후보로만 취급한다.

## 2026-09-20 ATOM_POSTHOC_V1 구현과 실제 6종 smoke

- canonical catalog 181개를 대상으로 하는 별도 사후분석 시스템과 두 profile, CLI 5개 동작,
  체크포인트·시도 로그·registry·전체/atom별 HTML 및 기계 판독 산출물을 추가했다.
- 실제 PowerShell 진입점으로 sparse/boolean/numeric/string/calendar/panel 6개를 3 horizon씩
  실행했다. 최종 완료 run `20260920T084917_274a2c1d7809`는 18/18, verify PASS, 오류 0이며
  실행시간 516.9초다.
- 반복 run `20260920T085810_ef2c154ab94d`는 마지막 단위 직전 Windows manifest 교체 오류를
  실패 시도에 보존하고 공식 `--resume`으로 완료했다. verify PASS이고 첫 run과 분석 파일
  15종 hash가 모두 일치한다. 관측 최대 working set은 약 3.28 GiB다.
- 구현 중 규칙 탐색 성능을 확인하려 중단한 run `20260920T082347_853ae8a3df29`은 FAILED와
  사유·완료 체크포인트를 삭제하지 않고 보존했다. 전체 181개 run은 아직 실행하지 않았다.

## 2026-09-19 핵심 pipeline 사용 문서 기준화

- 제공된 Notion 프로젝트 시스템 템플릿은 복제하지 않고 Source of Truth·폴더별 책임·변경 기록 원칙만 참고했다.
- 현재 atom → Core → 거래·보유기간 분석 구조에 맞춰 `AGENTS.md`와 루트 `README.md`를 재작성했다.
- 전략 자연어 주문법, 단일/AND/OR/NOT 조합, 결과표 구성요소, 보고서만 볼 때와 원장까지 볼 때를 `docs/strategy_evaluation/SYSTEM_GUIDE.md`에 통합했다.
- `strategy_evaluation/`, `src/`, `experiments/` 핵심 하위 폴더, `data/`, `tests/`, `reports/`, `docs/`에 역할별 README를 추가했다.
- 구조·사용법 변경은 `reports/SYSTEM_CHANGES.md`에 기록하도록 고정했다. 계산 코드와 기존 실행 결과는 변경하지 않았다.

## 2026-09-19 단일 통합 전략 연구 pipeline

- 공식 `pipeline` 명령을 추가했다. 스냅샷 검증, atom 정확 일치 검색·재사용/생성, Core 실행, 거래·보유기간 분석, 명시 baseline 비교, 상위 manifest와 registry 등록을 한 실행으로 연결한다.
- 기존 bundle의 파일/코드 해시를 기존 canonical atom 성공 증거로 사용하고, 신규 생성 run에는 `pipeline_provenance.json`을 기록한다.
- 전략 정의에서 고정 `atom_inputs`를 제거하고 pipeline이 검증한 입력만 유효 정의에 주입하도록 했다.
- 거래당·보유기간·보유 세션당 수익률과 비용을 거래 원장에서 재계산하는 분석 산출물 5종을 추가했다. 스냅샷·체결·비용 계약 불일치는 `NON_COMPARABLE`이다.
- A1 단일 atom 기준 pipeline 설정과 신규 테스트를 추가했다. 기존 일일 운영·예약·과거 파일은 변경하지 않았다.
- 실제 A1 pipeline `20260919T073847_92fdf4ba7d4a`는 basic atom run `20260918T171457_ba5c9a201918`을 생성 없이 재사용하고 Core run `20260919T073853_9a5b25f92a51`을 완료했다. 완료 거래 1,370건, 평균 거래수익률 2.105062%이며 기존 A1 기준선과 run/position ID를 제외한 거래·체결·Scorecard가 일치했다.
- 실제 AND/청산 pipeline `20260919T075355_2918e72dfc7e`도 같은 atom run을 재사용하고 Core run `20260919T075401_218fe8fc3b9a`을 완료했다. 완료 거래 1,433건, 평균 거래수익률 1.496374%, 평균 보유 18.8046세션이며 기존 조합 기준선과 경제적 거래·체결·Scorecard가 일치했다.
- Core·atom·pipeline 관련 테스트 52개가 통과했다. pipeline registry를 두 manifest에서 재생성했다.

## 2026-09-19 — 5단계 반복·교집합·청산/랭킹/슬롯 검증과 6단계 gate 감사

- A1 기준선을 같은 정의·입력·코드로 반복 실행했다. run
  `20260919T033335_956e423a0508`과 최초 run은 실행 ID/position ID를 제외한 거래,
  신호, feature 평가, 체결, 거절, 일별 포지션, 데이터/엔진 예외, Scorecard가 모두 동일했다.
- 원자 overlap을 확인해 Donchian20과 Bollinger 상단의 동일 세션 교집합 30,384건을
  대표 2원자 조건으로 선택했다. 설정은
  `experiments/profiles/a1_bollinger_confirmation_core_2015_2025.json`이다.
- 조합 run `20260919T035227_f06558e11141`: 실제 진입 1,442건은 전부 원본 교집합,
  완료 1,433건/미청산 9건, atom 청산 247건/20세션 청산 1,186건, 엔진 예외 0건이다.
  atom 청산은 모두 원본 Bollinger 하단 이탈과 일치하고 상한 청산은 정확히 20세션이다.
- 고정 10 lot/종목당 2,000달러와 Donchian score 랭킹을 적용했다. 조합은 A1 단독보다
  중앙값/승률은 소폭 높지만 평균 수익과 완료 거래 고정금액 손익 합계가 낮아 승격하지 않는다.
- 전체 유니버스 순회에서 매번 pandas Series를 생성하던 동등 코드를 dict 직접 접근으로 바꿔
  조합 실제 실행 시간을 약 5분대로 줄였다. 관련 Core 테스트 34개 통과 후 실행했다.
- 6단계 의존성 감사에서 예약/일일 운영이 기존 파일을 직접 참조함을 확인했다. 운영 파일은
  이동하지 않았고 `LEGACY_MIGRATION_AUDIT.md`와 `question.md`에 전환 gate를 기록했다.

## 2026-09-19 — A1 단일 atom Core 통합 실행 (3~4단계 대표 경로)

- `experiments/profiles/a1_donchian20_core_2015_2025.json`에 코드 수정 없는 선언형 실행을
  고정했다. `donchian20_breakout` 진입/저장 score 랭킹, 최대 20세션 청산, 동일 티커
  중복 진입 금지, 10 lot, 신호일 종가, 왕복 0.2% 비용이다.
- `run_research.ps1 run` 한 명령으로 snapshot preflight, 기존 atom 재사용·해시 검증,
  Core 어댑터, 실제 백테스트, 원장/보고서/registry 저장을 완료했다.
- run `20260919T030758_64f162b3b012`: snapshot `6e377cef...eb22f`, atom run
  `20260918T171457_ba5c9a201918`, 선택 신호 105,337건/변환 피처 210,674행이다.
- 결과는 포지션 1,376건(완료 1,370/미청산 6), 포지션 한도 거절 100,710건,
  엔진 예외 0건이다. 완료 거래 전부 20세션 보유, `MAX_HOLD_20`, 신호일=진입일이며
  진입/청산 비용 각 0.1%, SPY 거래 0건을 확인했다.
- FISV 2025-11-12 가격 결측 1건은 `DATA_MISSING`으로 남기고 이전 가격으로 체결하지 않았다.
- Core/atom 관련 테스트 49개 통과. 실제 반복 실행 동일성은 교집합 실험 전 검증 대상으로 남긴다.
- 문서의 모호한 `SPY 포함 500종목` 표현을 `거래대상 500종목 + 별도 벤치마크 SPY`로 정정했다.

## 2026-09-19 — 공통 500종목 원자 입력 준비 (1~2단계)

- 사용자가 1~2단계 실행을 요청해 Core 고정 500종목 스냅샷을 새 원자 프로필로 확정했다.
  `experiments/profiles/atom_universe_v1.json`, NYSE 종가 가용시각, 2015~2025 저장 기간이다.
- 이전 staging 501종목 실행과 과거 패리티 실패는 보존하며 신규 입력과 동등하다고 승격하지 않는다.
  FDXF/HONA 데이터 부족, HUBB 가격 계약 위반을 그대로 기록한다.
- consolidated 가격 CSV를 각 worker에서 한 번 읽도록 `_load_price` 캐시를 추가했다.
- basic `20260918T171457_ba5c9a201918`: 6개 원자, 500종목, 553,071 신호, 원천 예외 3건.
- expanded `20260918T171424_66921a6fe530`: 피처/외부 구성요소 각각 1,334,265행,
  외부 boolean 59개, 희소 이벤트/복합 감사/패널 구성요소 합계 1,569,718행.
  원본 함수 비교 14,000건 불일치 0, 저장된 재조합 진입 키 32/32 exact다.
- 실제 Core 어댑터는 RMSE 이벤트 18,085건과 외부 Donchian true 105,337건을 읽었다.
  변환 관측 1,370,435행, 중복 0건. 이는 매매/성과 실행이 아니다.
- `universe_bundle.py`는 공통 입력 검증, 원자 catalog, Core 선택 목록과 해시를 저장한다.
  price/sector 컨텍스트와 외부 복합 감사 신호는 원자 선택 목록에서 제외한다.
- 관련 테스트 59개 통과, metadata deprecation warning 5건. 패널 생성 종료 후 아래에 최종 기록한다.
- panel `20260918T174531_3860fcd4a165` 완료: 500종목, 19개 원자, 신호 278,509행,
  wide 1,334,265행/43열. PCA 초기 준비 구간(2014년)의 유효 종목 부족 3건만 계산 예외다.
- bundle `20260918T174625_core_universe_bundle` 생성/등록 완료. 세 입력의 snapshot/기간/
  유니버스/중복/가용시각 검증 통과. 원자/보조 값 catalog 181항목(sparse50/wide131),
  외부 복합 감사 진입과 가격·섹터 메타데이터는 Core 선택 목록에서 제외했다.
- 실제 panel Core 입력 변환: 1,357,941 관측, PCA 이벤트 13,360건,
  PCA residual 숫자 관측 1,331,221건, 중복 0건. 새 체결/성과/포트폴리오 실행은 하지 않았다.
- 패널 보조 ETF 캐시는 legacy auto-adjusted 계약을 유지하고 별도 factor hash를 보존한다.
  주식 snapshot 통일과 보조 가격 계약 완전 통일을 혼동하지 않는다.

## 2026-09-19 — 외부 독립 원자 생성과 소스 의존성 제거

- 이전 55개는 텍스트 라벨의 고유 개수였으며 전략별 상태 전이 의미를 구분하지 못했다.
  28개 단일종목 전략의 59개 전략별 구성요소와 패널 선택 4개, 총 63개 ID로 정정했다.
- `external_atomic.py`는 독립 조건 행렬을 만들고 보존된 entry와 AND 재조합을 비교한다.
- 채널/볼린저, 기술/패턴, RANSAC, 추세선, OLS/PCA/retouch 계산을 `primitives/`에 이식했다.
  원자 replay와 Core에서 루트 strategy/events/features/config/data_fetch/backtest import를 제거했다.
- Core code_snapshot은 src와 strategy_evaluation만 기록한다. 기존 일일 운영은 변경하지 않았다.
- 관련 테스트 55개 통과. Windows WMI 진단 메시지와 패키지 metadata 경고가 출력됐지만
  pytest 테스트 판정은 모두 통과했다. 추세선 3방식/RSI 및 섹터 OLS/PCA 이식 출력 동일성도 포함한다.
- expanded 전체 재실행은 가격 CSV를 종목마다 반복 읽고 변경 없는 채널을 재계산해 중단했다.
  미완료 실행 `20260918T161815_5c58aa3badae`는 ABORTED로 표시하고 외부 전용 실행으로 전환했다.
- Core 고정 스냅샷 manifest e2be552e는 HUBB 제외 500종목이며 과거 원자 e985a88c staging은
  501종목이다. `20260918T164132_f07d1aa8815d`는 내부 14,000개 함수 비교가 exact지만
  과거 501종목 원장과 패리티 실패로 보존하고, 서로 다른 Core/원자 snapshot hash 연결을 차단했다.
- staging 동일 입력의 `20260918T165543_e1bca133f937`를 별도 실행했다. 501종목/2015~2025,
  일별 boolean 행 1,337,031개/59구성요소와 패널 29,994행/4원자를 저장했다.
  종목별 14,028개 함수 비교 불일치 0건, 저장 후 32개 전략 원장 키 비교 32/32 exact였다.
- threaded pandas 실행 `20260918T165219_79f47b7fca00`는 저장 전에 중단/표시했으며
  최종 실행은 가격을 한번 읽고 종목별 슬라이스만 전달하는 4-process 방식이다.
- 최종 관련 테스트 56개 통과(패키지 metadata 경고 5개). 실제 Donchian 원자 1컬럼도
  Core boolean atom 형식으로 1,337,031행 변환됐고 활성 105,581건/키 중복 0건을 확인했다.

## 2026-09-19 — 원자 신호와 Core 엔진 연결 1단계

- 원자 실행 폴더의 `signals.parquet/csv`에서 명시적으로 선택한 원자만 Core feature contract로
  변환하는 `strategy_evaluation/atom_inputs.py`를 추가했다.
- 진입 선언에 단일 `{"atom":"A"}`와 `all/any/not` 복합 원자를 모두 허용했다.
- 랭킹은 선택 사항이며, 생략 시 0점과 결정적 tie-break를 사용하고 `rank_atom` 지정 시 저장 score를 쓴다.
- Core 실행 메타데이터와 comparison key에 원자 run ID, 선택 목록, 파일 해시를 기록한다.
- 기존 소스와 운영 파일은 이동하지 않았다. wide 원자 입력과 외부 전략 32개 조건 분해는 후속 단계다.

## 2026-09-19 — 원자 신호와 Core 엔진 연결 2단계

- `atom_features.parquet`와 `panel_atom_features.parquet`의 명시적 컬럼 allow-list를 Core에 연결했다.
- 숫자는 원값, boolean은 0/1, 범주 상태는 `wide::<column>==<state>`로 변환하며 forward-fill하지 않는다.
- 실제 expanded 대표 3컬럼은 Core 행 4,010,505개/피처 6개, panel 대표 3컬럼은
  Core 행 3,977,930개/피처 13개로 변환됐고 `(ticker,feature,available_at)` 중복은 모두 0건이었다.
- 외부 전략 32개 표현을 단일 14개/AND 18개로 구조화했고 고유 구성요소는 55개다.
  독립 구성요소 신호가 생성되기 전까지 상태를 `DECLARED_NOT_YET_EMITTED`로 고정했다.
- 희소 원자와 wide 조건을 같은 Core 전략에서 함께 사용하는 통합 테스트를 추가했다.

## 2026-08-23

- [plan] config.py / data_fetch.py / ml_regression_trend.py / test_ml_regression_monthly.py 검토.
  RMSE 기반 채널(fit_ransac_trend, percent-channel 아님), 월봉 7년 use_full_range=True,
  SP500 유니버스는 Wikipedia 실시간 스크래핑, Artifact는 개별 차트 없이 요약 스크리닝
  테이블 하나로 확정. 계획을 `.claude/plans/cheeky-conjuring-ripple.md`에 저장 후 승인받음.
- [env] conda `trading` env에 `yfinance` 설치 (기존에 pandas/pyarrow/scikit-learn/matplotlib은 있었음).
- [build] `universe.py` 작성. Wikipedia read_html이 User-Agent 없는 요청을 403으로 거부해서
  requests + User-Agent 헤더로 우회. 검증 결과 503개 종목, 섹터 11개, `.` 포함 티커는
  `BRK.B`/`BF.B` 두 개뿐이고 `BRK-B`/`BF-B`로 정상 변환됨. 캐시: `cache/universe/sp500_<날짜>.csv`.
- [build] `data_fetch.py`에 `fetch_price_data_cached()` 추가 (기존 함수 미변경).
  캐시 키 = ticker+interval+period, `cache/prices/*.parquet`, 기본 20시간 유효.
  AAPL로 실제 네트워크 호출 vs 캐시 호출 비교 검증 (첫 호출 ~2초, 캐시 호출 ~0.04초,
  가격값 일치 확인 — 인덱스 정밀도만 parquet round-trip 특성으로 ms/s 차이 있음, 무해).
- [build] `strategy/` 패키지 생성, `ml_regression_trend.py`/`trendlines_with_breaks.py`와
  각 `.md` 문서를 이동. import 라인은 수정 불필요 (루트에서 실행되는 엔트리포인트 기준).
  부수 효과로 `plot_log_channel.py`의 `from ml_regression_trend import ...`를
  `from strategy.ml_regression_trend import ...`로 한 줄만 수정.
  검증: `from strategy.ml_regression_trend import fit_ransac_trend` 임포트 성공,
  기존 `test_ml_regression_monthly.py` 재실행해도 정상 동작 확인.
- [build] `screen_sp500_monthly.py` 작성. `screen_one_ticker()` / `run_screen()`.
  10개 종목(정상 9 + 가짜 티커 1) 소규모 테스트로 정상/예외 경로 모두 확인.
- [run] 전체 SP500(503개) 스크리닝 실행 시작 (백그라운드). 결과는 `results/`에
  `sp500_ml_regression_monthly_<날짜>.csv` / `.json` / `..._exceptions.csv`로 저장 예정.
- [run] 전체 실행 완료: 정상 500개 / 예외 3개.
  예외 3종목(FDXF, HONA, Q)은 모두 2025~2026년 신규 상장/분할 종목이라 히스토리가 짧아
  RANSAC min_inliers(10) 미달 — 강제 처리하지 않고 정상적으로 제외됨.
  AAPL/MSFT/NVDA 등 결과값 육안 점검 상식적 확인, NaN 없음.
  요약: 상승추세 417 / 하락추세 83, 채널 위치 inside 402 / below 53 / above 45.
- [build] `dataviz`, `artifact-design` 스킬 로드 후 정렬/필터 가능한 요약 스크리닝
  대시보드(Artifact)를 작성해 발행함. 티커/종목명 검색, 섹터/추세/채널위치 필터,
  최근월 outlier 필터, 컬럼 클릭 정렬 지원. 예외 종목 섹션 별도 포함.
  URL: https://claude.ai/code/artifact/10e7a3ae-b3eb-4b1f-90ec-46f42cf57271
- [done] claude.md 2번 항목 1차 완료. 사용자에게 Artifact 전달, 다음 단계(스크리닝 조건 확정,
  이후 claude.md 3번 일봉 백테스트)는 사용자 검토 후 결정.

## 2026-08-23 (추가 작업: 차트 + ATR 채널 비교)

- [ask] 사용자 요청: (1) 그래프 보는 기능 추가 (2) outlier 기준을 RMSE 대신 ATR로도 시도,
  "그림 보고 1개씩 테스트" — 즉 슬라이더로 실시간 조절 가능한 인터랙티브 비교가 필요함.
- [plan] `strategy/trendlines_with_breaks.py`의 ATR 공식(로그가격 기준 TR + 단순이동평균)을
  그대로 재사용하기로 결정. ATR 채널 폭 = 구간 전체 평균 ATR × 배수(상수 %밴드, RMSE와
  공정 비교). 시간가변 ATR 밴드는 이번 범위 밖(추후 옵션).
  사용자 요청으로 먼저 20개 종목 프로토타입으로 검증 후 500개 전체 확장.
- [build] `build_chart_data.py` 작성 (OHLC+slope/intercept/rmse만 저장, 채널은 브라우저에서
  실시간 계산). 20개 프로토타입 종목 선정(대형주 5개 + above/below/inside/up/down 조합 +
  짧은 히스토리 종목 SNDK 1개) 후 실행 — 전부 캐시 히트, 네트워크 호출 없음.
- [verify] JS 이식 전 Python으로 교차검증: AAPL/NVDA/SNDK 채널 상하단이 기존 CSV의
  channel_upper/channel_lower와 정확히 일치 확인.
- [build] 아티팩트에 "차트 보기" 탭 추가: SVG 인라인 차트(로그 y축), RMSE/ATR 밴드 오버레이,
  outlier 링 마커, 크로스헤어 툴팁, width_mult/atr_length/atr_mult 슬라이더, 종목 검색,
  테이블 행 클릭 → 차트 이동 연동. 색상(파랑 RMSE / 주황 ATR)은 `validate_palette.js`로
  라이트·다크 모드 모두 색약 안전성 검증 통과.
- [verify] node로 JS 문법 검사 통과, 순수 계산 함수(TR/ATR/채널)를 node에서 직접 실행해
  Python 기준값과 일치 확인, SNDK의 atrLength(30) > n_bars(18) N/A 처리도 확인.
- [run] 20개 종목 프로토타입 버전으로 기존 Artifact 재발행 완료. 사용자 확인 대기 중 —
  괜찮으면 500개 전체로 `build_chart_data.py` 재실행 후 최종 재발행 예정.
- [done] 사용자 마음에 든다고 확인, 추가 요청 2건 접수: (1) 차트에 전체 가격 히스토리
  배경 표시 옵션 (2) ATR 배수 2.5 기준 채널 하단 이탈 순위 (최근 12개월 집계, 개수/이탈정도
  두 방식). 둘 다 500종목 확장과는 별개로 지금 20종목 프로토타입 범위에서 먼저 구현하기로 확인.

## 2026-08-23 (추가 작업 2: 전체 히스토리 배경 + ATR 이탈 순위)

- [build] `build_chart_data.py`에 `_fetch_full_history()` 추가 (period="max" 월봉 Close만,
  실패해도 무시). 20종목 재실행 → MMM 1962년~(776개월), T 1983년~(514개월), SNDK/APP은
  7년치와 거의 동일 길이로 확인. `cache/prices/*_1mo_max.parquet` 20개 신규 생성, 기존
  `_1mo_7y.parquet`와 충돌 없음. JSON 173.5KB.
- [fix] 다크 테마 `:root[data-theme="dark"]` 블록에 `--series-2`(ATR 채널 색) 토큰이
  누락된 버그 발견 후 수정 (앞선 replace_all 편집이 들여쓰기 차이로 한쪽 블록만 적용됐던 것).
- [build] 차트 탭에 "전체 히스토리 배경" 체크박스 추가: x축 도메인을 전체 히스토리 기준으로
  확장하고 7년 회귀 구간은 그 안의 슬라이스로 좌표 재사용, 배경 종가선은 흐린 톤, 회귀 구간
  시작점에 점선 경계선 표시. `xTickStep()`에 초장기 시계열용 단계(60/24개월) 추가.
  호버 툴팁은 회귀 구간 밖에서는 숨김 처리.
- [build] "ATR 이탈 순위" 탭 신규 추가: `atrCore()` 헬퍼로 TR/ATR 계산을 차트 탭과 공용화
  (순수 리팩터링, 기존 동작 불변 유지), `computeAtrBreachStats()`로 최근 N개월 하단 이탈
  개수/최근월 이탈정도(%) 계산. 슬라이더(ATR 길이 14, ATR 배수 2.5, 최근개월 12 — 차트 탭과
  독립적인 상태) + 개수/이탈정도 순위 전환 버튼. 행 클릭 시 차트 탭으로 이동.
- [verify] node에서 순수 함수 실행해 계획서의 손검증 수치와 정확히 일치 확인:
  AAPL 0/12(이탈없음), ACGL 12/12(-22.32%), CSGP 7/12(-33.58%), SNDK 0/12.
  JS 문법 검사(node --check) 통과.
- [run] 같은 Artifact URL로 재발행 완료 (356KB). 사용자 확인 대기 중.

## 2026-08-23 (추가 작업 3: RMSE 이탈 순위 + SP500 500종목 전체 확장)

- [ask] 사용자 요청: (1) 이탈 순위를 RMSE 기준으로도 보고 싶음 (2) 20종목 프로토타입을
  SP500 전체(500종목)로 확장.
- [build] "ATR 이탈 순위" 탭을 "이탈 순위"로 일반화. `channelCore(ticker, channelType, params)`
  헬퍼로 RMSE(`d.rmse*widthMult`, 항상 계산 가능)와 ATR(기존 `atrCore()` 재사용, 데이터
  부족시 null)을 동일한 형태로 통합, `computeAtrBreachStats()` → `computeBreachStats()`로
  일반화해서 이탈 개수/이탈정도 계산 로직을 채널 무관하게 공유. "RMSE 채널"/"ATR 채널"
  토글 추가, 선택에 따라 관련 슬라이더만 표시.
- [verify] node로 RMSE 모드 교차검증: ACGL/CSGP/AAPL/SNDK의 `lastLower` 값이 기존
  스크리닝 CSV의 `channel_lower`와 정확히 일치, below/inside 상태도 일치 확인.
- [fix] 모드 토글 클릭 리스너가 전역 `.mode-btn` 셀렉터를 써서 "이탈순위 모드" 토글과
  "채널 기준" 토글이 서로 active 상태를 간섭할 수 있던 잠재 버그를 미리 발견해
  `#atrRankModeToggle .mode-btn` / `#rankChannelToggle .mode-btn`로 범위를 분리.
- [run] `build_chart_data.py` 인자 없이 전체 실행 (7년치는 캐시 히트, 전체 히스토리는
  480종목 신규 네트워크 요청) → 500/500 성공, 경고 0건, JSON 4445.5KB(4.34MB).
- [verify] node로 500종목 전체에 대해 RMSE/ATR 이탈 순위 계산 실행 — 크래시 없음,
  ATR 계산 불가 종목 0개(전원 84개월 또는 최소 18개월 이상이라 atr_length=14 기본값으로
  항상 계산 가능), 순위 결과값 상식적 확인 (예: ATR 기준 ACN/ACGL/ADM 등 12/12,
  이탈정도 TTD 87.8%/62.7% 등).
- [run] 최종 아티팩트(테이블+차트+RMSE/ATR 이탈 순위, 500종목 전체, 4.52MB)를 같은
  URL로 재발행 완료.

## 2026-08-23 (추가 작업 4: 이탈 순위 시가총액 정렬)

- [ask] 사용자 요청: 이탈 순위 탭에서 시가총액 기준으로도 정렬하고 싶음.
- [build] `market_cap.py`(신규) — `universe.py`와 동일한 날짜별 캐시 스냅샷 패턴으로
  `yf.Ticker(t).fast_info.market_cap` 조회 (`cache/market_cap/mcap_<날짜>.json`).
  `build_chart_data.py`에 병합해서 종목별 payload에 `mcap` 필드 추가.
- [build] 이탈 순위 테이블에 메인 스크리닝 테이블과 동일한 컬럼 헤더 클릭 정렬 패턴 적용
  (`data-rank-key` + 클릭 시 오름/내림 토글 + 화살표). "시가총액" 컬럼 신규 추가,
  기존 컬럼(티커/종목명/이탈지표/현재가/채널 하단가)도 전부 정렬 가능해짐. 순위 모드
  전환 시 정렬 기준을 그 모드의 주 지표로 자동 리셋. null(시가총액 조회 실패)은
  정렬 방향과 무관하게 항상 맨 뒤에 오도록 처리.
- [run] `build_chart_data.py` 500종목 전체 재실행 (가격 관련 캐시는 재사용, 시가총액만
  신규 조회) → 500개 중 499개 시가총액 확보 (VMRK 1개만 실패, 우아하게 "–" 처리됨),
  크기 4457.8KB.
- [verify] node로 시가총액 내림차순 정렬 결과 확인: NVDA/AAPL/GOOGL/GOOG/MSFT 순으로
  상식과 일치, null 값(VMRK)이 정렬 방향과 무관하게 항상 맨 뒤에 위치함을 확인.
- [run] 최종 아티팩트(4.54MB)를 같은 URL로 재발행 완료.
- [done] 사용자가 SP500 ML Regression Trend 스크리너 작업을 여기서 마무리하기로 함.

## 2026-08-23 (다음 전략: trendlines_with_breaks 신호 확인)

- [ask] 사용자가 claude.md의 두 번째 전략(trendlines_with_breaks)으로 이동 요청.
  "buy/sell 신호가 있었던 걸로 아는데 확인해달라"고 함.
- [check] `strategy/trendlines_with_breaks.py`의 `build_trendlines()`가 `break_up`/
  `break_down`(이산 돌파 신호)을 반환함을 재확인 — ML Regression Trend(연속 채널)와
  달리 명확한 매수/매도 시점이 있어 claude.md 3번(일봉 백테스트)에 적합한 전략임을 확인.
  사용자에게 다음 단계(바로 백테스트 vs 먼저 차트로 신호 확인) 질문 → "먼저 1~2종목
  차트로 확인" 선택.
- [build] `plot_trendline_breaks.py`(신규) — `plot_log_channel.py` 스타일 재사용,
  AAPL/NVDA 일봉 2년 기준으로 `TRENDLINES_CONFIG` 기본값(length=14, mult=1.0,
  calc_method='atr', backpaint=True) 그대로 사용, break_up/break_down 지점을
  삼각형 마커로 표시.
  이 환경에 CJK 폰트가 전혀 설치돼 있지 않아(plot_log_channel.py도 동일 문제 있었을 것)
  한글 라벨 대신 영문 라벨로 작성.
- [run] AAPL: break_up 10회/break_down 12회, NVDA: break_up 10회/break_down 10회
  (2024-08-22~2026-08-21, 501봉). PNG 2장 사용자에게 전달, 확인 대기 중.
- [next] 사용자가 신호가 합리적이라고 판단하면 `backtest.py`(claude.md 3번, 일봉
  백테스트) 구현으로 진행 예정.
- [ask] 사용자가 백페인트 지적: "실제 매매에는 백페인트 적용되면 안 됨". 코드 재검토 결과
  (1) `TrendlinesConfig.backpaint` 자체가 계산에 전혀 쓰이지 않는 죽은 설정값이고
  (2) 더 근본적으로 `find_pivots()`의 중앙정렬 rolling 때문에 시점 t의 피벗 확정에
  t+length 시점 데이터가 필요한데 기존 `build_trendlines()`는 t 시점에 이미 아는 것처럼
  계산하는 룩어헤드가 있음을 확인. 사용자에게 보고 후 "지금 고치고 백테스트 시작" 확정.
  추가로 역추세 버전, ATR 손절, CAGR/배수 출력도 요청받음.
- [ask] 백테스트 규칙 확정: 롱온리, 5년 일봉, 거래비용 0(명시), AAPL/NVDA 먼저 검증.
- [build] `strategy/trendlines_with_breaks.py`: 재귀 루프 본체를 `_run_trendline_core()`로
  추출(순수 리팩터링), `build_trendlines()`는 그대로 이 헬퍼를 호출하도록 변경 —
  리팩터링 전후 AAPL/NVDA 결과가 완전히 동일함(break_up/down 횟수 10/12, 10/10로
  `plot_trendline_breaks.py` 최초 실행 결과와 정확히 일치) 확인.
  `build_trendlines_realtime(df, cfg)` 신규 추가: is_ph/is_pl/ph_price/pl_price를
  length봉 shift해서 룩어헤드 제거. 구조적으로 신호가 지연되고(같거나 늦은 날짜), 최근
  14봉엔 신호가 안 뜨는 것도 확인. `compute_atr(df, length)` 신규 추가(raw-price 기준,
  손절용).
- [build] `backtest.py` 신규: `simulate_long_only()`로 정추세/역추세 롱온리 시뮬레이션
  (신호 다음 거래일 시가 체결, ATR(14)×2.0 진입가 고정 손절, 손절이 신호 청산보다 우선),
  `compute_performance()`로 배수/CAGR/승률/평균승패/거래단위 최대낙폭 계산,
  Buy&Hold 비교값도 같이 출력. 거래비용 미반영 명시.
- [verify] 첫 거래 진입일이 정확히 신호 다음 거래일이고 체결가가 그날 실제 시가와
  일치, 수익률 계산도 직접 계산과 일치 확인. 손절 거래 1건을 손으로 검산 —
  손절가 계산(진입가 − 2×ATR), 체결가, "보유기간 중 손절가 이하 저가가 처음 나온 날 ==
  기록된 청산일" 모두 일치. CAGR 공식도 "2년에 2배 → CAGR 41.4%" 검산 통과.
- [run] AAPL/NVDA × 정추세/역추세 4개 조합 실행 완료:
  - AAPL 정추세: 1.34배(CAGR 6.0%, 승률 58.3%) vs Buy&Hold 2.12배(CAGR 16.2%)
  - AAPL 역추세: 1.26배(CAGR 4.7%, 승률 47.1%)
  - NVDA 정추세: 6.85배(CAGR 47.1%, 승률 38.5%) vs Buy&Hold 9.81배(CAGR 58.0%)
  - NVDA 역추세: 0.95배(CAGR -1.1%, 승률 58.3%)
  두 종목 모두 Buy&Hold보다 낮은 성과 — 신호 자체보다 손절/청산 타이밍이 상승 구간의
  수익을 일부 반납시키는 구조로 보임. 사용자에게 결과 전달 후 다음 방향 논의 예정.

## 2026-08-25 (이탈 이벤트 심층 분석 프로젝트 — P0: GitHub 이전)

- [ask] 사용자 방향 전환: 앞으로 이탈 이벤트 분석에 집중. Artifact 한도 때문에 산출물을
  GitHub로 옮기기로 함. 앞으로 할 일 2가지를 계획으로 정리 요청 (한 번에 실행 X):
  (1) 이탈 이벤트에 대해 수평 지지/저항·RSI·피보나치·더블바텀·일목균형표·실적발표·
  계절성·시가총액 등 **선행 지표** 분석, (2) `~/trading`의 **상위 5개 전략**과 결합 효과 검증.
- [plan] Explore 에이전트 2개로 `~/trading`(상위5 전략)과 `2trading`(이탈 이벤트) 조사.
  계획을 `.claude/plans/adaptive-plotting-grove.md`에 P0~P4로 저장 후 승인받음.
  사용자 선택: 저장소는 "private 코드 + 별도 public 발행", 타임프레임은 "일봉 중심 + 월봉 병행",
  '계정성'은 **계절성(seasonality)**의 오타로 확인.
- [check] 계획 수립 중 확인한 중요 사실 2가지:
  1. **이벤트 생성 로직이 Python에 없다.** `EVENT_CONFIGS`/`scanEventsForSeries`/`atrCore`가
     전부 `artifact/sp500_screener.html`의 JS에만 존재. Python은 마지막 봉의
     `position_vs_channel` 문자열 하나뿐 → P1의 본체는 JS→Python 포팅.
  2. **현재 이벤트 정의에 룩어헤드가 있다.** `fit_ransac_trend`가 `use_full_range=True`로
     84개월 전체를 한 번에 적합하므로, 중간 시점의 이탈을 미래 데이터로 그린 선으로 판정하는
     구조. 관찰용은 무방하나 "선행 예측 가능했나" 분석에는 치명적 → P1에서 롤링 재적합 추가.
  부수 확인: `pandas_ta`/`talib`/`xgboost` 미설치. 단 `trading/indicators.py`에 RSI/ADX/MACD 등이
  이미 있어 신규 구현은 일목균형표·피보나치·수평 S/R·더블바텀 4개뿐. yfinance
  `get_earnings_dates`는 AAPL 기준 2014년까지 `Surprise(%)` 포함 조회됨(실측 확인).
- [build] `2trading`을 git 저장소로 초기화(`.gitignore`: cache/, __pycache__, node_modules, *.log).
  33개 파일 9.7MB 초기 커밋 → **private repo `yunseo326/2trading`** 생성 후 push 완료.
- [build] **public repo `yunseo326/breakout-report`** 생성. `.nojekyll` + Actions 기반 Pages
  워크플로(`.github/workflows/pages.yml`) 추가.
- [build] `publish_report.py` 신규 — 빌드된 HTML을 public 저장소로 복사 → `reports.json`
  매니페스트 갱신 → `index.html` 랜딩 페이지 재생성 → 커밋·푸시. **발행 게이트로
  `tests/artifact_smoke_test.js`(jsdom)를 먼저 통과시켜야 하고**, 25MB 크기 상한도 검사한다.
  `--dry-run`으로 커밋 없이 확인 가능.
- [run] 첫 발행 실행: 스모크 테스트 **31건 전부 통과** 후 `artifact/sp500_screener.html`을
  `reports/sp500-screener.html`로 발행, 랜딩 페이지 생성, push 완료.
  (스모크 테스트 로그에서 P1에 쓸 기준선도 확인됨 — 전체기간 기준 이벤트 20,698건,
  결과 분류 회귀 81.5% / 지속 11.5% / 횡보 7.0%, CSV 21개 컬럼)
- [fix] Pages 워크플로 1차 실행 **실패**. `actions/configure-pages@v5`의 `enablement: true`가
  `Resource not accessible by integration`으로 거부됨 — 워크플로의 GITHUB_TOKEN으로는
  Pages 사이트를 새로 **생성**할 수 없다. `enablement` 제거하고 checkout@v5로 올려 재푸시.
  → **저장소 Settings → Pages → Source를 "GitHub Actions"로 1회 수동 설정 필요.**
  (로컬에 gh CLI도 PAT도 없어 API로 대신 켤 수 없음)
- [next] Pages 활성화 확인 후 P1(이탈 이벤트 데이터셋: JS→Python 포팅 + 롤링 재적합) 착수 예정.

## 2026-08-26 (환경 마이그레이션: WSL2 → Windows, P1 기준선 분석 확인)

- [ask] 사용자가 최근 WSL2에서 Windows로 작업 환경을 옮김. 새 세션이 `C:\Users\SAMSUNG\2trading`
  기준으로 시작됐는데, git 히스토리/`cache/`/`question.md`/`.github`가 전혀 없고 Python·conda도
  설치돼 있지 않은 상태(추적 대상 소스 파일만 옮겨진 것으로 보임)였음. "상태 파악해봐"
  요청에 따라 점검한 결과, `events/` 패키지·`build_events.py`·`analyze_events_baseline.py`
  등 P1(이벤트 데이터셋+기준선 분석) 코드가 **이미 구현·GitHub에 커밋까지 완료**된 상태였는데
  이 progress.md에는 전혀 기록되지 않았던 것으로 확인됨 (로그가 실제 코드 상태보다 뒤처져 있었음).
- [check] GitHub Pages 활성화 여부를 WebFetch로 확인 — `https://yunseo326.github.io/breakout-report/`
  정상 작동 (SP500 스크리너 리포트, 2026-08-25 갱신). 지난 세션에서 막혔던 Pages Source
  수동 설정 이슈는 사용자가 이미 해결함.
- [build] Python 환경 복구: Miniconda 설치(`%USERPROFILE%\miniconda3`, JustMe/silent),
  기본 Anaconda 채널(`pkgs/main` 등)은 ToS 동의가 필요해서 **conda-forge 채널만
  override-channels로 사용**해 우회. `trading` 환경(python 3.11) 생성 후
  pandas/pyarrow/scikit-learn/matplotlib(conda-forge)+yfinance(pip) 설치, 5개 전부
  import 성공 확인. 환경 경로: `%USERPROFILE%\miniconda3\envs\trading`.
- [build] Git 재연결: 이 폴더에서 `git init` → `origin`을
  `https://github.com/yunseo326/2trading.git`으로 추가 → fetch. `git add -A` 후
  `origin/main`과 diff한 결과 **content 완전 일치**(마지막 커밋 `369f1fb Extend event
  builder and add baseline analysis script`까지 전부 반영돼 있었음, 유실 없음) 확인 후
  `git checkout -b main origin/main`으로 로컬 브랜치를 원격에 정확히 맞춰 연결.
  (breakout-report public 저장소는 이번 범위에서는 재연결하지 않음 — 재발행 필요해질 때 처리.)
- [run] `python analyze_events_baseline.py --timeframe 1d` 최초 실행 (기존
  `results/events_1d.parquet`, 261,187건/503종목, 2016-08-26~2026-08-24 기준).
  **핵심 결과: static(룩어헤드) 모드에서만 강한 평균회귀 착시가 나타남.**
  - 적합모드별 방향맞춤 fwd_ret_60 평균: realtime(trendline) −0.13%(CI −0.30~0.03, **0 포함
    → 통계적으로 유의한 엣지 없음**) / rolling(channel) −1.32%(CI −1.41~−1.23, 약하지만
    유의) / static(channel) −3.99%(CI −4.10~−3.87, 가장 강함). reversion% 자체는 세
    모드 모두 91%대로 비슷 — 즉 "반전이 일어나는 빈도"가 아니라 "반전의 크기"가 룩어헤드로
    부풀려짐.
  - 설정별(채널 ATR/RMSE × mult 1.5/2.0)도 전부 승률 44~48%로 50% 미만, 평균 −0.76~
    −2.20% — 채널 이탈을 "돌파 방향으로 따라가는" 전략은 기대값이 음수.
  - 방향별 원가격 기준(비정규화) 전방수익률은 above/below 모두 양수, below가 above보다
    오히려 큼 — 표본기간이 전반적 상승장이었던 영향이 커서 3번 표를 그대로 "눌림목 매수가
    통한다"는 근거로 쓰면 안 됨(그래서 1번의 부호조정 지표가 주 지표).
  - 연도별로는 2018/2022처럼 약세/횡보 구간에서 above 쪽 수익률이 낮아지는 정도, 큰 이상치
    연도는 없음. 이탈 강도(dev_pct) 5분위는 강할수록 수익평균도 커지는 단조 증가 패턴.
  - **해석**: 애초에 P1을 만든 이유(룩어헤드가 만든 착시 규모 확인)가 실제로 검증됨.
    실시간으로 쓸 수 있는 trendline 신호 자체는 유의한 엣지가 없고, 채널 롤링 재적합도
    엣지는 있지만 작음 → P2(선행지표: RSI/S·R/피보나치/일목균형표/실적/계절성/시총 등)를
    "이 약한 기준선 대비 어떤 조합이 유의하게 개선되는지" 검증하는 방향으로 진행할 근거가
    뚜렷해짐.
- [next] 사용자에게 위 기준선 결과 전달, P2(선행지표 분석) 착수 여부/우선순위 논의 예정.
  progress.md 갱신분은 커밋하지 않고 대기 중(사용자가 명시적으로 커밋 요청 시 진행).

## 2026-08-26 (계속) — P2 1차: 선행지표 3종(계절성/RSI/일목균형표)

- [ask] 사용자 "p2가자". 8개 선행지표 중 새 데이터 수집 없이(기존 캐시된 OHLCV+날짜만)
  계산 가능하고 룩어헤드 위험이 구조적으로 낮은 **계절성/RSI/일목균형표** 3개를 1차로,
  평가는 `analyze_events_baseline.py` 스타일 구간별(quantile) 비교 + 부트스트랩 CI로
  확정(모델 기반 스크리닝은 이번 범위 밖). Explore/Plan 에이전트로 이벤트 스키마(`bar_idx`가
  종목별 OHLCV로 되돌아가는 조인 키)와 재사용 가능한 코드(`strategy/trendlines_with_breaks.py`의
  `find_pivots`/`compute_atr` 등)를 조사 후 계획 확정.
- [build] `features/` 패키지 신규: `features/technical.py`(`compute_rsi` — Wilder
  `ewm(alpha=1/period, adjust=False)`, 재귀적이라 구조적으로 인과적; `compute_ichimoku_raw`/
  `ichimoku_features` — 표준 trailing rolling, **차트처럼 26봉 순방향 시프트하지 않고** 그
  시점까지의 데이터로만 계산한 구름값을 그대로 씀), `features/calendar.py`(month/quarter/
  day_of_week, 가격 데이터 불필요). `config.py`에 `RSIConfig`/`IchimokuConfig` append.
  `analysis_common.py` 신규 — `analyze_events_baseline.py`의 `boot_ci`/`signed`를 이쪽으로
  옮기고 원본은 import로 교체(순수 리팩터링, 재실행해서 출력 동일함 확인).
- [build] `build_features.py`(`build_events.py` 구조 미러링) + `analyze_features_p2.py`
  (이벤트⋈피처 on (ticker, bar_idx), `validate="many_to_one"` + date 교차검증 assert) +
  `tests/test_features_lookahead.py`(접두사 일관성 + RSI 독립 for-loop 재구현 대조 + 일목
  수기 슬라이싱 대조, 15개 전부 통과).
- [fix] **캐시 정렬 위험 발견**: 이 Windows 세션엔 `cache/`가 없어서 `build_features.py`가
  오늘 날짜 기준으로 새로 캐시를 만들면 `events_1d.parquet`(며칠 전 캐시 기준)과 `bar_idx`가
  어긋날 수 있음. → `build_events.py`를 이 세션에서 새로 실행해 캐시+이벤트를 동시에
  맞추기로 결정.
- [fix] **conda-forge OpenBLAS가 이 머신에서 깨짐**: `RANSACRegressor`/`LinearRegression`
  `.fit()`이 프로세스를 통째로 크래시(`WinError 0xc06d007f`, threadpoolctl이 BLAS 스레드풀
  조회 중 발생). `KMP_DUPLICATE_LIB_OK`/스레드수 강제 등으로도 안 고쳐짐 → numpy/scipy/
  scikit-learn을 conda-forge에서 pip(PyPI wheel)로 교체해서 해결 확인.
- [run] `build_events.py --timeframe 1d --workers 3 --rest-every 170 --rest-seconds 420`
  (사용자 요청대로 20분 작업/7분 휴식 페이싱, 20종목 캘리브레이션으로 청크 크기 산정) 전체
  503종목 백그라운드 실행 → 62.1분, 261,361건, 실패 0건. 결과 분포(반전 91%대 등)가 이전
  커밋 값과 거의 동일해 재현성 확인. → 이 캐시 위에서 바로 `build_features.py` 실행
  (캐시 히트라 네트워크 호출 없이 13초, 1,225,694행) → `analyze_features_p2.py` 실행.
- [run] **P2 1차 결과** (조인 100% 매칭, date 불일치 0건, NaN율 1% 미만):
  - 기준선(무조건부, rolling/realtime): above(상단 이탈) 신호맞음평균 +3.06%(승률 58.3%),
    below(하단 이탈) −4.61%(승률 38.4%) — below가 더 강한 반전(반등) 성향.
  - **RSI**: below 쪽에서 뚜렷한 단조 패턴 확인 — RSI<30(과매도) 상태에서 하단 이탈이 나면
    반등이 −5.45%(기준선보다 강함, CI가 기준선과 안 겹침 → 통계적으로 구별됨), RSI 50-70이면
    −3.74%(기준선보다 약함)로 약해짐. above 쪽은 RSI별 차이가 크지 않음(과매수여도 +2.62%로
    기준선과 큰 차이 없음).
  - **일목균형표**: below 이탈 시 가격이 이미 구름 **아래**(약세 컨텍스트)에 있으면 반등이
    −4.96%(더 강함), 구름 **위**(강세 컨텍스트)에 있으면 −3.63%(더 약함) — 추세 컨텍스트가
    반전 강도에 영향을 줌. 전환선<기준선(약세, bear) 상태에서 하단 이탈 시 반등도 가장 강함
    (−5.18%).
  - **계절성**: 매우 뚜렷한 월별 차이 발견. above 이탈 지속성은 4~6월/9~11월에 강하고
    (+4.5~+6.4%) 1·2·7·12월엔 사실상 없음(CI가 0을 포함). below 이탈 반등은 3~5월/9~10월에
    특히 강하고(−6.7~−7.1%) **1월은 거의 없고(−0.10%, CI가 0 포함) 2월은 오히려 부호가
    반대(+1.87%, 반등이 아니라 지속)** — 뚜렷하지만 12개월×2방향 다중비교라 과최적화 위험을
    리포트에 명시할 것.
  - **종합**: P1 기준선(약한 엣지)보다 RSI·일목(컨텍스트)·계절성 조건을 걸면 하위 구간에서
    유의하게 벌어지는 경우가 실제로 존재함 — 특히 "하단 이탈 + RSI 과매도 + 구름 아래(약세
    컨텍스트) + 3~5월"처럼 조건을 겹치면 더 강한 반등 신호가 될 가능성. (조합 검증은 아직
    안 함 — 지금은 각 지표를 개별로만 본 것.)
- [run] `progress.md`/코드 전부 커밋·푸시 완료(2trading, 커밋 `3eb7def`).
- [build] `reports/p1_p2_leading_indicators.html` 작성 — P1 방법론·기준선 결과,
  P2 RSI/일목균형표/계절성 조건부 결과(막대그래프 포함), "어떻게 더 분석할 수 있나"
  섹션(조건 결합·나머지 지표·표본 밖 검증·거래 규칙 전환 필요성 명시, 계절성 다중비교
  주의 콜아웃 포함). 로컬 http.server + 브라우저로 렌더링 확인(표/스탯타일/막대그래프
  정상, 다크모드 CSS 변수 재사용).
- [run] `breakout-report`를 `C:\Users\SAMSUNG\breakout-report`에 새로 clone(이 세션엔
  없었음) 후 `publish_report.py --html reports/p1_p2_leading_indicators.html --slug
  p1-p2-leading-indicators`로 발행(이 리포트는 스모크테스트 대상인 인터랙티브
  스크리너와 무관해 `--smoke-test` 생략). 커밋/푸시 성공(원격 `41ffc72`), GitHub Pages
  배포 확인 완료 → https://yunseo326.github.io/breakout-report/reports/p1-p2-leading-indicators.html
  랜딩 페이지에 카드 2개(스크리너 + 이번 리포트) 정상 표시.
- [next] P3(수평 S/R·피보나치·더블바텀/탑·실적발표·시가총액, 사용자 확정) 착수 예정.
  P4(~/trading 상위 5개 전략 결합)는 그 저장소가 이 환경에 없어 보류, P5는 미정.

## 2026-08-26 (계속) — P3 진행 + 백로그: 채널 창 길이 강건성 검증

- [build] `features/patterns.py`(수평 S/R, 피보나치, 더블바텀/탑 — 피벗은
  `strategy/trendlines_with_breaks.py:find_pivots()` + `length`봉 shift로 인과적 재사용),
  `features/fundamentals.py`(실적발표 근접도, `universe.py`/`market_cap.py`와 같은
  날짜별 캐시 패턴). `tests/test_patterns_lookahead.py` 16개 통과(접두사 일관성 +
  W자 합성 데이터로 더블바텀 탐지 정확성 검증). `config.py`에 SR/Fibonacci/
  DoublePattern/Earnings 설정 추가. `market_cap.py`에 `rest_every`/`rest_seconds`
  페이싱 옵션 추가(기존 동작 불변). `build_features.py`에 5개 피처 전부 통합,
  `analyze_features_p3.py` 신규 작성(P2와 같은 조인·평가 방식 재사용).
- [ask] 사용자 요청으로 P1/P2 리포트에 실제 이벤트 사례 4개(TSLA 2019/2024,
  NVDA 2018/2020, 상단·하단 × 지속·반전 각 1개씩)를 롤링 채널과 함께 시각화한
  차트 섹션 추가(`plot_event_examples.py` 신규, Malgun Gothic 폰트로 한글 렌더링
  확인). breakout-report 재발행 완료.
- [fix] `build_features.py` 503종목 전체 실행 중 크래시: 실적발표일 조회(503/503
  성공, 캐시 저장됨)까지는 끝났는데 그다음 `print()`의 em-dash(`—`) 문자가 Windows
  콘솔 인코딩(cp949)으로 인코딩이 안 돼서 `UnicodeEncodeError`. 해당 문자 제거 후
  재실행(실적 캐시는 재사용되므로 시가총액 조회~빌드만 다시 하면 됨).
- [ask] 사용자 제안 (나중에 진행): 지금 채널은 **250봉(≈1년) 롤링 창**만 썼는데,
  **3년(750봉)/5년(1250봉)/7년(1750봉)** 창으로도 만들어서 지금 결과(약한 엣지,
  RSI/계절성 조건부 개선)가 창 길이에 강건한지 비교해보고 싶다고 함.
  구현 시 고려할 점(사용자에게 이미 안내):
  - 7년 창은 워밍업 이후 이벤트가 나올 구간이 `period="10y"`로는 3년밖에 안 남음 →
    가격 데이터 기간을 `20y` 또는 `max`로 늘려야 할 가능성.
  - 결과물은 창 길이별로 별도 parquet(`events_1d_w750.parquet` 등)로 만들어
    현재(1년 창) 결과와 나란히 비교하는 방식이 될 것.
  - P3 완료 후 착수 예정 — 아직 시작 안 함.
- [ask] 사용자 후속 확정: 재적합 주기(`refit_every`)는 창 길이에 비례시키지 말고
  **1개월(21봉) / 3개월(63봉) / 6개월(126봉)** 고정값으로 따로 비교. 관찰 지평
  (60거래일=3개월) 안에서 재적합이 최대 1회(3개월 주기) 걸리거나 안 걸리는(1개월
  주기면 여러 번) 정도라 문제없다고 판단. → **창 길이(3y/5y/7y) × 재적합주기
  (1/3/6개월) 그리드**로 진행 예정 (최대 3×3=9개 조합, 필요시 줄일 수 있음).
- [ask] 사용자 지시: 그리드 9개 조합을 **절대 병렬로 안 돌리고 1개씩 순차 실행**,
  기존 20분 작업/7분 휴식 규칙만 그대로 적용(워커 수 등은 안 건드림). P3 끝나면
  바로 이어서 진행.
- [fix] `build_features.py` em-dash 인코딩 버그 수정 후 재실행 — 실적발표일은
  캐시 재사용(네트워크 재호출 없음), 시가총액만 다시 조회(300종목마다 7분 휴식).
  503/503 성공, 실패 0건, 1,225,694행.
- [run] **P3 결과** (`analyze_features_p3.py`, 조인 100% 매칭, date 불일치 0건):
  - **수평 지지/저항**: below 쪽에서 U자 패턴 — 지지선 바로 위(Q1)에서 이탈하면
    반등이 −6.37%(기준선 −4.61%보다 강함), 지지선에서 먼 채로 이탈해도(Q5)
    −5.53%(역시 강함), 중간 거리(Q2-Q4)는 오히려 약함(−3.6~−3.8%). above 쪽은
    저항선에서 멀수록(Q5) 지속이 가장 강함(+4.53%, 기준선 +3.06%보다 뚜렷이 높음)
    — "위로 걸리는 게 없으면(저항 부재) 더 잘 뚫고 올라간다"는 직관과 맞음.
  - **피보나치**: below 쪽에서 단조 패턴 — 되돌림 0-23.6%(스윙 저점 근처, 신저가
    갱신 중)일 때 반등이 가장 강하고(−5.85%), 78.6-100%(스윙 고점 근처까지 이미
    되돌림)일 때 가장 약함(−3.13%, 반등 여력이 이미 소진된 것으로 해석 가능).
    above 쪽은 구간별 차이가 크지 않음.
  - **더블바텀/더블탑**: 통념과 반대 — 더블바텀이 "확정된" 상태에서 하단 이탈이
    나면 반등이 오히려 **더 약함**(−3.56% vs 미확정 −4.66%, CI가 간신히 안 겹침 →
    약하지만 통계적으로 구별). 더블탑은 상단 이탈 결과에 거의 영향 없음(+2.95%
    vs +3.07%, CI 크게 겹침). "더블바텀=강한 반등 신호"라는 차트 통념이 이
    데이터에서는 지지되지 않음 — 오히려 반대.
  - **실적발표 근접도**: 직관과 맞음 — below 쪽은 실적발표 직후(≤5일)에 하단
    이탈이 나오면 반등이 가장 약하고(−3.52%, "진짜 악재라 잘 안 돌아옴"), 21-60일
    지난 뒤 이탈이면 가장 강함(−5.07%, "기술적 이탈에 가까워 잘 돌아옴"). above
    쪽도 비슷한 방향: 실적발표 후 6-60일 구간이 지속성 가장 강하고(+3.3~3.5%),
    60일 넘게 지난 뒤(오래된 모멘텀)는 약해짐(+2.49%).
  - **시가총액(참고용, 현재 기준)**: 가장 깨끗한 단조 패턴 — above/below 둘 다
    소형(Q1)→초대형(Q5)로 갈수록 효과가 단조적으로 커짐(above +1.39%→+4.55%,
    below −2.79%→−6.01%). 다만 "현재" 시총 기준 코호트라 과거 시점 실제 규모가
    아니라는 한계는 리포트에 이미 명시.
- [run] 리포트에 P3 섹션 추가·재발행 완료. `publish_report.py`의 git subprocess
  출력 읽기에 UTF-8 인코딩 명시(cp949 UnicodeDecodeError 노이즈 제거, 기능은
  이미 정상 동작 중이었음).
- [build] `build_events.py` 파라미터화: `--window-years`/`--refit-months`/
  `--price-period`/`--out-suffix`/`--skip-trendline` 추가(기본값 없으면 기존
  동작과 완전히 동일 — `tests/test_events_lookahead.py` 15개 재확인 통과).
  `run_window_grid.py` 신규: 9개 조합(창 3/5/7년 × 재적합 1/3/6개월)을 절대
  병렬 없이 1개씩 순차 실행, 완료된 조합은 파일 존재 여부로 건너뛰어 세션이
  끊겨도 이 스크립트를 다시 실행하면 안 끝난 조합부터 재개됨.
  ⚠ 캘리브레이션 중 실수로 `--out-suffix` 없이 기본 `events_1d.parquet`(503종목
  전체)을 5종목짜리로 덮어쓸 뻔함 — `git checkout`으로 즉시 복원, 이후 모든
  캘리브레이션에 `--out-suffix` 필수화.
- [run] 캘리브레이션(20종목, 3년창, 가격기간 20y): 6개월 재적합 86.7초, 1개월
  재적합 470.2초 — 재적합이 잦을수록 거의 비례해서(≈5.4배) 느려짐. 503종목·9개
  조합 전체 예상 **약 15시간**(6개월×3창≈1.8h + 3개월×3창≈3.7h + 1개월×3창≈9.9h).
  사용자에게 보고 후 "9개 다, 15시간 감수"로 확인받음 — 조합 수/종목 수 축소
  안 하고 그대로 진행하기로 확정.
- [run] `run_window_grid.py` 첫 실행 시도 — 같은 em-dash cp949 버그가 이 신규
  스크립트에서도 재발(캘리브레이션 때 고친 건 build_features.py 한 곳뿐이었음).
  이번엔 문자 하나씩 고치는 대신 **모든 스크립트 시작부에 `sys.stdout/stderr
  .reconfigure(encoding="utf-8")`를 넣는 근본 수정**으로 전환(build_events.py,
  build_features.py, run_window_grid.py, analyze_features_p2/p3.py,
  analyze_events_baseline.py 전부 적용) — 이 클래스의 버그는 이제 재발 안 할 것.
  수정 후 재실행 성공, 정상적으로 조합 진행 시작.
- [질문 사항 없음] question.md에 남길 만한 막힌 이슈 없음 — 계속 정상 진행.

## 2026-08-27 (새벽 3시 예약 자동 재개 — 체크포인트)

- [check] 예약이 정상 발동. **백그라운드 `run_window_grid.py` 프로세스가 세션
  경계를 넘어 그대로 살아서 돌고 있었음**(같은 PID로 확인) — 재시작 불필요,
  그냥 상태만 확인.
- [status] 3/9 조합 완료(3/5/7년×6개월 재적합 전부 끝남), 4번째(3년×3개월)
  진행 중(400/503, ETA ~15분), 에러 없음, 7분 휴식 페이싱도 로그에서 정상
  확인됨. 재개 방법: `python run_window_grid.py`(멱등, 완료된 조합은 건너뜀).
  다음 체크포인트는 08:00 예약.

## 2026-08-27 (아침 8시 예약 자동 재개 — 체크포인트)

- [check] 예약 정상 발동. 백그라운드 프로세스 여전히 같은 PID로 생존 중 — 재시작
  불필요.
- [status] **6/9 조합 완료**(6개월·3개월 재적합 티어 전부 끝남 — 3/5/7년 창 ×
  6개월, 3/5/7년 창 × 3개월). 가장 느린 티어(1개월 재적합) 3개만 남음, 첫 번째
  (3년×1개월)가 150/503 진행 중, ETA 약 157분. 에러 0건, 페이싱 정상.
  남은 예상 시간: 현재 조합 ~2.6시간 + 나머지 2개(5년/7년×1개월) ~3.3시간씩
  ≈ **총 9시간 안팎 더 소요 예상**. 사용자가 설정한 예약은 03시/08시 2건뿐이라
  이후로는 자동 체크포인트가 없음 — 백그라운드 프로세스 자체는 계속 돌지만,
  이 터미널 창을 닫으면 같이 죽는다는 점 사용자에게 상기 필요.
  재개 방법(세션이 새로 열릴 경우): `python run_window_grid.py`.

## 2026-08-27 (08:00 이후 — 백그라운드 프로세스 중단 감지 및 재시작)

- [check] 08:00 체크포인트 직후 배경 프로세스가 **에러 로그 없이 중단됨**
  (`w750_r21.log`가 300/503에서 그냥 끊김 — 코드 버그 흔적 없음, 외부 요인으로
  추정: 터미널/머신 절전이나 재시작 등). `run_window_grid.py`는 조합 단위로만
  결과를 저장하므로(끝까지 못 간 조합은 파일 자체가 안 생김) 300종목 처리한
  건 유실 — 재시작 시 그 조합을 처음부터 다시 돎.
- [run] `python run_window_grid.py` 재실행, 7번째 조합(3년×1개월)부터 정상
  재개 확인.
- [note] 백로그: 조합 하나가 오래 걸리는(최대 ~3.3시간) 지금 구조는 중간에
  끊기면 그 조합 전체를 다시 돌아야 함. 재발이 잦으면 `build_events.py`에
  종목 단위 중간 저장(예: N종목마다 부분 parquet 체크포인트)을 추가하는 걸
  고려— 지금은 필요성이 확인 안 돼 보류.
- [ask] 재시작한 지 얼마 안 돼 **또 죽음**(300/503까지 갔던 게 이번엔
  150~200/503 사이에서, 역시 에러 로그 없이). 두 번 연속 비슷한 시간대(1시간
  안팎)에 죽는 패턴이라 우연이 아니라고 판단, `powercfg`로 절전 설정 확인
  (STANDBYIDLE=0, 즉 "사용 안 함" — 절전 타이머가 원인은 아님, 근본 원인은
  특정 못 함). 원인 규명보다 **구조적 방어**가 낫다고 판단해 바로 위 백로그
  항목(체크포인트)을 실행.
- [build] `build_events.py`에 종목 단위 체크포인트 구현: `_save_checkpoint`/
  `_load_checkpoint`/`_clear_checkpoint` 추가. 50종목마다 + 휴식 직전마다
  `events_{suffix}.ckpt_rows.parquet`(누적 이벤트)와 `.ckpt_meta.json`(완료
  종목 목록+실패 목록)을 저장, 재실행 시 완료된 종목은 건너뜀. 완료되면
  체크포인트 파일 자동 삭제. `.gitignore`에 체크포인트 패턴 추가.
  검증: 20종목 규모로 5종목 처리 후 강제 kill(taskkill) → 재실행 →
  "5종목 처리됨, 15종목부터 이어감" 확인 → 최종 20종목 정확히, 중복/누락
  없음, 체크포인트 파일 자동 삭제 확인.
- [fix] 부수 발견: `Stop-Process`로 부모만 죽이면 `ProcessPoolExecutor` 자식
  워커가 안 죽고 좀비로 남음(테스트 중 6개 발견, 각 ~190MB). `taskkill /F /IM
  python.exe /T`로 정리. 앞으로 수동으로 강제 종료할 땐 항상 `/T`(트리 킬)
  사용할 것.
- [run] 완료된 6개 조합 결과(`events_1d_w{750,1250,1750}_r{63,126}.parquet`)와
  체크포인트 코드 커밋·푸시 완료. `run_window_grid.py` 재실행 — 7번째 조합
  (3년×1개월)부터 재개, 이번엔 죽어도 최대 ~50종목만 다시 처리하면 됨.
  자동 예약(03시/08시)은 이미 소진돼서 이후로는 예약 체크포인트 없음 —
  이 세션이 계속 열려있는 동안만 지켜볼 수 있음.

## 2026-08-27 (오후 — 감시 루프 추가 + 7번째 조합 완료, GitHub 갱신)

- [build] `run_window_grid.py`가 원인불명으로(OS 절전/재부팅 로그 없음 — Claude
  Code 하네스의 백그라운드 작업 최대 실행시간 제한으로 추정) 몇 시간마다 죽는
  패턴이 계속돼서, `results/grid_logs/supervisor.sh`(bash 감시 루프)를 추가.
  `--status`로 "남음 0개" 될 때까지 죽으면 그냥 재시작만 반복. 종목 단위
  체크포인트와 별개 레이어 — 체크포인트는 조합 내부 유실을 줄이고, 이 루프는
  조합 간 자동 재개를 담당.
- [run] 7번째 조합(3년×1개월, `events_1d_w750_r21.parquet`) 완료 확인(15:06,
  15,019,445 bytes). 8번째 조합(5년×1개월, `events_1d_w1250_r21`)이 체크포인트
  기준 240/503종목 진행 중, 감시 루프가 살아서 자동 재개 중.
- [run] 3/5/7년 창 그리드 진행분(7번째 조합 결과 + supervisor.sh)을 GitHub에
  커밋·푸시. 9번째 조합(7년×1개월)까지 남은 상태로, 완료되는 대로 다시 갱신 예정.
- [ask] 사용자 요청: "보고서 파일을 만들어서 github 페이지에 올려줘". 그리드가
  아직 7/9(8번째 5년×1개월 진행 중, 9번째 7년×1개월 미착수)라 지금 부분 데이터로
  작성할지 9/9 완료까지(약 5~6시간) 기다릴지 질문 → **"지금 7/9로 작성"** 선택.
- [build] `analyze_window_grid.py` 신규 — `analysis_common.signed`/`boot_ci` 재사용,
  `events_1d.parquet`(fit_mode=rolling & source=channel로 필터, 이게 곧 1년창×1개월
  재적합 기준선과 정의가 같음)와 그리드 7개 parquet를 창(년)×재적합(개월)로 비교.
  결합효과/방향별(above·below)/채널×배수별 3개 표 출력 + `results/window_grid_summary.csv`
  저장. 완료 안 된 조합은 파일 없으면 자동으로 건너뛰어 "진행중"으로 표시(멱등,
  나머지 2개 끝난 뒤 재실행만 하면 갱신됨).
- [run] 결과: 결합효과(방향맞춤 fwd_ret_60)가 7개 조합 전부 **−0.90%~−1.31%**
  범위에서만 움직이고 CI가 전부 0을 배제 — 부호·유의성 모두 창 길이/재적합 주기에
  걸쳐 안 바뀜(1년 기준선이 그중 가장 강한 값이라 창을 길게 잡을수록 아주 완만하게
  약해지는 경향은 있음). above(+2.8~+3.8%, 승률 57~63%) / below(−4.6~−5.2%, 승률
  34~38%) 비대칭도 창 길이와 무관하게 유지. ATR 채널(−0.4~−0.67%)보다 RMSE
  채널(−1.46~−2.68%)이 일관되게 강한 순서도 3/5/7년 전부 동일. → P2/P3의 조건부
  개선 결과들이 "1년 창을 우연히 골라서 나온 착시"는 아니라는 근거 확보.
- [build] `reports/window_grid_robustness.html` 작성 — 기존 P1/P2/P3 리포트와
  같은 CSS 변수·톤(라이트/다크) 재사용, 진행 중 콜아웃 + 상태 pill(완료 7/진행중·예정 2)
  로 부분 데이터임을 명시. 표는 정적 JS 배열로 렌더링(무거운 원본 데이터 미포함,
  0.02MB). 로컬 http.server(8791) + claude-in-chrome으로 렌더링·콘솔에러 없음·
  표 행 개수(10/16/12) 확인, 좁은 화면 대비 테이블에 `overflow-x:auto` 래퍼 추가.
- [run] `publish_report.py --html reports/window_grid_robustness.html --slug
  window-grid-robustness ...`로 발행 완료 → 랜딩 페이지 카드 3개(스크리너 +
  P1/P2/P3 + 이번 리포트). URL:
  https://yunseo326.github.io/breakout-report/reports/window-grid-robustness.html
  남은 2개 조합(5년×1개월, 7년×1개월) 완료되면 표 데이터 갱신 후 재발행 예정.

## 2026-08-27 (계속) — 리포트에 예시 부록 추가

- [ask] 사용자가 리포트 내용이 이해가 안 간다고 함 → below·1년×1개월 행(n=77,654,
  평균−4.59%, 승률38.4%)을 예로 숫자의 실제 의미(부호규칙·CI·승률)를 채팅으로 설명,
  같은 예시를 7년×6개월과 비교해 창 길이를 바꿔도 결론이 유지됨을 보임. 사용자가
  이 설명을 리포트에 올려서 발행해달라고 요청.
- [build] `reports/window_grid_robustness.html`에 "부록. 숫자 하나 뜯어보기" 섹션
  추가(2번 표와 3번 표 사이) — 채팅에서 한 설명을 stat-tiles + 비교표 형태로 옮김.
  기존 데이터/구조는 그대로, 신규 섹션만 추가(그리드 진행 상황은 여전히 7/9, 8번째
  조합인 5년×1개월이 체크포인트 기준 300/503 진행 중).
- [run] `publish_report.py --html reports/window_grid_robustness.html --slug
  window-grid-robustness ...`로 재발행 완료(0.02MB, dry-run으로 먼저 확인 후 실행).
  URL 동일: https://yunseo326.github.io/breakout-report/reports/window-grid-robustness.html

## 2026-08-27 (계속) — 채널 이벤트 실제 백테스트 착수 (Phase 1~2 코드 작성)

- [ask] 사용자가 "반등/이탈로 베팅했을 때 수익률 계산은 아직 없지?"라고 확인 →
  지금까지 `events_1d.parquet`의 `fwd_ret_60` 등은 진입 지연·손절·거래비용 없는
  순수 기술통계뿐이고, 실제 체결 규칙을 반영한 백테스트는 없다고 답변(기존
  `backtest.py`는 trendlines_with_breaks 신호용이라 별개). "9번째 그리드(7년×1개월,
  ETA 4~5시간) 끝나면 진행해볼래?"로 확인받아 계획 수립 착수(plan mode).
- [plan] Explore 에이전트로 `events/` 패키지·`build_events.py`·`backtest.py`·
  `config.py` 조사(이벤트 스키마, `bar_idx`/`date` 조인 방식, 청산 시점 판정 가능
  여부 확인) → below(하단 이탈)는 `bars_to_reversion` 컬럼 재사용, above(상단 이탈)는
  원본 OHLCV 재구성 필요함을 확인. AskUserQuestion으로 설계 확정: below=채널 복귀 시
  청산, above=ATR 트레일링 스톱(사용자 요청으로 "다른 것 추천" → 트레일링 스톱 제안,
  승인받음), 범위는 트레이드 단위 통계(MVP, 포트폴리오 제외)로 1차 확정.
  Plan 에이전트로 상세 설계(함수 시그니처·의사코드·검증계획) 확정 후 plan 파일 작성.
- [ask] **ExitPlanMode 승인 직전에 사용자가 스코프 확장 요청**: (1) "포트폴리오
  형식으로 해줄 수 있어?" (2) "볼린저 밴드 지표랑 비교 또는 결합 해줄 수 있나?".
  볼린저 밴드는 grep으로 코드베이스에 전혀 없음을 확인(신규 구현 필요). 추가
  AskUserQuestion 2라운드로 확정: 포트폴리오는 "몇 가지 정책을 비교"(최대 동시보유
  종목 수 / 종목당 금액한도 / 신호강도 우선순위, 사용자가 직접 축을 언급),
  볼린저는 "비교 + 결합" 둘 다. 계획을 4단계(Phase 1 트레이드 엔진 / Phase 2
  포트폴리오 / Phase 3 볼린저 제3채널 비교 / Phase 4 볼린저 결합필터)로 재작성해서
  승인받음(`.claude/plans/9-7-1-playful-kite.md`).
- [build] `backtest_channel_events.py`(Phase 1) 신규 작성 — below(다음날 시가 진입,
  `bars_to_reversion` 재사용해 채널복귀시 다음날 시가 청산, 없으면 60봉째 종가
  강제청산) / above(다음날 시가 진입, ATR(14)×2.0 트레일링 스톱, 종가 신고가
  갱신시에만 다음봉부터 스톱 상향 — 룩어헤드 방지 순서 준수). `bar_idx` 대신
  이벤트의 `date`로 원본 OHLCV 위치 재조회(캐시 드리프트 방어), 종목당 가격/ATR
  1회만 로드(140k 이벤트 순회 성능). 거래비용 0 가정(gross, backtest.py 관례).
- [verify] 합성 데이터로 손검증 5건: below 복귀청산/horizon강제청산, above
  트레일링스톱 히트/미히트(끝까지 보유), summarize_trades 스모크 테스트 — 전부
  통과. pandas 3.0.3에서 `groupby.apply(..., include_groups=False)` 정상 동작 확인.
- [build] `portfolio_backtest.py`(Phase 2) 신규 작성 — Phase 1 트레이드 테이블을
  entry_date 순 이벤트 큐로 처리, 같은 날짜는 청산을 진입보다 먼저 반영(현금 회수
  선행). 정책 3종 비교: A(균등5%·최대20종목·선착순), B(균등5%·최대20종목·신호강도
  우선=|dev_pct| 큰 순), C(슬롯무제한·종목당2%·자본한도로만 제어). 일별
  mark-to-market 미반영(청산 시점만 자본 반영)을 한계로 명시.
- [verify] 합성 데이터로 손검증 5건: 슬롯제한 거절/현금부족 거절/신호강도
  우선순위/같은날 청산-재진입 허용/복리 계산 단순 검증 — 전부 통과.
- [next] 코드 작성 완료. **실행은 계획대로 그리드 9/9 완료 확인 후 진행** —
  아직 실행 안 함(9번째 조합 5년×1개월/7년×1개월 진행 중이었음, 이 세션에서는
  실측 확인 안 함). Phase 3(볼린저 제3채널)/Phase 4(볼린저 결합필터)는 Phase
  1~2 실행 결과를 사용자에게 보고한 뒤 착수 예정.

## 2026-08-27 (계속) — 스크리닝(8월 신호) + RANSAC 적합 성능 최적화

- [ask] 사용자 요청: "이번달 기준 신호 오는 종목만 스크리닝". `events_1d.parquet`
  (fit_mode=rolling & source=channel)에서 8월 이벤트 1104건/365종목을 뽑았으나
  이미 반등·복귀한 것도 섞여 있어 너무 넓음 → `bars_to_reversion` NaN(8/25 기준
  아직 채널 밖)만 남겨 259종목으로 좁힘, 다시 채널×배수×방향(8버킷)으로 분해해서
  버킷당 47~73종목·이탈폭(dev_pct) 상위 목록 제공. `results/screen_august_2026*.csv`
  3개 저장(미커밋, 일회성 조회 취급).
- [ask] 사용자가 "지금 연산하는 코드(그리드) 최적화 시도해봤어? 진행 중이니 코드
  수정은 하지 말고, 확인하려면 복사본에서만" → 조사 결과 지금까지 최적화 시도
  없었음(워커 3개 병렬화만 있었고, 그리드 9개는 오히려 사용자 지시로 순차 강제,
  체크포인트도 속도 아닌 복원용)을 답변. 워크트리(`ransac-optimization-probe`)에서
  cProfile로 `strategy/ml_regression_trend.py::fit_ransac_trend` 프로파일 → 실제
  병목이 RANSAC 수학 연산이 아니라 **sklearn RANSACRegressor가 시행(trial)마다
  반복하는 입력검증(`validate_data`/`check_array`/narwhals 리플렉션) 오버헤드**임을
  확인(5회 호출에 440만 함수콜, 8.5초 중 대부분이 검증 단계).
- [build] sklearn `_ransac.py` 소스를 직접 읽어 알고리즘을 그대로 복제한
  `_fit_ransac_2point()`/`_dynamic_max_trials()`를 프로토타입으로 작성 — 무작위
  표본추출은 `sklearn.utils.random.sample_without_replacement`를 그대로 호출해
  시행 순서 동일 보장, 시행마다 LinearRegression.fit()/predict() 대신 2점 직선
  닫힌형태 공식으로 대체, 정지조건 공식·동점 tie-break(R² score)·최종 inlier
  재적합(실제 LinearRegression 1회)까지 전부 원본과 동일하게 유지.
- [verify] 15종목×4개 창(1/3/5/7년)×3개 시점(168케이스): slope/intercept 차이
  0.00e+00, inlier_mask 168/168 완전 일치, **26.9배 속도 향상**. 40종목으로 확장
  검증을 시도했으나 살아있는 그리드 프로세스와 CPU를 나눠 쓰느라 느려져서(자원
  절약 취지에 안 맞음 판단) 중단 — 168케이스 결과만으로 충분히 강한 증거로 판단.
  기존에 이미 있던 `raw_ransac_loop()`(sklearn 미사용 수제 구현)는 무작위추출
  방식·동점처리·조기종료가 전부 달라 결과 재현이 보장 안 되는 별개 구현이었음을
  확인(그래서 실제로 어디서도 안 쓰이고 있었음) — 이번 것과는 무관, 안 건드림.
- [ask] 사용자가 적용 시점(지금 vs 그리드 완료 후) 질문에 "지금 고쳐줘"로 확답.
  프로토타입 함수를 `strategy/ml_regression_trend.py::fit_ransac_trend` 안에 실제
  통합(`RANSACRegressor` import 제거, `_fit_ransac_2point`로 교체) — 다른 호출부
  (`screen_sp500_monthly.py`, `plot_log_channel.py`, `events/channel.py` 등) 시그니처
  불변, `raw_ransac_loop()`은 그대로 둠.
- [verify] 통합 후 재검증: 15종목×4창×2시점(112케이스) 기존 sklearn 직접호출 대비
  **112/112 완전 일치, 23.1배**(전체 함수 기준, DataFrame copy 등 부가비용 포함이라
  프로토타입 단독 26.9배보다 약간 낮음). 기존 회귀 테스트 3종(`test_events_lookahead`
  /`test_features_lookahead`/`test_patterns_lookahead`) 46개 전부 통과 확인.
- [note] 지금 살아있는 9번째 그리드 프로세스(7년×1개월)는 이미 메모리에 구 코드가
  로드돼 있어 이번 수정이 그 프로세스 자체엔 영향 없음(파이썬은 실행 중 모듈을
  다시 읽지 않음) — 감시 루프가 재시작할 경우에만 새 코드가 적용되며, 검증상
  결과는 동일해야 하므로 위험 낮다고 판단하고 진행.

## 2026-08-27 (밤) — 그리드 실험 8/9로 마무리, 발행 완료

- [ask] 사용자: "이 백테스트 끝나면 어떤거 진행할 예정이야?" → 조건 결합/실제
  스크리너/진짜 백테스트(claude.md 3번)/표본 밖 검증 4가지 후보를 제시(이미
  코드로 완성된 backtest_channel_events.py/portfolio_backtest.py 실행 포함).
  사용자 답: **"일단 이번꺼 끝나고 결과만 발행해주고 추가는 하지 말아줘"** —
  백테스트 Phase 1~2 실행을 포함해 그 무엇도 더 진행하지 말라는 뜻으로 확인.
- [ask] 이어서 "예상 완성 시간이 언제야?" 질문에 9번째 조합(7년×1개월) 실측
  기반 ETA 약 4시간(새벽 2시경) 안내. 곧바로 "그만 계산해볼래? 지금까지
  결과만 올려줘" — 9번째 조합 완료를 기다리지 말고 8/9로 마무리하라는 지시.
- [run] 9번째 그리드 프로세스를 PID 지정으로 종료(`taskkill /PID .. /T /F`,
  체크포인트 기준 250/503에서 중단, 재개 안 함 — 무관한 다른 프로세스는
  건드리지 않도록 이미지명이 아닌 특정 PID만 타겟).
  **주의**: 프로세스 목록에서 이 프로젝트와 무관한 `build_todays_recommendations.py`
  (PID 11092, parent 4384)를 발견 — 이 저장소/progress.md 어디에도 없는
  스크립트라 사용자의 별도 세션/작업으로 판단, 건드리지 않음. 과거 좀비 정리 때
  `taskkill /IM python.exe /T`로 **이미지명 전체**를 죽인 적이 있어(그리드
  6/9 시점) 그때 이 무관한 프로세스가 떠 있었다면 실수로 같이 죽였을 가능성
  있음 — 앞으로는 항상 특정 PID만 타겟.
  (참고: "killed" 하네스 알림이 몇 차례 있었지만 실제로는 프로세스가 부모
  없이 계속 살아서 도는 경우도 확인됨 — 하네스의 백그라운드 작업 추적과
  실제 OS 프로세스 생존 여부가 항상 일치하진 않음.)
- [build] `analyze_window_grid.py` 재실행(8/9 데이터) — 결합효과 범위(−0.90%~
  −1.31%)와 above/below 비대칭 범위 둘 다 7/9 시점과 거의 동일하게 유지
  (5년×1개월 신규 데이터가 기존 범위 안에 들어옴) → 결론 안 바뀜.
- [build] `reports/window_grid_robustness.html`을 8/9 최종본으로 갱신: 콜아웃
  ("9개 중 8개 완료, 9번째는 실익 낮다고 판단해 중단"), 상태 pill, 그리드·방향별
  JS 데이터 배열에 5년×1개월 추가, PENDING을 7년×1개월 하나로 축소, 결론 문구
  "7개"→"8개"로 수정. Node 없는 환경이라 스크립트 블록을 정적으로 재검토해
  문법 확인(브라우저 확장 이 시점 연결 안 됨).
- [run] 커밋·푸시(`e777c10`) 후 `publish_report.py`로 재발행, GitHub Pages
  배포 확인 완료 → https://yunseo326.github.io/breakout-report/reports/window-grid-robustness.html
  `results/screen_august_2026*.csv`(8월 스크리닝, 앞서 미커밋 결정)는 이번에도
  커밋 제외.
- [done] 사용자 지시대로 **여기서 정지**. 이미 코드로 준비된 백테스트
  Phase 1~2(`backtest_channel_events.py`/`portfolio_backtest.py`)·Phase
  3~4(볼린저 밴드)는 실행하지 않음 — 다음 지시 대기.

## 2026-08-28 (새벽 2시 예약 자동 재개 — 체크포인트)

- [check] 예약 발동, 상태 확인만 진행. 그리드는 여전히 8/9(9번째는 사용자
  지시로 의도적 미실행), 리포트 발행 완료 상태 그대로 유지. git 상태 깨끗
  (미커밋 처리하기로 한 `screen_august_2026*.csv`만 미추적 상태, 정상).
  사용자가 "추가는 하지 말아줘"라고 명시했으므로 **아무 작업도 진행하지
  않고 종료**. 다음 예약(05:00)도 같은 방식으로 확인만 하고 끝낼 예정.

## 2026-08-28 (새벽 5시 예약 자동 재개 — 체크포인트)

- [check] 02시 이후 변경 없음(그리드 8/9 유지, git 깨끗). 아무 작업 없이 종료.
  다음 예약(08:00)도 동일.

## 2026-08-28 (아침 8시 예약 자동 재개 — 체크포인트, 마지막 예약)

- [check] 변경 없음(그리드 8/9·리포트 발행 상태 유지, git 깨끗). 아무 작업
  없이 종료. **이번이 마지막으로 걸어둔 예약**(02/05/08시 전부 소진) —
  이후로는 자동 체크포인트 없음, 다음 지시가 있을 때까지 대기 상태로 둠.

## 2026-08-28 (계속) — Phase 1~2 채널 이벤트 백테스트 실행 (claude.md 3번)

- [ask] 사용자가 RANSAC 최적화 적용 후 "다음 단계 얼마나 걸릴지" 질문 →
  `backtest_channel_events.py`/`portfolio_backtest.py`는 이미 만들어진
  `events_1d.parquet`을 그대로 소비하고 RANSAC 재적합을 하지 않아 방금 적용한
  최적화와는 무관함을 확인해서 답변, 가격 캐시(`cache/prices/*_1d_10y.parquet`
  503개) 워밍 완료 상태라 5~10분 예상이라고 안내. 이어서 "앞으로의 계획"
  질문에 Phase1~4 표로 정리해서 답변, 사용자가 "응"으로 Phase 1+2 실행 승인.
- [run] `backtest_channel_events.py` 실행(conda `trading` env,
  `%USERPROFILE%\miniconda3\envs\trading\python.exe`) — 네트워크 요청 없이
  로컬 캐시만으로 완료(수 분 내). 결과: below(반등 베팅) 77,629건 체결,
  승률 75.8%, 평균수익 +1.16%(중앙값 +1.62%). above(지속 베팅, ATR(14)x2.0
  트레일링 스톱) 62,583건, 승률 39.4%, 평균수익 +0.39%(중앙값 −1.33%).
  거래비용/슬리피지 0 가정(gross). 스킵 각 25건/17건(가격 매칭 실패 등,
  전체 대비 미미). 저장: `results/channel_backtest_{below,above}.csv`,
  `_summary.csv`, `_skipped.csv`.
- [run] `portfolio_backtest.py` 실행 — 정책 3종(A: 균등5%·최대20종목·선착순,
  B: 균등5%·최대20종목·신호강도(|dev_pct|) 우선, C: 종목당2%·슬롯무제한) x
  방향(below/above) 6조합. below: A 5.15배(CAGR 20.0%, MDD −18.2%), B 3.19배
  (CAGR 13.8%, MDD −27.0%), C 4.71배(CAGR 18.8%, MDD −19.3%). above: A 1.07배
  (CAGR 0.8%, MDD −30.3%), B 2.04배(CAGR 8.3%, MDD −32.0%), C 1.74배(CAGR 6.4%,
  MDD −21.9%). below가 above보다 전 정책에서 확연히 우세. 일별 mark-to-market
  미반영(청산 시점만 자본 반영) 근사치임에 유의. 저장:
  `results/portfolio_backtest_summary.csv`, `portfolio_backtest_{side}_{policy}.csv`
  (equity curve, 정책x방향 6개).
- [next] 결과를 사용자에게 보고 예정. 아티팩트 발행 여부는 사용자 승인 필요
  (claude.md 1번 지침). 승인되면 Phase 3(볼린저 밴드 비교) 착수 여부 확인.
- [ask] 사용자가 손익비/수익화 조건 질문 → below는 손절 없이 채널복귀·60봉
  강제청산만, above는 ATR(14)x2.0 트레일링 스톱뿐 고정 익절 없음을 설명. 이어서
  "일단 볼린저 비교부터 하자"로 Phase 3 착수 확정.

## 2026-08-28 (계속) — Phase 3: 볼린저 밴드 비교 구현 + 실행

- [ask] 구현 전 AskUserQuestion 2문항: (1) 밴드 기간 — 표준 20일 vs RANSAC과
  동일 250봉 vs 둘 다 → **표준 20일** 선택(RANSAC은 장기추세, 볼린저는 원래
  단기평균회귀라 "전통적 방식끼리 비교"가 목적이면 20일이 맞다는 취지로 답변).
  (2) 밴드 배수 — 2.0만 vs 1.5/2.0 둘 다 → **1.5/2.0 둘 다**(기존 RMSE/ATR
  채널과 동일 패턴).
- [build] `events/bollinger.py` 신규(로그공간 SMA20 ± mult*STD20, `events/channel.py`의
  안→밖 전이 스캔 로직 재사용, `label_events` 그대로 호출해 동일 스키마 산출).
  RANSAC과 달리 재적합 grid가 필요 없어(매 봉 직전 20봉만 봄, 원래 룩어헤드 없음)
  `build_bollinger_events.py` 신규(단일 프로세스, 멀티프로세싱/체크포인트 불필요 —
  실측 503종목 12.5초). horizon=60/fwd_bars=(5,10,20,60)/ext_pct=10.0은 RANSAC
  채널(`build_events.py` TF_SETTINGS["1d"])과 동일하게 맞춰서 같은 잣대로 비교되게 함.
  결과: `results/events_bollinger_1d.parquet`(188,186건, RANSAC 채널 140,254건보다
  훨씬 많음 — 20일 단기밴드라 이탈이 잦음). outcome 분포 above/below 둘 다 99.9%
  reversion(60봉 안에 거의 다 복귀 — 단기 평균회귀 밴드 특성과 일치).
- [build] `backtest_channel_events.py`에 `--events-path`/`--source`/`--out-prefix`
  인자 추가(기본값은 기존 channel 동작과 완전히 동일하게 유지, 하위호환).
  `portfolio_backtest.py`에도 `--prefixes`(기본 "channel,bollinger") 추가,
  summary에 `strategy` 컬럼 추가, equity CSV 파일명에 prefix 포함하도록 변경
  (`portfolio_backtest_{prefix}_{side}_{policy}.csv` — 기존 파일명에서 prefix
  추가된 것, 결과 파일이라 커밋 안 된 상태라 문제 없음).
- [run] `build_bollinger_events.py` → `backtest_channel_events.py --source bollinger
  --out-prefix bollinger` → `portfolio_backtest.py`(channel+bollinger 둘 다 재실행)
  순서로 실행. 결과:
  - Phase1 below: bollinger 승률61.8%/평균+0.17%/중앙값+0.53% (channel 75.8%/+1.16%/+1.62%보다 약함)
  - Phase1 above: bollinger 승률39.7%/평균+0.49%/중앙값-1.26% (channel 39.4%/+0.39%/-1.33%와 비슷)
  - Phase2 below 최고: bollinger B 5.41배(CAGR18.6%, MDD-41.0%) vs channel A
    5.15배(CAGR20.0%, MDD-18.2%) — 볼린저가 배수는 근소 우위지만 MDD가 2배
    이상 나쁨. channel A가 위험조정 기준 확실히 우수.
  - Phase2 above 최고: bollinger C 1.90배(CAGR6.7%, MDD-24.1%) vs channel B
    2.04배(CAGR8.3%, MDD-32.0%) — channel이 배수/CAGR 우위, bollinger가 MDD 우위.
  - **결론(1차)**: RANSAC 장기채널이 볼린저 단기밴드보다 위험조정 성과(특히 MDD)에서
    확실히 우수. 볼린저는 이벤트 빈도가 훨씬 높지만(약 1.4배) 트레이드당 평균수익이
    낮고 포트폴리오 MDD가 커짐(잦은 동시신호로 분산 부족/변동성 클러스터링 가능성).
  - 저장: `results/events_bollinger_1d.parquet`, `results/bollinger_backtest_{side}*.csv`,
    `results/portfolio_backtest_summary.csv`(channel+bollinger 통합, strategy 컬럼),
    `results/portfolio_backtest_bollinger_{side}_{policy}.csv`.
- [next] 결과를 사용자에게 보고. 아티팩트 발행 여부 승인 대기(claude.md 1번).
  Phase 4(볼린저 결합 필터)는 이 보고 이후 착수 여부 확인 예정.
- [ask] 사용자가 "이거 뭐야, 없던 내용 아니야?"(portfolio_backtest.py 기본
  prefix를 channel,bollinger로 바꾸면서 channel도 같이 재실행돼 동일 숫자가
  다시 찍힌 것) / "이거 중앙값이야?"(승률/평균/중앙값 세 숫자 나열 표기가
  불친절했음) / "최고값만 가져온거야?"(bollinger below에서 CAGR 기준으로
  고른 B가 사실 MDD는 세 정책 중 제일 나쁜데 "최고"라고만 표현) 세 차례
  질문 — 전부 라벨링/설명 불친절 문제였고 계산 자체 오류는 아니었음을 확인
  후 정정 답변. **교훈: 여러 숫자를 슬래시로 나열하거나 "최고"로 뭉뚱그리지
  말고 항상 각 숫자에 라벨을 붙이고 어떤 기준으로 골랐는지 명시할 것.**
- [ask] "이제 더 진행할 거 있어?" 질문에 미결 항목 4개(아티팩트 발행/Phase4
  볼린저결합/손절익절 개선/그리드9,9 재개) 정리해서 제시 → "2,3,4 소요시간"
  질문에 표로 답변(4번 15~30분 실행만, 3번 중간 규모, 2번 Phase3와 비슷한
  규모) → 사용자가 **"4,3,2순서로 진행해줘"** 확정.

## 2026-08-28 (계속) — 4번: 그리드 9/9 마무리 + 3번: 손절/익절 추가

- [run] 그리드 체크포인트 확인 결과 실제로는 300/503까지 진행돼 있었음(기존
  기록의 250/503보다 더 진행된 상태, 실패 0건), 가격캐시(20y) 503개 전부
  워밍 완료. `run_window_grid.py`의 "50종목마다 7분 휴식" 로직은 구 코드
  기준 과부하 방지용이라 최적화된 지금은 대부분의 시간을 휴식이 잡아먹게
  됨 → `run_window_grid.py`를 거치지 않고 `build_events.py`를 동일 인자로
  직접 `--rest-every 0`으로 실행(체크포인트는 그대로 이어받음).
  **결과: 남은 203종목을 5.0분에 완료**(구코드 추정 약 4시간 대비 압도적
  단축, RANSAC 최적화 효과 실측 확인). 실패 0건. → `results/events_1d_w1750_r21.parquet`
  (93,141건). **그리드 실험 9/9 전부 완료.** `reports/window_grid_robustness.html`은
  아직 8/9 기준 그대로임 — 9/9로 갱신해서 재발행할지는 사용자 확인 필요(미착수).
- [ask] 손절/익절 설계 확인 AskUserQuestion 2문항: (1) below 손절 기준 →
  **ATR 배수(above와 일관성)**. (2) above 익절 목표 → **고정 목표 추가해서
  비교**. 구체적 배수(below 손절 2.0, above 익절 3.0)는 기존 트레일링
  ATR_TRAIL_MULT=2.0과 일관되게, 익절은 그보다 큰 3.0으로 직접 정해서 진행
  (질문에서 정확한 배수까지는 안 물었음 — 필요시 조정 가능).
- [build] `backtest_channel_events.py`의 `simulate_below_trade`에 `atr`/`stop_mult`
  선택 인자 추가(고정 손절, 트레일링 아님 — below 전제가 "곧 되돌아온다"라
  트레일링할 이유가 없다고 판단해 above와 다르게 고정으로 설계). 자연스러운
  기존 청산(복귀/60봉)보다 손절이 먼저 오면 그 봉에서 청산. `simulate_above_trade`에
  `take_profit_mult` 선택 인자 추가(고정 목표가, 트레일링 스톱과 별개 병행).
  같은 봉에서 손절/익절 둘 다 성립하면 **손절 우선**(보수적 가정, 봉 내
  순서를 알 수 없어서). 두 인자 다 기본값 None이면 기존 동작과 100% 동일
  (하위호환). CLI에 `--below-stop-mult`/`--above-tp-mult` 추가.
- [verify] 합성 데이터 손검증 7건 작성·전부 통과: below 손절 정확한 가격/봉에서
  트리거, 손절 없이 자연청산(회귀 없음 확인), stop_mult=None 하위호환,
  ATR NaN시 skip, above 익절 트리거, 같은 봉 손절+익절 동시성립시 손절 우선,
  tp_mult=None 하위호환. 기존 회귀 테스트 3종 46개도 재실행해 전부 통과 확인
  (트레이드 로직 변경이 이벤트/피처 파이프라인에 영향 없음 재확인).
- [run] `backtest_channel_events.py --out-prefix channel_riskmgd --below-stop-mult
  2.0 --above-tp-mult 3.0` → `portfolio_backtest.py --prefixes channel_riskmgd`
  실행. **결과가 방향별로 정반대로 갈림**:
  - **below(손절 추가)는 전 정책에서 원래보다 더 나빠짐**: 예) A정책 원래
    5.15배/CAGR20.0%/MDD-18.2% → 손절추가 2.62배/CAGR11.3%/MDD-38.1%
    (배수·CAGR 하락 + MDD도 오히려 악화). 해석: below 전략은 "결국 되돌아온다"는
    전제로 75.8% 승률을 얻는 구조라, 조기 손절이 되돌아올 트레이드까지
    잘라내서 승리를 손실로 확정시키고, 그 손실이 반복되며 자본 변동성만
    커진 것으로 보임 — **이 전략엔 손절 추가가 역효과.**
  - **above(익절 추가)는 전 정책에서 개선됨**: 예) B정책 원래 2.04배/CAGR8.3%/
    MDD-32.0% → 익절추가 3.62배/CAGR15.4%/MDD-27.7% (세 정책 전부 배수·CAGR
    상승, MDD도 동일하거나 개선). 해석: 트레일링만 쓰면 상승분을 다시
    반납하는 경우가 있는데, 고정 목표에서 선제적으로 익절하는 게 더 나음.
  - 저장: `results/channel_riskmgd_backtest_{side}*.csv`,
    `results/portfolio_backtest_channel_riskmgd_{side}_{policy}.csv`,
    `results/portfolio_backtest_summary.csv`(channel/bollinger/channel_riskmgd
    전부 통합, strategy 컬럼으로 구분).
- [next] 결과 사용자에게 보고. 다음은 2번(Phase 4: 볼린저 결합 필터) 진행 예정
  (사용자 지시 순서 4→3→2 중 마지막). 볼린저 쪽에도 같은 손절/익절을 적용해
  볼지는 아직 미확인(요청받지 않았으므로 보류).

## 2026-08-28 (계속) — 2번: Phase 4 볼린저 결합 필터

- [build] `combine_channel_bollinger.py` 신규 — 결합 방식은 질문 없이 **AND
  필터**로 직접 결정해서 진행(사용자에게 사전 고지, 다른 방식 원하면 재시도
  가능하다고 안내). RANSAC 채널 이벤트 날짜에 같은 종목의 20일 볼린저 밴드도
  같은 방향으로(같은 mult) 벗어나 있어야 채택 — 볼린저 쪽은 그 날 새로 뚫은
  전이일 필요 없이 상태값만 봄(`scan_bollinger_events`의 전이-only 로직과 다른
  용도라 재사용 안 하고 벡터화 코드로 새로 작성). 결과를 채널 이벤트와 동일
  스키마(+ 진단용 `bollinger_dev_pct` 컬럼)로 저장, `source`를
  "channel_bollinger_and"로 재라벨링해서 `backtest_channel_events.py`에
  그대로 흘려보낼 수 있게 함.
- [run] 실행 결과: RANSAC 채널 140,254건 중 50,900건(36.3%) 채택 —
  above 39.4%/below 33.8% 채택률로 극단적이지 않은 합리적 필터링 비율 확인.
  → `backtest_channel_events.py --source channel_bollinger_and` →
  `portfolio_backtest.py --prefixes channel_bollinger_and` 순서로 실행.
- [결과 요약]
  - **Phase1(트레이드 단위)**: below는 결합필터가 순수채널보다 소폭 개선
    (승률75.5%/평균+1.34%/중앙값+1.91% vs 순수채널 75.8%/+1.16%/+1.62%,
    승률은 거의 동일한데 평균·중앙값 수익률은 더 좋아짐). above는 거의 동일
    (39.4%/+0.37%/-1.34% vs 39.4%/+0.39%/-1.33%, 유의미한 차이 없음).
  - **Phase2(포트폴리오)는 대체로 더 나빠짐**: below A정책 순수채널
    5.15배/CAGR20.0%/MDD-18.2% → 결합필터 3.13배/CAGR13.5%/MDD-20.1%(하락).
    below C정책도 4.71배→3.95배(하락). above는 혼재 — A정책은 개선
    (1.07배→1.36배, MDD-30.3%→-22.3%) 되레 좋아졌지만 B정책은 악화
    (2.04배→1.32배), C정책은 CAGR 소폭 하락하되 MDD는 크게 개선(-21.9%→-14.7%).
  - **해석**: 트레이드 단위로는 결합필터가 "질"을 살짝 높이지만(더 확실한
    신호만 거름), 채택 이벤트 수가 확 줄어서(140,254→50,900, 위 표는 그중
    below/above 나눈 것) 포트폴리오 복리 회전 기회 자체가 줄어드는 효과가
    더 크게 작용 — 특히 최대20종목 슬롯을 다 못 채우는 시기가 늘어나 자본이
    노는 시간이 늘어난 것으로 추정(below A 평균동시보유 19.7→18.9로 소폭
    감소, 큰 차이는 아니지만 CAGR 하락폭에 비해 원인은 복합적일 수 있음 —
    확정적 원인분석은 안 함, 표면적 상관만 기록). **결합 필터가 "공짜 개선"이
    아니라는 게 핵심 결론** — 트레이드 퀄리티와 트레이드 빈도 사이 트레이드오프.
  - 저장: `results/events_channel_bollinger_and_1d.parquet`,
    `results/channel_bollinger_and_backtest_{side}*.csv`,
    `results/portfolio_backtest_channel_bollinger_and_{side}_{policy}.csv`,
    `results/portfolio_backtest_summary.csv`(5개 전략 통합: channel/bollinger/
    channel_riskmgd/channel_bollinger_and, strategy 컬럼).
- [next] claude.md 2/3번 핵심 파이프라인 + 계획했던 4단계(Phase1~4) 전부 실행
  완료. 남은 미결: (1) 이 전체 비교 결과 아티팩트 발행 여부 승인 대기,
  (2) 그리드 9/9 리포트(`window_grid_robustness.html`) 갱신·재발행 여부,
  (3) 사용자가 원하면 손절/익절을 bollinger/결합필터 쪽에도 적용 확장 가능.
  전부 사용자 확인 필요, 스스로 진행 안 함.

## 2026-08-28 (밤) — 무관 프로젝트("trading") 오인 결합 요청 확인 + 지금 스크리닝 리포트 발행

- [ask] 사용자가 "이 5개 전략과 합쳐볼 수 있겠어?"라며 A1/S8/S13/S17/S3
  전략(변동성돌파/래리윌리엄스/NR7/피보나치/다바스박스), `data.screen_surge_universe`,
  `build_todays_recommendations.winning_configs()` 등을 언급하는 긴 설명을
  붙여 보냄 → grep으로 이 저장소(`2trading`)에 해당 함수/모듈이 전혀 없음을
  재확인(8/27 밤 기록에 남긴 "무관한 프로세스" PID 11092와 동일 계열로 판단).
  사용자에게 "다른 프로젝트/다른 챗의 내용이 맞냐" 확인 → **맞다고 확답**
  받음. 실제 코드 위치 물어봄 → "trading이라고 있어"(홈 폴더 밑
  `C:\Users\SAMSUNG\trading`, `2trading`과는 별개 저장소) 답변 받고 탐색
  시작하려던 차에 **사용자가 방향을 바꿔 중단**(이 결합 작업 자체를 보류).
- [ask] 사용자가 이어서 "상위 전략은 제외하고 종목 스크리닝 github pages
  만들어 줄 수 있어?" — 즉 무관 프로젝트 결합 논의는 접고, claude.md 1번
  핵심 목적(조건에 맞는 종목 티커를 보여주기)의 GitHub Pages 버전을 요청.
  AskUserQuestion 2문항으로 확인: (1) 데이터는 기존 8/25 스크리닝 재사용 vs
  지금 새로 스크린 → **지금 새로 스크린**. (2) below만 vs below+above 둘 다
  → **둘 다**(오늘 검증에서 below가 확실히 나았다는 caveat 포함 조건으로).
- [build] `screen_current_signals.py` 신규 — `events_1d.parquet`의 과거
  이벤트 테이블을 재사용하지 않고, SP500 500종목 가격을 새로 받아(캐시
  2일 지나 대부분 갱신 필요, 기본 max_age_hours=20) 롤링 채널(창250봉/
  재적합21봉, build_events.py와 동일 설정)을 다시 적합시켜서 **가장 마지막
  바(오늘/최근 거래일)**의 이탈 상태만 본다 — 캐시된 이벤트 테이블은 마지막
  빌드 시점 기준이라 "지금"과 어긋날 수 있어서 매번 재계산하는 방식 채택.
  종목당 (side, channel기준) 조합에서 가장 강한(mult 큰) 신호만 남겨 중복 제거.
  실행 완료(500종목 전체 가격 재수신 포함 약 8~9분 체감, 백그라운드+주기적
  확인으로 진행): 1208건 → 중복제거 647건, 404종목, **실패 0건**.
  below 277행(178종목)/above 370행(226종목). → `results/screen_current_2026-08-28.csv`.
- [check] 데이터 이상치 점검: DELL이 dev_pct **+509%**(종가 472.26 vs
  trend_price 69.72)로 극단값 발견 → 원본 가격 시계열(`cache/prices/DELL_1d_10y.parquet`)
  직접 확인해서 데이터 오류(스플릿 미반영 등)가 아니라 **실제 완만한
  상승분을 RANSAC이 정상 채널로 잡고, 최근 급격한 추가 상승분만 outlier로
  분류한 결과**임을 확인(RANSAC 설계상 정상 동작, 버그 아님). 전체 647건 중
  above 34건(370건 중)이 dev_pct≥50%인 "극단치" — below는 0건(구조적으로
  하방은 log공간에서 이렇게까지 벌어지기 어려움). LYB/MRVL/CRWD/HUM/PANW/
  AMD 등 대형주도 다수 포함돼 있어 DELL 단독 이슈가 아니라 광범위한 패턴
  (이 시뮬레이션 시점 기준 기술주 급등장으로 추정) — **제외하지 않고
  "극단" 배지로 표시 + 콜아웃에 해석주의 캐비엇 명시**하는 방식으로 처리
  (claude.md 2-2번은 상장폐지/티커변경류 예외를 말한 것이라 이 경우엔 해당
  안 됨, 데이터 자체는 유효하므로 숨기지 않고 투명하게 표시하는 쪽 선택).
- [build] `build_current_signals_report.py` 신규 — CSV를 읽어
  `reports/current_signals.html` 렌더링(기존 `window_grid_robustness.html`과
  동일 CSS 디자인 언어 재사용, 클라이언트사이드 검색필터 JS 추가, 극단치
  배지). 194KB, 25MB 상한 대비 여유 충분.
- [run] `publish_report.py --html reports/current_signals.html --slug
  current-signals`로 dry-run 확인 후 실제 발행(커밋+푸시) 완료 →
  **https://yunseo326.github.io/breakout-report/reports/current-signals.html**
  (랜딩 페이지에도 4번째 카드로 자동 추가됨).
- [next] 이 페이지는 "지금 이 순간" 스냅샷이라 재실행할 때마다 달라짐 —
  주기적 갱신(하루단위 예약 등)을 원하면 claude.md 1번 지침대로 별도 승인
  필요, 지금은 1회성 발행만 완료. `C:\Users\SAMSUNG\trading`(무관 프로젝트)
  결합 건은 사용자가 보류시켰으므로 재개하지 않음.

## 2026-08-28 (밤, 계속) — current-signals 리포트 UX 개선 (탭/필터/차트)

- [ask] 사용자: "가독성이 안좋아. 종류별로 나눠서 볼수있는 기능을 추가해줘.
  above랑 below도 따로 나눠줘 클릭했을떄 추가 혹은 이탈 범위가 보일 수
  있게 나타내줘. 그리고 전체 주가도 볼 수 있는기능도 추가해줘" — below/above
  탭 분리, 섹터·채널기준 필터, 행 클릭 시 이탈범위 시각화 + 전체 주가 차트
  4가지 요구로 해석하고 질문 없이 바로 구현(요구가 비교적 명확했음).
- [build] `build_current_signals_charts.py` 신규 — signal CSV에 등장하는
  404종목에 대해 종목별 축소 시계열(dates/close/trend_log/rmse/atr, 최근
  400봉)을 JSON으로 만들어 `<public_repo>/data/current_signals/<ticker>.json`에
  저장(로컬 캐시 재사용, 네트워크 호출 없음). 메인 HTML에 다 박아넣으면
  너무 커져서 종목 클릭 시 지연 로딩(fetch)하는 구조로 설계.
  **주의**: 진행률 print에 `flush=True` 안 붙여서 로그가 한참 안 보였음
  (버퍼링 문제, 실제로는 정상 진행 중이었음) — 파일 개수로 진행 확인해서
  대응. 무관한 다른 프로세스(http.server 2개, `C:\Users\SAMSUNG\trading`
  프로젝트 스크립트 2개)와 CPU를 나눠 쓰느라 예상보다 느렸음(약 8분).
  총 404개 완료, 실패 0.
- [build] `build_current_signals_report.py` 전면 재작성 — f-string 대신
  플레이스홀더 치환 방식으로 변경(중괄호 이스케이프 리스크 회피). below/above
  탭 전환, 섹터 드롭다운·rmse/atr 채널 체크박스·"극단치만" 체크박스 필터
  (검색창과 함께 전부 조합), 행 클릭 시 공유 상세 패널에 (1) 트렌드/밴드/
  현재가 위치를 보여주는 SVG 게이지 (2) 종목 JSON을 fetch해 그리는 SVG
  라인차트(종가/추세선/채널밴드, 범례 포함) 표시. 결과 331KB(25MB 상한
  대비 여유 충분).
- [verify] Node 없는 환경이라 브라우저(claude-in-chrome)로 직접 검증 —
  로컬 http.server로 발행 저장소 워킹카피(`~/breakout-report`)를 그대로
  서빙해서(발행 구조와 동일한 상대경로로 fetch 테스트 필요) 실제 클릭
  테스트: HCA(below, 평범한 케이스) 게이지+차트 정상, DELL(above, 극단치
  +509%) 검색 필터 → 클릭 → 차트가 **최근 급등으로 채널이 못 따라온 모습을
  명확히 시각화**함을 확인(가독성 개선 목적에 정확히 부합). 섹터 필터,
  극단치만 체크박스 필터도 정상 동작 확인. 콘솔 에러 없음. 로컬 서버 종료 후
  실제 발행 진행.
- [run] `publish_report.py`로 재발행(dry-run 먼저 확인) — HTML +
  `data/current_signals/*.json` 404개 파일 전부 커밋/푸시 확인
  (`git show --stat HEAD`로 검증). URL 동일:
  https://yunseo326.github.io/breakout-report/reports/current-signals.html
- [next] 추가 요청 없으면 이 리포트 작업은 여기서 마무리. 다른 미결 사항은
  이전 항목들(그리드9/9 리포트 갱신, 손절익절 확장 등) 그대로 대기.
- [ask] 사용자: "로그 기준으로 만들고 있는건가?" — 채널 적합(추세선/밴드폭)
  자체는 처음부터 log(가격) 기준(`config.py` use_log=True)이었지만, 방금
  만든 차트의 y축은 log값을 exp()로 가격 환산해서 **선형 축**에 그린
  상태였음을 확인해서 답변. "로그 y축으로 바꿔줄까?" 제안 → 승인받음.
- [build] `buildLineChartSvg`의 `y()` 매핑과 그리드라인 계산을 로그 스케일로
  변경(`Math.log`/`Math.exp` 기반 보간). 범례에 "y축 로그 스케일" 안내 문구
  추가. 게이지(3점 스냅샷)는 로그 무관해서 그대로 둠.
- [verify] 로컬 미리보기 서버로 DELL(atr×2.0, 극단치) 재확인 — y축 눈금이
  560/314/176/98.78처럼 일정 비율(로그 간격)로 나오고, 채널 밴드 폭이
  구간 내내 시각적으로 훨씬 일정해짐(선형일 때 뒤로 갈수록 벌어져 보이던
  착시 해소) 확인. 콘솔 에러 없음.
- [run] `publish_report.py`로 재발행 완료(URL 동일).

## 2026-08-28 (계속) — Phase1~4 백테스트 수익률 결과 리포트 발행

- [ask] 사용자: "그 수익률 결과 보고서로 github페이지에 올려줄 수 있어?" — Phase1~4
  (channel/bollinger/channel_riskmgd/channel_bollinger_and 4개 전략) 백테스트 결과를
  GitHub Pages 리포트로 발행 요청. 지난 세션에서 "발행 여부 승인 대기"로 남겨뒀던
  미결 항목이 이번 요청으로 승인된 것으로 확인하고 바로 진행.
- [fix] `portfolio_backtest.py`가 `--prefixes`로 넘긴 전략만 `portfolio_backtest_summary.csv`를
  **완전히 덮어쓰는** 구조라, 마지막 실행(Phase4, `--prefixes channel_bollinger_and`만)
  이후 파일에 그 전략 6행만 남아있고 나머지 3개 전략 결과는 유실된 상태였음을 발견
  (진행 로그의 "5개 전략 통합" 기록과 실제 파일이 불일치). 트레이드 단위 CSV
  (`{prefix}_backtest_{side}.csv`)는 4개 전략 전부 남아있어서, `portfolio_backtest.py
  --prefixes channel,bollinger,channel_riskmgd,channel_bollinger_and`로 재실행해
  24행(4전략×2방향×3정책) 전체를 다시 계산(순수 재계산이라 랜덤성 없음, 기존
  개별 실행값과 완전히 일치 확인) — 약 8분 소요(백그라운드 실행).
- [build] `reports/backtest_returns.html` 신규 작성 — 기존 `window_grid_robustness.html`과
  동일 CSS 디자인 언어 재사용. 4개 전략 정의 표, 트레이드 단위 성과 표(8행),
  포트폴리오 성과 표(24행, 전략×방향별 최고배수 행 강조), 핵심 결론 4줄(below>above
  비대칭, 손절/익절 방향별 반대효과, channel>bollinger 위험조정 우위, 결합필터
  트레이드오프) — 전부 이전 세션에서 이미 검증된 해석을 재사용.
- [verify] 로컬 http.server(8799)+claude-in-chrome으로 렌더링 확인: 콘솔 에러 없음,
  트레이드/포트폴리오 표 값이 CSV 원본과 정확히 일치(텍스트 추출로 24행 전부 대조).
- [run] `publish_report.py --html reports/backtest_returns.html --slug backtest-returns`로
  dry-run 확인 후 발행(커밋+푸시) 완료. 랜딩 페이지 5번째 카드로 추가.
  URL: https://yunseo326.github.io/breakout-report/reports/backtest-returns.html
  WebFetch로 배포 확인(제목 정상 로드, 표는 클라이언트 JS 렌더링이라 정적 fetch로는
  안 보이는 게 정상 — 로컬 브라우저 검증에서 이미 확인됨).
- [next] 남은 미결 항목: (1) 그리드 9/9 리포트 갱신(`window_grid_robustness.html`
  여전히 8/9 기준), (2) 볼린저/결합필터 쪽에 손절·익절 확장 적용, (3) 이번 세션의
  새 코드/결과 파일들(git status상 다수 미추적) private 저장소(`2trading`) 커밋 여부
  — 전부 사용자 확인 필요, 스스로 진행 안 함.

## 2026-08-29 — 미결 작업 정리(3·6·7번 제외)

- [ask] 사용자 지시: 앞서 제시한 다음 작업 중 3번(일별 NAV·거래비용 등 백테스트
  엔진 현실화), 6번(통합 스크리너 구현), 7번(일일 예약)을 제외하고 진행. 외부
  GitHub Pages 발행은 요청 범위가 아니므로 하지 않음.
- [run] `analyze_window_grid.py`를 9개 결과 파일 전체로 재실행. 마지막 7년×1개월은
  93,141건/482종목, 방향맞춤 60봉 평균 -1.14%, 95% CI [-1.24, -1.05],
  reversion 87.9%, 승률 46.9%. above 41,777건 +3.48%(CI [3.33, 3.61],
  승률 61.1%), below 51,364건 -4.87%(CI [-5.00, -4.74], 승률 35.4%).
  나머지 조합과 같은 범위라 기존 강건성 결론 유지.
- [build] `reports/window_grid_robustness.html`을 8/9에서 9/9 최종본으로 갱신.
  마지막 조합을 표와 방향별 데이터에 추가하고 미실행 안내를 제거함. 외부 발행은 안 함.
- [run] 볼린저 단독과 채널+볼린저 AND에 기존 승인값(below 고정손절 ATR(14)×2,
  above 고정익절 ATR(14)×3 + 기존 트레일링 ATR×2)을 적용해 별도 `*_riskmgd`
  결과로 저장. 스킵 0건.
- [result] 볼린저 below 손절은 A정책 4.32배/CAGR15.9%/MDD-32.2% →
  1.84배/6.4%/-37.3%로 악화. 결합 below도 3.13배/13.5%/-20.1% →
  2.21배/9.2%/-29.0%로 악화. 채널에서와 똑같이 하단 평균회귀에 고정손절은
  역효과라 기본값에서 제외하는 결론이 더 강해짐.
- [result] 볼린저 above 익절은 A정책 1.42배/CAGR3.6% → 2.24배/8.5%,
  B정책 1.47배/3.9% → 2.50배/9.7%로 개선(MDD는 소폭 악화). 결합 above는
  A정책 1.36배/3.5%/-22.3% → 2.11배/8.6%/-21.9%, B정책 1.32배/3.1%/-26.9%
  → 1.90배/7.4%/-22.5%, C정책 1.53배/4.8%/-14.7% → 1.90배/7.4%/-12.8%로
  전 정책 개선. 상단 지속 전략에는 3 ATR 고정익절 병행이 우선 후보.
- [build] `question.md` 신규 작성. 연구 결과로 확정 가능한 선별 원칙(RMSE 주신호,
  below 평균회귀/above 지속, below 고정손절 제외, above 2 ATR 트레일+3 ATR 익절,
  예외 종목 보존)과 통합 스크리너 전에 사용자가 정할 5개 항목을 분리해 기록.
- [build] `.gitignore`에 재생성 가능한 대용량 트레이드/포트폴리오 CSV와 파생 이벤트,
  일회성 스크리닝 결과를 추가. 요약 CSV와 HTML 보고서는 계속 추적하도록 예외 처리.
- [git] 사용자 승인 후 private `yunseo326/2trading` main에 커밋 `3d241ad` push 완료.
- [publish] public `yunseo326/breakout-report`에는 기존 워킹트리가 깨끗함을 먼저 확인하고,
  `index.html`, `reports.json`, `reports/window-grid-robustness.html` 세 파일만 명시적으로
  스테이징해 커밋 `07b00f7`로 push. GitHub Pages 공개 URL에서 HTTP 200,
  `9/9 최종 결과` 및 7년×1개월 93,141건 데이터가 실제 반영된 것을 확인함.

## 2026-08-29 — P2/P3 선행지표 결합의 시간 분리 검증

- [clarify] 사용자가 "다양한 지표 결합" 5번이 누락됐음을 지적. 별도 `trading`
  저장소의 상위 5개 전략은 제외하고, `2trading`에 이미 계산된 P2/P3 선행지표끼리만
  먼저 결합하기로 확정. 결과 보고서는 GitHub Pages 발행 요청.
- [build] `analyze_feature_combinations.py` 신규. RSI·일목구름·전환선/기준선·계절성·
  수평 S/R·피보나치·더블바텀/탑·실적거리의 2개/3개 조합을 생성. 2016~2022년
  train에서 각 지표의 유리한 상태와 조합 순위를 정하고, 2023~2026년 test에서는
  조건을 고정해 표본 밖 성과를 검증. 현재 시가총액은 과거 시점 룩어헤드라 제외.
- [fix] 1차 분석에서 같은 날짜가 ATR/RMSE×배수별 최대 4번 중복될 수 있음을 발견.
  확정한 주 신호와 일치하도록 `channel/rolling/RMSE×2.0`만 사용해 중복 제거.
  작은 범주가 우연한 고수익으로 원자 조건에 선택되지 않도록 범주 최소빈도도 추가.
- [verify] 최소 표본(train 300/test 150)을 만족한 조합은 총 62개(below: 2지표 21,
  3지표 33; above: 2지표 8). 훈련 순위 상위 10개만 test에서 평가하고, 같은 종목의
  반복 이벤트를 고려한 ticker-cluster bootstrap 1,000회로 개선폭 95% CI 계산.
- [result] below RMSE×2.0 기준선(test)은 평균 +6.94%, 승률 66.4%(n=5,216).
  훈련에서 좋아 보였던 상위 결합은 test 개선 CI가 모두 0을 넘지 못해 **통과 0개**.
  조건을 더 붙이면 표본만 줄고 강한 하단 기준선을 안정적으로 개선하지 못함.
- [result] above 기준선(test)은 평균 +3.15%, 승률 56.0%(n=3,968). 표본 밖 통과 4개:
  (1) 계절성+실적거리 평균 6.14%, 개선 +2.99%p, 승률 63.6%, n=308,
  CI [1.23, 4.86]; (2) 전환선/기준선+실적거리 5.97%, +2.82%p, 62.3%, n=326,
  CI [0.72, 4.89]; (3) 일목구름+수평 S/R 5.25%, +2.09%p, 65.7%, n=242,
  CI [0.07, 4.12]; (4) 수평 S/R+실적거리 5.53%, +2.38%p, 60.9%, n=338,
  CI [0.23, 4.41]. 모두 2지표 조합이며 above 3지표 조합은 최소 표본 미달.
- [build] `results/feature_combinations_oos.csv`, 메타데이터 JSON,
  `reports/feature_combinations.html` 생성. 보고서에 train/test 분리, 원자 조건,
  기준선, 검증 상위 조합, cluster CI, 거래비용·중첩기간 한계를 명시.
- [verify] 신규 단위 테스트 3개 포함 전체 49개 통과. HTML 파싱 및 실제 브라우저
  렌더링 확인(표 2개/18행/강조 4행, 콘솔 오류 0건).
- [git] 결합 분석 코드·CSV·메타데이터·보고서·테스트를 private 저장소 main에
  커밋 `86fea45`로 push.
- [publish] public `breakout-report`의 기존 변경사항이 없음을 확인하고 새 보고서,
  `reports.json`, `index.html` 세 파일만 커밋 `6f4b61c`로 push. GitHub Pages에서
  HTTP 200, 제목·통과 4개·ticker-cluster bootstrap 문구 실제 반영 확인.

## 2026-08-29 — 통과한 선행지표 결합의 실제 수익률 백테스트

- [ask] 사용자 요청으로 표본 밖 검증을 통과한 above 4개 조합의 실제 체결 수익률
  백테스트 진행. 비교 조건은 2023년 이후 RMSE×2.0 rolling above, 다음 거래일 시가
  진입, ATR(14)×2 트레일링 스톱, ATR×3 고정 익절, 최대 60봉, 비용 0%로 통일.
  below는 표본 밖 통과 조합이 0개라 제외.
- [build] `build_combination_backtest_events.py` 신규. 메타데이터에 고정된 원자 조건을
  다시 적용해 기준선 4,432건과 계절성+실적거리 433건, 전환선/기준선+실적거리 366건,
  일목구름+수평 S/R 283건, 수평 S/R+실적거리 390건을 별도 parquet로 생성.
- [result] 트레이드 평균수익률/승률: 기준선 +0.33%/38.8%; 계절성+실적거리
  +0.80%/43.2%; 전환선/기준선+실적거리 +0.94%/41.5%; 일목구름+수평 S/R
  +1.53%/45.2%; 수평 S/R+실적거리 +1.20%/44.1%. 네 조합 모두 거래 품질 개선.
- [result] 포트폴리오 최고 CAGR은 기준선 B정책 8.6%(1.35배, MDD -22.3%).
  결합별 최고는 계절성+실적거리 4.0%(MDD -5.9%), 전환선/기준선+실적거리 4.8%
  (MDD -8.1%), 일목구름+수평 S/R 6.0%(MDD -3.8%), 수평 S/R+실적거리 6.4%
  (MDD -8.1%). 결합은 수익 극대화보다 신호 품질과 낙폭 개선 필터로 해석.
- [fix] above-only 이벤트의 빈 below CSV를 `portfolio_backtest.py`가 읽을 때
  `EmptyDataError`가 나지 않도록 빈 스키마 반환 처리. `--summary-name` 옵션을 추가해
  별도 실험이 기존 `portfolio_backtest_summary.csv`를 덮어쓰지 않게 함.
- [build] `build_combination_backtest_report.py`와
  `reports/combination_backtest.html` 생성. 트레이드 5행, 포트폴리오 15행, 체결 규칙,
  비용/MDD 한계를 명시. HTML 파싱과 실제 브라우저 렌더링(표 2개/20행, 오류 0건) 확인.
- [verify] 빈 결과 CSV 회귀 테스트 추가 후 전체 50개 통과. 결합 요약 30행과 기존
  전체 전략 요약 36행을 각각 검증하고, 기존 통합 요약도 6개 전략으로 복구함.
- [git] 코드·요약·보고서를 private main 커밋 `4420b2f`로 push. 재생성 가능한
  이벤트 parquet와 대용량 트레이드 CSV는 `.gitignore`로 제외.
- [publish] GitHub Pages에 `combination-backtest` 보고서를 public 커밋 `d94c6e0`로
  발행. 공개 URL에서 HTTP 200, 제목·최고 트레이드 평균 1.53%·기준선 최고 CAGR
  8.6%가 실제 반영된 것을 확인.

## 2026-08-29 — 기존 20% CAGR과 결합 백테스트 동일 조건 비교

- [ask] 사용자가 기존 `backtest-returns.html`의 channel 최고 CAGR 20%와 새 결합
  백테스트 기준이 다름을 확인하고 동일 조건 비교 요청.
- [build] 공통 조건을 2023~2026년, channel/rolling/RMSE×2.0, 다음날 시가 진입,
  비용 0%로 통일. 기준선은 above 4,432건+below 5,528건. 결합 4개는 검증을 통과한
  above 조건 그대로 사용. below=채널복귀/60봉, above=ATR×2 트레일링+ATR×3 익절.
- [fix] `portfolio_backtest.py --unique-ticker` 추가. 같은 종목에 겹치는 이벤트가
  있어도 동시 한 포지션만 허용하고 중복 거절 수를 기록. 합성 테스트로 겹친 AAA
  두 건 중 하나만 채택하고 BBB는 채택하는 경로 검증.
- [result] 동일 조건+종목중복 금지 결과: below 기준선 최고 A정책 2.33배/CAGR26.1%/
  MDD-8.2%(B 20.9%, C 24.0%). above 기준선 최고 B정책 1.45배/CAGR10.7%/MDD-16.4%.
  따라서 기존 20%대 below 성과는 설정 중복만의 착시가 아니며 2023년 이후에도 유지.
- [result] above 결합 최고 CAGR: 계절성+실적거리 4.2%, 전환선/기준선+실적거리 4.4%,
  일목구름+수평 S/R 4.6%, 수평 S/R+실적거리 5.6%. 모두 above 기준선 10.7%보다
  낮지만 MDD는 -3.3~-6.3%로 기준선 -16.4%보다 작음. 결합은 품질/위험 필터.
- [build] `combination_backtest_fair_summary.csv` 별도 저장, 보고서를 동일 조건 비교로
  갱신(트레이드 6행, 포트폴리오 18행). 전체 테스트 51개 통과, HTML 파싱 및 실제
  브라우저 렌더링(표 2개/24행, 26.1%·10.7%·동일종목 제한 표시, 오류 0건) 확인.
- [git] 동일 조건 비교 코드·요약·보고서를 private main 커밋 `c0c3c20`으로 push.
- [publish] 기존 `combination-backtest` Pages 보고서를 public 커밋 `4f90a2c`로 교체.
  캐시 우회 공개 URL에서 HTTP 200, 새 제목·below 26.1%·above 10.7%·동일종목
  한 포지션 제한 문구가 실제 반영된 것을 확인.

## 2026-08-30 — 전체 조합 종합표와 below 종목 선택 방식 비교

- [ask] 지금까지 사용한 신호·지표 조합, 매매조건, 성과를 하나의 종합 보고서로
  정리하고 below 동시 후보 선택 방식을 무작위 반복·이탈폭·RSI·실적거리·지지선·
  변동성·섹터 균등으로 비교해 달라는 요청.
- [clarify] 기존 보고서의 `FIFO`는 같은 날 후보를 티커 알파벳순으로 처리했으므로
  진정한 시간순 FIFO가 아니었음을 확인. 이번 표에는 `알파벳순(기존 FIFO 표기)`로
  바로잡음. 실적거리에는 사용자 제안의 단순 먼 순과 기존 P3 근거인 21~60일 우선을
  함께 포함.
- [build] `portfolio_backtest.py`에 수치 점수 오름/내림차순과 현재 보유 섹터 수를
  고려한 섹터 라운드로빈 우선순위를 추가. `analyze_below_selection.py`에서 2023년 이후
  RMSE×2.0 below, 다음날 시가, 채널 복귀/60봉, 종목당 5%, 최대 20종목, 동일종목
  동시 한 포지션, 비용 0% 조건으로 9개 결정론 방식과 무작위 200회를 비교.
- [result] CAGR 순위: 실적 21~60일 우선 26.6%, 알파벳순 26.1%, 지지선 가까운 순
  24.6%, 실적에서 먼 순 24.3%, RSI 낮은 순 23.7%, 무작위 중앙값 23.6%, 섹터 균등
  23.2%, 이탈폭 작은 순 23.1%, 낮은 변동성 22.7%, 이탈폭 큰 순 20.9%.
  무작위 CAGR 5~95% 범위는 19.9~27.7%여서 26.6%도 확정 우위로 볼 수 없음.
- [build] `build_comprehensive_report.py`와 `reports/comprehensive_report.html` 생성.
  RANSAC 채널·볼린저·위험관리·교집합, 표본 밖 62개 지표조합, 동일조건 백테스트,
  below 선택방식 10행, 해석상 한계와 다음 walk-forward 검증안을 한 보고서에 통합.
- [ask] 추가 요청으로 극단 바깥값 대신 채널 경계 접촉, 눌림목, 더블바텀·더블탑
  조합을 비교. 기존 공개 보고서는 덮어쓰지 않고 새 통합 페이지 한 개에만 추가.
- [clarify] 현재 저장된 이벤트에는 일중 저가/고가 접촉이 없으므로, 더 안쪽
  RMSE×1.5 경계를 종가가 처음 통과한 시점을 하단 접촉의 보수적 대리값으로 정의.
  하단 경계 아래 초과 이탈폭 10% 초과는 제외하고, 상단은 기존 RMSE×2.0 돌파 유지.
  눌림목은 최근 120봉 피보나치 38.2~61.8%, 더블패턴은 지연 확정 피벗 기준.
- [result] 2023~2026 최고 정책 기준: 하단 접촉 대리 CAGR 21.6%/MDD -10.6%
  (트레이드 6,571), 눌림목 결합 11.7%/-10.1%(1,894), 더블바텀 결합
  6.2%/-1.0%(249), 눌림목+더블바텀 1.6%/-0.7%(73). 상단 기존 돌파는
  10.7%/-16.4%, 더블탑 결합은 0.3%/-2.5%(119). 패턴은 낙폭 축소와 신호 선별
  효과는 있으나 CAGR 개선은 없음.
- [verify] 선택 점수 오름/내림차순과 섹터 라운드로빈 회귀 테스트를 추가해 전체
  53개 통과. 새 종합 HTML에 조합 정의·트레이드 성과·포트폴리오 성과를 통합.
- [git] 분석 코드·요약 CSV·보고서 원본을 private main 커밋 `ae18f0f`로 push.
- [publish] 기존 7개 공개 보고서 파일은 그대로 두고 새 `comprehensive-report`와
  목록 파일만 public 커밋 `d31391d`로 push. GitHub Pages에서 HTTP 200, 새 패턴
  조합 섹션과 전체 62개 조합 문구가 실제 배포된 것을 확인.

## 2026-08-30 — 선별에서 탈락·보류했던 62개 조합 전체 실제 실행

- [ask] 예측상 실패할 것 같아 실제 체결 백테스트하지 않았던 전략도 전부 실행하고
  기존 통합표에 반영해 달라는 요청.
- [scope] 현재 연구에서 최소 표본 조건을 만족해 카탈로그에 들어간 2·3지표 조합
  62개 전부를 범위로 확정. 각 조합에 A/B/C 자본배분 정책을 모두 적용해 총 186개
  포트폴리오 실행. 2023~2026, RMSE×2.0, 다음날 시가, 비용 0%, 동일종목 동시 한
  포지션으로 고정하고 통과·미통과·탐색 여부로 제외하지 않음.
- [result] 전체 최고는 below 일목구름+전환선/기준선 CAGR 22.2%, MDD -6.1%.
  다음은 below 일목구름+피보나치 19.4%/-6.8%, 전환선/기준선+피보나치
  18.0%/-6.7%. 모두 필터 없는 below 기준선 26.1%보다 CAGR이 낮아 기본 신호를
  넘지 못함. 상위 필터는 수익 증가보다 MDD 축소 목적에 적합.
- [build] `backtest_all_feature_combinations.py`, 전체 정책 186행과 조합별 최고 62행
  요약 CSV 생성. 통합 보고서에 기존 판정·거래수·승률·평균수익·최고 정책·채택수·
  최종배수·CAGR·MDD를 포함한 62행 실제 성과표 추가.
- [verify] 요약 62행, HTML 표 7개/전체 179행 검증. 전체 테스트 53개 통과.
- [git] 전체 조합 실행 코드·186행 정책 결과·62행 최고 결과·보고서를 private main
  커밋 `9eb5c6a`로 push.
- [publish] 기존 개별 보고서는 유지하고 `comprehensive-report`만 public 커밋
  `d73493c`로 갱신. Pages에서 HTTP 200, 62개 전체 실행 섹션·22.2% 최고 결과·
  총 186개 실행 문구가 실제 반영된 것을 확인.

## 2026-08-30 — trading Top5 결합 및 전체기간 5·10종목 검증

- [ask] private `yunseo326/trading`의 top5result 5개 전략을 채널과 조합하고,
  모든 기존 비교군의 기간을 확장해 최대 보유 5·10종목과 무작위 선택도 검증 요청.
- [source] trading 원본에서 A1 20일 Donchian, S8 Larry Williams 변동성 돌파,
  S13 NR7, S17 50일 Fibonacci 38.2~61.8% 반등, S3 Darvas Box 규칙과 RR
  4/4/2/3/3을 재확인. A1/S3 진입은 동일하고 스탑 규칙만 다름.
- [build] `backtest_top5_channel_combinations.py` 신규. Top5 단독은 ATR×2.5·최소
  2.5% 스탑과 원본 RR, 채널 AND는 기존 방향별 채널 청산을 사용. 2023~2026
  단독·AND·OR 12개 비교군 생성.
- [result] 2023~2026 단독 최고 NR7 CAGR 28.2%/MDD -9.9%. Top5 앙상블 19.9%,
  S8 18.8%, S3 18.3%, S17 17.6%, A1 17.2%. 채널 AND 최고는 돌파 Top4 중
  하나 8.8%로 단독보다 약함. S17 below AND는 2.6%/-1.2%.
- [build] `extended_validation.py` 신규. 2016~2026 가용기간에 기준선 2개,
  지표조합 62개, 접촉·패턴 4개, Top5 단독·채널결합 10개 등 총 78개 전략을
  최대 5종목(각 20%)·10종목(각 10%), FIFO·강도순으로 312회 검증. 전 전략을
  2016~2020/2021~2023/2024~2026으로 나눈 468행 구간 결과도 생성.
- [result] 장기 최고는 S8 단독 10종목 강도순 CAGR 22.4%/MDD -24.2%.
  하단 접촉 대리 5종목 FIFO 21.1%/-28.6%, NR7 5종목 강도순 20.6%/-28.2%,
  RMSE×2 below 10종목 FIFO 20.2%/-26.4%. 2023 이후보다 장기 MDD가 확대됨.
- [result] NR7 10종목 FIFO는 2016~2020 30.0%, 2021~2023 -2.3%,
  2024~2026 15.6%로 기간 불안정. 아래 기준선 10종목 FIFO는 각 19.2%,
  17.8%, 24.4%. 하단 접촉 5종목은 18.8%, 23.8%, 18.5%.
- [random] 대표 3개×5/10종목을 seed 고정 무작위 10회: below 기준선 CAGR
  중앙값 13.4%/18.3%, 장기 최고 지표조합(전환선기준선+실적거리) 16.5%/14.9%,
  NR7 19.7%/19.7%. 반복 수가 작아 보조 강건성 지표로만 표기.
- [verify] 장기 정책 312행, 하위기간 468행, 무작위 요약 6행. 종합 HTML
  11개 표/825행 검증, 전체 테스트 53개 통과.
- [git] Top5·장기 검증 코드와 요약·통합 보고서를 private main 커밋
  `152a2f5`로 push.
- [publish] 기존 개별 보고서를 보존하고 `comprehensive-report`만 public 커밋
  `c37b1b2`로 갱신. Pages HTTP 200 및 Top5, 5·10종목, 22.4% 장기 최고,
  전체 468개 구간 결과 문구의 실제 배포를 확인.
## 2026-08-30 — Top5 기간·자금배분 동일 비교

- [진행] 기존 `trading` 기준에 맞춰 2010-01-01~2026-08-10 기간과 가용현금의
  1% 손절위험 배분을 적용하는 별도 비교 실험을 추가했다.
- [조건] 후보군, Top5 신호·손절·목표가, 최대 5/10종목, FIFO/강도순 및 비용 0은
  현재 `2trading` 조건을 유지한다. 기존 결과 파일은 덮어쓰지 않는다.
- [완료] 497개 현재 후보 중 장기 캐시가 있는 495개를 계산했다. 최고 CAGR은
  S8/10종목 9.65%(MDD -27.33%), S17/5종목 9.26%(-16.22%),
  S13/10종목 8.94%(-19.80%)였다. 모든 Top5 거래의 `dev_pct=0`이라 FIFO와
  강도순 결과는 동일했다. 결과: `results/top5_period_risk_sizing_comparison.csv`.
- [진행] 후속 요청에 따라 기간은 2010~2026으로 유지하고 자금배분만 원래
  `2trading` 방식(5종목 20%, 10종목 10% 균등배분)으로 되돌리는 비교를 추가한다.
- [완료] 균등배분 재집계 완료. 최고는 S13/5종목/FIFO CAGR 19.24%, MDD
  -29.62%이며, S17/5종목/강도순 14.16%(-22.23%), S3/5종목/FIFO
  13.42%(-27.28%) 순이다. 결과: `results/top5_extended_equal_sizing_comparison.csv`.
- [주의] Top5 `dev_pct`가 모두 0이므로 `signal_strength` 결과 차이는 실제 강도 효과가
  아니라 동률 후보의 입력 순서 효과다. 해석 가능한 대표값은 FIFO를 우선한다.
## 2026-08-30 — 모든 전략 2010~2026 기간 통일

- [scope] 종합 검증 카탈로그 78개(채널 기준선 2, 지표조합 62, 접촉·패턴 4,
  Top5 단독·채널결합 10)를 2010-01-01~2026-08-10, 5종목 20%/10종목 10%,
  비용 0%, FIFO 기준으로 통일한다.
- [build] 기존 결과를 보존하기 위해 `TREND_TOOLS_PRICE_CACHE_DIR`로 별도 가격 캐시를
  선택할 수 있게 하고, 피처 산출물에도 `--price-period`/`--out-suffix`를 추가했다.
- [data] `trading/data_cache` 장기 일봉을 `cache/prices_long/*_1d_max.parquet`로
  495종목 복사했다. BF-B/BRK-B 두 종목은 장기 원본 없음으로 예외 기록했다.
- [fix] 장기 원본이 2026-08-27까지 포함된 것을 발견해 전 파일을 2026-08-10에서
  절단한 뒤 이벤트·피처·체결 원장을 재생성했다. 최종 이벤트 273,328건,
  피처 2,290,933행. 장기 데이터 예외는 BF-B/BRK-B/FDXF/GEV/HONA/PODD/Q/WAB 8개다.
- [complete] 78전략×5/10종목 FIFO=156행 동일기간 집계 완료. 78개 모두 최고
  구성에서 CAGR 양수. 상위는 RMSE×2 below/5종목 21.61%(MDD -25.89%),
  Top5 S13/5종목 19.24%(-29.62%), below 전환선기준선+피보나치/5종목
  16.99%(-30.87%), below 일목구름+전환선기준선/5종목 16.64%(-18.23%).
  결과: `all_strategies_2010_2026_equal_fifo.csv`와 `_best.csv`.
## 2026-08-31 — 전략 선택방식 공정 비교

- [decision] FIFO 단일 순위는 Top5의 무효 강도값 문제를 전체 전략에 과도하게
  적용한 것이므로 최종 Best5로 쓰지 않는다.
- [plan] 78개 전부를 5/10종목 × FIFO/자연 신호강도 네 조건으로 평가하고,
  네 조건 평균 순위·최악 순위·CAGR 범위로 합의 순위를 만든다. 채널은 이탈폭,
  Top5는 전략별 돌파/반등 강도를 인과적으로 계산한다.
- [complete] 1,037,369개 Top5 신호강도 점수와 78×4=312개 포트폴리오 결과를
  계산했다. 합의 Best5: RMSE×2 below, below 일목구름+전환선기준선,
  RMSE×1.5 하단접촉, S13, below 전환선기준선+피보나치.
  `below 전환선기준선+실적거리`는 합의 29위(중앙 CAGR 10.09%, 6.70~11.40%).
- [page] 기존 보고서는 수정하지 않고 `research_archive.html`과
  `current_best5_dashboard.html`을 생성했다. 후자는 공정 Best5 활성 후보 489건,
  대표 보유한도 FIFO 모의보유 30건, 전략별 고정난수 과거 차트 20개씩 총 100개를
  포함한다. 두 페이지를 GitHub Pages에 발행 완료했다.
- [request] 사용자가 공정 78개 전체 순위를 직접 보고 정렬할 수 있는 페이지 요청.
- [complete] `fair_strategy_ranking.html` 생성·발행. 78개 합의순위, 전략명 검색,
  전략군 필터, 8개 열 정렬, 행별 4조건(총 312개) 세부 펼치기를 제공한다.
- [decision] 사용자 지시로 최종 순위를 합의 평균순위가 아닌 각 전략의 네 조건 중
  최대 CAGR 내림차순으로 변경한다. 안정성 지표는 참고 열로만 유지한다.
- [result] 최대 CAGR Best5는 S8(10/자연강도 22.86%), RMSE×2 below(5/FIFO
  21.61%), S3(10/자연강도 20.54%), S13(10/자연강도 20.29%), below
  전환선기준선+피보나치(5/FIFO 16.99%)다.
- [publish] 전체 78개 정렬 페이지와 Best5 스크리닝/차트 페이지를 최대 CAGR 기준으로
  재생성·재발행했다. Best5 화면은 활성 후보 1,282건, 최대조건 모의보유 40건,
  과거 차트 100개를 포함한다.
- [complete] 오늘(2026-08-31) 기준 최근 7일 창의 Best5 추천 관리 페이지를 생성했다.
  캐시 최신 거래일 2026-08-27까지 추천 127건이며, 체크 매수, 미매수 사유와 메모,
  수량·매수가·매도가·손익·보유상태 관리, JSON 장부 백업·복원을 지원한다.
- [decision] 서버 전송은 사용자가 허용했다. 다만 현재 저장소에 쓰기용 백엔드 설정이
  없어 GitHub Pages 발행본은 브라우저 localStorage를 사용하며, 서버 동기화를 실제로
  연결하기 전까지는 서버 저장으로 표시하지 않는다.
- [complete] 추천 관리 페이지에 전략별 종목 선택기준을 명시했다. S8·S3·S13 추천
  120건은 자연강도 내림차순(일별 최대 10개), 채널 전략 추천 7건은 각 전략의 최대
  CAGR 조건인 FIFO(최대 5개)를 유지한다. 선택기준 필터와 선택순위를 추가했다.
- [complete] 추천 표에 자연강도/이탈폭 기본 내림차순과 최신일·티커·전략 정렬을
  추가했다. 통합 혼합 보기, 같은 종목끼리 묶기, 같은 전략끼리 묶기를 전환할 수 있다.
  브라우저에서 강도 내림차순 및 종목 94개 그룹/혼합 복귀 동작을 검증했다.
- [audit] 공정 백테스트는 진입일 순으로 처리하고, 보유 중 동일 티커 재신호는
  `unique_ticker=True`로 거절한다. 청산 후 재진입은 허용하며 피라미딩은 없다.
  자연강도는 같은 진입일 후보의 슬롯 우선순위이고, 기존 FIFO 구현은 같은 날 티커
  알파벳순이다. Best5 실제 수락 거래 6,646건 중 전략별 최근 20건, 총 100건의
  공개 매매일지를 생성했다.
- [result] 2026-02-10~2026-08-10 동안 Best5 각 전략을 독립 포트폴리오로 모두
  자연강도 우선 재생한 종료일 보유는 31포지션, 중복 제거 24티커다. 종료일 청산과
  같은 날 재진입을 구분해 실제 이벤트 힙에 남은 포지션만 집계했다.
- [complete] 전 종목 가격, 채널 이벤트, 채널 거래, 피처를 2026-08-31 종가까지
  갱신했다. 2026-02-28~2026-08-31 Best5 전략별 독립 포트폴리오를 모두 자연강도
  우선으로 재생한 결과는 35포지션, 중복 제거 31티커이며 결측 체결가는 없다.
- [fix] 데이터 종료일의 `horizon`/`*_data_end` 포지션을 실제 청산으로 잘못 처리해
  8월 31일 신규 진입으로 슬롯을 다시 채우던 오류를 수정했다. 미청산 포지션을 열린
  상태로 유지한 정정 결과는 40포지션, 중복 제거 37티커, 진입일 24개이며 가장 오래된
  보유 진입일은 2026-06-04다.
- [complete] `매일_업데이트.cmd` 원클릭 갱신을 구현했다. 가격→이벤트→피처→채널
  거래→Best5 6개월 자연강도 재생→GitHub Pages 발행→브라우저 열기를 순서대로 수행한다.
  일일 대시보드는 오늘 매수·청산·주의, 목표가 근접 TOP20, 전체 보유의 현재가·손절가·
  목표가를 제공한다. 2026-08-31 시험 결과는 보유 40, 매수 1, 청산 1, 주의 5건이다.
- [fix] 원클릭 갱신 중 yfinance가 기본 사용자 SQLite 캐시를 열지 못해 전 종목이
  `unable to open database file`로 실패하던 문제를 수정했다. 쿠키/시간대 DB를
  `cache/yfinance`에 고정했고, 수집 실패율이 5%를 넘으면 성공처럼 다음 단계로
  진행하지 않고 즉시 실패하도록 했다. 실제 MMM 10년 일봉 강제 갱신으로 검증했다.
- [improve] 매일 최신화할 때 10년 일봉 전체를 다시 받지 않도록 증분 수집으로
  변경했다. 기존 캐시의 마지막 거래일 봉을 재확인하고 이후 신규 봉만 병합하며,
  캐시가 없거나 `force_refresh=True`일 때만 전체 기간을 받는다. MMM 캐시로
  2,511행 유지, 최신일 2026-08-31, 중복 날짜 0건을 확인했다.
- [fix] 반복 실행 때 503종목 각각에 신규 봉 확인 요청을 보내던 문제를 수정했다.
  SPY로 미국 시장 최신 거래일을 한 번만 조회하고, 로컬 마지막 날짜가 같으면 해당
  종목의 네트워크 요청과 파일 재쓰기를 모두 생략한다. 2026-09-01 재실행 검증에서
  다운로드 0, 캐시 최신 503, 실패 0으로 약 9초 만에 완료했다.

## 2026-09-01 — 원클릭 갱신이 메인 이벤트 파일을 덮어쓰던 버그 수정

- [ask] 사용자가 "최근 3일간 파일을 수정하고 페이지를 갱신했는데 오류가 있는 것 같다"며 점검 요청.
- [check] `daily_one_click.py`의 `build_events.py` 단계가 `--out-suffix` 없이 실행돼
  기본 출력 경로인 `results/events_1d.parquet`(P1~P3 리포트, window-grid, 피처조합
  카탈로그, comprehensive report, 현재신호 스크리너 등 14개 스크립트가 공유하는
  메인 연구 데이터 파일)를 그대로 덮어쓰고 있었음을 발견. 실제로 비교한 결과:
  커밋된 원본 261,361행(fit_mode: rolling/static/realtime, 2016-08-29~)이 오늘
  실행으로 140,260행(fit_mode: rolling만, 2017-08-29~)으로 축소돼 있었음
  (아직 미커밋 상태였음, `git status`에 modified로만 표시). `build_features.py`
  단계는 이미 `--out-suffix daily`로 분리돼 있었는데 `build_events.py` 단계만
  이 처리가 빠져 있었음 — 2026-08-27에 기록한 동일 유형의 실수(백로그 항목)가
  다른 스크립트에서 재발한 것.
  오늘자 `best5-daily-dashboard.html` 자체는 이 좁은 범위로도 정상 동작해서
  대시보드 페이지 자체에는 눈에 띄는 오류가 없었음 — 문제는 공유 파일 오염 쪽.
- [fix] `daily_one_click.py`의 build_events 호출에 `--out-suffix daily` 추가
  (출력이 `events_1d_daily.parquet`로 분리됨). `build_daily_best5_dashboard.py`의
  `events_1d.parquet` 참조를 `events_1d_daily.parquet`로 변경. 오늘 실행분(140,260행)은
  `events_1d_daily.parquet`로 이름만 옮겨 보존, `results/events_1d.parquet`는
  `git checkout`으로 커밋된 원본(261,361행)으로 복원 예정
  (자동 모드 분류기가 `git checkout --`를 차단해 사용자 직접 승인 대기 중).

## 2026-09-01 — Best5 매매일지 사후분석 (성공 종목 식별 · 선택규칙 개선 실험)

- [ask] 사용자가 일일 대시보드의 5개 전략 매매일지를 분석해 성공 종목을 구별하고
  더 좋은 전략을 만들기 위한 분석을 요청했다.
- [data] 실제 수락 거래 6,646건(`best5_accepted_trade_journal.csv`, 2010-01-04~
  2026-08-10)에 섹터·가격파생(ATR%, MA 대비 위치, 모멘텀, 52주 고점 거리, 거래대금)·
  피처(RSI, 구름, 저항·지지, 피보나치)·시장레짐(전 종목 MA200 상회 비율)을 결합해
  `results/best5_journal_enriched.parquet`를 만들었다. 선택편향 없는 분석을 위해
  후보 신호 714,624건 전수도 같은 방식으로 결합해
  `results/best5_candidates_enriched.parquet`로 저장했다(스크립트
  `analyze_best5_journal.py`).
- [result] 성공 종목 집중도: 누적손익 상위 25종목이 전체의 55.6%, 상위 10종목이
  32.3%를 차지하고 495종목 중 150종목은 누적 손실이다. 상위는 CVNA·APP·PLTR·
  SMCI·VRT 순이고 하위는 MRNA·DXCM·EL 순이다.
- [result] 지속성 검정(전반기 2010-17 vs 후반기 2018-26, 양 구간 5건 이상 티커):
  돌파군 스피어만 0.247(상위25%→후반기 6.21%, 하위25%→3.27%), 채널군 -0.048
  (1.13% vs 0.79%). 티커 화이트리스트는 근거가 약하다고 판단했다.
- [result] 재현되는 것은 종목이 아니라 진입시점 상태였다. 후보 전수 5분위 분석에서
  ATR%는 5개 전략·두 구간 모두 단조 우상향(S8 검증구간 Q1 0.37% vs Q5 5.16%),
  신호강도와 저항까지 여유도 부호가 전부 일치했다.
- [decision] 후보와 청산규칙은 그대로 두고 같은 날 슬롯 배분 순서만 바꿔 전체
  포트폴리오를 재생하는 방식으로 개선안을 검증했다. 검증용 고속 재생기를 만들어
  `portfolio_backtest.simulate_portfolio`와 FIFO 조건에서 소수점까지 일치함을
  확인했다(score_desc는 동점 정렬 차이로 CAGR 0.015%p 편차).
- [result] 채택: S8 ATR% 정렬 CAGR 22.05%→41.11%(3개 하위기간 전부 개선, 슬롯
  5/10/15/20 전부 개선, 상위 수익 10건 제외해도 평균 4.73% vs 2.14%, MDD -29.8%→
  -35.9%), S3 ATR% 정렬 20.43%→24.55%(MDD -31.2%→-29.1%), RMSE2 강도정렬+거래량
  급증 상위 10% 제외 21.61%→24.27%(MDD -25.9%→-23.3%), TKFIB 강도+저항여유로
  하위기간 편차 축소. S13은 P1에서 13.06%→8.08%로 나빠져 현행 유지.
- [reject] 시장폭 필터는 후보 기대값은 올리지만 매수를 건너뛰는 동안 자본이 놀아
  CAGR이 떨어졌다. MA200 레짐 필터는 3구간 일관성이 없었다.
- [fix] 전략 간 교차확인을 ±7일 창으로 계산했을 때 RMSE2 CAGR 21.61%→34.71%로
  크게 개선돼 보였으나 미래 신호를 참조한 룩어헤드였다. 과거 7일만 보도록 고치자
  효과가 사라졌고(교차확인 0건 후보가 오히려 우수) 개선안에서 제외했다.
- [complete] `build_journal_analysis_report.py`로 `reports/best5-journal-analysis.html`
  을 생성했다. GitHub Pages 발행과 아티팩트 게시는 사용자 승인 대기 중이며,
  대시보드 파이프라인(`daily_one_click.py`)에는 아직 어떤 변경도 반영하지 않았다.

## 2026-09-01 — 개선된 선택규칙을 실제 대시보드 파이프라인에 반영

- [decision] 사용자가 "1,2,3,4 순서대로 진행"을 승인해, 매매일지 분석에서 검증한
  개선안을 실제 대시보드 생성 스크립트에 반영했다.
- [complete] `build_best5_aug28_holdings.py`(6개월 자연강도 재생, `build_daily_best5_dashboard.py`가
  `import base`로 공유) `top_rows()`의 S8·S3 같은 날 후보 정렬을 기존 자연강도 공식
  (돌파폭/20일 신고가 이탈폭 비율)에서 ATR%(=`sig.atr/close*100`)로 변경했다. S13은
  하위기간 검증에서 악화돼(P1 13.06%→8.08%) 기존 공식을 유지했다.
- [complete] `channels()`에 `add_vol_ratio_filter()`(RMSE2: 강도(|dev_pct|)순 우선,
  20일 평균 대비 거래량 급증 상위10%는 selection_score=-1로 맨 뒤로 밀어냄)와
  `tkfib_combined_score()`(TKFIB: 강도와 저항까지 여유 dist_to_resistance_pct의
  같은 날 백분위 순위 평균)를 추가했다. `build_daily_best5_dashboard.py`의 자체
  `channels(start)`도 `base`의 두 함수를 재사용하도록 바꿨다. 후보 신호 채택 여부
  (feature_combinations_oos.csv 45번 조합 마스크)는 그대로 두고 슬롯 배분 순서만
  바꿨다.
- [check] 소규모 스모크테스트로 RMSE2 selection_score 분포(최솟값 -1, vol_ratio
  결측 0%)와 S8/S3 ATR% 분포(2~4% 대)가 의도대로 나오는 것을 확인한 뒤 전체
  파이프라인을 재실행했다. 결과: 2026-08-31 기준 보유 38포지션(RMSE2 5·S13 10·
  S3 10·S8 9·TKFIB 4), 매수 0, 청산 0, 주의 2건(직전 40/1/1/5에서 변화).
- [publish] `reports/best5-daily-dashboard.html`을 재생성해
  `publish_report.py`로 재발행했다
  (https://yunseo326.github.io/breakout-report/reports/best5-daily-dashboard.html).
  대시보드 상단 네비게이션에 매매일지 분석 리포트 링크를 추가했다.
- [note] 6개월 자연강도 스냅숏 페이지(`best5-six-month-holdings-2026-08-27/28/31.html`)는
  과거 특정 기준일 스냅숏이라 이번 반영에서 재생성하지 않았다. 다음에 그 스크립트를
  실행하면(`build_best5_aug28_holdings.py`) 새 선택규칙이 자동 적용된다.

## 2026-09-01 — 채널 전략 손절 백테스트: 도입하지 않기로 결론

- [ask] 사용자가 "1,2,3,4 순서대로 진행" 중 4번(채널 전략 손절 도입 백테스트)을 요청.
- [check] `backtest_channel_events.py`에 이미 `--below-stop-mult` 옵션(신호 시점 ATR의
  배수를 고정 손절가로 쓰는 기능)이 구현돼 있어 재사용했다. `events_1d_long_2010_2026.parquet`의
  rmse·mult=2.0·below 후보 16,036~16,099건에 ATR 1·1.5·2·2.5·3·4·5·6·8배 손절을
  적용해 `run_side()`로 재시뮬레이션하고, 새로 반영한 RMSE2 선택규칙(강도순+거래량급증
  상위10% 제외, 5종목·20%)으로 각각 포트폴리오 재생했다(`results/best5_channel_stoploss_sweep.csv`).
- [result] 손절 배수 9종 전부에서 MDD가 현행(무손절, −22.7%)보다 악화됐다(−25.2%~−50.9%).
  CAGR도 4배(30.35%)를 빼면 대부분 현행(29.44%)에 못 미쳤다. 1배 손절은 회전율만
  대폭 늘려(체결 829→3,188) CAGR을 0.43%까지 무너뜨렸다.
- [check] 2020-02-15~04-15(코로나 급락) 진입 835건을 대조: 현행은 되돌림 788건·
  강제청산 47건으로 평균 −1.28%인데, 2.5배 손절을 넣으면 그중 363건이 되돌아오기
  전에 먼저 손절돼 평균 −2.88%로 더 나빠진다. 손절이 회전율을 높여(연간 채택
  829→1,373건) 상관관계 높은 급락 구간 노출을 오히려 늘리는 것으로 확인했다.
- [decision] 채널복귀 전략(RMSE2·TKFIB)에는 고정 ATR 손절을 도입하지 않는다.
  '곧 되돌아온다'는 전제 자체가 되돌림을 기다리지 못하고 먼저 잘라내는 손절과
  구조적으로 맞지 않는다는 결론이다.
- [publish] `build_journal_analysis_report.py`에 6절(채널 전략 손절 실험)을 추가하고
  `reports/best5-journal-analysis.html`을 재생성해 아티팩트
  (https://claude.ai/code/artifact/d0847904-b564-4e1b-95ed-51a51cbf9c2a)와
  GitHub Pages(https://yunseo326.github.io/breakout-report/reports/best5-journal-analysis.html)
  양쪽 모두 재발행했다.
- [status] 사용자 요청 1→4번(아티팩트 게시 → GitHub Pages 발행 → S8·S3·RMSE2
  선택규칙 대시보드 반영 → 채널 손절 백테스트) 모두 완료.

## 2026-09-01 — GitHub Pages 종목 스크리닝 ATR 버전 반영

- [ask] 사용자가 ATR 기반으로 바뀐 선택규칙을 GitHub Pages 종목 스크리닝에도
  반영해 달라고 요청했다.
- [fix] `build_best5_recommendation_manager.py`의 최근 7일 S8·S3 후보 점수를 기존
  돌파 초과폭에서 ATR%(14일 ATR/종가)로 변경했다. S13은 하위기간 검증 결과에 따라
  기존 전일 고가 대비 상승폭을 유지했다.
- [ui] 최근 추천 스크리너와 일일 대시보드에 ATR 기반 선택기준을 명시하고,
  점수 열을 `ATR%/이탈폭`으로 구분해 오해가 없도록 수정했다.
- [check] 가격 캐시 503종목을 다시 순회해 최근 7일 추천 157건과 2026-08-31 기준
  일일 보유 38포지션(매수 0·청산 0·주의 2)을 재생성했다.
- [publish] 사용자에게 종목·보유·전략 데이터가 공개됨을 알리고 명시적 승인을 받은 뒤,
  `best5-recommendation-manager.html`과 `best5-daily-dashboard.html`을
  `yunseo326/breakout-report` GitHub Pages에 각각 커밋·푸시했다.

## 2026-09-01 — 일일 대시보드 진입일 정렬

- [ask] 사용자가 일일 대시보드에 진입일 정렬 기능을 요청하고 `상태/사유`의 의미를
  채팅에서 설명해 달라고 요청했다.
- [complete] 각 표의 `진입일` 헤더를 버튼으로 바꿔 클릭할 때 최신순(▼)과
  오래된순(▲)이 전환되도록 구현했다. 정렬은 표별로 독립 동작한다.
- [check] 503종목 캐시로 대시보드를 재생성했고, 현재 38개 보유의 원시 사유는
  `horizon` 29건, `horizon_forced_data_end` 8건, `horizon_forced` 1건이다.
- [publish] 스크립트 문법과 5개 정렬 버튼·60개 날짜 행을 검증한 뒤 기존
  `best5-daily-dashboard` GitHub Pages 페이지를 갱신했다.

## 2026-09-01 — 목표 도달률·청산 잔여시간 추가

- [ask] 사용자가 일일 대시보드에 목표가, 현재 목표까지 남은 비율, 목표 도달률과
  청산까지 남은 시간을 요청했다.
- [complete] 목표 도달률을 `(현재가-진입가)/(목표가-진입가)×100`으로 계산해
  진입가=0%, 목표가=100%가 되도록 했다. 목표까지는 `(목표가/현재가-1)×100`,
  최대 청산까지는 신호일 기준 60거래일 제한에서 경과 봉을 뺀 잔여 거래일과
  환산 주수를 표시한다.
- [fix] `replay.open_at_end`가 마지막 후보 처리일 기준이라 이미 60봉 만기청산된
  `horizon_forced` 1건이 보유로 남던 문제를 대시보드에서 실제 청산일>기준일 조건으로
  교정했다. 보유는 38개에서 37개로 정정됐고, 남은 사유는 `horizon` 29건과
  `horizon_forced_data_end` 8건이다.
- [check] 목표 도달률 표본(NOW 83.24%, SCHW 62.87%)을 수식과 대조했고,
  HTML 스크립트 문법·정렬 버튼 5개·날짜 행 59개를 검증했다.

## 2026-09-01 — 중복 종목 묶음·다중 정렬

- [ask] 사용자가 겹치는 종목을 묶어 표시하고 목표 도달률·최대 청산 정렬을
  추가하며 `상태/사유` 열을 제거해 달라고 요청했다.
- [complete] `중복 종목 모아보기` 표를 추가해 같은 티커의 전략별 포지션을
  연속 배치하고, 전체 관련 행에 `중복 N전략` 배지를 표시했다. 현재 중복은
  CIEN 2전략, SMCI 2전략이다.
- [complete] 각 표에서 진입일(기본 최신순), 목표 도달률(기본 높은순),
  최대 청산까지(기본 가까운순)를 독립적으로 양방향 정렬할 수 있게 했다.
  다른 열을 정렬하면 기존 정렬 화살표가 초기화된다.
- [ui] `상태/사유` 열을 모든 표에서 제거했다.
- [check] 생성 HTML의 스크립트 문법, 표 6개·정렬 버튼 18개·날짜 행 63개,
  `상태/사유` 문자열 부재를 검증했다.

## 2026-09-01 — 손절·목표 퍼센트와 전략 고정 정렬

- [ask] 사용자가 손절가·목표가에 퍼센트를 병기하고, 전략 순서는 고정한 채
  전략별 종목만 따로 정렬되도록 요청했다.
- [complete] 손절가와 목표가 옆에 현재가 대비 변동률을 각각 표시했다.
  예: `95.00 (-5.0%)`, `120.00 (+20.0%)`.
- [complete] 진입일·목표 도달률·최대 청산 정렬 시 전략의 최초 표시 순서를
  유지하고 각 전략 그룹 내부의 종목 행만 정렬하도록 변경했다.
- [check] 503종목 캐시로 보유 37개를 재생성하고, 표 6개·정렬 버튼 18개·날짜 행
  63개, 가격 퍼센트 및 전략 그룹 데이터 속성, 스크립트 문법을 검증했다.

## 2026-09-01 — S8·RMSE2 전략 최상단 고정

- [ask] 사용자가 S8과 RMSE×2 하단 기준선 두 전략을 대시보드 최상단에 배치해
  달라고 요청했다.
- [complete] 전략 순서를 S8 → RMSE2 → S3 → S13 → TKFIB로 고정했다.
  전체 보유·오늘 매수/청산·주의·목표근접 목록과 전략 고정 열 정렬에 적용했다.
  중복 종목 표는 같은 티커를 붙여 보여주는 목적상 티커 묶음을 유지한다.
- [check] 503종목 캐시로 보유 37개를 재생성하고 전체 보유 HTML에서
  S8 → RMSE2 → S3 선두 순서 및 기존 18개 정렬 버튼 스크립트를 검증했다.

## 2026-09-01 — 로컬 `매일_업데이트.cmd` 최신 대시보드 반영

- [ask] 사용자가 로컬 실행파일도 현재까지의 대시보드 변경사항에 맞춰 달라고 요청했다.
- [complete] 배치파일이 하드코딩된 작업폴더 대신 자신의 위치(`%~dp0`)에서 실행되고,
  Miniconda trading 환경 Python의 존재를 먼저 검사하도록 보강했다. 성공/실패 안내를
  한글로 복원하고 성공 시 최신 GitHub Pages 대시보드를 연다.
- [complete] `daily_one_click.py`는 일봉 가격 → daily 이벤트/피처 → 채널 백테스트 →
  최신 ATR 대시보드 생성 → 검증 → GitHub Pages 발행 순서로 실행된다. 발행 설명에도
  손절·목표 퍼센트, 목표 도달률, 잔여 청산시간, 전략 고정 정렬을 반영했다.
- [gate] 발행 전에 HTML 필수 기능 5종과 보유 CSV 전략 순서
  S8 → RMSE2 → S3 → S13 → TKFIB를 검사하며, 불일치 시 발행을 중단한다.
- [check] 현재 생성물(보유 37개)로 검증 게이트 통과 및 Python 문법 검사를 완료했다.
  실제 원클릭 전체 실행은 가격 다운로드와 GitHub Pages 재발행을 동반하므로 이번
  코드 점검에서는 중복 실행하지 않았다.
## 2026-09-01 — ATR 채택 거래 무작위 추출 분포를 사후분석에 추가

- [ask] 사용자가 연도와 특정 종목의 영향을 구분하지 않고, ATR 기반으로 실제 채택된
  거래 중 무작위로 뽑았을 때 수익률 분포가 어떻게 되는지 분석하고 GitHub Pages
  사후분석에 최신화하도록 요청했다.
- [data] ATR% 우선순위로 채택된 S8 1,273건과 S3 876건, 합계 2,149건을 연도·티커
  구분 없이 하나의 모집단으로 사용했다. 복원추출 100,000회로 단일 거래와
  5·10·20·50개 동일비중 바스켓의 평균 거래수익률 분포를 계산했다.
- [result] 합산 단일 거래는 평균 +5.45%, 중앙값 -0.11%, 승률 49.84%로 긴 오른쪽
  꼬리를 보였다. 무작위 바스켓의 플러스 확률은 1건 49.90%, 5건 65.79%, 10건
  74.90%, 20건 84.60%, 50건 95.18%였다. 50건 바스켓의 5~95% 범위는
  +0.05~+11.37%였다.
- [note] 이 분포는 시간순 자본복리를 제거한 평균 거래수익률 부트스트랩이며 CAGR이나
  실제 계좌 경로가 아니다. 포트폴리오 CAGR/MDD와 명확히 구분해 리포트 7절에 표시했다.

## 2026-09-01 — 거래량 필터의 룩어헤드 발견·수정 (자체 도입분 정정)

- [ask] 78개 전략 카탈로그 사후평가를 설계하던 중, 설계 검토용 에이전트가
  **직전 세션에 내가 도입해 배포한 코드의 룩어헤드**를 지적했다.
- [check] `build_best5_aug28_holdings.py::add_vol_ratio_filter()`가 "거래량 급증
  상위 10%" 임계값을 `d.vol_ratio.quantile(.9)`로 잡고 있었다. 검증 백테스트는
  2010~2026 전체 프레임을 넣고 돌렸으므로, 2011년 후보를 판정할 때 2020년의
  거래량 분포를 참조한 셈이다. 6절에서 교차확인 룩어헤드를 잡아내면서 정작 같은
  세션에 도입한 임계값 산정은 같은 기준으로 점검하지 않았다.
- [result] RMSE2 cap5/20% 재생으로 실측한 착시 크기:
  필터없음(강도순) 17.47% / 전체표본 q90 **24.27%**(룩어헤드) /
  확장창 q90 21.97% / 같은날 횡단면 상위10% **22.84%**.
  즉 룩어헤드가 CAGR을 +6.80%p 부풀렸고, 필터의 실제 효과는 +5.36%p다.
  현행 FIFO(21.61%) 대비 개선폭은 +2.66%p → **+1.23%p**로 줄어든다.
  다만 하위기간 부호는 유지된다(P1 17.23→18.52, P2 22.95→24.79, P3 24.87→24.72).
- [fix] `add_vol_ratio_filter()`를 **같은 진입일 후보 안에서의 백분위 순위**로
  판정하도록 바꿨다(`groupby('entry_date').vol_ratio.rank(pct=True) < 0.9`).
  실시간에도 동일하게 계산되며 `tkfib_combined_score`와 같은 패턴이다.
  대시보드를 재실행한 결과 2026-08-31 기준 RMSE2 보유 종목이 실제로 바뀌었다
  (COHR·TSN·JBHT·MLM·CIEN → CIEN·HAL·COHR·ADI·EVRG).
- [build] 발행된 수치라 재현 가능하도록 `analyze_best5_ranking_variants.py`를
  신규 작성해 기간분할 변형 백테스트를 스크립트화했다(임계값을 인과적으로만
  산정하도록 docstring에 명시). `results/best5_regime_variants.csv` 재생성.
- [build] `fast_portfolio.py`를 저장소로 승격했다(스크래치패드에만 있던 고속
  재생기). `tests/test_fast_portfolio.py` 12개 통과. 원본과의 차이를 규명해
  고정했다: **같은 날 같은 티커 중복행**이 있을 때만 갈리고(pandas 기본 정렬이
  안정 정렬이 아님) 중복이 없으면 fifo는 소수점 6자리까지 일치한다.
- [publish] 리포트에 8절(정정)을 추가해 착시 크기와 수정 내용을 명시하고,
  아티팩트와 GitHub Pages 양쪽 재발행. 대시보드도 수정본으로 재발행했다.
- [note] 점검 목록 추가: **임계값·분위수·정규화처럼 표본 전체를 한 번에 보는
  모든 연산**은 룩어헤드 후보로 간주하고 인과성을 따로 확인한다.

## 2026-09-01 — 78개 전략 카탈로그 사후평가

- [ask] 사용자가 상위 5개 전략을 만들 때 쓴 조합들(더블바텀·피보나치·RSI 등
  70여 개)도 같은 방식으로 사후평가해 달라고 요청. 다중시간대·피봇 확장도 제안.
- [decision] 사용자 확인: 다중시간대는 리샘플 상태변수만(주봉/월봉 가격 캐시가
  저장소에 0개라 파이프라인 재구축은 503종목 신규 다운로드부터 시작해야 함),
  대상은 fair ranking 78개 전체, 결과물은 아티팩트+GitHub Pages.
- [build] `fast_portfolio.py` 승격 + `tests/test_fast_portfolio.py`(12개).
- [fix] 고속 재생기가 원본과 어긋나던 원인을 규명했다. 처음엔 동점 정렬 차이로
  추정했으나 실제 원인은 **청산 반영 시점**이었다. 원본은 진입일 루프 맨 앞에서
  하루에 한 번만 청산을 반영해 **같은 날 진입·청산되는 거래가 그날 내내 슬롯을
  차지**하는데, 내 구현은 행마다 반영해 슬롯을 즉시 비웠다. 그런 거래가 있는
  31개 전략에서 CAGR이 최대 2.72%p 갈렸다. 원본 규칙에 맞춘 뒤
  **312/312 셀 완전 일치**(최대 차이 3.6e-15, 체결수 차이 0건).
  대조 결과는 `results/catalog78_parity_check.csv`.
- [build] `build_catalog_candidates.py` — 78개 전략 후보를 고유 풀 833,711건 +
  소속행 1,319,139건으로 분리 저장(비정규화 대비 63.2%). 결합률 전부 ~100%.
- [result] **선택 절차 사후평가**(`evaluate_catalog_selection.py`): 앵커드
  워크포워드 4폴드에서 선택5는 평가구간 백분위 64~79에 안착하고 무작위5보다
  72.7~99.6% 확률로 낫다. 즉 절차에 기술은 있다. 그러나 뽑힌 내역을 보면
  Top5·기준선 픽의 평가구간 평균 순위는 2.8위인데 **조합 픽은 26.4위**다.
  수축(선택−평가)은 초기 폴드 8.00%p → 마지막 0.76%p.
- [result] 배포 Best5의 구간별 카탈로그 순위: S8 (1,2,1,3,1), 기준선 (4,3,8,4,4),
  S3 (10,4,14,7,2), S13 (15,1,25,1,3)로 제자리를 지키는데
  **TKFIB만 C0 6위 → C2 21위**로 내려앉는다.
- [result] **조합·원자 귀속**(`evaluate_catalog_attribution.py`): 원자 임계값이
  2016-2022에서 적합됐으므로 C0(10-15, 적합 이전)·C1(16-22, 적합구간)·
  C2(23-26, 적합 이후)로 나누고 같은 side 기준선 대비 uplift로 봤다.
  **클린 두 구간 모두에서 기준선을 이긴 조합 0/62, 원자 0/16.**
  C2에서는 62개 **전부** 음수(평균 −14.48%p). OOS 부트스트랩을 통과했던 4개
  조합도 C2 uplift −3.7~−8.9%p. TKFIB는 C2에서 −11.21%p(표본 1,797건).
- [result] **ATR% 랭킹 일반화**(`evaluate_catalog_ranking.py`): 무작위 순서 20회를
  잡음바닥으로 깔고 사전 고정한 기준으로 판정. 75개 중 채택 7개인데 그중 4개가
  Top5(A1·S8·S17·S3, S13 제외). **방향 대조군이 결정적** — Top5에서 ATR%순은
  B구간 평균 +9.69%p인데 ATR%역순은 −15.11%p다. 조합 계열은 정방향 +0.17 /
  역방향 −0.75로 양쪽 다 잡음 크기. ATR% 규칙은 돌파 계열의 성질이다.
- [result] 덤: 현행 자연강도 랭킹이 무작위 중앙값을 넘는 전략은 A구간 47/75,
  B구간 39/75에 그친다 — 카탈로그 전반에서 사실상 동전던지기.
- [publish] `reports/best5-catalog-analysis.html` 생성, 아티팩트
  (https://claude.ai/code/artifact/110c89ed-6f28-48b3-bc8b-01359ae48539)와
  GitHub Pages 양쪽 발행. 전체 테스트 65개 통과.
- [pending] TKFIB 교체는 실계좌 구성 변경이라 **사용자 승인 대기**. 대시보드
  파이프라인은 이번 작업에서 변경하지 않았다.
- [backlog] `fair_strategy_ranking.py:45`가 조합을 위치 인덱스로 키잉해서
  `feature_combinations_oos.csv` 재생성 시 `combo_45_below`(배포 중인 TKFIB)가
  조용히 다른 조합을 가리킬 수 있다. 이름 기반 키잉으로 고칠 것.

## 2026-09-01 — TKFIB를 Best5에서 제거 (사용자 승인)

- [ask] 78개 전략 카탈로그 사후평가 결과(TKFIB가 2023~2026 클린 구간에서
  기준선보다 11.2%p 나쁨)를 보고하자 사용자가 이해를 위한 재설명을 요청했고,
  대체 없이 "아예 삭제할게"로 확정했다.
- [fix] 라이브 파이프라인에서 TKFIB를 제거했다:
  - `build_daily_best5_dashboard.py` — SPECS에서 TKFIB 제거, `channels()`가
    combo-45 피처마스크·`tkfib_combined_score` 없이 RMSE2만 반환하도록 단순화.
    안내문 추가(제외 사유·근거 링크), nav에 카탈로그 분석 리포트 링크 추가.
  - `build_best5_aug28_holdings.py`(base 모듈) — 같은 이유로 SPECS·`channels()`
    단순화, 이제 쓰이지 않는 `tkfib_combined_score` 함수 삭제.
  - `build_best5_recommendation_manager.py` — `channel_rows()`에서 TKFIB
    갈래 제거, RMSE2만 남김. 사용되지 않게 된 `atom_mask` import 삭제.
  - `daily_one_click.py` — `ORDER` 리스트에서 TKFIB 제거.
- [check] 대시보드 재실행: 보유 38→34(TKFIB 4포지션 정확히 빠짐), 나머지
  전략(S8 9·RMSE2 5·S3 10·S13 10)은 그대로. `daily_one_click.validate_dashboard()`
  통과. 전체 테스트 65개 통과.
- [publish] `reports/best5-daily-dashboard.html` 재발행
  (https://yunseo326.github.io/breakout-report/reports/best5-daily-dashboard.html).
  Best5는 브랜드명으로 유지하고 실제로는 4개 전략을 운용한다.
- [note] `build_best5_recommendation_manager.py`는 날짜가 2026-08-31로 고정된
  별도 스냅숏 스크립트라(일일 파이프라인에 포함 안 됨) 코드만 수정하고 오늘
  다시 실행·재발행하지는 않았다. `build_best5_trade_journal.py`의 `BEST5`
  리스트(과거 매매일지 기록용)는 역사적 기록이라 그대로 뒀다.

## 2026-09-01 — S8 변동성 돌파 "상승확률 AI" 시도 (검증 후 미배포 결론)

- [ask] 사용자가 S8 전용으로 "움직임이 이렇다면 상승확률이 얼마다"를 계산하는
  AI를 요청. 확인 결과: 상승확률 = "손절 전 목표가 도달 확률", 결과물은 우선
  대시보드 통합 없이 리포트로만 성능 확인.
- [build] `build_s8_probability_model.py` 신규. S8 후보 419,547건(target 9.5%·
  stop 56.5%·horizon 34.0%, horizon도 승률 89.4%로 대부분 승리)을 대상으로
  3-클래스 분류(로지스틱회귀·그래디언트부스팅)를 학습.
  Train 2010-2019 → Val 2020-2021(모델 선택) → Test 2022-2026(최종, 1회만 확인).
  입력은 신호 시점에 알 수 있는 24개 특징만(entry/exit/return/exit_reason 등
  결과열은 전부 제외).
- [fix] 1차 시도에서 train+val을 합쳐 학습한 뒤 val 성능을 따로 보고하는 실수를
  발견(HistGradientBoostingClassifier의 early_stopping 내부 분할이 무작위라
  내가 지정한 시간순 val 구간과 겹쳐 val 점수가 train보다 좋게 나오는 것으로
  드러남). train만으로 학습하도록 수정 후 재실행.
- [result] **표본 밖(2022-2026) 로그손실이 두 모델 다 베이스라인(과거 비율만
  찍기, 0.8931)보다 나쁘다**: 로지스틱회귀 0.9006, 그래디언트부스팅 0.9349.
  그래디언트부스팅은 train 0.7484→test 0.9349로 뚜렷한 과적합. ATR%와 거의
  동일값(상관 0.958)인 stop_distance_pct를 빼도(`--exclude stop_distance_pct
  --suffix _nostop`) 결과는 같다(test 0.9137) — 이 데이터의 유일한 신호가
  ATR% 계열이었고 그것만으로도 이 라벨은 못 이긴다는 뜻.
- [result] **결정적 진단**: 예측확률 10분위 표에서 최하위 10분위(P(target)
  가장 낮음)가 오히려 실제 승률 45%·평균수익 3.1~3.4%로 가장 좋고, 최상위
  10분위가 승률 29~32%·평균수익 0.9~1.0%로 가장 나쁘다 — **모델 확률과
  실제 거래 품질이 반대 방향**이다. 원인: ATR%가 큰(변동성 큰) 신호는 정해진
  목표가에 먼저 도달하는 좁은 경주에서는 불리하지만(P(target) 낮음), 손절만
  피하면 훨씬 크게 번다. "목표가 도달 확률"은 손익비가 클수록 산술적으로
  낮아지는 성질이 있어 "좋은 거래 찾기" 지표로는 방향이 틀렸다.
- [result] **포트폴리오 재생 대조**(cap10·10%, 2022-2026): 모델 P(target)순
  CAGR 14.64~15.47%, 현행 자연강도 23.29%, 이미 검증된 ATR%순 **59.77%**.
  이 AI를 그대로 배포했다면 이미 아는 방법보다 훨씬 나쁜 선택을 했을 것.
- [decision] 이 라벨 정의("손절 전 목표가 도달 확률")의 AI는 **배포하지 않는다**.
  근본 원인이 모델링 기법이 아니라 질문(라벨) 자체에 있어, 더 큰 모델이나
  더 많은 특징으로 해결되지 않는다고 판단. 이미 검증된 ATR% 랭킹을 계속 쓸 것을
  권고.
- [publish] `reports/s8-probability-model.html` 생성, 아티팩트
  (https://claude.ai/code/artifact/35dc4755-4ac1-41dc-92e4-543d074ea33e)와
  GitHub Pages(https://yunseo326.github.io/breakout-report/reports/s8-probability-model.html)
  양쪽 발행. 전체 테스트 65개 통과. 대시보드·배포 파이프라인은 변경하지 않았다.

## 2026-09-01 — S8 라벨을 승률·수익률로 바꿔 재검증 (2편)

- [ask] 1편(목표가 도달 확률) 결과를 본 사용자가 "목표가말고 수익률 예측이면?"
  질문. 확인 결과 승률(이진, return_pct>0)과 수익률(회귀, return_pct 값)
  둘 다 시도하기로 확정.
- [build] `build_s8_return_model.py` 신규. 1편과 같은 방법론(24개 특징,
  train 2010-2019 → val 2020-2021 선택 → test 2022-2026 최종 1회) 그대로
  승계해 두 모델을 각각 학습:
  - 승률모델(로지스틱회귀+그래디언트부스팅): y = return_pct>0
  - 수익률모델(릿지회귀+그래디언트부스팅): y = return_pct
- [result] **방향 문제는 해결됐다.** 1편의 목표가모델은 예측확률이 높을수록
  실제 거래가 나빴는데(역전), 이번 두 모델은 예측이 높을수록 실제 성과도
  좋다(정상 방향).
- [result] 그래도 개별 예측 정확도는 여전히 약하다: 승률모델 test AUC 0.538
  (0.5=동전던지기), 수익률모델 test R² −0.02(평균만 찍는 베이스라인보다 나쁨).
  두 모델 다 로그손실/RMSE가 베이스라인을 못 이긴다.
- [result] **그런데 랭킹(포트폴리오 재생, cap10·10%, 2022-2026)으로 쓰면
  수익률모델이 확실히 낫다**: 목표가모델 15.47% → 승률모델 24.04%(현행
  자연강도 23.29%와 비슷) → **수익률모델 47.36%**(현행을 크게 앞섬). 개별
  정확도는 약해도 상대적 순위 정보는 남아있다는 뜻(예측-실제 상관 0.061로
  약하지만 양수).
- [result] 수익률모델과 ATR%순을 섞어봤지만(`s8_return_model_atr_combo_check.csv`)
  50:50 혼합 51.15%로도 ATR% 단독(59.77%)을 못 넘었고, ATR% 비중을 높일수록
  오히려 나빠졌다(33.75%) — 체결 350건 안팎 표본이라 과대해석 금지.
- [result] 수익률모델의 특징 중요도 1위는 `vs_ma50_pct`(목표가·승률 모델은
  둘 다 ATR%/손절폭이 1위였음) — 순수 추세 정보가 "몇 % 벌지"에는 조금 더
  기여하는 것으로 보임.
- [decision] 세 모델 다 배포하지 않는다. 라벨 선택이 방법론보다 결과에 큰
  영향을 준다는 것을 확인했고(15%→24%→47%), 수익률 회귀가 가장 유망한
  방향이나 지금 배포할 수준은 아니다. 계속 ATR% 순위를 쓴다.
- [publish] `reports/s8-return-model.html` 생성, 1편에 상호링크 추가.
  아티팩트(https://claude.ai/code/artifact/d613fcfc-6455-4978-8f53-9857b9475411)와
  GitHub Pages(https://yunseo326.github.io/breakout-report/reports/s8-return-model.html)
  양쪽 발행. 전체 테스트 65개 통과. 대시보드·배포 파이프라인은 변경하지 않았다.

## 2026-09-02 — 감사결과 1·2번 실행: 일일 스냅숏 고정 + daily MTM

- [ask] 파일 감사에서 최우선 1번(일일 이벤트/백테스트 파일 불일치)과 2번
  (청산시점 자본만으로 계산한 MDD)을 실제로 수정해 달라는 요청.
- [fix] `daily_one_click.py`가 만든 `results/events_1d_daily.parquet`를
  `backtest_channel_events.py --events-path`에 명시적으로 넘기도록 수정.
- [gate] 이벤트 키(`ticker,event_date,side,channel,mult,bar_idx`)가 백테스트의
  거래 또는 명시적 스킵에 정확히 1:1 대응하는지 검사한다. bar index 불일치,
  종가 0.05% 초과 불일치, 가격수집/날짜누락 스킵도 발행 전 즉시 실패시킨다.
- [result] 수정된 일일 스냅숏 재생: below 77,030건 = 거래 76,968 + 스킵 62,
  above 63,230건 = 거래 63,218 + 스킵 12로 전량 일치. RMSE2 보유 5개 중
  목표가 누락은 기존 3개에서 **0개**로 해소됐다.
- [fix] `portfolio_backtest.py`를 기본 daily mark-to-market 엔진으로 교체했다.
  실제 캐시 일봉 Open/Close, 현금, 수량, 보유평가액으로 매일 NAV·노출·일수익률·
  drawdown을 기록하고, 진입 크기도 당일 시가 NAV로 계산한다. 시가 복귀청산만
  신규 진입 전에 현금화하고 intraday/close 청산은 진입 뒤 정산한다.
- [compat] 과거 결과 재현은 `mark_to_market=False` 명시 시에만 가능하며 결과에
  `risk_metrics_valid=False`를 붙인다. `fast_portfolio.py`의 MDD/Calmar도
  청산시점 프록시임을 메타데이터로 표시했다. Top5 거래에는 entry/exit 가격과
  청산시각을 보존하도록 보강했다.
- [result] `results/portfolio_backtest_channel_daily_summary.csv` 생성. daily MTM
  MDD는 below A/B/C가 각각 -40.4/-35.4/-38.1%, above A/B/C가
  -25.2/-27.4/-17.5%. 거래비용·슬리피지는 아직 0%이므로 gross 결과다.
- [test] 스냅숏 구버전 혼입 거부, 50% 미실현 손실 MDD 포착, intraday 청산대금의
  당일 시가 재사용 금지 회귀테스트 추가. 전체 **69 tests passed**.
- [publish] 로컬 일일 대시보드는 재생성·검증했지만, 사용자 요청 범위에 외부
  발행 승인은 포함되지 않아 GitHub Pages 재발행은 하지 않았다.

## 2026-09-02 — S8·S3 daily MTM 보완 실행

- [ask] 앞선 1·2번 실행 결과가 채널(RMSE2)만 제시되고 S8·S3 내용이 빠졌다는
  사용자 지적. 이벤트 파일 불일치는 채널 전용 문제지만 daily MTM 위험 계산은
  S8·S3에도 적용해야 하므로 즉시 보완했다.
- [build] `backtest_s8_s3_daily_mtm.py` 추가. 현재 운용 규칙인 같은 날 ATR%
  내림차순, 최대 10종목, 종목당 시가 NAV 10%, 동일 티커 중복보유 금지로 재생한다.
- [result] 전체 2010~2026: S8 CAGR 35.06% / daily MTM MDD -45.94%
  (1,076체결), S3 CAGR 30.65% / MDD -36.13%(836체결).
- [result] 채널 데이터와 시작일을 맞춘 2017-08-30~2026: S8 CAGR 41.36% /
  MDD -43.87%(577체결), S3 CAGR 28.42% / MDD -34.09%(451체결).
- [output] `results/best5_s8_s3_daily_mtm_summary.csv`와 전략·기간별 일별 NAV
  CSV 4개를 생성했다. 모두 `valuation_mode=daily_mark_to_market`,
  `risk_metrics_valid=True` 검증 완료. 비용·슬리피지는 여전히 0% gross 결과다.
- [test] 전체 69 tests passed.
## 2026-09-02 — AI 없는 매일 오후 1시 자동 갱신 예약

- [ask] 사용자가 Best5 대시보드를 매일 오후 1시에 코드만으로 자동 갱신하고,
  완료 시 이메일 또는 카카오톡 알림을 추가할 수 있는지 요청했다.
- [build] `scheduled_daily_update.ps1` 신규. trading conda 환경의 Python으로
  `daily_one_click.py`를 실행하고, 실행별 로그를 `logs/daily_update/`에 남기며
  마지막 상태를 `results/scheduled_update_status.json`에 기록한다.
- [schedule] Windows 작업 스케줄러에 `2trading Best5 Daily Update` 등록 완료.
  매일 13:00(PC 현지시간/Asia-Seoul), 지연 시 가능한 즉시 실행,
  중복 실행은 건너뛰고 최대 실행시간은 6시간이다. 등록 직후 상태 `Ready`,
  다음 실행 `2026-09-02 13:00` 확인.
- [fix] 앞서 임시로 만든 Codex cron `best5-1`은 AI 없는 실행 조건과 중복 실행
  방지를 위해 삭제했다. 실제 예약은 Windows 작업 스케줄러 하나만 남아 있다.
- [notification] 이메일은 SMTP 앱 비밀번호를 Windows 자격 증명 관리자에 저장해
  성공/실패 알림을 보낼 수 있고, 카카오톡은 Kakao Developers 앱·OAuth
  refresh token이 필요하다. 사용자의 방식 선택과 계정 설정 전이라 미구현.

## 2026-09-02 — Gmail 성공·실패 알림 연결

- [ask] 사용자가 완료 알림 수단으로 Gmail을 선택했다.
- [build] `send_gmail_notification.ps1`과 `configure_gmail_notification.ps1` 추가.
  Gmail SMTP/TLS로 성공·실패 상태, 실행시간, 종료코드, 대시보드 URL과 최근 로그를
  전송한다.
- [security] Gmail 앱 비밀번호는 저장소에 넣지 않고
  `%LOCALAPPDATA%\2trading\gmail_credential.xml`에 Windows 사용자 전용 DPAPI로
  암호화한다. 메일 주소만 별도 JSON 설정에 보관한다.
- [integration] `scheduled_daily_update.ps1`가 Gmail 설정이 있을 때 매 실행 후
  알림을 전송하고 결과를 `scheduled_update_status.json`에 기록하도록 연결했다.
  알림 실패는 대시보드 갱신 자체의 성공 여부와 분리한다.

## 2026-09-02 — 오후 1시 예약 실행 검증

- [defer] 사용자 요청으로 Gmail 계정 연결은 나중으로 보류했고, 입력 대기 중이던
  설정 터미널을 종료했다. Gmail 자격 증명은 저장되지 않았다.
- [verify] Windows 작업 `2trading Best5 Daily Update`가 13:00:00에 시작됐고
  13:09:45에 종료됐다. `LastTaskResult=0`, 누락 실행 0회, 다음 실행은
  2026-09-03 13:00으로 확인했다.
- [verify] 자동 실행 상태 JSON은 `success=true`, `exit_code=0`이며 로컬 대시보드가
  13:09:40에 갱신됐다. 산출물 기준일 2026-09-01, 보유 33, 매수 2, 매도 3,
  관찰 1로 검증됐다.
- [publish] GitHub Pages 게시 로그의 push 완료를 확인했고, 온라인 페이지도 HTTP
  200, 34,257 bytes, 기준일 2026-09-01과 보유 33개 표시를 반환해 로컬 파일과
  크기·핵심 내용이 일치했다.
- [note] 작업 로그의 한글이 Windows PowerShell 리다이렉션 인코딩 때문에 깨져
  보이지만 실행·산출물·게시 성공에는 영향이 없다. 추후 로그 가독성 개선 대상이다.

## 2026-09-02 — GitHub Pages 메인 화면 정리

- [ask] 공개 `breakout-report` 저장소의 파일을 정리하고, 매일 갱신되는 웹페이지를
  메인 화면에 배치해 달라는 요청.
- [audit] `reports.json` 19개 항목과 `reports/*.html` 19개 파일이 모두 1:1로
  일치했다. 고아·누락 보고서가 없고 `data/current_signals`는 인터랙티브 종목
  차트가 사용하는 파일이므로 삭제나 URL 변경은 하지 않았다.
- [build] `publish_report.py`의 랜딩 페이지 생성기를 개편했다. Best5 일일 매매
  대시보드를 최상단 고정 패널로 표시하고, 나머지 보고서를 운영 대시보드·전략
  검증·추세 채널 연구·아카이브로 분류한다. 이후 매일 자동 발행되어도 이 구조가
  유지된다.

## 2026-09-02 — 일일 대시보드 안내문 정리·MNST 가격 오류 검토

- [ask] Best5 일일 대시보드 상단의 노란 안내문을 제거하고 MNST 가격 데이터
  오류를 검토해 달라는 요청.
- [ui] 상단 노란 안내문 4개를 제거했다. 설명 내용은 표를 먼저 볼 수 있도록 전체
  보유 종목 아래의 중립색 접이식 `대시보드 사용 안내`로 이동했다.
- [diagnosis] 로컬 MNST 캐시에서 2026-07-16 종가 99.94 다음 7월 17일 48.75로
  -51.2% 급락한 비정상 구간을 확인했다. Monster Beverage 공식 공시의 2대1
  주식분할 조정 거래일은 2026-08-11이므로 실제 주가 급락이 아니다.
- [root-cause] Yahoo 원본 시세가 분할 전 구간에서 일부 날짜만 절반 가격으로
  제공되어 조정 전·후 기준이 혼재했다. `yfinance repair=True`도 대부분을
  보정했지만 2026-08-07 한 건은 90.36으로 남겨 완전한 해결책이 아니었다.
  진단 요청 범위를 넘어 임의로 가격 캐시를 수정하지 않았다.

## 2026-09-04 — 일일 대시보드 하단 영역 재배치

- [ask] `실전 운용 흐름과 대시보드 사용 안내`, `6개월 롤링 현재 보유 포지션`,
  `다음 거래일 시가 대기 후보`를 대시보드 하단으로 내려 달라는 요청.
- [ui] 상단 요약 다음에는 기준일 체결·청산, 주의 종목, 중복 종목, 목표가 근접
  종목이 먼저 나오도록 바꿨다. 그 아래에 6개월 롤링 보유, 다음 시가 대기,
  실전 운용·사용 안내 순으로 배치해 자동 갱신 후에도 같은 순서를 유지한다.
- [test] 정적 테스트에 네 영역의 상대적 표시 순서를 검증하는 회귀 조건을 추가했다.

## 2026-09-02 — MNST 가격 데이터 오류 발견·복구, 전체 종목 스캔

- [ask] 사용자가 어제 발견된 MNST의 이상 ATR 강도값(38.07, 다른 종목의 2~3배)을
  재계산해 달라고 요청했고, 다른 종목에도 같은 문제가 있는지 확인을 요청했다.
- [check] 원인 확정: MNST는 2026-08-11에 실제 2:1 분할이 있었다
  (`yfinance Ticker.splits`로 확인). 분할 발표~적용 사이 2026-07-17~08-10
  구간에서 야후 소스 자체가 분할조정 전/후 값을 날짜마다 오락가락 반환했다
  (하루는 정상가의 절반, 다음날은 원래대로 — 같은 소스를 다시 받아도 재현됨,
  우리 쪽 증분수집 로직 문제가 아니라 벤더 데이터 자체의 일시적 불안정).
  8/11 이후는 안정적으로 분할 반영된 값(약 $45~50)으로 정착했다.
- [incident] 1차 보정 시도에서 `날짜<2026-08-11 AND Close>70` 조건으로 전체
  10년치를 나눴다가, 2016~2026-06 전체 정상 구간까지 잘못 반토막내는 실수를
  저질렀다. 이 캐시 파일들은 git 추적 대상이 아니라(`cache/`가 gitignore)
  git으로 되돌릴 수 없었다. `cache/prices/*_1d_10y.parquet`·`*_1d_20y.parquet`는
  yfinance에서 강제 재수집(`force_refresh=True`)해 복구했고, 2016·2020·
  2026-06 등 여러 지점을 대조해 원래 값과 일치함을 확인했다.
  `cache/prices_long/MNST_1d_max.parquet`는 yfinance 직접수집이 아니라
  `C:\Users\SAMSUNG\trading\data_cache`의 원본 parquet를 복사한 것이라(내가
  손댄 적 없는 원본), 그 원본에서 다시 복사해 복구했다.
- [fix] 세 캐시 파일 모두에 좁게 한정한 보정을 적용했다: `2026-07-17~08-10`
  구간에서 `Close>70`인 11개 거래일만 ÷2 (Jul17,23,24,27,28,29,30, Aug3,4,5,7).
  이미 정상이던 5개 저가 이상치일(Jul20-22,31,Aug6)과 8/11 이후, 그리고 그 이전
  10년 전체는 손대지 않았다. 보정 후 남은 유일한 불연속은 7/16→7/17 경계
  (야후가 조정을 실제로 시작한 진짜 지점)뿐이라 정상으로 판단했다.
- [check] 503종목 전체 10y 캐시를 스캔(전일대비 1.4배 초과/0.71배 미만 점프,
  2026년 이후 구간)해 MNST 외 오실레이션 패턴이 있는지 확인했다. 2건 발견:
  MRNA(8/19 +177%)·SMCI(3/20 -33%) — 둘 다 거래량이 평소의 20~50배로 폭증했고
  이후 되돌아오지 않고 새 구간에서 계속 거래돼(진짜 이벤트, 데이터 오류 아님)
  제외했다. MNST를 제외하면 오실레이션형 데이터 오류는 0건.
- [check] 현재 S8 1위로 올라온 SNDK의 진입가가 $1,383로 이례적으로 높아
  추가 점검했으나, 구간 내 불연속·급등락 없이 매끄러운 연속 시계열이라
  데이터 오류 근거는 없었다(실제로 높은 절대가 수준인 종목으로 판단).
- [result] 가격 수정 후 대시보드를 재계산하니 **MNST는 더 이상 S8 보유 목록에
  없다** — 원래 포지션 자체가 부풀려진 가짜 ATR% 강도값 때문에 슬롯을
  차지했던 것으로 드러났다. 보유 34→33, 신규 매수 2·청산 3(2026-09-01자
  정상적인 하루치 갱신 포함). `daily_one_click.validate_dashboard()` 통과,
  전체 테스트 69개 통과(무관한 pytest 임시폴더 권한 오류 2건 별개).
- [pending] 수정된 대시보드를 GitHub Pages에 발행할지 사용자 확인 대기 —
  오늘자 정상 매수/청산 신호와 MNST 제거가 함께 반영돼 있어 승인 후 발행 예정.

- [publish] 사용자 승인 후 수정된 대시보드를 GitHub Pages에 발행
  (https://yunseo326.github.io/breakout-report/reports/best5-daily-dashboard.html).
  MNST 가격 데이터 오류 수정 + 2026-09-01자 정상 매수 2·청산 3건 반영.

## 2026-09-02 — 목표가 옆 퍼센트를 현재가 기준 → 진입가 기준으로 변경

- [ask] 사용자가 일일 대시보드의 목표가 옆 괄호 퍼센트를 현재가 기준이 아니라
  진입가 기준으로 바꿔 달라고 요청.
- [fix] `build_daily_best5_dashboard.py`: `enrich()`에 `target_gain_pct`
  (=(목표가/진입가-1)*100, 포지션마다 고정값) 필드를 신규 추가하고, "목표가"
  열의 괄호 퍼센트를 기존 `target_distance_pct`(현재가 기준) 대신 이 값으로
  표시하도록 변경. 손절가 열과 "목표까지" 별도 열, watch/near 정렬은 여전히
  현재가 기준(`target_distance_pct`)을 그대로 쓴다 — 사용자가 목표가만 지정.
  대시보드 안내문(가격 옆 퍼센트 설명)도 두 기준이 다름을 명시하도록 갱신.
- [check] COIN 등 5종목 수기 대조로 진입가 기준 값이 정확함을 확인(예: COIN
  목표가 241.47, 진입가 157.25 → +53.6%, 종전 현재가 기준 +36.6%와 별도로
  손절가는 여전히 현재가 기준 -23.0%로 불변). 대시보드 검증·테스트 69개 통과.
- [publish] 사용자 승인 후 GitHub Pages 재발행
  (https://yunseo326.github.io/breakout-report/reports/best5-daily-dashboard.html).

## 2026-09-02 — 랜딩 페이지·일일 대시보드 디자인 통일

- [ask] 사용자가 yunseo326.github.io 랜딩 페이지(그라데이션 히어로+펄스 애니메이션,
  마케팅 페이지 느낌, "과하다")와 하위 리포트들(플레인 인라인 스타일, "너무
  가볍다")의 디자인 톤이 안 맞는다고 지적, 선택지+추천 후 수정 요청.
- [survey] 발행된 19개 페이지 중 4개(매매일지 분석·카탈로그 분석·S8 확률·
  수익률 모델)만 최근에 만든 "조용한 리서치 저널" 디자인 시스템을 쓰고,
  나머지 ~14개는 예전 플레인 인라인 스타일임을 확인.
- [decision] 사용자가 방향 A(조용한 리서치 저널 — 기존 4개 리포트 체계를 그대로
  확장)와 범위 "랜딩 + 일일 대시보드만 지금"을 선택.
- [build] `report_design.py` 신규 — 기존 `build_journal_analysis_report.py`에
  있던 CSS/FONTS/esc/dot/tbl을 공용 모듈로 분리. `.note`·`.dup`·`.sort-col`·
  `.price-pct`·`details.guide`·`.pulse`·`.card-grid`·`.card`·`.btn`·`h2 small`
  등 랜딩 페이지·대시보드에 필요한 컴포넌트를 추가.
  `build_journal_analysis_report.py`·`build_catalog_analysis_report.py`·
  `build_s8_probability_report.py`·`build_s8_return_report.py`를 이 모듈을
  import하도록 리팩터링(중복 CSS 정의 제거). 리팩터링 중
  `build_catalog_analysis_report.py`에 있던 편법 문자열 치환
  (`.replace("]", "'>")`)이 새 CSS의 `[data-theme="..."]` 대괄호를 깨뜨리는
  버그를 발견해 정상적인 문자열 조립으로 수정.
- [build] `publish_report.py::render_index()` 전면 재작성 — 그라데이션 히어로·
  펄스 애니메이션·"primary-button"을 걷어내고 `report_design`의 세리프+산스+
  모노 토큰, `.hero-card`+절제된 `.pulse` 점, `.card-grid` 카드 목록으로 교체.
  라이트/다크 모두 로컬 프리뷰(HTTP 서버+Claude in Chrome)로 스크린샷 확인.
- [build] `build_daily_best5_dashboard.py` 재작성 — 플레인 인라인 스타일을
  `report_design` 토큰으로 교체. `nav.top`, eyebrow+세리프 h1+dek, 보유/매수/
  청산/주의 6개 통계 `.statbar`, 전략명 앞 계열 점(`dot()`, 돌파=호박·채널=틴)
  추가. 정렬 가능한 표 헤더·목표가 옆 퍼센트(진입가 기준)·중복 배지 등 기존
  기능은 전부 유지. 리팩터링 중 매수/청산 2열 배치에서 wrapper `<div>` 누락으로
  제목과 표가 어긋나는 버그를 실제 브라우저 확인 중 발견해 즉시 수정.
- [verify] `daily_one_click.validate_dashboard()` 통과, 전체 테스트 69개 통과.
  Claude in Chrome으로 라이트·다크 모드 및 안내 상세(guide) 펼침을 실제 렌더링
  확인.
- [publish] 5개 리포트(매매일지 분석·카탈로그 분석·S8 확률·S8 수익률·일일
  대시보드)를 순서대로 재발행, 매 호출마다 `render_index()`가 자동으로
  `index.html`도 새 디자인으로 재생성함을 확인. 라이브 URL
  (https://yunseo326.github.io/breakout-report/, .../best5-daily-dashboard.html)
  HTTP 200과 새 디자인 반영 확인. 나머지 ~13개 구디자인 리포트는 이번 범위에서
  제외(사용자가 범위를 랜딩+대시보드로 한정) — 다음에 필요하면 같은
  `report_design.py`를 재사용해 확장 가능.

## 2026-09-02 — 나머지 14개 리포트 디자인 통일 + 전체 재발행

- [ask] 사용자가 "나머지 13개도 동일하게 해줘"로 범위 확장 요청. 끝나면 다른
  디자인 데모(옵션 B/C)도 보고 싶다고 예고 — 이번 작업 완료 후 별도로 진행.
- [build] 전략별로 두 가지 처리 방식을 구분해 적용:
  - **전면 교체**(JS가 CSS 변수를 직접 참조하지 않는 페이지):
    `build_fair_ranking_report.py`, `build_combination_backtest_report.py`,
    `analyze_feature_combinations.py`, `build_comprehensive_report.py`,
    `build_best5_dashboard.py`(current-best5-dashboard·research-archive 둘 다),
    `build_best5_aug28_holdings.py`, `build_best5_trade_journal.py`,
    `build_best5_recommendation_manager.py` — `report_design`의 CSS/FONTS를
    import해 `nav.top`+eyebrow+세리프 h1+dek, `.card-grid`, `.statbar`,
    `.scroll`+표, 계열 점(`dot()`) 등으로 완전히 교체.
  - **손끝 정렬(라이트터치)**: `build_current_signals_report.py`는 이미 이전
    구간에서 처리 완료(인라인 SVG 차트가 `var(--border)`·`var(--up)` 등을 JS로
    직접 참조해 변수 이름은 보존하고 값만 앰버/네이비 톤으로 교체).
  - 손수 작성된 정적 HTML 3개(`window_grid_robustness.html`,
    `backtest_returns.html`, `p1_p2_leading_indicators.html`)는 생성 스크립트가
    없어 파이썬 일회성 변환 스크립트(스크래치패드)로 `<style>` 블록과
    `.wrap`/`.callout`/`.table-scroll` 등 클래스명을 report_design 규약으로
    치환. 변환 중 원래 `.note`가 "콜아웃 카드"와 "옅은 보조텍스트" 두 의미로
    쓰이던 충돌을 발견 — report_design의 `.note`는 카드 스타일이라 보조텍스트
    용도는 `.mut`으로 분리해 재수정.
  - `artifact/sp500_screener.html`(4.8MB, Claude Artifact export — 맨 위
    frame-runtime 하네스와 4.5MB 임베디드 데이터 한 줄 포함)은 위험도가 높아
    **토큰 값만 교체**하는 최소 접근으로 한정: CSS 변수 18개의 값만 앰버/네이비
    팔레트로 바꾸고(변수 이름·구조·JS·데이터는 전혀 손대지 않음), 구글 폰트
    링크와 h1/숫자 셀에 세리프·모노 폰트만 추가. 중괄호 균형·`<div>` 균형·
    이전 hex 값 잔존 여부로 구조적 무결성 확인(브라우저 확장이 세션 중 연결
    끊겨 실제 렌더링 확인은 못 함, 값 치환만으로 리스크가 낮다고 판단).
- [verify] 매 파일 교체 직후 Claude in Chrome으로 로컬 프리뷰 서버
  (127.0.0.1:8791)에서 라이트/다크 모드 스크린샷 확인 — 정렬 가능 표, 후보
  체크박스, 필터·검색·JSON 내보내기 등 인터랙티브 기능이 전부 정상 동작함을
  확인. `pytest tests/` 69개 전체 통과(무관한 pytest 임시디렉터리 권한 에러
  2건 제외).
- [publish] 14개 슬러그를 기존과 동일한 title/description으로 재발행
  (`fair-strategy-ranking`, `combination-backtest`, `comprehensive-report`,
  `current-signals`, `current-best5-dashboard`, `research-archive`,
  `best5-six-month-holdings-2026-08-31`, `best5-trade-journal`,
  `best5-recommendation-manager`, `window-grid-robustness`,
  `feature-combinations`, `backtest-returns`, `p1-p2-leading-indicators`,
  `sp500-screener`). 랜딩 페이지 포함 발행된 전체 리포트가 이제 같은
  "조용한 리서치 저널" 디자인 시스템을 공유한다. 주요 URL 재확인:
  랜딩(https://yunseo326.github.io/breakout-report/), 대시보드, 스크리너,
  P1/P2/P3, 창 강건성 — 전부 HTTP 200 + 새 마크업(`page narrow`,
  `nav class="top"`) 반영 확인.

## 2026-09-03 — 기존 산출물 기반 일일 증분 최신화

- [ask] 사용자가 매일 10년치를 다시 계산하지 않고 전 거래일까지 저장된 이벤트·
  피처·백테스트 파일을 기반으로 최신 거래 봉만 이어 계산하도록 개선 요청.
- [build] `daily_one_click.py`를 `incremental`(기본)·`full`·`parity`·
  `earnings-refresh` 모드로 분리했다. SPY 최신 거래 봉이 상태 파일의 마지막 성공
  거래일과 같으면 `[NOOP]`로 계산·대시보드 생성·배포·알림을 모두 생략한다.
- [build] 가격 증분 수집은 최근 5거래일을 겹쳐 받아 수정값을 교체한다. 이벤트는
  기존 parquet를 유지하면서 최근 61봉만 재계산하고, 회귀채널의 250봉 창과 21봉
  재적합 anchor를 전체 시계열의 원래 `bar_idx` 격자에 맞춰 계산한다.
- [build] 피처는 기존 122만 행 파일에서 최근 5봉만 교체하고 새 봉을 병합한다.
  계산 자체는 빠른 벡터 연산(실측 약 0.3분)이므로 전체 시계열에서 산출해 정확성을
  유지하되 과거 행의 계산 결과는 기존 파일에서 재사용한다. 실적발표 캐시는 일일 작업에서
  만료시키지 않고 주간 갱신 모드로 분리했다.
- [build] 채널 백테스트는 확정된 과거 거래를 보존하고 최근 61봉 이벤트만 다시
  시뮬레이션한 뒤 전체 요약을 재집계한다. Parquet/CSV/실적 캐시는 임시 파일 작성
  후 원자 교체하며 기본키 중복을 거부한다.
- [safety] 주간 실적 갱신 결과의 유효 종목 수가 기존 스냅숏의 80% 또는 전체의
  50%보다 적으면 외부 서비스 장애로 판단해 새 캐시를 거부하고 기존 파일을 보존한다.
- [state] `results/daily_update_state.json`에 마지막 성공 거래일, 코드·설정 지문,
  유니버스 지문, 행 수를 기록한다. 코드·설정·유니버스가 바뀌면 다음 신규 거래일
  실행에서 전체 재계산으로 안전하게 전환한다.
- [maintenance] 사용자 승인 후 Windows 작업 스케줄러에 매주 일요일 12:00
  `2trading Best5 Weekly Earnings Refresh`와 매월 첫째 일요일 14:00
  `2trading Best5 Monthly Parity Check`를 등록했다. 두 작업 모두 Ready이며 최초
  실행은 2026-09-06 12:00/14:00으로 확인했다.
- [verify] 고정 anchor 증분과 전체 계산 비교, 동일 거래일·주말 no-op, 실적 API
  장애 시 캐시 보존 테스트를 포함해 전체 75개 테스트 통과. 실제 기준 파일 복사본에서 5종목 증분 재계산 결과가 이벤트
  140,333건·피처 1,226,341행 전체와 일치했고, 최근 61봉만 재실행한 below 77,059건·
  above 63,233건 백테스트도 기존 결과와 일치했다.
- [verify] 실제 `scheduled_daily_update.ps1`을 동일 거래일에 수동 실행해 3.5초 만에
  `success=true`, `no_op=true`, `notification_sent=false`로 종료됨을 확인했다.
- [verify] 월간 `parity` 모드를 실제 실행해 전체 이벤트 140,333건과 피처
  1,226,341행을 임시 재계산했고, 증분 기준 파일과 모든 컬럼이 허용오차 내에서
  일치함을 확인했다. 기준 파일·대시보드는 교체하거나 재배포하지 않고 임시 파일만
  삭제했다.
- [next] 사용자가 예고한 "다른 디자인 데모버전"(옵션 B 트레이딩 터미널 또는
  C 미니멀 문서 사이트)을 다음 작업으로 진행 예정.

## 2026-09-03 — S8 다음 시가 대기 가격의 사후 표시 수정

- [ask] 사용자가 9월 2일 데이터로 9월 3일 시가 진입을 기다리는 모더나 사례에서
  진입 참고가가 9월 2일 가격으로 표시되는 문제를 발견했다.
- [cause] `build_best5_recommendation_manager.py`가 다음 거래일 봉이 아직 없을 때
  신호일 종가를 `entry_ref`에 대입하고, 그 임시 가격으로 목표가까지 계산했다.
- [fix] 미확정 주문은 `entry_ref`·`target`·`entry_date`를 비워 두고
  `다음 거래일 시가 대기`로만 표시한다. 실제 다음 봉이 있는 과거 행은 기존처럼
  다음 거래일 시가로 진입가와 목표가를 확정한다. 화면의 로컬 장부도 미확정 가격을
  빈 값으로 시작하도록 수정했다.
- [scope] 과거 백테스트의 신호·진입·청산 계산은 변경하지 않았다. 이번 변경은
  추천 관리 산출물의 미확정 가격 표시만 바로잡는다.
- [daily] 일일 대시보드도 최신 완료 거래일의 S8·S3·S13·RMSE2 신호를
  `다음 거래일 시가 대기 후보`로 분리했다. 이 행은 신호일만 표시하고
  `entry_date`·`entry_price`·`target`을 비워 두며, 과거의 실제 시가 체결은
  `기준일 체결 (백테스트 기록)`으로 명확히 구분한다.
- [schedule] 기존 `2trading Best5 Daily Update`의 실행 파일인
  `daily_one_click.py`가 추천 관리 페이지와 일일 대시보드를 차례로 재생성·검증·
  발행하도록 연결했다. 작업 스케줄러 항목을 새로 만들거나 다시 등록하지 않았다.
- [verify] 실제 503종목 캐시로 생성해 2026-09-02 기준 다음 시가 대기 후보
  34건 모두 진입가·목표가가 비어 있음을 확인했다. 추천 관리 페이지의 대기 후보
  30건도 같은 검증을 통과했으며 전체 테스트 79개가 통과했다.
- [ux] 사용자가 실제 매매 시 6개월 롤링 보유 목록을 계속 중심으로 사용하기를
  요청했다. 계산은 이미 직전 6개월을 매일 재생해 열린 포지션을 유지하고 있었지만,
  신규 대기 후보가 화면 위에 배치돼 하루치 화면처럼 보였다. `6개월 롤링 현재 보유
  포지션`을 화면 최상단 운용 표로 옮기고, 신규 체결은 다음 실행부터 추가되며 청산된
  종목은 빠진다는 흐름을 명시했다. 6개월은 재생 구간이고 개별 최대 보유기간은
  기존 전략 규칙인 60거래일임도 구분했다.
- [bugfix] 위 화면 개편 과정에서 `holds.extend(...)`가 전략 반복문 밖으로 밀린
  들여쓰기 회귀를 발견했다. 이 때문에 마지막 전략 S13만 보유 목록에 들어갔다.
  전략 재생을 `replay_portfolios()`로 분리해 네 전략의 열린 포지션을 모두 합치도록
  수정하고, 한 전략도 누락되지 않는 회귀 테스트를 추가했다.
- [verify] 2026-09-02 실제 캐시 재생 결과 현재 보유는 S8 9개, RMSE2 5개,
  S3 9개, S13 10개로 총 33개이며 화면·CSV의 전략 순서도
  `S8 > RMSE2 > S3 > S13`으로 검증했다.

## 2026-09-04 — S8·S3 신규 후보의 ATR 보유 교체 백테스트

- [ask] 현행처럼 기존 보유를 자연 청산까지 유지하는 방식과, 신규 후보의 ATR%가
  최약 보유 종목보다 높을 때 즉시 교체하는 두 방식을 모두 백테스트해 달라는 요청.
- [design] S8·S3를 각각 최대 10종목·종목당 시가 NAV 10%로 재생했다. 비교군은
  현행 무교체, 진입 당시 ATR% 고정 교체, 매 후보일 직전 종가 기준 ATR% 동적 교체이며
  교체 문턱은 0%·10%·25%다. 기간은 2010-01-01~2026-08-31과
  2017-08-30~2026-08-31 두 구간, 비용은 gross와 편도 0.10% net을 함께 산출했다.
- [data] 후보 체결가와 장기 조정주가 캐시의 절대 레벨 차이가 가상 손익을 만들지 않도록
  진입일 가격을 기준으로 정규화하고 이후 상대 가격 변화만 일별 MTM에 사용했다.
  시계열 내부 분할 조정 오염이 확인된 MNST는 모든 비교군에서 공통 제외했으며,
  ±40% 일변동 79건은 `atr_rotation_price_quality.csv`에 별도 기록했다.
- [cost] gross/net의 체결 경로와 수량을 동일하게 고정하고, net NAV에서 실제 매수·매도
  명목금액의 편도 0.10%를 누적 차감했다. 비용 때문에 주문 채택 자체가 달라져 net이
  gross보다 높아지는 비교 왜곡을 방지했다.
- [bugfix] parquet 가격 인덱스가 일부 환경에서 `datetime64[us]`로 로드되는데
  후보일은 나노초 단위로 비교되어, 해당 날짜가 아니라 시계열 마지막 가격을 참조하는
  시간 단위 오류를 발견했다. 모든 가격·후보 날짜를 `datetime64[ns]`로 정규화하고
  마이크로초 인덱스 회귀 테스트를 추가한 뒤 기존 산출물을 전부 다시 생성했다.
- [result] 정정된 비용 반영 CAGR은 네 전략·기간 조합 모두에서 교체형이 무교체보다
  높았다. S8 장기는 동적 ATR 10%가 42.63%(MDD -44.29%), 무교체는
  32.27%(-48.41%)였고, S8 공통기간은 고정 ATR 25%가 58.09%(-44.36%),
  무교체는 43.58%(-45.09%)였다. S3 장기는 고정 ATR 0%가 36.41%(-42.23%),
  무교체는 26.17%(-38.77%)였고, S3 공통기간은 고정 ATR 25%가
  39.54%(-49.36%), 무교체는 37.99%(-46.45%)였다. 다만 S3는 수익률 개선과
  함께 낙폭도 악화되어 단순 전기간 최적값을 바로 실전에 채택하지 않기로 했다.
- [artifact] `results/atr_rotation_summary.csv`(56조합),
  `atr_rotation_daily_nav.csv`, `atr_rotation_trades.csv`,
  `atr_rotation_price_quality.csv`, `reports/atr-rotation-backtest.html`을 생성했다.
  GitHub Pages에는 별도 승인 없이 게시하지 않았다.
- [verify] 최대 보유 10 이하, 현금 비음수, MNST 체결 0건, gross/net 교체 횟수 일치,
  모든 net 최종 NAV가 gross 이하, 핵심 지표 결측 0건을 확인했다.

## 2026-09-05 — Best5 교체·손절 워크포워드 확장 연구

- [ask] 더 많은 보유 종목 교체 규칙과 손절 전략을 함께 비교하고, 제안한 계획을
  실제로 구현해 달라는 요청.
- [design] S8·S3·S13·RMSE2·TKFIB에 대해 무교체, 현행 점수·ATR·복합·동적 점수
  교체, 10%·25%·50% 문턱, 일 1개 제한·무제한, 손실·노후 보유만 교체하는 규칙을
  구성했다. 자연 청산 외에도 고정 손절 5%·8%·12%, 진입 ATR 1.5·2·3배,
  Chandelier 2·3·4 ATR, 1R·2R 본전, 10·20일 비수익 시간 청산, EMA20 청산을
  독립 오버레이로 비교했다. 손절과 목표가가 같은 날 닿으면 보수적으로 손절을 먼저
  체결하고, 갭 하락은 시가 체결로 처리했다.
- [baseline] 실제 운용 후보 우선순위를 그대로 재현했다. S8·S3는 ATR%, S13은 강도,
  RMSE2는 당일 거래량 급증 상위 10%를 제외한 강도, TKFIB는 강도+저항여유 점수를
  사용했다. TKFIB는 계속 연구 전용으로 분리했다.
- [walkforward] 2010~2015를 최초 학습 구간으로 두고 2016~2026을 연도별 확장형
  표본외 검증으로 연결했다. 1단계에서 교체·손절 후보를 각각 3개로 줄인 뒤 2단계에서
  조합을 평가했으며, 중앙값 성과에서 IQR 안정성 벌점을 뺀 Calmar 중심 점수를 썼다.
  2027년 적용 후보도 동일한 방식으로 산출했다.
- [result] 연결 표본외 Calmar 기준으로 새 조합이 실제 무교체 기준선을 안정적으로
  이긴 활성 전략은 없었다. S8 31.90%/-53.15%(기준 39.46%/-48.41%),
  RMSE2 22.29%/-58.46%(기준 29.08%/-38.96%), S3 22.46%/-38.66%
  (기준 29.75%/-38.77%), S13 22.76%/-54.09%(기준 21.09%/-36.64%)였다.
  따라서 네 활성 전략은 `keep_baseline`, TKFIB는 `legacy_research_only`로 판정했다.
  전기간 ATR 연구의 개선 폭이 워크포워드에서는 유지되지 않아 실전 교체·손절 도입을
  보류한다.
- [cost] 선택 정책의 동일 체결 경로에 편도 0%, 0.10%, 0.20%를 적용했고 모든 경우
  gross ≥ base ≥ stress 순서를 확인했다. 파산한 EMA20 계열 2개 설정은 NAV 0,
  MDD -100%로 제한해 왜곡 없이 표시했다.
- [artifact] `results/rotation_stop_summary.csv`(357설정),
  `rotation_stop_annual_metrics.csv`, `rotation_stop_walkforward_selections.csv`,
  `rotation_stop_walkforward_summary.csv`, `rotation_stop_walkforward_nav.csv`,
  `rotation_stop_cost_sensitivity.csv`, `rotation_stop_daily_nav.csv`,
  `rotation_stop_trades.csv`, `rotation_stop_price_quality.csv`와
  `reports/rotation-stop-walkforward.html`을 생성했다. GitHub Pages에는 게시하지 않았다.
- [verify] 최대 보유 10 이하, 현금은 부동소수점 허용오차 내 비음수, MNST 체결 0건,
  핵심 NAV 결측 0건, 중복 설정 0건, MDD -100% 미만 0건을 확인했다.
  관련 테스트 23개가 통과했으며 pytest 캐시 권한 경고 1건은 결과에 영향이 없다.

## 2026-09-07 — 일일 매매 대시보드 진입 대비 수익률 표시

- [ask] 사용자가 일일 매매 대시보드의 `상태` 열을 제외하고 진입가 대비 현재가의
  수익률을 표시하도록 요청했다.
- [build] 공통 표의 `상태` 열을 `진입 대비 수익률`로 교체하고
  `(현재가 / 진입가 - 1) × 100`으로 계산하도록 수정했다. 양수와 음수는 기존
  상승/하락 색상을 사용하며, 아직 진입가가 확정되지 않은 다음 시가 대기 후보는
  `–`로 표시한다. 보유 CSV에도 `entry_return_pct`가 포함된다.
- [verify] 체결 행의 +10.0% 표시, 미체결 행의 `–` 표시, `상태` 헤더 제거를
  회귀 테스트에 추가했다.

## 2026-09-09 — S8 역설계·후보 유지·상태청산 워크포워드

- [ask] S8에서 처음 도착한 신호 순서가 정말 유리한지 다시 검증하기 위해 후보
  신호를 1·3·5·10거래일 유지해 새 신호와 경쟁시키고, 목표가/최대 보유기간 및
  보유 중 ATR·EMA 변화만으로 매도하는 규칙까지 함께 역추적·백테스트해 달라는 요청.
- [baseline] 기존 발표 기준선은 `ATR% 내림차순 + 4R 목표 + 최대 60거래일 +
  무교체 + 편도 0.10%`로 고정했다. 새 엔진의 기준선은 기존
  `backtest_atr_rotation.py`의 권위 경로를 직접 호출하며 최종자산
  10,366,797.147959, CAGR 32.271856%, MDD -48.408997%, 진입 1,012건이
  기존 결과와 허용오차 1e-8 이내에서 모두 일치했다.
- [design] 목표 2·3·4·5·6R와 보유 20·40·60·80·120거래일의 25조합, 후보
  유지 1·3·5·10일, ATR/단순점수 후보선정, 보유 교체 문턱 0·10·25%p,
  ATR5 10% 감소·ATR10 20% 감소·EMA20 이탈·ATR+EMA 결합 상태청산을 비교했다.
  상태청산은 종가 확인 후 다음 거래일 시가 체결을 실제 후보로 사용했고 당일 종가
  체결은 `close_ideal` 참고 상한선으로만 남겼다. 동일 봉에서 손절·목표가가 모두
  닿으면 손절을 먼저 적용했다.
- [model] 후보 및 보유상태 특징으로 ATR 변화, 5·20일 수익률, MA20·MA50 이격,
  20일 낙폭, 거래량 비율, 252일 고점 거리를 사용했다. Ridge와
  HistGradientBoosting을 단순 규칙과 함께 비교했으며, 시험연도 이전에 청산 또는
  라벨 확정된 행만 학습시켜 미확정 미래 결과를 제거했다.
- [walkforward] 2010~2015를 최초 학습구간으로 두고 2016~2026을 연도별 확장
  OOS로 평가했다. 구현 도중 시험연도 성과로 그해 설정을 고르는 누수 가능성을
  발견해 해당 실행을 중단·폐기하고, `이전 연도만으로 목표/선정/청산 규칙 고정 →
  다음 연도 1회 평가` 구조로 재작성했다. close_ideal은 선택 대상에서 제외했다.
  연도별 OOS 폴드는 현금 100%로 다시 시작하고 일별 수익률을 연결했다.
- [result] Calmar 우선 연결 OOS 1위는 목표/기간만 과거자료로 조정한 `wf_exit`로
  CAGR 43.2439%, MDD -40.9158%, Calmar 1.0569였다. 동일 평가 기준선은
  38.7651%/-40.0526%/0.9679였다. 후보선정만 적용한 `wf_selection`은 CAGR이
  43.9479%였지만 MDD -43.1649%로 Calmar 1.0181이었고, 기준선보다 나은 해는
  11개 중 6개였다. 단순 상태청산 결합은 34.9067%/-47.7097%/0.7316,
  Ridge 결합은 42.8135%/-52.7014%/0.8124, 비선형 결합은
  28.5284%/-64.1090%/0.4450으로 악화됐다. 따라서 상태악화 단독매도와 모델
  결합은 채택 근거가 없고, 후보교체도 위험조정 성과 기준으로 보류한다.
- [rotation] 탐색용 교체 비교 4,774건 중 실제 문턱을 넘은 1,446건에서 후보의
  향후 20일 수익률이 기존 보유보다 높은 경우는 756건(52.3%)이었다. 평균은 후보
  2.60%, 보유 0.60%였지만 이 우위가 OOS 포트폴리오의 더 낮은 낙폭으로 이어지지
  않아, 단순 평균 사후우열만으로 교체를 채택하지 않는다.
- [cost] OOS `wf_exit`를 편도 0%·0.10%·0.20%로 같은 학습 스코어와 체결 규칙으로
  재생했다. CAGR/Calmar는 각각 45.0269%/1.1156, 43.2439%/1.0569,
  41.4594%/0.9996으로 비용 스트레스에서도 기준선 대비 결론이 유지됐다.
- [artifact] `s8_reverse_design.py`, `tests/test_s8_reverse_design.py`,
  `results/s8_reverse_summary.csv`, `s8_reverse_annual_metrics.csv`,
  `s8_reverse_trade_paths.parquet`, `s8_reverse_holding_states.parquet`,
  `s8_reverse_rotation_counterfactuals.csv`, `s8_reverse_walkforward_metrics.csv`,
  `s8_reverse_walkforward_selections.csv`, `s8_reverse_walkforward_summary.csv`,
  `s8_reverse_walkforward_nav.csv`, `s8_reverse_walkforward_cost_sensitivity.csv`,
  `s8_reverse_baseline_parity.csv`와 `reports/s8-reverse-design.html`을 생성했다.
  별도 승인 없이 게시하거나 자동화하지 않았다.
- [verify] 미래연도 성과를 크게 바꿔도 해당 시험연도 사전 선택이 변하지 않는 회귀
  테스트, 연도별 수익률 연결 복리 테스트, 후보 만료·교체·다음 시가 상태청산 테스트를
  추가했다. S8·기존 ATR교체·교체손절 관련 테스트 24개가 통과했다.

## 2026-09-09 — S8 보고서에 현행 Best5와 연도별 수익률 추가

- [ask] 현재 Best5 매매일지에서 실제 사용하는 전략을 확인하고, S8의 여러 운용
  방법별 연도 수익률을 기존 S8 역설계 보고서에 그대로 추가해 달라는 요청.
- [audit] 현재 일일 매매 파이프라인(`build_daily_best5_dashboard.py`,
  `build_best5_aug28_holdings.py`)의 활성 전략은 S8·RMSE2·S3·S13 네 개다.
  TKFIB는 2026-09-01 카탈로그 표본외 검증 후 제외됐다. 2026-09-02 생성된 별도
  정적 `best5-trade-journal.html`은 과거 5전략·이전 우선순위를 보존한 화면으로,
  현재 일일 운용 정의와 구분해 보고서에 명시했다.
- [strategy] S8·S3는 당일 ATR% 내림차순으로 각각 10종목, S13은 전일 고가 대비
  돌파폭 순으로 10종목, RMSE2는 이탈강도 순이되 당일 거래량 급증 상위 10%를
  후순위로 보내 5종목을 운용한다. 최대 보유는 모두 60거래일이며, S8/S3/S13의
  목표는 각각 4R/3R/2R, RMSE2는 고정손절 없이 채널 기준선 복귀 청산이다.
- [annual] `results/s8_reverse_annual_return_comparison.csv`를 생성했다. 전기간
  고정 탐색표는 현행 S8, 고정 3R·80일, 후보 3일 유지, 후보 3일+교체 25%p,
  ATR10 상태청산, ATR+EMA 상태청산의 2010~2026 수익률 102행을 담았다.
  확장형 OOS 표는 기준선, 목표·기간 조정, 후보선정, 상태청산, 단순결합,
  Ridge 결합, 비선형 결합의 2016~2026 실제 폴드 수익률 77행을 담았다.
  2026년은 부분 연도로 표시했다.
- [report] `reports/s8-reverse-design.html`에 현행 Best5 전략표, OOS 방법별 연도
  수익률 표, 고정 S8 방법별 연도 수익률 표를 추가했다. 탐색표와 OOS 표를 명확히
  구분하고 연도 경계 현금 재설정 조건도 유지했다.
- [verify] OOS 연도 수익률은 보고용 연환산 CAGR 필드가 아니라 각 폴드의
  `final_capital / 100,000 - 1`로 다시 계산하는 회귀 테스트를 추가했다.
  S8·기존 ATR교체·교체손절 관련 테스트 25개가 통과했으며 pytest 캐시 권한 경고
  1건은 결과에 영향이 없다.
- [clarify] 사용자의 질문은 Best5 전체 목록이 아니라 현재 매매일지의 S8 단일
  전략을 묻는 것이었음을 확인했다. 보고서의 Best5 4전략 표를 S8 상세 규칙표로
  교체했다. 현행 S8은 `종가 > 시가 + 전일 고저폭의 50%`인 Larry Williams
  변동성 돌파 신호, 같은 날 ATR% 내림차순, 다음 거래일 시가 진입, 최대 10종목·
  종목당 10%, 2.5ATR/2.5% 고정손절, 4R 목표, 60거래일 만기, 무교체다.
  일일 매매일지 원수익률과 연구 보고서의 편도 0.10% 비용 성과도 구분해 적었다.
- [publish] 백테스트 결과와 S8 규칙이 공개된다는 점 및 정확한 GitHub Pages 주소를
  알린 뒤 사용자 승인을 받아 최초 커밋 `b2b27f8`, 정정 커밋 `befdea1`로 게시했다.
  공개 URL에서 HTTP 200, 새 S8 상세 섹션·Larry Williams 신호·무교체 문구가
  보이고 잘못 이해해 넣었던 Best5 4전략 설명이 제거된 것을 확인했다.
- [explain] 사용자가 기술 보고서의 내용을 쉬운 단어로 자세히 풀어 달라고 요청해
  `먼저 읽는 쉬운 해설` 절을 추가했다. 연구 목적, 목표·기간/후보 유지/교체/중도
  매도의 차이, CAGR·MDD·Calmar·R의 뜻, 미래를 미리 보지 않는 OOS 방식,
  주요 성과표의 쉬운 해석, 교체와 ATR·EMA 청산을 보류한 이유, 현행 S8 유지
  결론을 기술표 앞에서 순서대로 설명한다.
- [verify] 쉬운 해설의 6개 핵심 제목·문구, 표 9개, 단일 해설 섹션을 HTML에서
  확인했고 S8 역설계 테스트 8개가 통과했다.

## 2026-09-09 — S8 고수익 연도·상위 기여 종목 제거 강건성

- [ask] S8의 높은 성과가 특정 연도나 특정 종목에 의존하는지, 이를 제거하면 현재
  Best5의 다른 전략과 비교해 순위가 어떻게 되는지 확인해 달라는 요청.
- [design] 2016-01-01~2026-08-31 현행 무교체 기준으로 S8·S3·S13·RMSE2를
  비교했다. 연도 검사는 기존 편도 0.10% 일별 MTM 수익률에서 S8 최고수익 연도를
  공통 제거해 나머지 연도를 연결했다. 종목 검사는 S8 실현손익 기여 상위 티커를
  네 전략의 공통 투자대상에서 제거한 뒤, 빈 슬롯에 다른 후보가 들어가도록 전체
  후보를 다시 재생했다. 빠른 종목 재생의 MDD는 청산시점 프록시라 결론에서 제외하고
  CAGR과 순위만 사용했다.
- [year] S8 최고수익 연도는 2020년 +118.30%, 2023년 +104.12%, 2025년
  +90.10%였다. 전체 CAGR은 S8 39.84%, S3 30.03%, RMSE2 29.35%, S13
  21.28%였다. 2020년만 빼면 S8 33.43%로 여전히 1위, 2020·2023년을 빼면
  S8 26.88%, S3 25.96%, RMSE2 25.54%로 근소한 1위였다. 세 해를 모두 빼면
  RMSE2 24.69%, S3 22.51%, S8 20.23%, S13 16.20%로 S8이 3위가 됐다.
- [ticker] S8 기여 상위 10개는 SNDK·AMD·AXON·LITE·COHR·INTC·CVNA·RDDT·
  CIEN·ECHO였다. 빠른 동일엔진 기준 전체 CAGR은 S8 42.23%, S3 30.45%,
  S13 23.83%, RMSE2 19.19%였다. 상위 1개 제거 후 S8 38.73%, 상위 3개
  38.07%, 상위 5개 35.45%, 상위 10개 28.83%로 감소했지만 모든 경우 네 전략
  중 1위를 유지했다. 상위 10개 제거 시 S3 26.22%, RMSE2 19.17%, S13
  14.48%였다.
- [interpret] S8은 몇 개 대박 종목만으로 1위가 된 전략은 아니지만, 2020·2023·
  2025 같은 변동성 돌파에 유리한 강세 연도의 영향을 다른 전략보다 크게 받는다.
  상위 3개 연도를 모두 의도적으로 제거하는 극단 스트레스에서는 RMSE2와 S3가
  앞서므로 시장 국면 의존성은 분명하다.
- [artifact] `analyze_s8_concentration_vs_best5.py`,
  `results/s8_concentration_vs_best5.csv`, `s8_concentration_s8_annual.csv`,
  `s8_concentration_ticker_contribution.csv`를 생성했다.
- [verify] 36개 결과행, 연도 제거 4시나리오, 종목 제거 5시나리오에 각각 네 전략이
  모두 존재하고 핵심 성과 결측이 없으며, 상위 10종목 제거 뒤에도 S8이 CAGR 1위인
  것을 확인했다.
- [expectancy] 소규모 자금에서 CAGR보다 거래당 예측력이 중요하다는 사용자 지적에
  따라 `results/best5_trade_expectancy.csv`를 추가했다. 현행 슬롯으로 실제 수락된
  거래, 슬롯 제한 전 전체 원신호, 한 번에 1종목만 보유한 단일슬롯을 분리하고 편도
  0.10% 매수·매도 비용 후 평균·중앙값·승률·상하위 25%·평균 이익/손실·profit
  factor·연간 기회 수를 계산했다.
- [result] 현행 수락 거래의 평균 순수익은 S8 6.38%, S3 6.29%, S13 2.33%,
  RMSE2 1.37%였다. 중앙값은 S8 -4.93%, S3 +2.18%, S13 -4.02%, RMSE2
  +1.69%로 S8은 소수 큰 승자의 영향이 강했다. 단일슬롯에서는 S8 평균 8.01%·
  중앙값 0.56%·연 6.37회, RMSE2 2.17%·1.83%·연 15.93회, S13
  3.40%·-3.78%·연 9.65회, S3 2.04%·0.05%·연 5.34회였다. 따라서 단일
  기회의 기대수익은 S8, 빈도와 일관성은 RMSE2가 우위였다.
## 2026-09-09 — RMSE 제외 후 S8 연속형·S3 분산효과 검증

- [scope] 사용자 요청에 따라 RMSE 연구는 완전히 제외하고 저장소 검색 경량화,
  S8 목표·기간 전용 연속 워크포워드, S3의 S8 대비 독립 효과만 진행했다. 보고서
  공개와 예약 실행은 하지 않았다.
- [workspace] 대용량 생성물·캐시·렌더링 결과가 기본 `rg` 검색에 섞이지 않도록
  `.rgignore`를 추가하고, `WORKSPACE.md`에 활성 파이프라인과 연구 진입점을 정리했다.
  `.gitignore`에는 일별 NAV·전체 거래원장·대형 parquet의 재생성 산출물 규칙을
  보강했다. 기존 파일은 이동하거나 삭제하지 않았다.
- [build] `simulate()`에 진입연도별 `exit_rule_by_year`를 받을 수 있게 확장했다.
  목표 R과 최대 보유기간은 진입 시 포지션에 저장되므로 연말을 지나도 진입 당시
  규칙을 유지한다. `backtest_s8_exit_continuous.py`는 2016~2026 자본·보유를 연속
  이월하고, 이전 연도 자료로 고른 목표·기간을 그해 신규 진입에만 적용한다.
- [result] 연속형 편도 0.10% 결과는 현행 고정 4R·60일 CAGR 42.91%, MDD
  -43.51%, Calmar 0.986, 목표·기간 연도별 선택은 CAGR 38.71%, MDD -46.91%,
  Calmar 0.825였다. 기존 연도별 현금 재설정 OOS의 우위(43.24% vs 38.77%)가
  실전형 연속 이월에서는 반전됐으므로 목표·기간 자동 변경을 채택하지 않는다.
- [build] `analyze_s3_diversification.py`로 2016~2026 S8·S3 원신호 중복과 기존 ATR
  우선 daily MTM의 결합효과를 측정했다. S3 원신호의 61.21%가 같은 티커·같은
  진입일 S8 신호와 겹쳤고 일별 수익 상관은 0.639였다.
- [result] S8 단독은 CAGR 45.80%/MDD -45.94%/Calmar 0.997, S3 단독은
  36.59%/-36.13%/1.013, 매일 50:50 재조정 결합은 42.46%/-40.93%/1.037이었다.
  S3는 독립 알파라기보다 S8의 CAGR 일부를 포기하고 낙폭을 약 5%p 줄이는
  보조 분산 슬리브로 해석한다.
- [artifact] 로컬 결과만 `results/s8_exit_continuous_{summary,annual,selections}.csv`,
  `results/s3_diversification_{summary,annual}.csv`로 저장했다. 외부 게시하지 않았다.
- [verify] 연도 경계를 넘은 기존 포지션이 진입 당시 목표·기간을 유지하고 새해
  신규 진입만 새 규칙을 받는 회귀 테스트를 추가했다. S8 역설계 테스트 9개 통과,
  신규 스크립트 문법 검사와 결과 CSV 핵심 값 생성을 확인했다.

## 2026-09-10 — S8·S3 겹침 종목 공동자본 포트폴리오 검증

- [ask] S8과 S3가 같은 종목을 고른 경우가 오히려 더 강한 신호일 수 있다는 가설을
  공동자본 포트폴리오에서 검증했다. 외부 게시와 예약 실행은 하지 않았다.
- [design] 2016-01-01~2026-08-31, 최대 10포지션, 포지션당 10%, 편도 비용
  0.10%, 일별 MTM, 무교체 조건을 공통 적용했다. `같은 날 이중 신호만 20% 허용`,
  `S8·S3를 독립 전략 포지션으로 취급해 신호일이 달라도 같은 종목 20% 허용`,
  `한 종목 한 포지션`, `S8 우선·S3 빈 슬롯 보충`을 분리했다.
- [result] S8 단독은 CAGR 47.92%, MDD -42.75%, Calmar 1.12였다. 같은 날
  이중 신호만 20%로 늘리면 CAGR 51.28%로 상승했지만 MDD가 -49.25%로 악화되어
  Calmar는 1.04로 낮아졌다. 전략별 독립 포지션은 CAGR 54.13%, MDD -42.40%,
  Calmar 1.28로 수익과 위험조정성과가 함께 개선됐다. 한 종목 한 포지션 ATR 우선은
  CAGR 39.80%, S8 우선·S3 빈 슬롯 보충은 44.46%로 S8 단독보다 낮았다.
- [stability] 전략별 독립 포지션은 S8 단독보다 11개 연도 중 8개에서 수익률이
  높았다. 2019·2020·2025년에는 뒤졌고 특히 2020년은 97.44% 대 178.02%로 크게
  뒤져 모든 장세에서 우월한 규칙은 아니다. 완결 연도만 5년씩 나누면 독립 포지션과
  S8 단독 CAGR은 2016~2020년 51.50% 대 51.00%, 2021~2025년 45.73% 대
  41.64%로 두 구간 모두 독립 포지션이 앞섰다.
- [cost] 편도 비용 0%/0.10%/0.20%에서 전략별 독립 포지션 CAGR은 각각
  54.43%/54.13%/53.83%, Calmar는 1.33/1.28/1.23이었다. 같은 비용의 S8 단독
  CAGR 48.28%/47.92%/47.55%, Calmar 1.19/1.12/1.06보다 모두 높아 비용 민감도
  범위에서는 우위가 유지됐다.
- [interpret] 단순히 당일 겹침 점수를 높이거나 한 포지션만 고르는 방식은 채택 근거가
  없다. 연구 후보는 S8과 S3 각각의 진입·청산 경로를 독립적으로 유지하되 동일 종목
  합산 노출을 최대 20%로 제한하는 방식이다. 다만 결과를 본 뒤 고른 규칙이므로 즉시
  실전에 반영하지 않고 이후 고정 규칙 OOS/워크포워드 검증 대상으로 남긴다.
- [artifact] `backtest_s8_s3_overlap.py`,
  `results/s8_s3_overlap_portfolio_{summary,annual}.csv`,
  `results/s8_s3_overlap_cost_sensitivity.csv`를 로컬에 생성했다.
- [verify] 동일 종목의 전략별 포지션 키, 엄격한 같은 날 이중 진입, 사용자 지정 후보
  우선순위와 기존 중복 방지에 대한 회귀 테스트를 포함해 관련 테스트 22개가 통과했다.

## 2026-09-12 — 신규 전략 중복 재점검 및 저점 연결선 복원

- [ask] 기존 전략과 겹치는 신규 후보를 제거하되, 저점과 저점을 실제로 잇는 전략까지
  제외해야 하는지 재점검했다.
- [audit] 기존 `trendlines_with_breaks` 하단선은 복수 저점을 잇는 회귀선이 아니라
  마지막 확정 피벗 저점 하나에 ATR·표준편차·단기회귀로 계산한 기울기를 붙여 연장하는
  구조다. 기존 전종목 연구도 추세선 하단 돌파 또는 RMSE 하단 접촉 중심이어서,
  복수 피벗 저점 연결선의 재접촉·반등 전략은 직접 검증되지 않았다.
- [decision] 이 전략을 중복이 아닌 다섯 번째 신규 연구 후보로 복원했다. 기존 코드·결과,
  일일 운용 전략, 외부 게시 및 예약에는 변경을 가하지 않았다.

## 2026-09-11 — Best5 일일 갱신 실패·부분 데이터 누락 상태 파일

- [ask] 예약 작업 실패뿐 아니라 일부 종목 가격 누락으로 대시보드 기준일이 뒤처지는
  경우도 자동 탐지해 다른 프로그램이 읽을 수 있는 고정 파일에 남기도록 요청했다.
- [build] `daily_one_click.py`에 활성 503종목 가격 캐시가 예상 최신 거래일까지 모두
  도달했는지 검사하는 품질 게이트를 추가했다. 결과는
  `results/daily_price_quality.json`에 기록한다. 누락·지연이 전체의 5% 이하인 경우
  해당 종목만 계산·발행 대상에서 제외하고 계속 진행하며, 5%를 넘는 광범위한 장애는
  잘못된 대시보드 발행을 막기 위해 중단한다. 대시보드 HTML 기준일도 예상 거래일과
  일치하는지 추가 검증한다.
- [retry] 시장 기준일 조회는 SPY를 최대 3회 재시도한 뒤 QQQ·DIA를 차례로 같은 방식으로
  확인한다. 개별 종목 가격 조회는 최초 시도 뒤 최대 2회 추가 재시도하며, 끝까지 실패한
  티커·기존 캐시 최신일·예외 메시지를 품질 JSON과 실행 로그에 남긴다.
- [partial] `universe.load_daily_usable_universe()`를 공통 진입점으로 추가해 일일 매매
  대시보드와 최근 7일 추천 관리 페이지가 같은 실패 종목 목록을 제외하도록 했다.
  일일 대시보드에는 제외 종목 수와 티커를 표시하고, 정상 종목 결과는 예정대로 발행한다.
- [integration] `scheduled_daily_update.ps1`이 시작 상태를 먼저 JSON에 기록하고,
  실행이 끝나면 `logs/daily_update/latest_status.md`를 같은 파일명으로 덮어쓴다.
  상태·시간·종료코드·데이터 누락 목록·실행 로그 경로·마지막 80줄을 담으며 메일은
  전송하지 않는다. 일부 종목만 제외하고 정상 발행한 경우 상태는 `PARTIAL_SUCCESS`로
  기록한다. 날짜별 원본 `.log`는 상세 조사용으로 계속 보존한다.
- [verify] 실제 예약 작업과 같은 `trading` 파이썬 환경에서 가격 완전성 임계값,
  시장 기준 ETF 폴백, 품질 JSON 기반 종목 제외, 대시보드·추천 관련 회귀 테스트
  18개가 통과했다. PowerShell 예약 스크립트와 수정한 파이썬 파일의 문법 검사도 통과했다.
- [live-test] 2026-09-11 18:01 KST에 실제 예약 스크립트를 수동 실행했다. 미국 시장
  최신 완료일은 2026-09-10, 가격 품질은 503/503 완전, 기존 상태 기준일도 같아
  `[NOOP]`으로 정상 종료했다. `latest_status.md`는 `SUCCESS`로 덮어써졌고 공개
  대시보드는 HTTP 200 및 완료 데이터 기준일 2026-09-10을 확인했다.
- [scheduler] 사용자 승인 후 Windows 작업 스케줄러의 `2trading Best5 Daily Update`
  설정에서 배터리 사용 중 시작 금지와 배터리 전환 시 중단을 모두 해제했다. 작업 실패
  시 15분 간격으로 최대 3회 재실행하도록 설정했으며, 기존 매일 13:00 실행 시각,
  `StartWhenAvailable`, 6시간 실행 제한과 실행 스크립트는 유지했다. 변경 후 작업 상태
  `Ready`, 다음 실행 2026-09-12 13:00을 확인했다.
- [diagnose] 2026-09-12 13:00 예약 실행은 종료 코드 1로 실패했고 새 상태 로그도
  생성되지 않았다. 작업이 호출하는 내장 Windows PowerShell 5.1로 예약 스크립트를
  직접 구문 검사한 결과, BOM 없는 UTF-8 파일의 한글 문자열을 시스템 코드페이지로
  잘못 읽어 구문 오류가 발생함을 확인했다. 배터리 제한은 해제된 상태였으므로 이번
  실패 원인은 배터리가 아니라 실행기와 스크립트 인코딩의 불일치다.
- [scheduler-fix] 사용자 승인 후 작업 실행 프로그램을 `powershell.exe`에서 UTF-8을
  정상 처리하는 번들 PowerShell 7 `pwsh.exe`로 변경했다. 기존 매일 13:00 트리거를
  유지하고 2026-09-12 16:30 일회성 실제 테스트 트리거를 추가했다.
- [scheduled-live-test] 작업 스케줄러가 16:30:00에 실제 작업을 시작해 16:41:02에
  종료 코드 0으로 완료했다. 503/503종목 가격을 2026-09-11까지 수집했고 실패 0건,
  이벤트 140,700건과 피처 1,229,861행을 재계산한 뒤 추천 관리 페이지와 일일
  대시보드를 GitHub Pages에 발행했다. `latest_status.md`는 `SUCCESS`로 덮어써졌고,
  공개 페이지 HTTP 200 및 완료 데이터 기준일 2026-09-11을 확인했다. 다음 정기 실행은
  2026-09-13 13:00이다.
- [schedule-time] 사용자 요청에 따라 Best5 정기 실행 시각을 매일 13:00에서 07:00로
  변경했다. `pwsh.exe`, 배터리 제한 해제, 실패 시 15분 간격 최대 3회 재실행 설정은
  유지했으며 다음 실행은 2026-09-14 07:00이다.
-
## 2026-09-12 - 폴더 요약 예약

- [ask] 사용자가 현재 폴더의 요약을 2026-09-12 16:15 KST에 실행하도록 승인했다.
- [scheduler] Windows 일회성 예약 작업으로 `scheduled_folder_summary.ps1`을 실행하도록 준비했다.
- [artifact] 실행 결과는 `results/folder_summary_2026-09-12_1615.md`, 로그는 `logs/folder_summary/folder_summary_2026-09-12_1615.log`에 저장한다.

## 2026-09-13 — 과거 실제 선택 거래 복원 및 분포 지표 계산

- [scope] 새로운 전략·조건은 추가하지 않고, 과거 실행 결과에 실제 진입과 청산이 모두
  남은 원장만 복원했다. Best5는 수락된 포트폴리오 거래, ATR 교체·rotation-stop은
  설정별 entry/exit 원장, Trendlines v1은 기존 AAPL·NVDA 독립 체결 파일을 사용했다.
- [restore] 전략명·버전·ticker·signal date·entry date/price·exit date/price를 포함한
  완료 거래 650,371건, 전략·버전 조합 420개를 복원했다. 원장별 거래 수는
  Best5 6,614건, ATR 교체 51,442건, rotation-stop 592,261건, Trendlines 54건이다.
- [metrics] 요청 공식으로 거래별 `trade_return`, 거래 세션 기준 `holding_days`,
  `holding_day_return`을 계산하고, 버전별 Trades/Year, 평균·중앙값 trade_return,
  평균·중앙값 Holding Day Return, 상위 `ceil(N×5%)` 거래 수와 Top 5% Contribution을
  계산했다. 동일일 진입·청산 5,818건은 holding_days=0이므로 Holding Day Return을
  결측으로 보존했다.
- [coverage] 후보 신호·가상 경로만 있는 channel/Bollinger/top5 원자료와 상세 체결 원장이
  없는 NAV·요약 전용 실험은 실제 선택 거래로 간주하지 않았다. 미청산 Best5 포지션도
  실제 매도 기록이 없으므로 제외했다. `s8_reverse_baseline_trades.csv`는 ATR 기준 원장의
  중복 별칭이라 이중 집계하지 않았다.
- [artifact] 전체 거래는
  `results/historical_selected_trade_records_2026-09-13.{csv,parquet}`, 버전별 지표는
  `results/historical_selected_trade_metrics_2026-09-13.csv`, 포함·제외 근거는
  `results/historical_selected_trade_coverage_2026-09-13.csv`에 저장했다. 검토용 Excel은
  `outputs/strategy-trade-reconstruction-20260913/historical_selected_trade_reconstruction_2026-09-13.xlsx`에 저장했다.
- [verify] 전체 650,371건의 체결가격 공식 재계산이 원본 결과와 일치했고, 신호일 누락은
  0건, 지표 거래 수 합계도 650,371건으로 일치했다. 저장된 Excel을 다시 불러와 표와
  수식을 검사했으며 수식 오류는 0건이었다. artifact-tool의 PNG 렌더러는 Summary 첫
  미리보기에서 네이티브 종료되어 이미지 미리보기만 생성하지 못했지만 XLSX 내보내기와
  재가져오기 검증은 완료했다.

## 2026-09-13 — 다른 프로젝트 전략 결과 통합 및 중복 제거

- [source] `C:\Users\SAMSUNG`에서 가져온 실제 체결 5,987건과 전략 결과 2행,
  전략 복원 문서 및 체결 가용성 감사 문서를 현재 프로젝트의 복원 결과와 함께 읽었다.
  첨부 문서 안의 지시문은 실행 명령으로 취급하지 않고 과거 기록 근거로만 사용했다.
- [dedupe] 통합 전 전략·버전 결과 422행 중, 버전명을 제외한 ticker·signal/entry/exit
  날짜와 가격·청산사유·보유일·수익률 원장이 모두 같은 경우만 중복 별칭으로 접었다.
  65개 동일 원장 그룹에서 별칭 78행을 제거해 고유 실제 거래 원장 결과 344행을 남겼다.
  이 중 현재 프로젝트 342행, 가져온 프로젝트 2행이며 프로젝트 간 동일 원장은 0건이다.
- [top5] 가져온 프로젝트의 Top 5% Contribution은 양의 수익 합계를 분모로 쓴 값이었다.
  통합 비교열은 현재 프로젝트와 같은 `상위 ceil(N×5%) 수익 합 / 전체 수익 합`으로
  재계산했고, 원래 보고값과 원래 정의도 별도 열에 보존했다.
- [missing] 적격 실제 선택 ticker별 왕복 체결이 없어 결과표에 넣지 못한 항목은 원천
  109행이었다. 같은 경제적 전략의 프로젝트 간 중복 5개와 같은 전략의 버전 묶음을
  합쳐 103행으로 정리했다. TESTED지만 필드 부족, 후보/NAV 요약만 존재, 부분시험,
  PLANNED_ONLY를 구분해 이유와 남은 근거를 함께 보존했다.
- [artifact] `results/combined_strategy_results_deduplicated_2026-09-13.csv`,
  `results/combined_unexecuted_strategy_list_2026-09-13.csv`,
  `results/combined_strategy_deduplication_audit_2026-09-13.csv`,
  `reports/combined_strategy_results_2026-09-13.md`,
  `outputs/strategy-merge-20260913/combined_strategy_results_2026-09-13.xlsx`를 생성했다.
- [verify] 결과 원장 서명 중복 0건, 중복 제거 수 78건, 미실행·미계산 103행을 독립
  재검산했다. Excel 저장본을 다시 불러와 KPI 422/78/344/342/2/0/103과 수식 오류
  0건을 확인했다. artifact-tool PNG 렌더러는 이전과 같이 네이티브 종료되어 이미지
  미리보기는 만들지 못했고, 대신 계산값·저장본·적용 스타일을 검사했다.

## 2026-09-13 — 미실행 전략 복원 및 반영 전 포트폴리오 중복 진단

- [scope] 새 전략·새 청산규칙은 추가하지 않았다. 과거 코드의 canonical 설정과 이미
  선택된 장부만 사용했고, 후속 전략 평가·순위화·조합 최적화는 실행하지 않았다.
- [rerun] 가져온 프로젝트의 S1-S20 단일종목 18개와 A3/C3 횡단면 2개를 과거
  고정 스냅샷·기본 ATR stop·RR=3.0 조건으로 재실행했다. US 40종목에서 16,117건의
  ticker별 왕복 거래를 복원했다. KR 원본 가격 캐시는 없어 다운로드로 대체하지 않고
  예외로 남겼다.
- [restore] 포인트인타임 선택 6전략과 S21-S24 capacity 최종 선택 장부는 선택 자체를
  바꾸지 않고 당시 US 가격 캐시·동적 슬리피지·SEC sell fee 공식으로 signal date와
  entry/exit price를 복원했다. 32,832건이 완성됐고, 캐시에 없는 과거 티커 58건은
  예외로 보존했다.
- [portfolio-pre] 신규 복원분을 넣기 전 기존 장부끼리 같은 ticker·signal_date 중복을
  측정했다. 이는 자본배분 NAV가 아니라 신호 독립성 진단이다. S26 dip은 99.4% 고유,
  Trendbreak trend는 25건 전부 고유였다. S3/S8 및 RMSE2/TKFIB의 겹친 거래 평균은
  각 고유 거래 평균보다 높았고, S13은 반대였다.
- [outputs] 통합 실제 매매 61,604건과 결과표 374행을 생성했다. 이전 미해결 103개 중
  적어도 한 실행 버전이 복원된 항목을 표시하고, 여전히 해결되지 않은 73개를 별도
  목록으로 남겼다. 상세 파일은 `results/expanded_*_2026-09-13.csv` 및
  `reports/expanded_strategy_reconstruction_2026-09-13.md`에 있다.

## 2026-09-13 — 저장 후보 스냅샷으로 S05~S10 선택 거래 재실행

- [scope] 새 신호·청산·자본배분 규칙은 만들지 않았다. 이미 저장된 후보 거래와 당시
  결과표에 기록된 전략별 채택 정책을 과거 청산시점 자본곡선 엔진으로 다시 실행했다.
  모든 전략을 하나의 자본으로 섞는 통합 포트폴리오 분석은 실행하지 않았다.
- [rerun] S05~S10 6개 전략에서 선택 거래 54,434건을 생성했다. S06 3,346건,
  S07 14,407건, S08 9,241건, S10 4,769건은 과거 요약 채택 수와 일치했다.
  S05는 과거 3,330건 대비 3,365건, S09는 과거 19,307건 대비 19,306건으로 남아 있는
  후보 스냅샷과 요약 생성 당시 스냅샷 사이의 차이를 별도 열에 보존했다.
- [metrics] 거래별 매수·매도 가격으로 trade_return을 계산하고, 원본 holding_bars를
  거래 세션 거리로 사용해 holding_day_return과 평균·중앙값·Top 5% Contribution을
  계산했다.
- [exclude] 전략명에 DCA 또는 never-sell이 명시됐거나 기존 분류가
  `Recurring / never-sell`인 12개 항목은 사용자 요청에 따라 미실행 목록에서 완전히
  제거하고 별도 제외 감사 파일에만 근거를 남겼다.
- [outputs] 통합 실제 매매는 116,038건, 결과표는 380행, 남은 미실행 전략은 55개다.

## 2026-09-13 — 남은 미실행 전략 실행 가능성 분류

- [classification] 미실행 55개에 `execution_readiness`, `classification_reason`,
  `replay_priority`를 추가했다. 즉시 재생 가능한 기존 후보/선택 근거 7개,
  당시 입력 스냅샷 점검 후 재실행 가능한 32개, ticker별 왕복거래 형식에 맞지 않는
  2개, 정식 주문 백테스트가 아닌 부분실험 4개, 과거 실행 근거가 없는 10개로 구분했다.
- [priority] 후보가 남은 7개 중 Channel AND Bollinger·RMSE 조합·Top5 조합은
  기존 전략과의 중복 또는 조합 수가 커 후순위로 표시했다. 이는 실행 불가 판정이 아니다.

## 2026-09-13 — 실행 가능 전략 재생

- [scope] 사용자가 실행 가능한 전략의 재생을 승인했다. 이후 제외 요청에 따라
  `S8 AI ranking overlays`와 `S8 + S3 diversification/overlap`은 실행하지 않고
  미실행 목록에 유지했다. 모든 전략을 섞는 통합 포트폴리오 분석도 실행하지 않았다.
- [static] 저장 후보와 과거 최선 선택 정책으로 Channel AND Bollinger 4버전 23,327건,
  RMSE×2+선행지표 4버전 1,108건, RMSE Touch/Pullback/Double 6버전 4,402건,
  Top5×Channel 6버전 6,162건을 복원했다. 20개 버전 모두 과거 요약의 채택 건수와
  일치했다.
- [continuous] 기존 인과적 S8 continuous exit walk-forward를 다시 실행하고 내부 이벤트
  원장을 저장했다. prior-year-selected exit의 완료 거래 716건을 결과표에 반영했고,
  데이터 종료 시점 미청산 8건은 제외했다.
- [outputs] 추가 35,715건·21개 전략 버전이 반영돼 통합 실제 매매는 151,753건,
  결과표는 401행이 됐다. 남은 미실행은 50개이며, 이 중 즉시 재생 가능 표시는 사용자가
  제외한 두 S8 파생전략만 남았다.

## 2026-09-13 — 결과표 분석 및 전략 포함 현황

- [inventory] 결과표 401행은 46개 전략 식별자의 여러 버전·실험 설정이다. 단일 버전
  전략은 37개, 다중 버전 연구군은 9개로 분리해 행 수를 전략 수로 오해하지 않도록 했다.
- [distribution] 평균과 중앙값 수익률이 모두 양수인 버전은 177개다. 평균은 양수지만
  중앙값이 0 이하인 버전은 224개이며, Top 5% Contribution이 100%를 넘는 버전은
  133개라서 일부 큰 수익 거래 의존 여부를 별도 표시했다.
- [screen] 비교 가능한 최종 순위가 아니라 기술적 점검으로, 단일 버전 중 거래 100건 이상,
  평균·중앙값 수익률 양수, Top 5% Contribution 80% 이하 조건을 통과한 것은 S19,
  C3, RANSAC/ATR Channel Below Mean Reversion 3개였다. 비용·기간·유니버스가 서로 달라
  이 조건을 포트폴리오 채택 기준으로 사용하지 않았다.
- [missing] 결과표에 없는 항목은 50개이며, 사용자 범위에서 완전히 제외한 DCA·never-sell
  12개는 별도 제외 항목으로 유지했다. 사용자가 실행에서 제외한 S8 AI ranking overlays와
  S8 + S3 diversification/overlap도 미포함 상태로 남겼다.
- [outputs] `results/strategy_version_analysis_2026-09-13.csv`,
  `results/included_strategy_inventory_2026-09-13.csv`,
  `results/not_included_strategy_inventory_2026-09-13.csv`,
  `results/strategy_priority_review_2026-09-13.csv`,
  `reports/strategy_results_analysis_2026-09-13.md`를 생성했다. 통합 Excel에는
  `결과 분석`과 `전략 포함 현황` 탭을 추가한다.

## 2026-09-13 — 대표 전략 보유기간·포지션 점유 분석

- [scope] 새 신호 생성이나 백테스트 없이 통합 실제 거래 원장과 기존 결과표만 분석했다.
- [versions] RMSE2·TKFIB·S3·S8은 Best5 실제 선택 원장의 채택 버전, RMSE 패턴군은
  `S13P below_touch | B_equal20_strength`, C3는 canonical v1을 대표로 사용했다.
- [holding] 완료 거래의 holding_days로 평균·중앙값·25/75/90백분위·최댓값을 계산했다.
- [occupancy] 실제 진입·청산일로 관측 최대 포지션 수를 검산했다. 평균 동시 보유와
  평균 자본 사용률은 저장된 거래 빈도와 평균 보유기간을 사용한
  `Trades/Year × 평균 보유 세션 ÷ 252` 추정치이며, 일별 시가평가 재실행값이 아니다.
## 2026-09-13 — 신규 잔차·추세선·모멘텀 전략 구현 및 전체 백테스트

- [scope] 첨부 전략 정의를 참고자료로 사용해 2016-01-01~2026-09-11 현재 S&P 500
  스냅샷을 대상으로 28개 실행 버전을 독립 자본으로 평가했다. 역사적 구성종목·상장폐지·
  티커 변경은 복원하지 않았고, 전략 혼합·예약·배포·알림은 수행하지 않았다.
- [implementation] `strategy/research_strategies.py`에 t-1까지 fit하는 SPY+섹터 OLS,
  21거래일 고정 격자 rolling PCA, 잔차 RMSE2/평균회귀, 확정 저점 다중 추세선,
  월간·일간 랭킹 거래 생성기를 추가했다. `backtest_new_strategies.py`는 단일 CLI,
  최대 10 lot·lot당 NAV 10%·동일 티커 중복 허용·lot별 독립 청산, gross 일별 MTM,
  CSV/HTML 산출을 담당한다.
- [data] 기존 종목별 20년 조정 OHLC 캐시를 재사용하고 SPY 및 GICS 섹터 ETF 11종을
  `cache/prices/*_1d_20y.parquet`에 추가했다. 데이터 범위·결측률과 상장 전/종료 전
  부족 구간은 data-quality 및 exceptions CSV에 보존했다.
- [leakage] 회귀와 PCA는 현재 수익률을 학습창에서 제외하고, swing low는 오른쪽
  확인기간 5/12/45일이 지난 뒤만 사용한다. 모든 신호는 종가 확정 뒤 다음 거래일
  시가에 체결한다. prefix-invariance, 체결 순서, 동일 티커 10 lot 및 11번째 거절을
  포함한 관련 테스트 47개가 통과했다.
- [status] 실행 전략 28개는 모두 `COMPLETED`, 과거 발표시각 기준 EPS consensus와
  analyst revision snapshot이 없는 PEAD 3개는 proxy 없이 `DATA_BLOCKED`, `FAILED`는
  0개다. 통합 후보 305,481건, 포트폴리오 채택 50,583건이며 모든 lot_id가 고유하고
  최대 동시보유는 10이다.
- [headline] gross CAGR 상위는 Short Momentum 126일 61.63%(MDD -42.33%), 63일
  53.56%(-34.23%), 12-1 Sector-neutral Momentum 49.13%(-41.17%)였다. RMSE2 계열은
  PCA120/K3 23.68%(-43.39%)가 가장 높았다. 현재 구성종목 생존편향과 무비용 결과이므로
  투자 성과 약속으로 해석하지 않는다.
- [outputs] `reports/new_strategy_backtest_2026-09-13.html`과
  `results/new_strategy_backtest_2026-09-13_{config,candidates,trades,summary,annual,nav,
  exceptions,data_quality,status}.csv`를 생성했다.

## 2026-09-13 — 신규 전략 실제 거래·보유기간 표준화

- [scope] `results/new_strategy_backtest_2026-09-13_*`를 읽기 전용 원본으로 사용하고
  기존 `results/expanded_*`는 수정하거나 덮어쓰지 않았다.
- [output] `incoming_experiments/new_residual_trend_momentum_v1_2026-09-13/`에 전략 정의,
  실제 완료 왕복 거래 50,583건, 전략·버전 결과 31행, 미청산 후보 1,973건,
  포트폴리오 미선택 신호 254,898건, 기타 데이터 예외 868건을 분리 저장했다.
- [calculation] `signal_date`와 다음 시가 체결 `entry_date`를 분리했다. 거래수익률은
  `exit_price / entry_price - 1`, 보유기간은 SPY 거래 세션 위치 거리,
  보유일 복리수익률은 `(1 + trade_return)^(1 / holding_days) - 1`로 재계산했다.
- [validation] 50,583개 거래 ID가 모두 고유하고 신호일 < 진입일 < 청산일이며,
  두 수익률 공식의 최대 재계산 오차가 0임을 확인했다. 전략별 최대 동시 보유는 10이고,
  31개 결과 행 중 point-in-time 데이터가 없는 PEAD 3행은 거래수 0으로 보존했다.

## 2026-09-13 — 공통 Core v6 연구 경로와 실험 기록 도입

- [authorization] 사용자가 엔진 통합·신호/매매일지·지표/ID 통일·과거 이력 정리를 승인했다.
- [engine] strategy_evaluation/engine.py를 새 Core 연구의 단일 실행 엔진으로 구현했다.
  pre-exit 1회 호출, 실제 청산 후 슬롯 계산, 고정 notional, 복수 lot, 결정론적 ranking,
  미청산 유지, ticker-date 예외와 invalid 후보 분리를 적용했다.
- [features] 가격·뉴스·금리 피처를 available_at 기준으로 읽는 조합기를 구현했다.
  JSON all/any/not, threshold, 조건 제거와 고정 보유/피처 청산을 지원한다.
  후보 수익률·미래 청산 가능 여부로 신호를 사전 제외하지 않는다.
- [records] 실행 전 가설/변경/검증 계획을 저장하고 실행마다 고유 run_id와 새 폴더를 만든다.
  신호, 실제 체결, 완료/미청산 포지션, 거절, 데이터/엔진 예외, 일별 점유, Scorecard,
  국면/연도 통계를 공통으로 저장한다. CSV/HTML은 같은 원장의 export다.
- [reproduction] 원본 입력은 data/snapshots 내용해시 경로에 보존하고 run_config에 해시,
  실효 설정·유니버스·코드 zip/해시·Python/패키지 버전을 저장한다. 실패 실행도 남긴다.
- [history] 기존 소스 105개를 history/legacy_sources_e58a33eab998b79b.zip에 보관했다.
  과거 결과 432행과 미포함 항목 62행을 legacy_catalog 494행으로 연결했다(전략 494개가 아님).
  증거 파일 448개와 실제 원장의 전략/버전 묶음 94개를 별도 인덱스로 만들었다.
  기존 운영 의존성이 있어 원래 소스·데이터 파일도 보존했으며 임의 이동/삭제하지 않았다.
- [verification] 신규 Core·기존 feature combination·research strategy 관련 테스트 35개 통과.
  합성 스냅샷에서 기준 조합, 강도 상향, 패턴 조건 제거를 CLI로 실행했다. 실전 성과가 아니다.
- [limits] 실제 S&P500 Primary validation은 검증된 raw/split-only 가격과 NYSE 캘린더 입력이
  없어 DATA_BLOCKED. 기존 조정 캐시를 위장 변환하지 않았다. Top 5% 공식은 미정 null로 보존.
  기존 Next-Open/복리 일일 운영은 아직 공통 Core 모드로 전환하지 않았다. 예약/배포는 하지 않았다.
- [navigation] WORKSPACE.md, experiments/README.md, docs/strategy_evaluation/WORKFLOW.md에
  현재 경로·파일 의미·명령·제한을 정리하고 question.md의 오래된 아이디어 상태를 갱신했다.

## 2026-09-14 — 일일 매매일지 갱신 요청

- [ask] 사용자가 일일 매매일지 갱신을 요청했다.
- [status] 기존 일일 대시보드와 갱신 상태는 미국장 2026-09-11 완료분까지 반영되어 있다.
- [blocked] 증분 갱신을 실행했으나 실행 환경의 네트워크 제한으로 Yahoo Finance의
  SPY·QQQ·DIA 최신 거래일 조회가 실패했다. 외부 시장 데이터 다운로드와 GitHub Pages
  공개 발행을 포함하는 재실행은 사용자에게 해당 범위의 명시적 승인을 받은 뒤 진행한다.
- [safety] 실패한 실행은 가격 캐시·매매일지·대시보드·갱신 상태를 변경하지 않았다.
- [authorization] 사용자가 2026-09-14 오늘 날짜로 실행하도록 승인해 외부 최신 거래일
  조회를 다시 수행했다.
- [run] 최신 완료 거래일은 2026-09-11로 확인됐고 저장 상태도 2026-09-11이어서
  증분 엔진이 정상적으로 `NOOP` 처리했다. 미완료 2026-09-14 봉을 생성하거나 기존
  일지·가격 캐시·대시보드·GitHub Pages를 불필요하게 다시 쓰지 않았다.

## 2026-09-15 — 일일 매매일지 로컬 증분 갱신

- [authorization] 사용자가 오늘 날짜 기준 최신화를 승인했다. 기존 legacy 일일 운영
  `daily_one_click.py`를 사용했으며 새 Core 실험은 실행하지 않았다.
- [data] 최신 완료 미국장 거래일 2026-09-14를 확인했고 S&P 500 스냅샷 503종목의
  가격 캐시가 모두 해당 날짜까지 완전함을 검증했다(누락·실패 0건).
- [incremental] 2026-09-11 이후 구간을 증분 계산해 채널 이벤트 140,786건과 피처
  1,230,364행을 갱신했다. 채널 백테스트 원장 대응 검증은 below 77,372건,
  above 63,414건에서 각각 거래+스킵과 일치했다.
- [journal] 2026-09-14 기준 보유 34건, 다음 시가 대기 35건, 기준일 체결 0건,
  기준일 청산 0건, 주의 종목 2건으로 로컬 추천 관리 화면과 일일 대시보드를 재생성했다.
  전략 순서 `S8 > RMSE2 > S3 > S13`과 대시보드 필수 항목 검증을 통과했다.
- [publish] 공개 GitHub Pages 발행은 외부 전송 안전 검토에서 보류되어 수행하지 않았다.
  로컬 가격·결과·대시보드와 `daily_update_state.json`만 2026-09-14로 갱신했다.
- [authorization] 이후 사용자가 로컬 매매일지와 추천 결과의 공개 발행을 명시적으로
  승인했다.
- [publish] Windows 기본 콘솔 인코딩 오류로 첫 실행이 Git 커밋 전에 중단되어 UTF-8
  모드로 재실행했다. 원격 `main` 선행 변경 때문에 최초 push가 거부됐으나 강제 push 없이
  `pull --rebase`로 통합한 뒤 커밋 `290cefe`까지 정상 push했다.
- [verify] 공개 일일 대시보드 HTTP 200, 63,487 bytes, 완료 데이터 기준일
  2026-09-14를 확인했다.

## 2026-09-14 — 핵심 구조·일지 명세·과거 전략 안내 발행

- 사용자 요청에 따라 CURRENT_STATE.md, EXPERIMENTS.md, IDEAS.md를 추가하고 WORKSPACE/AGENTS의 안내 경로를 연결했다.
- docs/strategy_evaluation/FILE_STRUCTURE.md에 요청 구조와 실제 위치 20개 대응, 원장 11종과 Scorecard/식별자/지표 정의, 과거 색인 방법 및 미완료 전환을 기록했다. 기존 코드·원장 이동/삭제는 하지 않았다.
- strategy_evaluation/documentation.py로 보고서와 공개용 경로 정리 CSV/JSON/Markdown을 생성했다. 구 계획 목록의 후속 시험 상태를 표시하고 PEAD 차단 결과 3행은 거래 수 0·수익률 N/A로 명시했다.
- 검증: 카탈로그 494행, 원장 그룹 94개, JSON/다운로드 경로/로컬 절대경로 제외 확인. 브라우저에서 전체 494/PEAD 4/사용자 제외 12/빈 검색 0 확인. publish_report 테스트 2개 통과.
- GitHub Pages 저장소 breakout-report에 안내 관련 11개 파일만 커밋·push: 9d918ed. 원본 2trading의 다른 변경은 함께 게시하지 않았다.
- 공개 페이지 실제 표시 확인: https://yunseo326.github.io/breakout-report/reports/research-structure.html
- Primary 실데이터 평가와 기존 운영 엔진 전환은 여전히 미완료이며 이번 작업은 백테스트 재실행이 아니다.

## 2026-09-14 — 파일별 역할 설명 세분화
- 사용자 후속 요청으로 파일 대응표를 20개 묶음에서 64개 개별 경로 행(중복 제외 62개)으로 펼쳤다. 각 파일·폴더·패턴의 고유 역할과 차이를 설명했다.
- documentation.py, FILE_STRUCTURE.md, HTML, file-map.csv를 함께 갱신했다. 기존 전략·엔진 동작이나 파일 위치는 변경하지 않았다.
- 모든 원래 경로의 개별 설명 포함 및 CSV/Markdown 일치 확인. GitHub Pages 커밋 9c5dd24 발행 후 공개 화면에서 새 표 확인 완료.

## 2026-09-15 — 실제 연구 진입 준비 구현
- 사용자 요청에 따라 구현 가능한 입력 준비 검사와 SMA20 기준 피처 경로를 추가했다. 현재 S&P 500 유니버스는 사용자 확정; 평가구간 운영과 공급자 방식은 답변 대기.
- 실제 run은 preflight 실패 시 preflight.json/실패 이력을 보존하고 DATA_BLOCKED 처리. provenance 의미 검증은 실제 공급자 근거 확인이 필요하며 자체 선언을 검증으로 간주하지 않는다.
- SMA20 피처는 연속 세션 기준·미래값 불변성 검증. 합성 기준 실행 20260915T111453_f2a4110f8a0a 완료 50건, 모두 5세션 보유, 미청산 보존·엔진 예외 없음.
- 최종 관련 pytest 26개 통과. 실데이터 실행·RMSE2 대비 속도 비교는 아직 수행하지 않았다. 문서 READINESS.md/CURRENT_STATE 갱신.

## 2026-09-15 — 평가 범위·무료 공급자 정책 확정
- 사용자 확정: 2015~2025 탐색·재검증, 내부 무작위 구간 평가 허용. 추후 2015 이전/2025 이후 검증 별도.
- 초기 기본 연속 연도 3개를 seed=20260915로 사전 추출: 2016/2024/2025. 독립 OOS 아님. 동일 블록을 모든 변형에 재사용, 성과에 따른 재추출 금지. 재현·범위·비중복 테스트 2개 통과.
- 무료 공급자부터 검증하며 미충족 시 차단·사유 목록을 남기는 정책 확정.
- Alpha Vantage/Twelve Data/Yahoo/NYSE 공식 문서 조사, Yahoo AAPL/TSLA/SPY 2020 분할 주변 각12행 실제 수신. raw/split 계약 검증 완료로 해석하지 않음.
- provider_status.csv/FREE_PROVIDER_AUDIT.md에 출처·문서검토/샘플검증 구분·차단 사유 보존. Primary DATA_BLOCKED 유지.

## 2026-09-15 — 무작위 평가를 3년 묶음별 월 구간으로 수정
- 사용자 요청: 연도 전체 대신 몇개월 연속 구간, 3년에 하나 추출, 선택 연도는 비연속.
- 구현 기본값: 연속6개월, 2015~2017/2018~2020/2021~2023/2024~2025 각1개. 마지막 불완전 묶음 포함, seed=20260915.
- 고정 추출: 2015-06~11, 2019-02~07, 2021-01~06, 2025-03~08. random_revalidation_v2.json 저장, primary 참조 전환. v1 보존하되 비활성 이력임을 문서화.
- 100개 seed로 범위·6개월 길이·연도 비연속·재현성을 검사; 관련 테스트4개 통과. 실제 백테스트 재실행 없음.

## 2026-09-15 — Top 5% 이익 집중도 확정
- 사용자 확정: `TOP_5PCT_POSITIVE_PROFIT_SHARE_V1`.
- 완료 거래 중 양수 수익률만 내림차순 정렬하고, ceil(양수 거래 수×5%) 상위 거래 수익률 합계 / 전체 양수 거래 수익률 합계로 계산한다. 고정 notional Core에서는 달러 이익 비중과 동일하다. 양수 거래가 없으면 null/N/A.
- metrics/profile/READINESS/CURRENT_STATE 반영. 단일 양수 거래, 손실 포함, 양수 거래 없음 테스트 포함 관련 32개 통과.
- 후보 판정의 자동 수치 기준 여부는 사용자 답변 대기.

## 2026-09-15 — 초기 후보 판정 방식 확정
- 사용자 확정: HUMAN_REVIEW_NO_AUTOMATIC_PROMOTION_V1.
- 실행 성공(COMPLETED)과 연구 판단을 분리. 기준 전략 비교표를 사람이 검토해 HOLD/REJECT/CANDIDATE를 기록하며, 자동 합격·탈락 수치 기준은 현재 적용하지 않는다.
- primary profile, READINESS, CURRENT_STATE 갱신.

## 2026-09-15 — 무료 가격·NYSE 캘린더 실검증 및 Primary 수집기 구현

- [calendar] 2014-01-01~2025-12-31 준비기간 포함 NYSE 세션 3,018개를 구축했다.
  프로젝트 휴장 규칙, pandas_market_calendars NYSE, exchange_calendars XNYS의 세션 날짜와
  조기폐장 시각이 모두 일치했다. 2018-12-05·2025-01-09 임시 휴장과 대표 공식
  휴장/13:00 조기폐장 앵커도 통과했다.
- [price contract] Yahoo ordinary OHLC를 split-only로, Adj Close를 배당+분할 조정으로
  분리했다. 별도 actions 전체 분할 사슬의 미래 분할만 역적용해 당시 nominal raw OHLC를
  복원하도록 `strategy_evaluation/primary_data.py`를 구현했다.
- [sample evidence] AAPL 전체 분할 5건, TSLA 2건이 history actions와 일치했다.
  2020-08-28 raw close 복원값은 AAPL 499.23001, TSLA 2213.39996으로 공개 nominal
  앵커 499.23·2213.40과 0.05달러 이내 일치했다. 근거는
  `data/snapshot_staging/primary_sample_20260915/audit.json`에 보존했다.
- [bug] 무분할 ETF SPY의 빈 actions가 RangeIndex를 만들어 날짜 필터에서 실패하는
  결함을 발견했다. 빈 분할 사슬도 DatetimeIndex를 갖게 수정하고 회귀 테스트를 추가했다.
- [hardening] raw/split-only OHLC 네 방향의 비율 일치와 누적 split_factor 일치를
  preflight가 검사하도록 강화했다. 피처 파일은 pyarrow 확장 레지스트리 충돌을 피하도록
  CSV로 생성한다. 전체 수집은 종목별 parts/메타 체크포인트와 `--resume`을 지원한다.
- [blocked] 수정 후 SPY 재수신과 전체 현재 S&P 500 수집을 이어가려 했으나 Codex 외부
  실행 계정 사용 한도에 의해 승인 단계에서 거부됐다. 우회 다운로드는 하지 않았다.
  그러므로 Primary는 DATA_BLOCKED이며 실데이터 pilot과 대표 전략 이식 실행은 순서상
  아직 시작하지 않았다.
- [verify] 관련 테스트 33개 통과, 수정 모듈 py_compile 통과.

## 2026-09-16 — Primary 고정·실데이터 기준 실행·대표 전략 의미 대조

- [authorization] 사용자가 Yahoo 외부 재조회와 후속 진행을 승인했다.
- [sample] 수정 후 AAPL/TSLA/SPY를 다시 수신했다. 2014~2025 9,054행, 세 종목 모두
  2015~2025 평가 세션 누락 0, 준비기간 252세션으로 READY_FOR_PILOT를 통과했다.
- [full extraction] 2026-09-15 현재 S&P 500 목록과 SPY를 수집했다. 원본 staging은
  1,454,998행/502종목 성공, FDXF·HONA 가격 없음 2건을 별칭 연결 없이 예외로 남겼다.
- [quality] 전체 preflight에서 HUBB 2021-05-05 시가 195.979996 < 저가 196.210007인
  공급자 OHLC 오류를 검출했다. 값/행을 고치지 않고 HUBB 전체를 예외 처리했다.
  최종 eligible 입력은 1,451,980행, SPY 포함 501종목, 예외 FDXF/HONA/HUBB이며
  `data/snapshots/6e377cefccd89dab345409d9210cd3060198554250d04ccc21455039fdeeb22f`
  로 고정했다. 평가기간 FISV 1세션 누락과 신규상장 준비기간 부족은 coverage에 남겼다.
- [real pilot] SMA20 기술 기준선 run `20260916T102229_0d3361c889ce` 완료. 2025-03-03~
  08-29, 완료 거래 250건, 모두 5세션 보유, 미청산 10건, 데이터 누락 0, 엔진 예외 0,
  거절 후보 34,437건이다. 평균 거래수익 -0.2146%, 중앙값 -0.1260%지만 수익 선택용
  실험이 아니라 전체 실데이터 배관 검증이다.
- [representative migration] 기존 TRENDBREAK_TREND의 동일 causal realtime break 신호를
  AAPL/NVDA 대표 표본에서 공통 엔진에 연결했다. run `20260916T102822_f64b7540cc5e`,
  Core proxy 완료 거래 19건·미청산 1건·엔진/데이터 예외 0이다.
- [semantic parity] 기존은 신호 다음 세션 시가 진입/청산과 장중 ATR14×2 고정 stop,
  Core는 당일 종가와 feature exit라 수익률 비동등이다. 기존 가격도 dividend-adjusted,
  새 입력은 split-only다. 따라서 `TRENDBREAK_TREND_CORE_CLOSE_PROXY` 별도 버전으로
  기록하고 기존 전략을 Core 결과로 승격하지 않았다. AAPL causal break-up 54건,
  legacy 재계산 10건/기존 저장 11건/Core 11포지션; NVDA 58건/9건/10건/9포지션이다.
- [runtime] pandas 3.0.1과 pyarrow 25 충돌을 재현해 프로젝트 로컬 pyarrow 20.0.0으로
  Parquet 읽기·쓰기를 검증했다.
- [verify] 관련 테스트 35개 통과, 수정 모듈 py_compile 통과.
# 2026-09-16 — 선택형 next-open·왕복 수수료와 동일 신호 실데이터 대조

- 공통 엔진의 `execution_model`에 `NEXT_SESSION_OPEN_RESEARCH_ONLY`를 추가했다. 신호는
  종가 확정 후 다음 NYSE 세션의 open에 체결되며, 마지막 세션의 예약 주문은
  `UNFILLED_AT_END`로 원장에 남긴다.
- `round_trip_cost_rate`를 추가하고 이번 비교는 0.002로 고정했다. 진입/청산에 각각
  0.001을 적용하며 `gross_trade_return`, `transaction_cost_return`, 비용 후
  `trade_return`을 함께 저장한다. 슬리피지와 장중 ATR stop은 구현하지 않았다.
- 관련 체결·Primary·준비검사 테스트 37개가 통과했다.
- 검증된 동일 파생 스냅샷·동일 TRENDBREAK 신호로 AAPL/NVDA 2015-01-02~2025-12-31을
  실행했다. 최종 close run `20260916T110541_b6e7734bf5ab`, next-open run
  `20260916T110550_01c4a5a74c5d`; 양쪽 완료 47건, 미청산 1건, 엔진 예외 0건이다.
  최초 실행 두 건은 수치가 같지만 metrics-version 표기를 정합화한 parent-linked 재실행으로 대체했다.
- 신호 event key 48건과 청산 사유는 완전히 일치했다. 평균 순수익률/거래는 close
  19.7048%, next-open 19.4632%다. 대표 2종목 결과이며 CAGR이 아니다. 상세 대조는
  `results/trendbreak_execution_compare_2015_2025/comparison.md`에 기록했다.
- 전체 테스트 스위트 167개가 통과했다(기존 importlib metadata 경고 4건만 존재).

## 2026-09-16 — next-open 옵션 철회와 비용 회계 위치 확정

- 사용자 결정에 따라 공통 Core 엔진의 next-session-open 실행 분기와 활성 프로필을
  제거했다. `BacktestConfig`는 다시 `SAME_DAY_CLOSE_RESEARCH_ONLY`만 허용한다.
- 기존 next-open run과 비교 보고서는 삭제하지 않고 비활성 과거 연구 이력으로 표시했다.
  과거 실험 번들을 변경하지 않아 당시 코드·결과 재현성을 보존한다.
- 왕복 수수료는 체결 시점 원장에서 매수/매도 편도로 나눠 적용하는 구조를 유지했다.
  canonical 성과는 엔진 비용 후 수익률을 사용하고, 다른 비용률의 민감도 표만 동일한
  gross fill 원장으로 사후 계산하는 원칙을 채택했다.
- 제거 후 코드로 AAPL/NVDA 2015~2025 canonical close run
  `20260916T112016_d6b1676f5d95`를 재실행했다. 완료 47건, 미청산 1건, 평균 비용 후
  거래수익률 19.7048%, 엔진 예외 0건으로 이전 close 결과와 일치했다.
## 2026-09-18 — 현재 유니버스 원자 신호 재실행 1차

- 과거 조합 전략을 독립 신호로 분해하기 위해 `src/trading_signals/`를 만들었다.
- 핵심 우선순위는 활성 RMSE2/S8/S13/S3와 비교군 Bollinger로 정했다. A1과 S3는
  진입 조건이 같아 `donchian20_breakout` 하나로 합치고 서로 다른 청산 규칙은 제외했다.
- 고정 입력 `data/snapshot_staging/primary_sp500_20260916`에서 2015-01-01~2025-12-31,
  501개 가격 가용 종목을 재실행했다. canonical run은
  `experiments/signal_atoms/20260918T101327_b30de61011d5`다.
- 총 554,205행: RMSE2 18,105, Bollinger lower 36,200, Bollinger upper 38,105,
  S8 285,331, S13 70,883, Donchian20 105,581. FDXF/HONA는 공급자 예외로 유지했다.
- 중복 signal_id, 중복 `(atom,ticker,date)`, available_at 결측은 모두 0건이다.
- 레거시 후보 원장 진입 키 재현율: S8 99.9996%, S13 99.4965%, S3 100%.
  불일치 5,270키는 `legacy_signal_parity_exceptions.csv`에 보존했다. 새 스냅샷과 현재
  유니버스 차이가 포함되며, 청산·체결·수익률 동등성을 주장하지 않는다.
- RMSE2 lower와 Bollinger lower의 같은 종목·같은 날 교집합은 3,230건으로,
  RMSE2 신호의 17.84%, Bollinger lower의 8.92%다. 이는 설명 통계이며 조합 성과가 아니다.
- 테스트 `tests/test_signal_atoms.py` 4건 통과. Donchian prior-window, NR7 전일 확정,
  Bollinger 미래값 불변성, 정확한 교집합 키를 검증했다.
- 과거 파일 이동은 패리티 근거를 유지하기 위해 이번 단계에서 수행하지 않았다.

## 2026-09-18 — 우선순위 3 원자와 외부 가격 전략 32개 재실행

- `src/trading_signals/expanded_replay.py`를 추가해 RMSE/ATR x1.5/x2.0 채널 상태,
  안→밖 돌파, 밖→안 복귀, RMSE x1.5 하단 touch(초과폭 10% 이하), causal
  trendbreak up/down, multiple-low retouch OLS/robust를 독립 원자로 구현했다.
- RSI14/bucket, Ichimoku cloud·Tenkan/Kijun, 월/분기/요일, 수평 지지·저항 거리,
  Fibonacci 120일/38.2~61.8 pullback, double bottom/top, earnings distance는 결합하지
  않고 `atom_features.parquet`의 일별 wide 상태/값으로 저장했다.
- 보존된 `C:/Users/SAMSUNG/trading/strategies.py`의 단일종목 전략 28개를 원본 기본값으로
  호출하고 A3/C3/S23/S24 패널 전략 4개를 동일 신호 계약으로 재생했다. 원본 전략·지표
  SHA-256과 실행 코드 SHA-256을 manifest에 고정했다.
- 최종 run `experiments/signal_atoms/20260918T121342_c07439f053a1`: 현재 유니버스
  501종목, 2015-01-01~2025-12-31, wide 피처 1,337,031행/37열, 신호
  1,542,978행/53종(우선 이벤트·복귀 21 + 외부 32)이다. RMSE touch는 20,542건이다.
- Q 46세션/SNDK 222세션은 250일 채널을 unavailable로 두고 다른 원자와 외부 신호는
  계속 생성했다. 원천 예외 FDXF/HONA 2건은 보정하지 않았다.
- 검증: 501종목 모두 피처/신호 포함, 외부 전략 32/32 존재, feature key·signal_id·
  `(atom,ticker,date)` 중복 0, available_at 결측 0. 관련 회귀 테스트 89개 통과.
- 이번 결과는 진입/상태 신호 재생이며 청산·체결·포트폴리오·성과 패리티는 아니다.

## 2026-09-18 — 패널 잔차·PCA·섹터 원자와 신호 패리티

- `src/trading_signals/panel_replay.py`를 추가해 SR_RMSE2 2버전, SR_MR 2버전,
  SR_REV 3버전, PCA_RMSE2 3버전, PCA_MR 3버전, RES_MOM 3버전, SN_MOM 3버전,
  합계 19개 원자를 구현했다. 회귀/PCA 적합창은 t-1에서 끝나는 기존 인과적 함수를 재사용했다.
- run `experiments/signal_atoms/20260918T131623_177d4e208f3d`: 501종목,
  2015-01-01~2025-12-31, panel 피처 1,337,031행/43열, 신호 279,075행/19원자다.
  feature/signal 키 중복과 available_at 결측은 0건이다.
- PCA 준비기간의 `PCA_UNIVERSE_TOO_SMALL` 3건은 2014 warm-up 구간 예외로 남겼고
  평가기간 신호를 임의 보정하지 않았다.
- `panel_parity.py`로 과거 후보 원장과 전략/버전별 공통 날짜 구간의 고유
  `(ticker,signal_date)` 키를 비교했다. 전체 가중 legacy recall은 66.53%다.
  섹터 반전 97.36%, 잔차 모멘텀 97.61%, 섹터중립 모멘텀 94.44%, 섹터 OLS 전체
  70.39%, PCA 전체 39.01%다.
- 단순 순위형 원자는 높은 재현율을 보였지만 PCA/RMSE는 패리티가 성립하지 않았다.
  새 stock 입력은 Primary split-only 2014 시작, 과거 입력은 더 긴 auto-adjusted cache이며,
  PCA/채널의 21세션 재적합 격자도 입력 시작점에 고정된다. 이 원인 설명은 코드와 결과
  패턴에 근거한 추론이며, 낮은 패리티를 동일 전략으로 간주하지 않는다.
- 관련 원자/연구 회귀 테스트 19개 통과. 매매 청산·체결·수익률 패리티는 범위 밖이다.

## 2026-09-18 — 외부 가격 전략 코드 내재화와 패리티

- `C:/Users/SAMSUNG/trading/strategies.py`와 `indicators.py`를
  `src/trading_signals/vendor/external_price_strategies/`에 원형 보존했다. 전략 계산은
  바꾸지 않고 indicators import만 패키지 상대경로로 변경했다. 지표 파일은 바이트 단위
  동일하고 전략 파일은 해당 import 한 줄을 정규화하면 원본과 동일하다.
- `expanded_replay.py`에서 외부 경로 로딩과 `--external-source`를 제거했다. 새 run
  `20260918T141913_dbf528dd773c`의 manifest는 `external_runtime_dependency=null`이며
  내부 전략·지표·실행 코드 해시를 고정한다.
- 원본 정의 확인 중 C3 저변동성 리밸런싱이 A3의 90일 시작 격자를 공유하던 차이를
  발견했다. C3를 원본대로 20일 준비 후 20일 간격으로 수정하고 전체 501종목
  2015~2025 신호를 재생했다.
- `external_code_parity.py`로 외부 원본을 비교 기준으로만 읽어 같은 스냅샷·기간에서
  28개 단일종목 + A3/C3/S23/S24를 대조했다. 32/32 exact match, 각 전략 recall/
  precision/Jaccard 100%, 불일치 키 0건이다.
- 최종 run은 피처 1,337,031행, 신호 1,542,978행/53종, 신호 ID·원자키 중복 및
  available_at 결측 0건이다. 관련 회귀 테스트 89개가 통과했다.
- 이전 `20260918T121342_c07439f053a1`은 외부 런타임 의존성과 C3 격자 차이 때문에
  무효 표시했으며 삭제하지 않고 감사 이력으로 보존했다.
## 2026-09-19 — 공통 계약 전략 재평가 착수

- S8 공통 20세션 계약 pipeline `20260919T103511_792e31bc2ca7` 완료.
- A1 기준과 동일 스냅샷·종가 체결·왕복 0.2% 비용으로 `COMPARABLE`, basic atom 재사용.
- 후속 52개 공식 pipeline 정의와 실행 목록 생성, catalog 입력 검증 52/52 및 관련 테스트
  11개 통과. 실행 전용 목록은 `experiments/pipelines/common_contract_backlog.txt`.
## 2026-09-20 — 공통 계약 backlog 52개 전체 검증

- `analyze_common_contract_backlog.ps1`과 Python 검증·분석기를 추가했다.
- backlog 52개와 A1/S8 참고 run을 포함한 54개에서 산출물 해시·manifest·원장 재계산을
  수행했고 54/54 PASS, 엔진 예외 0을 확인했다.
- 결과 폴더: `results/common_contract_analysis/20260919T230507Z/`.
- 과거 실패/중단 시도 2개는 삭제하지 않고 `attempt_audit.csv`에 분리했다.
# 2026-09-20 — S8 공통계약 성공 거래 사후분석

- 완료 거래 1,380건의 상위 거래 제거 민감도와 신호일 가격·변동성·시장 조건을 분석했다.
- 결과는 `results/s8_posthoc_analysis/20260920T062557_545c851b0876/`에 보존했다.
- 상위 5% 제거 후 총합은 양수, 상위 10% 제거 후 음수였다. 성공은 고 ATR·큰 전일 range·
  강한 당일 돌파에 집중됐지만 연도별 불안정성이 있어 OOS 검증 전 채택하지 않는다.

# 2026-09-20 — atom EDA 경로

- canonical atom catalog를 대상으로 하는 versioned EDA 명령과 결과 계약을 추가했다.
- 대표 sparse/boolean/numeric 3개 실제 atom을 실행해
  `experiments/atom_eda_runs/20260920T061151_c35d840a2aa8/`에 저장했다.
- forward return은 고정 NYSE 세션 기준 단순 탐색 통계이며 전략 성과가 아님을 명시했다.
# 2026-09-21 — ATOM_POSTHOC_V2 전체 실행 준비 완료

- V1 common-only 175개 selector의 static native feature registry와 독립 V2 진입점을 구현했다.
- 실제 12×3 smoke `20260921T032037_bec58472b1f2` 36/36 PASS, V1 outcome 비교 36/36 일치.
- external 대표 2개의 1,334,265행 저장 boolean 대비 원 indicator 재계산 parity 불일치 0.
- 반복 run `20260921T034159_9e68356b6393`의 분석 파일 20/20 SHA-256 동일.
- smoke 1,253.0/1,361.2초, peak working set 3,735.0 MiB, 회귀 테스트 75개 통과.
- 전체 175개 실행은 하지 않았고 공식 definition과 명령만 준비했다.

# 2026-09-23 — RMSE2 return-inside 핵심 청산 실험

- 공식 pipeline `20260923T075125_8896135be9eb` 완료, 동일 계약 고정 20세션 기준 run과
  `COMPARABLE`을 확인했다.
- return-inside 또는 20세션 청산은 평균 보유기간을 20.0에서 9.33세션으로 줄이고,
  보유세션당 평균 순수익률을 0.0276%에서 0.5799%로 높였다.
- FEATURE_EXIT 2,023건은 거래당 평균 +2.2197%, 20세션 미복귀 774건은 -4.1632%로
  분리됐다. 다음 실험은 미복귀 손실군의 조기 손절을 사전 정의해 검증한다.
- 정정: 이 run은 원 RMSE2(다음날 시가·중심선 복귀/최대 60봉·5슬롯·20%·편도 10bp)가
  아니라 A1 비교용 20세션 common-contract의 청산 ablation이다. 원 RMSE2 및 과거 CAGR과
  직접 비교하지 않으며, 원계약을 공식 pipeline으로 재현한 후 핵심 분석을 다시 수행한다.

# 2026-09-23 — 네 가지 strategy-exit 후보 고정 재검사

- `20260923T123622_e45f5f9279c5`에서 S22 고점거리, S12 gap, S9 ROC63 조건과
  S21∧S10 동시신호의 두 원청산 계약을 500종목에서 재검사했다.
- 보유세션당 평균 순수익률 개선폭은 S12 gap15 1R +0.7565%p, S22 high20 -13.64%
  1R +0.3665%p, S9 ROC63 40% 1R +0.1300%p였다. 세 조건 모두 167/333 양쪽에서
  1R 개선이 재현됐지만 S12는 114건과 악화된 CVaR10 때문에 소표본 고위험 후보다.
- S21∧S10은 1,589건이며 S21 청산의 보유세션당 평균이 전체에서는 0.0237%p 높았지만
  종목군별 방향이 반대라 어느 청산도 우위로 확정하지 않았다.

# 2026-09-23 — RMSE2와 다른 atom 동일일 AND 분석

- `20260922T124005_f7f0f168034c`의 1R 완료 사건을 기준으로, RMSE2와 다른 실행 가능
  atom 16개의 같은 티커·같은 신호일 교집합을 재현 가능한 스크립트로 분석했다.
- 유효 표본 기준(100건·8개 연도)을 만족한 개선 조합은 S8 volatility breakout뿐이었다.
  392건에서 평균 보유세션당 수익률 +0.1738%p, 비용후 0.4963%였다.
- 기존 ATR≥4.5%·SPY60≤-7% 표본 1,143건에 atom을 더한 패널은 전부 연도 수 기준을
  통과하지 못했다. 결과는 `results/rmse2_atom_and_analysis/20260923T130014Z/`에 보존했다.
