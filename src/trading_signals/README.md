# Atomic signal replay — pipeline의 atom 생성 계층

> 공식 사용법: 신규 연구에서 이 모듈을 직접 실행하지 않는다. `experiments/pipelines/*.json`에 필요한 atom ID와 family를 선언하면 `strategy_evaluation/pipeline.py`가 정확 일치 run을 재사용하거나 필요한 family를 생성한다. 직접 replay는 진단·복구·새 atom 개발 검증용이다.

Notion 대응 역할: `src/features/`.

## Family 선택

| family | 저장 형태 | 생성 단위 | 사용 예 |
| --- | --- | --- | --- |
| `basic` | `signals.parquet` 희소 이벤트 | 요청한 atom만 | Donchian/Bollinger/S8/S13 |
| `expanded` | sparse signal + wide feature/boolean | family 전체 | 기술·패턴·추세·외부 가격 전략 |
| `panel` | sparse selection + wide panel feature | family 전체 | 섹터 OLS/PCA/횡단면 모멘텀 |

새 atom을 추가하면 계산 코드, version/parameter 기록, causal availability 테스트, catalog/bundle 선택 가능 여부를 함께 갱신한다.

This package reconstructs legacy entries as independent, causal signal atoms.
It does not apply exits, fills, ranking, capital allocation or portfolio rules.
Those choices must be tested later by joining immutable atom rows on
`ticker,date`.

Initial priority was chosen from the repeatedly accepted/current legacy set and
the Bollinger control used in earlier channel comparisons:

| Atom | Legacy source | Priority decision |
| --- | --- | --- |
| `rmse2_lower_break` | RMSE2 | active core mean-reversion entry |
| `s8_volatility_breakout` | S8 | active core continuation entry |
| `s13_nr7_breakout` | S13 | active core contraction breakout entry |
| `donchian20_breakout` | S3 and A1 | one shared entry atom; exit rules made them different strategies |
| `bollinger_lower_break` | Bollinger below | independent control/confirmation atom |
| `bollinger_upper_break` | Bollinger above | independent control/confirmation atom |

TKFIB and the legacy feature-combination inputs are now daily columns in the
expanded wide atom table; residual/PCA families are implemented in panel_replay.
Exit/ranking overlays remain outside signal generation. Old files are not moved by this phase; moving them before parity
checks would make source evidence harder to audit.

`expanded_replay.py` adds the priority channel/trend/pattern atoms and replays
the 32 vendored price-based external strategies without a legacy-folder runtime
dependency.  Continuous or persistent
state atoms are stored in `atom_features.parquet`; sparse transitions and the
external composite entries are stored in `signals.parquet`.

The exact preserved `strategies.py` and `indicators.py` are under
`vendor/external_price_strategies/`; only the indicators import was made
package-relative. `external_code_parity.py` verifies all 32 strategy key sets
against the preserved source on the same snapshot and date interval.

`panel_replay.py` covers the causal panel families SR_RMSE2, SR_MR, SR_REV,
PCA_RMSE2, PCA_MR, RES_MOM, SN_MOM, and XS_MOM as 20 versioned atoms.
`panel_parity.py` maps those atoms back to the preserved candidate ledger and
compares unique ticker/date keys over each pair's common date interval.

`external_components.py` compiles the 32 preserved external entry expressions
into structured single-atom or ALL definitions. `external_atomic.py` emits
59 strategy-scoped single-name component columns; the four panel selection
components remain sparse rows. Stateful edges are strategy-scoped rather than
one incorrectly shared global rising-edge atom. Use `external_atomic_audit.py`
to compare recomposed entries with the immutable canonical composite ledger.
The preserved composite remains the parity oracle during migration.

Offline channel, regression, pattern, technical and panel primitives now live
in `primitives/`; signal replay and Core no longer import root
`strategy/`, `features/`, or `events/`. Legacy daily operations are unchanged.

The run folder contains `overlap_summary.csv`, which is descriptive key overlap
only.  It is not a combined strategy or a return test.  For S8/S13/S3, run
`python -m trading_signals.legacy_parity <run-folder>` to compare the new atom
keys with the replayable legacy candidate ledgers.  This is entry-key parity,
not exit, fill, selection or performance parity.

Example:

New Core-compatible research uses the 500-symbol immutable snapshot selected by
`experiments/profiles/atom_universe_v1.json`, not the historical 501-symbol staging
input below. `universe_bundle.py` validates and indexes basic/expanded/panel runs
and writes an atomic catalog plus explicit Core input selections. See
`docs/strategy_evaluation/ATOM_UNIVERSE.md`. Historical staging results remain audit evidence.

```powershell
$env:PYTHONPATH = ".runtime_pkgs;.;src"
python -m trading_signals.replay `
  --snapshot data/snapshot_staging/primary_sp500_20260916 `
  --start 2015-01-01 --end 2025-12-31 --workers 8
```
