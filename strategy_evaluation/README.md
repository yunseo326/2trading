# strategy_evaluation — 공식 연구 실행 계층

3줄 요약:

- 이 폴더는 스냅샷 확인부터 atom 해석, Core 백테스트, 거래 분석과 저장까지 연결한다.
- 신규 연구의 진입점은 `pipeline.py`이며 모듈을 개별 호출하는 것은 진단·테스트용이다.
- 이 계층의 의미를 바꾸면 관련 테스트와 `reports/SYSTEM_CHANGES.md`를 함께 갱신한다.

Notion 대응 역할: `src/run_experiment.py`, `metrics.py`, `validation.py`.

## 주요 파일

| 파일 | 역할 |
| --- | --- |
| `pipeline.py` | pipeline JSON 검증, atom 재사용/생성, Core 실행, 분석, manifest/registry 연결 |
| `analysis.py` | 거래 원장에서 거래·보유기간·비용 지표 재계산과 baseline 비교 |
| `engine.py` | 세션 순회, 청산·진입·슬롯 제한, 포지션 상태 처리 |
| `combinations.py` | atom/피처의 단일·AND·OR·NOT 조건과 랭킹 해석 |
| `atom_inputs.py` | sparse/wide atom을 Core feature 계약으로 변환 |
| `atom_posthoc.py` | canonical atom의 1/5/20세션 전체기간 사후 진단·후보·검증·재개 |
| `atom_posthoc_v2.py` | V1 common-only 175개 selector의 원 저장 native feature 매핑·V1 outcome 비교 |
| `strategy_exit_posthoc.py` | 저장 매수 신호를 유지한 전략별 stop·1/2/3R·고유 매도조건 사후분석 |
| `strategy_candidate_followup.py` | 완료된 500종목 strategy-exit 원장에서 고정 후보조건과 복합신호 청산을 167/333 종목군으로 재검사 |
| `atom_exit_posthoc.py` | canonical 181개 atom의 실행 가능 진입/명시 차단과 1/2/3R 청산 사후분석 |
| `posthoc_all_universe.py` | 두 167종목 청산 run을 재사용하고 333종목만 보완해 500종목 결과 병합 |
| `storage.py` | Core run ID, 입력·코드 해시, 원장, Scorecard, 보고서 저장 |
| `metrics.py` | 거래·보유기간 Scorecard 공식 |
| `snapshot.py`, `preflight.py` | 고정 입력 계약 확인과 실행 전 준비 상태 검사 |
| `config.py`, `interfaces.py` | 엔진 설정과 데이터/전략 자료형 계약 |
| `__main__.py` | `run_research.ps1`이 전달하는 CLI 명령 |

## 변경 시 검증

- pipeline/재사용: `tests/test_research_pipeline.py`
- Core 체결·비용·보유기간: `tests/test_strategy_evaluation_core.py`
- atom 연결·조합: `tests/test_atom_core_integration.py`
- atom/청산 사후분석: `tests/test_atom_posthoc.py`, `tests/test_atom_posthoc_v2.py`, `tests/test_strategy_exit_posthoc.py`, `tests/test_atom_eda.py`
- 전체 관련 테스트 명령은 `tests/README.md`를 따른다.

공식 출력과 지표 의미는 `docs/strategy_evaluation/SYSTEM_GUIDE.md`, 기술 계약은 `docs/strategy_evaluation/WORKFLOW.md`가 기준이다.
