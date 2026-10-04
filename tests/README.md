# tests — 연구 계약 검증

Notion 대응 역할: `src/tests/`.

## 핵심 범위

| 테스트 | 검증 내용 |
| --- | --- |
| `test_research_pipeline.py` | exact atom reuse, 불일치 재생성 판단, 실패 manifest, 거래 분석, NON_COMPARABLE |
| `test_strategy_evaluation_core.py` | 체결·비용·보유기간·미청산·미래값 불변성 |
| `test_atom_core_integration.py` | 단일/AND 조합, wide/sparse adapter, snapshot 불일치 차단 |
| `test_atom_universe_bundle.py` | basic/expanded/panel bundle 계약 |
| `test_signal_atoms.py` | basic atom 생성 |
| `test_expanded_signal_replay.py` | expanded family |
| `test_panel_signal_replay.py` | panel family |
| `test_signal_source_independence.py` | 새 signal code의 legacy runtime 독립성 |
| `test_atom_eda.py` | sparse/boolean/numeric atom EDA, 고정 세션 선행수익률, 동명 선택자 |
| `test_atom_posthoc.py` | 사후 사건·세션 수익률·결측 NOT·국면·fold·후보·상태·완료검증·registry |
| `test_atom_posthoc_v2.py` | 175개 정적 매핑, source/hash, causal direct reuse, 범주·bool·비유한값, V1 비교, 완료검증 |
| `test_strategy_exit_posthoc.py` | 28개 exit registry, 167개 결정 선별, 1/2/3R, 동일봉 보수 우선순위, 미래값 불변성 |
| `test_atom_exit_posthoc.py` | 181개 registry 완전성, paired exit, semantic 차단, ATR risk 인과성, 167종목 profile |
| `test_posthoc_all_universe.py` | 167+333 여집합, 500종목 benchmark, 병합 통계, 차단 보존 |
| `test_s8_posthoc.py` | S8 상위 거래 제거 집중도와 신호일 prior-range 피처 계약 |

관련 전체 실행:

```powershell
$python = "$env:USERPROFILE/.cache/codex-runtimes/codex-primary-runtime/dependencies/python/python.exe"
$env:PYTHONPATH = ".runtime_pkgs;."
& $python -m pytest tests/test_atom_posthoc_v2.py tests/test_atom_posthoc.py tests/test_atom_eda.py tests/test_strategy_evaluation_core.py tests/test_atom_core_integration.py tests/test_atom_universe_bundle.py tests/test_research_pipeline.py tests/test_signal_atoms.py tests/test_expanded_signal_replay.py tests/test_panel_signal_replay.py tests/test_signal_source_independence.py -q
```

새 atom은 causal availability/known-answer 테스트를, pipeline 변경은 실패 보존과 end-to-end 테스트를 추가한다. 테스트 통과는 전략이 우수하다는 의미가 아니라 구현 계약이 유지된다는 의미다.
