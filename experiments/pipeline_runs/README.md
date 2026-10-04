# pipeline_runs — 통합 실행의 상위 기록

각 하위 폴더는 pipeline 한 번의 실행이다. Notion 대응 역할은 formal experiment artifact bundle이다.

```text
<pipeline_run_id>/
├── pipeline_manifest.json
├── effective_strategy_definition.json
└── analysis/
    ├── analysis_report.html
    ├── analysis_summary.json
    ├── trade_analysis.csv
    ├── holding_analysis.csv
    └── comparison.csv
```

## 읽는 순서

1. `pipeline_manifest.json`: `COMPLETED/DATA_BLOCKED/FAILED`, atom 재사용·생성, Core run, baseline 확인
2. `analysis_report.html`: 사람이 결과 요약 확인
3. `analysis_summary.json`: 비교 가능 여부와 정확한 수치 확인
4. manifest의 `backtest_run_path`: 특정 거래·체결·신호 원장 확인

단계 상태는 `PENDING`, `RUNNING`, `REUSED`, `COMPLETED`, `DATA_BLOCKED`, `FAILED`다. 실패 폴더도 원인 기록이므로 삭제하지 않는다. 이 폴더의 README는 실행 산출물이 아니며 registry 재생성 대상에서 제외된다.
