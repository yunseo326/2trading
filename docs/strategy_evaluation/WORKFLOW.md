# 백테스트 연구의 단일 통합 실행 경로

사용자 관점의 주문법, 파일 구조, 결과표와 보고서 읽는 법은 `SYSTEM_GUIDE.md`를 먼저 본다. 이 문서는 구현자가 지켜야 할 세부 계약이다.

## 공식 신규 연구 명령

```powershell
./run_research.ps1 pipeline --definition experiments/pipelines/<연구명>.json
```

실행 순서는 `통합 설정 → 스냅샷 검증 → atom 정확 일치 검색 → 재사용 또는 필요한 family 생성 → Core 전략 실행 → 거래·보유기간 분석 → 명시 기준 run 비교 → 등록`이다. 기존 `run`, `sweep`, 개별 replay는 진단·복구와 과거 재현용 저수준 명령이다. 기존 일일 운영은 변경하지 않는다.

pipeline JSON 필수 항목은 `pipeline_id`, `snapshot_profile`, `atom_requirements`, `strategy_definition`, `analysis`다. `atom_requirements`는 `{"id":"donchian20_breakout","family":"basic"}` 형식이며 같은 family를 `atoms` 배열로 묶어도 된다. `analysis.mode`는 `self` 또는 `compare`이고, compare에는 `baseline_run_id`가 필수다. `output_root` 기본값은 `experiments/pipeline_runs`다.

전략 JSON에는 Core 식별·가설 기록과 진입·청산·랭킹·최대 보유기간·포지션 수·비용을 둔다. `atom_inputs` 또는 atom run 경로를 직접 고정하면 pipeline이 거부한다. 실행기가 확인한 atom만 `effective_strategy_definition.json`에 주입한다.

atom 재사용은 다음이 모두 같을 때만 허용한다: snapshot manifest SHA-256, 생성 시작/종료일, atom ID·버전·파라미터, family 생성기 코드 해시, panel 유니버스·factor 해시 또는 expanded 보조 earnings 해시, 성공 증거와 필수 파일. 하나라도 다르면 basic은 요청 atom만, expanded/panel은 현재 구현 단위인 family 전체를 새로 생성한다. 유사 결과는 재사용하지 않는다.

`pipeline_manifest.json`은 pipeline run 아래에 snapshot, 재사용/생성 atom run, 유효 전략 정의, Core backtest run, 기준 run과 분석 산출물을 연결한다. 단계 상태는 `PENDING`, `RUNNING`, `REUSED`, `COMPLETED`, `DATA_BLOCKED`, `FAILED`다. 중간 실패 결과는 삭제하지 않는다. `pipeline-index` 명령은 manifest들에서 `experiments/pipeline_registry.csv`를 재생성한다.

분석 산출물은 `trade_analysis.csv`, `holding_analysis.csv`, `comparison.csv`, `analysis_report.html`, `analysis_summary.json`이다. compare는 명시한 기준 run 하나만 읽는다. 스냅샷·체결 모델·비용이 다르면 `NON_COMPARABLE`로 표시하고 우열 판정을 하지 않는다. 성과 범위는 거래당 수익률, 보유기간, 보유 세션당 수익률, 비용 영향이며 NAV·CAGR·MDD·Sharpe·현금회계는 포함하지 않는다.

모든 신규 문서와 설정에서 유니버스는 **거래대상 S&P 500 구성종목 500개 + 거래대상이 아닌 별도 SPY 벤치마크**로 표현한다.

2026-09-13 사용자 승인에 따라 공통 엔진·기록·조합 실험 체계를 도입했다.
기준 순서: Core Spec v6 → Glossary v6 → Output Draft → 이 구현 명세.
첨부 원본은 `reference/`에 내용 변경 없이 보관한다.

## 현재 확정한 경로

- 새 Core 연구: `python -m strategy_evaluation run --definition <실험.json> --snapshot <입력폴더>`
- 강도·조합·제거 실험: `python -m strategy_evaluation sweep --definition <기본.json> --variants <변형목록.json> --snapshot <입력폴더>`
- 기계 기록 입구: `experiments/registry.csv`, `experiments/strategy_results.csv`.
- 과거 연구 입구: `experiments/legacy_catalog.csv`, `experiments/legacy_evidence_index.csv`.
- 사람용 보고서: 각 실행 폴더의 `report.html`, 완료 거래·신호 CSV.
- 기존 일일 운영: `daily_one_click.py` 파이프라인. 기존 자본배분 의미를 보존하기 위해 아직 변경하지 않았다.

공통 엔진은 **Core v6 연구용 1개**다. 복리/Next-Open/손절의 장중 체결은 지원한다고 표시하지 않는다.
과거 엔진은 `history/legacy_sources_*.zip`에 원본 해시와 함께 보관했다. 기존 운영 import가 남아
원래 경로의 파일도 유지한다. 폴더를 이동해 운영을 깨거나, 다른 모델의 숫자를 Core 결과로 바꾸지 않는다.

## 입력 스냅샷 계약

각 입력 폴더:

| 파일 | 내용 |
|---|---|
| manifest.json | provider, calendar_source=NYSE, universe_name/as_of_date/symbols, price_basis=RAW_AND_SPLIT_ONLY |
| sessions.csv | date, close_at(시간대 포함 실제 NYSE 정규장 종료 시각, 조기폐장 반영). 준비기간도 포함 |
| securities.csv | ticker, listing_date, listing_date_source(PROVIDER/INFERRED), delisting_date(선택) |
| prices.parquet 또는 prices.csv | ticker,date, raw/split_adj × open/high/low/close, split_factor,split_event |
| features.parquet 또는 features.csv | ticker,date,feature,value,available_at,feature_version,source_event_id |

기존 가격 캐시: `cache/prices/`; 기존 유니버스: `cache/universe/`.
기존 auto_adjust 가격을 raw·분할 전용 가격으로 추측 변환하지 않는다. 검증 가능한 새 스냅샷이 필요하다.
스냅샷은 실행 시 `data/snapshots/<내용해시>/`로 보존한다. 실행별로 반복 복사하지 않는다.
입력 manifest의 NYSE·보정 방식 선언은 공급자 증빙을 대체하지 않는다. 공급자 추출 과정도 검증해야 한다.
준비기간은 max(전략 lookback, 220, 기타 lookback). 평가 전 데이터는 지표 계산에만 사용한다.
IPO 이후 history 부족은 INSUFFICIENT_HISTORY. 상장폐지·티커 변경의 자동 복원/연결은 하지 않는다.

## 피처와 신호 조합

피처는 threshold 적용 이전 값까지 저장한다. RMSE 기준을 낮추거나 조건을 제거해도 같은 입력을 재사용한다.
조합 설정은 all(AND), any(OR), not, gt/ge/lt/le/eq/ne 조건을 지원한다. 결측은 NOT으로도 통과하지 않는다.
원자 실행 결과는 실험 정의의 `atom_inputs`에 실행 폴더와 명시적 atom allow-list를 기록하면 Core가
`signals.parquet`를 point-in-time 피처로 변환해 사용한다. 단일 진입은 `{"atom":"원자명"}`이며,
복수 진입은 `{"all":[{"atom":"A"},{"atom":"B"}]}` 또는 `any/not`으로 선언한다.
두 개 이상의 원자를 강제하지 않는다. `rank_feature`가 없으면 모든 통과 후보의 rank_score는 0이며
Core의 고정 tie-break를 사용하고, `rank_atom`을 지정하면 해당 원자의 저장 score를 사용한다.
선택한 원자 파일과 manifest 해시는 run_config에 남기며, 희소 원자는 발생한 당일에만 존재한다.
같은 `atom_inputs` 항목의 `wide`에는 파일명과 사용할 컬럼 allow-list를 선언한다. 숫자와 boolean은
`wide::<컬럼>`으로 보존하고 문자열 상태는 `wide::<컬럼>==<상태>` one-hot 피처로 변환한다.
wide 값의 available_at은 입력 스냅샷의 해당 NYSE 세션 close_at이며 결측값은 채우지 않는다.
boolean 전체 일별 원자를 `{"kind":"atom"}`으로 읽으면 `atom::<컬럼>`과 0/1 값을 생성해
단일 `{"atom":"컬럼명"}`이나 조합에 사용할 수 있다. 외부 단일종목 구성요소는
`external_atom_features.parquet`, 패널 선택 구성요소는 `signals.parquet`에 저장한다.
상태 전이의 의미가 다른 rising-edge 원자는 전략별 이름공간으로 분리한다.
예: `{"run_path":"...","wide":[{"file":"atom_features.parquet","columns":["rsi_14"]}]}`.
기본 피처는 당일 관측만 사용(feature_max_age_sessions=0). 최근 N거래일 허용은 설정에 명시한다.
뉴스·금리 등 공통 값은 ticker=`*`로 저장 가능하다. available_at은 실제 당시 알 수 있었던 시각이다.
같은 피처의 수정치는 새 available_at을 갖는 행으로 보존한다. 미래 수정값은 과거 조건을 바꾸지 않는다.
정규장 종료 후 발표는 당일 후보에 쓰지 않는다. 이 버전은 당일 Close 기준만 지원한다.

`source_event_id`는 원본 신호/피처의 식별자다. 조합 후보 `signal_id`는 전략·버전·티커·평가일로 생성한다.
후보 context에 원본 feature 버전·source_event_id·available_at을 보존한다.
FeatureCombinationStrategy는 당일 재평가형 유효기간을 사용한다. N일 지속 신호 등 다른 정책은
Strategy Interface로 구현하고 원본 발생일을 EntryCandidate.signal_date로 전달할 수 있다.
매일 거래 가능 후보만 엔진에 반환하고, 필터를 통과하지 못한 ticker-day도 feature_evaluations에 보존한다.
청산은 feature exit 또는 거래 세션 기준 최대 보유기간이다. 현재 DSL은 단순 long 연구 전략 대상이며
모든 과거 전략의 복잡한 청산을 자동 변환하는 도구가 아니다.

## 원장과 지표

- `trades.parquet`: 완료+미청산 Position 원본. `actual_trade_records.csv`: 완료 거래만 같은 원본에서 export.
- `signal_journal.parquet/csv`: 엔진에 전달된 후보와 체결/거절/invalid 판정. 원본 신호 데이터는 입력 스냅샷.
- `feature_evaluations.parquet`: 조합 필터 이전의 ticker-day 값·판정. 체결을 가정한 수익률은 넣지 않는다.
- `fills.csv`: ENTRY/EXIT 모의 체결 event. broker 실거래를 뜻하지 않는다.
- `open_positions_at_end.csv`: 실제 진입된 미청산 포지션. 후보 미청산과 구분한다.
- `rejected_entry_candidates.csv`: position limit 때문에 거절된 날짜별 event만.
- `data_exceptions.csv`: ticker-date 상태. `engine_exceptions.csv`: 계약 위반.
- `daily_positions.csv`: 매일 청산/진입 완료 후 포지션 수·고정 notional 사용량. 빈 날도 포함.
- `scorecard.csv`: 지표 계산 원본. 통합 `strategy_results.csv`는 이를 모아 생성한다.
- `regime_metrics.csv`: 진입 국면별 집계. `annual_metrics.csv`: 청산 연도별 완료 거래 진단.

수익률은 fraction(0.1=10%). entry_price/exit_price 별칭은 split-only이며 raw 필드를 별도로 둔다.
HoldingDays는 시장 세션 거리(거래정지 포함); 완료 거래는 >=1. 미청산을 완료 통계에서 제외하되
슬롯·사용자본에서는 제외하지 않는다. exit 실패 시 슬롯을 유지하며 전날 가격으로 체결하지 않는다.
rank_score는 높은 값 우선, entry_rank는 해당 날짜 정렬 순위(1부터), entry_rank_score는 원 점수다.
Win Rate=양수 거래/완료 거래; 0% 거래는 분모에만 포함. average_win은 양수 평균, average_loss는 음수 평균.
평균/중앙값/백분위는 완료 거래에만 적용. 백분위는 선형 보간. 표본 0이면 null, HTML은 N/A.
Trades/Year 분모=(평가 종료일-시작일).days/365.25. 단일 세션은 완료 거래 불가능하므로 빈 집계 0.
1 calendar year 미만이면 short_backtest_warning=true.
Top 5% Contribution은 미정이므로 null + TOP_5PCT_FORMULA_UNDEFINED. 기존 서로 다른 공식과 섞지 않는다.
slot 한도는 설정값으로 검증하며, 자본=실제 open lot 수×2000. 10 lot 기본에서만 최대 20000이다.
신호 기록과 거래 기록은 역할이 달라 필드가 완전히 같지는 않다. 진입하지 않은 신호의 체결 필드는 생성하지 않는다.

## 실험·검증·이력

실험 정의는 실행 전 hypothesis/changes/validation_plan/stage와 함께 저장한다.
strategy_code+version은 규칙 계보, experiment_id는 가설 묶음, run_id는 실행마다 새 식별자다.
parent_run_id(선택)로 파생 관계를 연결하며 parameters 전체를 보존한다.
BASELINE/EXPLORATION/CANDIDATE/ROBUSTNESS는 연구 단계, RUNNING/COMPLETED/FAILED/DATA_BLOCKED는 실행 상태다.
COMPLETED는 수익성 통과를 뜻하지 않는다. Core v1은 FINAL/ENSEMBLE 승격을 허용하지 않는다.
각 실행은 새 폴더에 저장한다. 실패도 정의·오류·코드/입력 확보 상태를 남긴다. 과거 실행 폴더를 덮지 않는다.
run_config에는 실효 설정·입력 해시·실행 코드 zip/해시·Python/패키지 버전·제공자·유니버스를 기록한다.
comparison_key는 평가 조건·가격/캘린더 스냅샷·공통 엔진 코드·지표 정의가 같은지 확인하기 위한 값이다.
키가 같아도 연구 가설, 피처 제공 가능 시점, 표본 조건의 적절성을 별도로 검토한다.
누적 시도 횟수는 registry의 experiment_id별 실행 건수로 확인한다. 검증구간 열람 후 조건 변경은 changes에 쓴다.
라벨 기반 탐색은 `validation.purged_split`을 사용해 학습 라벨 종료가 검증 시작 전인 데이터만 학습한다.

## 이행 상태와 제한

공통 엔진/저장/조합을 합성 데이터로 검증했다. 기존 S&P500 결과를 새 엔진에서 재실행한 것은 아니다.
실제 Primary validation은 독립 NYSE 캘린더, raw/split-only 가격, 당시 사용 가능 피처 스냅샷 확보 후 활성화한다.
기존 기록은 legacy_catalog에서 원본 결과·거래 원장·버전/조합과 연결한다. 실행 시각·사전 가설이 없으면
그대로 미상으로 남기며 파일 수정시각을 실행일로 만들지 않는다. 과거 숫자의 재계산·덮어쓰기도 하지 않는다.
전체 데이터셋은 현재 메모리에서 평가한다. 대규모 grid 전에는 한 전략으로 메모리/시간을 측정한다.
