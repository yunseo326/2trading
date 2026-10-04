# atom_posthoc_runs — ATOM_POSTHOC_V1 실행 기록

각 하위 폴더는 canonical atom의 전체기간 사후 내부 진단 실행 하나다. 기존 atom 원본과
Core/pipeline run은 수정하지 않는다. 결과는 비용·포지션 제한 없는 신호일 종가 기준
가격수익률이며 독립 OOS, 백테스트 또는 신규 atom 승격이 아니다.

```powershell
./run_research.ps1 atom-posthoc --definition experiments/profiles/atom_posthoc_v1.json
./run_research.ps1 atom-posthoc --status-run experiments/atom_posthoc_runs/<run_id>
./run_research.ps1 atom-posthoc --verify-run experiments/atom_posthoc_runs/<run_id>
./run_research.ps1 atom-posthoc --definition experiments/profiles/atom_posthoc_v1.json --resume <run_id>
./run_research.ps1 atom-posthoc --rebuild-registry
```

`manifest.json`과 atom/horizon 체크포인트가 원본 계약이다. CSV와 HTML은 파생 표현이다.
완료검증 `PASS`는 입력·산출물·선정 계약의 일관성을 뜻하며 미래 수익성을 뜻하지 않는다.
