# AGENTS.md — 2trading 단일 전략 연구 규칙
모호한 부분이 결과에 중요한 영향을 줄 수 있다면, 임의로 추측해서 구현하지 말고 가정을 명시하거나 구현 전에 질문한다. 
여러 구현 방법이 있고 그 선택에 따라 장단점이 크게 달라진다면, 선택지를 간단히 제시하고 결정하기 전에 질문한다. 
## 프로젝트 목적

이 프로젝트의 최우선 목표는 새로운 전략을 한 경로에서 만들고, 조합하고, 실행하고, 거래 단위로 분석하며, 나중에 같은 조건으로 재현할 수 있게 하는 것이다.

공식 흐름은 다음 하나다.

```text
pipeline JSON
→ 고정 스냅샷 검증
→ 필요한 atom 정확 일치 검색
→ 일치 run 재사용 또는 필요한 family 생성
→ 전략 JSON 해석과 Core 백테스트
→ 거래·보유기간 분석
→ 명시한 기준 run 비교
→ manifest와 registry 등록
```

`trendlines_with_breaks`, `ml_regression_trend` 등 새 아이디어도 최종적으로 이 흐름에 atom과 전략 정의로 편입한다. 기존 일일 운영을 새 연구 pipeline과 같은 것으로 취급하지 않는다.

## 공식 명령

신규 연구는 반드시 다음 명령을 사용한다.

```powershell
./run_research.ps1 pipeline --definition experiments/pipelines/<연구명>.json
```

`run`, `sweep`, 개별 atom replay는 pipeline 실패 진단, 복구, 과거 결과 재현에만 사용한다. 공통 pipeline 기능을 임시 스크립트로 다시 만들지 않는다.

## Source of Truth

| 정보 | 기준 파일 |
| --- | --- |
| AI가 지킬 최상위 규칙 | `AGENTS.md` |
| 사용자용 시작점과 주문법 | `README.md` |
| 전체 구조·상세 사용법·결과 해석 | `docs/strategy_evaluation/SYSTEM_GUIDE.md` |
| pipeline 기술 계약 | `docs/strategy_evaluation/WORKFLOW.md` |
| 현재 구현 상태와 blocker | `CURRENT_STATE.md` |
| 이미 실행한 연구 검색 | `experiments/pipeline_registry.csv`, `EXPERIMENTS.md` |
| atom별 탐색 분석 검색 | `experiments/atom_eda_runs/registry.csv` |
| 아직 실행하지 않은 아이디어 | `IDEAS.md` |
| 결정이 필요한 질문 | `question.md` |
| pipeline 한 번의 연결 관계와 상태 | `experiments/pipeline_runs/<pipeline_run_id>/pipeline_manifest.json` |
| 실제 전략 실행 조건 | 해당 Core run의 `definition.json`, `run_config.json` |
| 거래·보유기간 요약 | pipeline run의 `analysis/analysis_summary.json` |
| 거래 원본 | 해당 Core run의 `trades.parquet`, `fills.csv`, `signal_journal.parquet` |
| 시스템 구조 변경 기록 | `reports/SYSTEM_CHANGES.md` |
| 시간순 작업 이력 | `progress.md` |

같은 내용이 충돌하면 위 표의 더 직접적인 원본을 우선한다. HTML 보고서와 CSV 요약은 사람이 읽기 위한 파생물이며 manifest·설정·원장을 대체하지 않는다.

## 작업 시작 시 읽는 순서

모든 파일을 매번 읽지 않는다.

- 일반 작업 재개: `AGENTS.md` → `CURRENT_STATE.md`
- 새 전략: `CURRENT_STATE.md` → `experiments/pipeline_registry.csv` → `IDEAS.md` → `experiments/README.md`
- 기존 결과 분석: `pipeline_registry.csv` → 해당 `pipeline_manifest.json` → `analysis_report.html` → 필요할 때 원장
- atom EDA 분석: `experiments/atom_eda_runs/registry.csv` → 해당 `manifest.json` → `analysis_report.html`
- atom 추가/수정: `src/README.md` → `src/trading_signals/README.md` → 관련 테스트
- Core/pipeline 수정: `strategy_evaluation/README.md` → 관련 코드 → `tests/README.md`
- 과거 상세 이력: 필요한 날짜나 키워드로 `progress.md` 검색

## 사용자가 전략을 주문했을 때

사용자의 자연어 요청을 다음 두 파일로 분리한다.

1. `experiments/strategies/<전략명>.json`: 진입, 청산, 랭킹, 최대 보유기간, 종목 수, 비용과 연구 가설.
2. `experiments/pipelines/<연구명>.json`: 스냅샷, 필요한 atom ID/family, 전략 JSON, self/compare 분석과 기준 run.

전략 주문에서 아래 내용을 확인한다.

- 진입: 단일 atom, `all`(AND), `any`(OR), `not`, 또는 숫자 피처 조건
- 청산: 청산 atom, 최대 보유 세션, 또는 둘의 조합
- 랭킹: 어떤 atom score/피처를 큰 순서 또는 작은 순서로 사용할지
- 포지션: 최대 동시 보유 종목 수와 동일 티커 중복 진입 허용 여부
- 비용: 왕복 거래비용률
- 비교: 비교할 `baseline_run_id`; 없으면 self 분석
- 신규 계산: 기존 catalog에 없는 atom인지 여부

결과가 크게 달라지는 항목이 빠졌으면 사용자에게 확인한다. 단순 파일명 등 작은 구현 세부사항은 안전한 기본값을 사용한다. 전략 JSON에 특정 atom run 경로나 `atom_inputs`를 직접 쓰지 않는다.

## Atom과 전략의 경계

- atom은 한 가지 인과적 신호 또는 상태 계산이다. 청산·랭킹·포지션 수·비용을 섞지 않는다.
- 전략은 atom을 단독 또는 AND/OR/NOT으로 결합하고 청산·랭킹·보유·비용을 부여한다.
- basic은 필요 atom만 생성한다. expanded와 panel은 family 전체를 생성하되 전략에는 요청한 항목만 주입한다.
- atom은 스냅샷 manifest, 평가 기간, ID·버전·파라미터, 생성기와 전이 의존 코드 해시, panel/expanded 보조 입력, 성공 상태, 필수 파일이 모두 일치할 때만 재사용한다.
- 비슷한 기간·파라미터·스냅샷은 일치로 간주하지 않는다.

## 데이터와 평가 범위

- 공식 유니버스 표현은 **거래대상 S&P 500 구성종목 500개 + 거래대상이 아닌 별도 SPY 벤치마크**다.
- 현재 구성종목을 과거에 재생하므로 생존편향을 명시한다.
- 상장폐지·티커 변경·누락 가격을 임의 대체하지 않고 예외로 남긴다.
- 성과 범위는 거래당 수익률, 보유 세션, 보유 세션당 수익률, 비용 전후 차이다.
- NAV·CAGR·MDD·Sharpe·현금회계는 이 pipeline의 공식 평가가 아니다.
- 수익률 단위는 fraction이다. 예: `0.021`은 `2.1%`다.

## 결과 해석 규칙

- 먼저 `analysis_report.html`에서 조건과 거래·보유기간 요약을 본다.
- 비교 결론을 내리기 전 `comparison_status`가 `COMPARABLE`인지 확인한다.
- `NON_COMPARABLE`이면 수치를 나란히 설명할 수 있지만 우열을 판정하지 않는다.
- 거래 사례나 이상치를 설명할 때는 `actual_trade_records.csv` 또는 `trades.parquet`를 확인한다.
- 신호가 왜 채택/거절됐는지는 `signal_journal.csv`, `rejected_entry_candidates.csv`, `feature_evaluations.parquet`를 확인한다.
- 데이터 문제는 `data_exceptions.csv`, 구현 계약 문제는 `engine_exceptions.csv`를 확인한다.
- 실패 run과 중간 생성물을 삭제하지 않는다.

## 검증과 변경 기록

- 공통 pipeline, metric, atom 계산 또는 파일 계약을 바꾸면 smoke/known-answer/실패 보존/end-to-end 테스트를 실행한다.
- 변경이 결과 의미나 사용법에 영향을 주면 `reports/SYSTEM_CHANGES.md`에 변경 이유, 영향, 호환성, 확인 방법을 기록하고 관련 README도 같은 작업에서 갱신한다.
- `CURRENT_STATE.md`에는 현재 상태와 blocker만, `progress.md`에는 중요한 이력과 milestone만 남긴다.
- 기존 실험을 확인하지 않고 같은 아이디어를 다시 실행하지 않는다.
- raw snapshot과 완료된 run 산출물을 소급 수정하지 않는다.
- 기존 일일 운영, 예약 작업, legacy 파일 위치는 사용자의 별도 승인 없이 변경하지 않는다.

## 사용자 응답 규칙

- 수식보다 의미와 판단 기준을 먼저 설명한다.
- 실행 성공과 전략 우수성을 구분한다.
- 선택지를 제시할 때 우선순위와 근거를 같이 쓴다.
- HTML/게시/예약 작업은 사용자가 명시적으로 요청하거나 승인한 경우에만 진행하고, 진행 사실을 알린다.
- 사용자가 보는 핵심 결과와 재현에 필요한 파일을 링크한다.
