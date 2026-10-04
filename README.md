# 2trading 단일 전략 연구 시스템

이 저장소에서 앞으로 새로운 전략을 연구하는 공식 경로는 하나다.

```text
전략 주문
→ atom 필요 여부 확인
→ strategy JSON + pipeline JSON
→ 스냅샷/atom 검증
→ Core 백테스트
→ 거래·보유기간 분석
→ 기준 run 비교
→ 실행 관계 등록
```

## 1. 가장 빠른 사용법

기존 atom으로 전략을 만들 때는 다음처럼 요청하면 된다.

> `donchian20_breakout` 단독 진입 전략을 만들어줘. Donchian score가 큰 순서로 최대 10종목을 선택하고, 20거래일 뒤 청산해줘. 동일 티커 중복 진입은 금지하고 왕복 비용은 0.2%로 해줘. 기존 A1 run을 기준선으로 비교해줘.

전략을 합칠 때는 다음처럼 요청한다.

> `donchian20_breakout`과 `bollinger_upper_break`가 같은 날 모두 발생해야 진입하게 해줘. `bollinger_lower_break`가 발생하거나 20세션이 지나면 청산해줘. Donchian score로 랭킹하고 기존 단일 Donchian run과 비교해줘.

새 계산식이 필요하면 atom의 관측 시점과 파라미터도 적는다.

> 60일 회귀 추세 기울기가 양수이고 종가가 추세선을 상향 돌파할 때 발생하는 새 basic atom을 만들어줘. 당일 NYSE 종가 이후 사용 가능하고 미래값을 쓰지 않는지 테스트해줘. 그 atom 단독 전략을 self 분석으로 실행해줘.

AI는 주문을 다음 두 설정으로 나눈다.

- `experiments/strategies/<전략>.json`: 진입·청산·랭킹·보유기간·포지션·비용
- `experiments/pipelines/<연구>.json`: 스냅샷·atom family·분석 모드·기준 run

전략 JSON에는 atom 실행 폴더를 적지 않는다. pipeline이 정확히 일치하는 atom을 찾아 주입한다.

## 2. 직접 실행

```powershell
./run_research.ps1 pipeline --definition experiments/pipelines/a1_donchian20_baseline.json
```

AND 진입, 청산 atom, 최대 보유기간 예제:

```powershell
./run_research.ps1 pipeline --definition experiments/pipelines/a1_bollinger_confirmation.json
```

pipeline registry 재생성:

```powershell
./run_research.ps1 pipeline-index
```

canonical atom 전체의 사후 특성·위험·개선 후보를 분석할 때는 전략 pipeline과 분리된
`ATOM_POSTHOC_V1`을 사용한다. 이는 전체기간 사후 내부 진단이며 OOS나 백테스트가 아니다.

```powershell
./run_research.ps1 atom-posthoc --definition experiments/profiles/atom_posthoc_v1.json
./run_research.ps1 atom-posthoc --status-run experiments/atom_posthoc_runs/<run_id>
./run_research.ps1 atom-posthoc --verify-run experiments/atom_posthoc_runs/<run_id>
```

중단된 프로세스가 종료된 뒤에는 같은 정의와 코드·입력·환경에서만 `--resume <run_id>`를
사용한다. 최초 전체 181개 실행 전 smoke 결과와 `CURRENT_STATE.md`의 준비 상태를 확인한다.

V1에서 공통 feature만 사용한 175개 selector의 원 atom 고유 feature 분석은 V1을 보존하는
별도 `ATOM_POSTHOC_V2` 진입점을 사용한다. HIGH/MEDIUM mapping만 모델·후보에 허용하고,
매핑할 수 없는 항목은 이유가 있는 `MAPPING_BLOCKED`로 남긴다.

```powershell
.\run_atom_posthoc_v2.ps1 --definition experiments/profiles/atom_posthoc_v2.json
.\run_atom_posthoc_v2.ps1 --status-run experiments/atom_posthoc_v2_runs/<run_id>
.\run_atom_posthoc_v2.ps1 --verify-run experiments/atom_posthoc_v2_runs/<run_id>
```

V2의 `v1_comparison.csv`는 사건 모집단과 outcome 계약이 V1과 변하지 않았는지 확인한다.
V1과 달라질 수 있는 것은 native feature, 모델 진단과 후보 규칙뿐이다.

## 3. 실행 후 무엇을 보는가

일반적인 전략 판단에는 아래 세 파일이면 충분하다.

1. `experiments/pipeline_registry.csv`: 원하는 실행과 상태 찾기
2. `experiments/pipeline_runs/<pipeline_run_id>/pipeline_manifest.json`: 실제 atom/Core/baseline 연결 확인
3. 같은 폴더의 `analysis/analysis_report.html`: 거래·보유기간 결과 읽기

다만 보고서만으로 원인을 단정하면 안 되는 경우가 있다.

- 특정 거래 확인: Core run의 `actual_trade_records.csv`
- 미청산 포함 전체 lot: `trades.parquet`
- 진입·청산 가격 확인: `fills.csv`
- 신호 채택/거절 이유: `signal_journal.csv`, `rejected_entry_candidates.csv`
- 데이터/엔진 문제: `data_exceptions.csv`, `engine_exceptions.csv`
- 기계 판독·자동 비교: pipeline의 `analysis_summary.json`, `comparison.csv`

`analysis_report.html`은 사람이 보는 시작점이고, 원장은 근거다. `NON_COMPARABLE` 비교는 보고서에 수치가 있어도 우열 판단에 사용하지 않는다.

신호 자체를 보려면 단계에 따라 파일이 다르다. atom 발생일은 `experiments/signal_atoms/<run>/signals.parquet`, 전략 조합과 랭킹을 거친 후보는 Core run의 `signal_journal.csv`, 실제 체결은 `fills.csv`와 `trades.parquet`를 본다. raw atom 신호 수와 실제 거래 수는 포지션 제한·중복 정책·청산 때문에 다를 수 있다.

## 4. 핵심 파일 구조

괄호 안은 제공된 Notion 템플릿에서 가장 가까운 역할이다. 폴더 이름을 그대로 복제했다는 뜻이 아니다.

```text
2trading/
├── AGENTS.md                         (Notion: AGENTS.md)
├── README.md                         (Notion: 프로젝트 시작 안내)
├── CURRENT_STATE.md                  (Notion: CURRENT_STATE.md)
├── IDEAS.md                          (Notion: IDEAS.md)
├── progress.md                       (Notion: progress.md)
│
├── strategy_evaluation/              (Notion: src/run_experiment.py + metrics/validation)
│   ├── pipeline.py                   # 전체 orchestration
│   ├── engine.py                     # 체결·포지션 Core
│   ├── combinations.py               # 단일/AND/OR/NOT 전략 해석
│   ├── analysis.py                   # 거래·보유기간 분석
│   └── storage.py                    # Core run 저장
│
├── src/trading_signals/              (Notion: src/features/)
│   ├── atoms.py                      # basic atom
│   ├── expanded_replay.py            # expanded family
│   ├── panel_replay.py               # panel family
│   └── primitives/                   # 재사용 계산 원형
│
├── experiments/                      (Notion: experiments/)
│   ├── pipelines/                    # 연구 전체 연결 설정
│   ├── strategies/                   # 전략 규칙 설정
│   ├── profiles/                     # 고정 스냅샷/공통 프로필
│   ├── signal_atoms/                 # atom run과 catalog
│   ├── pipeline_runs/                # 상위 실행 manifest와 분석 보고서
│   ├── pipeline_registry.csv         # 공식 pipeline 검색 인덱스
│   └── <experiment_id>/<run_id>/     # Core 원장·Scorecard
│
├── data/snapshots/                   (Notion: data/raw + immutable processed input)
├── tests/                            (Notion: src/tests/)
├── reports/                          (Notion: reports/)
│   └── SYSTEM_CHANGES.md             # 시스템 의미/구조 변경 기록
└── docs/strategy_evaluation/         (Notion: 구현·실험 규격 문서)
    ├── SYSTEM_GUIDE.md               # 전체 사용 설명서
    └── WORKFLOW.md                   # 세부 기술 계약
```

## 5. 결과표 핵심 구성

`analysis/trade_analysis.csv`는 거래 수, 평균·중앙 거래수익률, 승률, 평균 이익·손실, 비용 전후 수익률을 담는다. `holding_analysis.csv`는 평균·중앙 보유 세션, P25/P75/P90, 최대 보유기간, 보유 세션당 수익률을 담는다. `comparison.csv`는 현재 run과 명시 baseline의 값·차이·비교 가능 상태를 담는다.

Core의 `scorecard.csv`는 더 넓은 실행 진단표다. 거래 품질 외에도 거절 후보, 미청산, 데이터 누락, 동시 포지션 같은 실행 상태가 포함된다. 이 프로젝트의 공식 성과 판단은 거래·보유기간과 비용 영향이며 NAV·CAGR·MDD·Sharpe는 포함하지 않는다.

## 6. 문서 지도

| 알고 싶은 것 | 읽을 파일 |
| --- | --- |
| 전략을 어떻게 주문하는가 | 이 `README.md` 1절, `experiments/strategies/README.md` |
| 단일/조합 전략을 어떻게 설정하는가 | `experiments/strategies/README.md` |
| pipeline JSON을 어떻게 작성하는가 | `experiments/pipelines/README.md` |
| 전체 구조와 결과표 필드 의미 | `docs/strategy_evaluation/SYSTEM_GUIDE.md` |
| atom을 어떻게 추가하는가 | `src/trading_signals/README.md` |
| Core/pipeline 코드를 어떻게 수정하는가 | `strategy_evaluation/README.md` |
| 실행 결과 폴더를 어떻게 읽는가 | `experiments/pipeline_runs/README.md`, `experiments/README.md` |
| 보고서와 원장의 차이 | `reports/README.md`, `docs/strategy_evaluation/SYSTEM_GUIDE.md` |
| 테스트 범위와 실행법 | `tests/README.md` |
| 데이터 스냅샷 규칙 | `data/README.md`, `data/snapshots/README.md` |

거래대상은 현재 S&P 500 구성종목 500개이며 SPY는 거래대상이 아닌 별도 벤치마크다. 기존 일일 운영과 과거 연구 파일은 이 pipeline 도입만으로 변경되지 않는다.
