# 2trading workspace map

## Start here — 2026-09-19

- 사용자 시작점·주문법: `README.md`.
- 전체 구조·결과표·분석 순서: `docs/strategy_evaluation/SYSTEM_GUIDE.md`.
- 현재 구현과 blocker: `CURRENT_STATE.md`.
- 기존 실행과 중복 확인: `experiments/pipeline_registry.csv`, `EXPERIMENTS.md`.
- 미실험·데이터 차단 아이디어: `IDEAS.md`.
- 구현 계약: `docs/strategy_evaluation/WORKFLOW.md`.
- 공식 신규 연구: `./run_research.ps1 pipeline --definition experiments/pipelines/<연구명>.json`.

This file is the source map; current status is maintained in CURRENT_STATE.md. Read relevant registry rows instead of all logs/results.

This file is the short entry point for source-oriented work. Generated data is
kept beside the code for reproducibility, but broad text searches exclude it via
`.rgignore`.

## 두 실행 경로

- 공식 신규 연구: `run_research.ps1` → `strategy_evaluation/pipeline.py` → Core run/analysis.
- 기존 일일 운영: `daily_one_click.py`와 기존 dashboard/portfolio 경로. 공식 연구 pipeline으로 전환하지 않았다.

## Strategy research

- `s8_reverse_design.py`: S8 exit, candidate persistence, replacement, and state-exit research
- `backtest_s8_exit_continuous.py`: S8 target/horizon-only continuous walk-forward
- `analyze_s3_diversification.py`: S3 overlap and diversification diagnostics versus S8

## Data boundaries

- `cache/`: downloaded/rebuilt price data; never source context
- `results/`: generated tables and large intermediate data
- `reports/`: rendered HTML outputs
- `progress.md`: chronological research log; use targeted date/keyword searches

The historical S8/S3 operational workstream remains separate from the new Core research path.
