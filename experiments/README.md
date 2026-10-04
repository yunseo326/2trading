# experiments — 공식 연구 설정과 실행 기록

3줄 요약:

- 이 폴더는 pipeline/strategy 설정, atom run, Core run, 분석 run과 검색 registry를 보관한다.
- 신규 연구는 `pipelines/` 설정 하나를 `run_research.ps1 pipeline`으로 실행한다.
- registry는 검색용 색인이고, 실제 조건과 결과의 기준은 각 run의 manifest·config·원장이다.

Notion 대응 역할: `experiments/`.

## 현재 구조

```text
experiments/
├── pipelines/                    # 상위 연구 연결 설정
├── strategies/                   # 진입·청산·랭킹·보유·비용 규칙
├── profiles/                     # 스냅샷과 공통 입력 프로필
├── signal_atoms/                 # atom run, catalog, bundle
├── atom_eda_runs/<id>/            # atom별 탐색 분석의 불변 실행 결과
├── pipeline_runs/<id>/           # pipeline manifest와 analysis
├── <experiment_id>/<run_id>/     # Core 실행 원장과 Scorecard
├── pipeline_registry.csv         # 공식 pipeline 실행 검색표
├── registry.csv                  # Core run 검색표
└── strategy_results.csv          # Core Scorecard 집계표
```

## 신규 연구 절차

1. `pipeline_registry.csv`에서 같은 전략·조건이 이미 있는지 확인한다.
2. `strategies/`에 run 경로가 없는 전략 JSON을 만든다.
3. `pipelines/`에 atom requirement와 분석 모드를 연결한다.
4. 공식 pipeline 명령을 실행한다.
5. `pipeline_runs/<id>/pipeline_manifest.json`에서 각 단계 상태를 확인한다.
6. `analysis/analysis_report.html`을 읽고 필요할 때 Core 원장으로 내려간다.

## Registry 구분

| 파일 | 한 행 | 용도 |
| --- | --- | --- |
| `pipeline_registry.csv` | pipeline 실행 하나 | atom/Core/baseline/최종 상태를 한 행으로 검색 |
| `registry.csv` | Core 백테스트 하나 | 전략·파라미터·스냅샷·Core run 위치 검색 |
| `strategy_results.csv` | 완료 Core Scorecard 하나 | 같은 계약의 실행 결과 수치 비교 |
| `signal_atoms/registry.csv` | atom 생성 run 하나 | snapshot·기간·atom run 검색 |
| `atom_eda_runs/registry.csv` | atom EDA 실행 하나 | atom 목록·horizon·입력 hash·EDA run 검색 |

`comparison_key`가 다르거나 pipeline 분석이 `NON_COMPARABLE`이면 성과 우열을 직접 판단하지 않는다. 합성 데이터 run은 실제 전략 성과가 아니다.

과거 연구는 `legacy_catalog.csv`, `legacy_ledger_index.csv`, `legacy_evidence_index.csv`에서 찾으며 공식 신규 pipeline 실행과 섞지 않는다.
