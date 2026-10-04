# ATOM_POSTHOC_V2 runs

이 폴더는 V1 전체 run에서 `COMMON_FEATURES_ONLY`였던 175개 selector에 원 atom 고유
feature를 연결해 다시 진단한 versioned 결과를 저장한다. V1 코드·정의·run은 수정하지 않는다.

- `HIGH`: canonical atom 산출물의 원 저장값을 직접 재사용한다.
- `MEDIUM`: 같은 source 함수·파라미터로 신호일까지 재계산하고 known-answer parity를 통과한다.
- `MAPPING_BLOCKED`: 입력 누락, 비인과 값, 파라미터 불일치, parity 실패 또는 의미 불명확이다.

LOW proxy와 V1 공통-feature fallback은 사용하지 않는다. 차단된 selector는 원본 관측 통계만
남기고 모델과 후보를 생성하지 않으며, 실패 코드와 사유가 반드시 기록된다.

주요 감사 파일은 `mapping_registry.json/csv`, `feature_lineage.csv`,
`mapping_failures.csv`, `v1_comparison.csv`, `v1_comparison_report.html`이다. 완료 검증은 같은
selector/horizon의 모집단·결측·outcome이 V1과 일치하는지도 확인한다.

```powershell
.\run_atom_posthoc_v2.ps1 --status-run experiments/atom_posthoc_v2_runs/<run_id>
.\run_atom_posthoc_v2.ps1 --verify-run experiments/atom_posthoc_v2_runs/<run_id>
.\run_atom_posthoc_v2.ps1 --definition experiments/profiles/atom_posthoc_smoke_v2.json --resume <run_id>
```

이 분석은 전체기간 사후 내부 진단이며 OOS 검증이나 전략 승격 근거가 아니다.

검증 기준 smoke는 `20260921T032037_bec58472b1f2`(36/36 PASS)이고 반복 run은
`20260921T034159_9e68356b6393`이다. 분석 파일 20종은 반복 SHA-256이 동일했다.
실행시간은 1,253.0/1,361.2초, 관측 peak working set은 3,735.0 MiB다.
