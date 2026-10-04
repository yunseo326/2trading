# Core signal atom experiments

Notion 대응 역할: 재사용 가능한 `src/features/`의 생성 artifact. 공식 신규 연구에서는 이 폴더의 run을 직접 고르지 않고 pipeline resolver가 정확 일치 여부를 판정한다.

Core-compatible default bundle (500 tradable symbols; SPY is a separate benchmark):
`20260918T174625_core_universe_bundle`. Its `atom_catalog.json` indexes basic,
expanded/external and panel inputs; `core_input_selection.json` provides explicit
allow-lists. Select only the atoms/columns needed for each future experiment.
All three runs share the Core snapshot e2be552e and 2015~2025 interval.
See `docs/strategy_evaluation/ATOM_UNIVERSE.md`. Older 501-symbol canonical runs
below remain historical audit baselines, not the default Core inputs.

External independent components canonical (2026-09-19):
`20260918T165543_e1bca133f937`. The prior 55 textual labels resolve to 63
strategy-scoped IDs (59 boolean single-name columns plus four sparse panel
selection atoms). `external_atom_features.parquet` has 1,337,031 ticker/session
rows. `atomic_parity/external_atomic_parity.csv` shows 32/32 exact entry-key
matches against the previous external canonical on identical staging inputs.
Use `atomic_parity/external_strategy_definitions.json` for the Core input
allow-lists and entry rules. Boolean wide inputs use `kind=atom`.
Do not mix this 501-symbol staging input with the Core 500-symbol immutable
snapshot: the Core adapter now blocks mismatching snapshot manifest hashes.

Legacy strategies are replayed here as independent entry signals.  The current
historical staging expanded canonical run is `20260918T141913_dbf528dd773c`, covering the frozen
current S&P 500 snapshot from 2015-01-01 through 2025-12-31.  The earlier
six-entry-atom run `20260918T101327_b30de61011d5` remains the parity baseline.

- `signals.parquet`: canonical compact signal table.
- `signals.csv`: portable copy of the same rows.
- `summary.csv`: counts and coverage per atom.
- `overlap_summary.csv`: same-ticker/same-date intersections; descriptive only.
- `exceptions.csv`: source and generation exceptions; no alias/backfill.
- `legacy_signal_parity.csv`: entry-key comparison for replayable S8/S13/S3 ledgers.
- `legacy_signal_parity_exceptions.csv`: every unmatched legacy/new key.
- `manifest.json`: frozen definition, parameters, hashes and run metadata.
- `registry.csv`: index of completed atom runs.

The expanded run also contains:

- `atom_features.parquet`: one wide causal row per ticker/session for RSI,
  Ichimoku, seasonality, support/resistance, Fibonacci, double patterns,
  earnings distance and channel state/value atoms.
- `signals.parquet`: 21 sparse priority event/return-inside atoms plus the
  32 replayed external price-strategy entries.
- `external_strategy_expressions.csv`: each external strategy and its atomic
  expression.  The vendored source and indicator file hashes are frozen in
  `manifest.json`.
- `external_code_signal_parity.csv`: 32/32 preserved-source comparisons over
  the same 2015-2025 run interval; all are exact matches.
- `external_code_signal_parity_exceptions.csv`: empty when source parity is
  exact.  The legacy folder is used only while running this audit, not replay.

Panel residual/PCA/sector run `20260918T131623_177d4e208f3d` adds:

- `panel_atom_features.parquet`: causal OLS/PCA residuals and levels, RMSE/z
  states, sector-relative scores, and residual/sector-neutral momentum values.
- `signals.parquet`: 19 threshold-transition or Top-10 selection atoms.
- `panel_signal_parity.csv`: version-level legacy key comparison.
- `panel_signal_parity_exceptions.csv`: every legacy-only and new-only key.
- `PARITY_NOTES.md`: input-contract caveats and interpretation.

Do not treat an overlap as an approved combined strategy.  A return experiment
must separately declare entry timing, exits, costs, position limits and the
exact atom versions joined.

## Atom EDA

완료된 atom run을 수정하지 않고 catalog의 각 atom을 탐색하려면 다음 명령을 사용한다.

```powershell
./run_research.ps1 atom-eda --atoms donchian20_breakout rsi_14 --horizons 1 5 20
./run_research.ps1 atom-eda --all-atoms --horizons 1 5 20
```

versioned 결과는 `experiments/atom_eda_runs/<eda_run_id>/`에 저장한다. 이는 빈도·커버리지·분포와
겹치는 사건을 허용한 단순 선행수익률 EDA이며 Core 포트폴리오 백테스트가 아니다. 자세한
산출물 계약과 동명 atom 선택법은 `experiments/atom_eda_runs/README.md`를 본다.
