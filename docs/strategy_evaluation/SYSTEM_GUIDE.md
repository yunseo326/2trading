# 단일 전략 연구 시스템 사용 설명서

이 문서는 핵심 pipeline의 파일 구조, 전략 주문법, 단일·조합 전략 설정법, 결과표 구성과 분석 순서를 한곳에 설명한다. 제공된 [Notion 프로젝트 시스템 템플릿](https://app.notion.com/p/3db0dd81f24d801a91dcef2cfa4fd0d6)은 역할 분리와 Source of Truth 원칙만 참고했고, 실제 구조는 현재 2trading 코드에 맞췄다.

## 1. 시스템 구성과 책임

괄호 안은 Notion 문서의 대응 역할이다.

| 현재 경로 | 책임 | Notion 대응 |
| --- | --- | --- |
| `AGENTS.md` | AI 작업 규칙, 공식 실행 경로, 금지 사항 | `AGENTS.md` |
| `README.md` | 사용자 시작점, 자연어 주문 예시 | 프로젝트 시작 안내 |
| `CURRENT_STATE.md` | 현재 구현과 blocker만 요약 | `CURRENT_STATE.md` |
| `IDEAS.md` | 미실험 전략·atom 아이디어 | `IDEAS.md` |
| `strategy_evaluation/` | pipeline, Core 엔진, 설정 해석, 저장, 분석 | `src/run_experiment.py`, `metrics.py`, `validation.py` |
| `src/trading_signals/` | 재사용 가능한 atom과 계산 primitive | `src/features/` |
| `experiments/` | 설정, atom run, Core run, pipeline run과 registry | `experiments/` |
| `data/snapshots/` | 고정 입력 스냅샷 | `data/raw/` + 실행용 processed input |
| `tests/` | atom/Core/pipeline 계약 검증 | `src/tests/` |
| `reports/` | 여러 run을 묶은 사람용 보고서와 시스템 변경 기록 | `reports/` |
| `progress.md` | 시간순 milestone과 중요한 결정 | `progress.md` |

## 2. 전략 주문법

좋은 주문에는 아래 일곱 항목이 있다.

| 항목 | 사용자가 말할 내용 | 예시 |
| --- | --- | --- |
| 진입 | 단일/AND/OR/NOT 조건 | Donchian과 Bollinger 상단이 같은 날 모두 발생 |
| 청산 | atom, 최대 보유기간, 또는 둘 | Bollinger 하단 또는 20세션 |
| 랭킹 | 점수와 방향 | Donchian score 내림차순 |
| 포지션 | 최대 수와 중복 정책 | 최대 10종목, 같은 티커 중복 금지 |
| 비용 | 왕복 비용률 | 0.2% |
| 비교 | baseline run 또는 self | A1 기준 run과 비교 |
| 신규 atom | 계산식·기간·가용시점 | 60일 회귀, 당일 종가 이후 사용 가능 |

권장 주문 템플릿:

```text
[진입 조건]으로 전략을 만들어줘.
청산은 [청산 조건]이고 최대 [N]세션 보유해줘.
[점수]를 [내림/오름]차순으로 최대 [N]종목 선택해줘.
같은 티커 중복 진입은 [허용/금지], 왕복 비용은 [비율]로 해줘.
[baseline_run_id/self] 기준으로 거래당 수익률과 보유기간을 분석해줘.
새 atom이라면 [계산식, 파라미터, 신호 사용 가능 시점]도 구현하고 누수 테스트해줘.
```

AI는 주문을 전략 JSON과 pipeline JSON으로 분리한다. 결과에 큰 영향을 주는 조건이 빠졌으면 확인 질문을 해야 하며, 특정 과거 atom 폴더를 임의 선택하면 안 된다.

## 3. 단일 전략과 조합 전략

### 단일 atom

```json
"entry": {"atom": "donchian20_breakout"}
```

### 같은 날 모두 충족하는 AND

```json
"entry": {
  "all": [
    {"atom": "donchian20_breakout"},
    {"atom": "bollinger_upper_break"}
  ]
}
```

### 하나라도 충족하는 OR

```json
"entry": {
  "any": [
    {"atom": "donchian20_breakout"},
    {"atom": "s13_nr7_breakout"}
  ]
}
```

### NOT

```json
"entry": {
  "all": [
    {"atom": "donchian20_breakout"},
    {"not": {"atom": "bollinger_lower_break"}}
  ]
}
```

결측 atom은 NOT을 참으로 만들지 않는다. 조합은 `ticker,date`와 당시 사용 가능한 시각을 기준으로 평가한다.

청산 atom과 최대 보유기간은 전략 평가 시 OR로 작동한다. 먼저 충족된 청산 이유가 거래 원장에 기록된다.

## 4. 저장과 관찰 흐름

```text
experiments/pipelines/<research>.json
        │
        ├─ experiments/strategies/<strategy>.json
        ├─ experiments/profiles/<snapshot>.json
        └─ atom requirements
                 ↓
experiments/pipeline_runs/<pipeline_run_id>/pipeline_manifest.json
        │
        ├─ reused/generated atom run
        ├─ effective_strategy_definition.json
        ├─ Core backtest run
        ├─ explicit baseline run
        └─ analysis/*
```

pipeline은 같은 atom 파일을 여러 전략에서 재사용하지만 각 전략의 Core run은 별도로 만든다. 중간 실패 시 이미 생성한 atom이나 Core 결과를 삭제하지 않는다.

### 신호를 어디서 보는가

“신호”는 세 단계로 나뉜다.

| 보고 싶은 것 | 파일 | 의미 |
| --- | --- | --- |
| atom 자체 발생일 | `experiments/signal_atoms/<atom_run_id>/signals.parquet` | 아직 청산·랭킹·포지션 제한을 적용하지 않은 원신호 |
| 지속형/연속형 atom 값 | 같은 run의 `atom_features.parquet`, `external_atom_features.parquet`, `panel_atom_features.parquet` | threshold 또는 전략 조합 전의 일별 값/상태 |
| 전략에서 평가된 진입 후보 | Core run의 `signal_journal.csv/.parquet` | 조합·랭킹·슬롯 정책까지 적용한 후보와 결정 |
| 실제 모의 체결 | Core run의 `fills.csv`, `trades.parquet` | 엔진이 진입·청산한 포지션과 가격 |

단일 atom 전략도 raw atom 신호 수와 실제 거래 수가 같다고 가정하면 안 된다. 랭킹, 최대 포지션, 중복 진입, 데이터 상태와 미청산 때문에 달라질 수 있다.

## 5. 분석 결과 파일

### pipeline 분석 폴더

| 파일 | 역할 | 보통 사용자가 보는가 |
| --- | --- | --- |
| `analysis_report.html` | 거래·보유기간과 baseline 비교를 사람이 읽는 보고서 | 항상 먼저 봄 |
| `analysis_summary.json` | 모든 분석값과 비교 가능 여부의 기계 판독 원본 | 자동화·정밀 확인 시 |
| `trade_analysis.csv` | 거래 수익률, 승률, 평균 이익/손실, 비용 전후 결과 | 표 계산·필터 시 |
| `holding_analysis.csv` | 보유 세션 분포와 세션당 수익률 | 보유 특성 검토 시 |
| `comparison.csv` | 현재/baseline/차이/COMPARABLE 상태 | 비교 근거 확인 시 |

### trade_analysis 구성요소

| 지표 | 의미 |
| --- | --- |
| `trade_count` | 완료된 왕복 거래 수 |
| `mean_trade_return` | 비용 차감 후 평균 거래수익률 |
| `median_trade_return` | 비용 차감 후 중앙 거래수익률 |
| `win_rate` | 수익률이 0보다 큰 완료 거래 비율 |
| `average_win` | 양수 거래의 평균 수익률 |
| `average_loss` | 음수 거래의 평균 수익률 |
| `mean/median_gross_trade_return` | 비용 차감 전 거래수익률 |
| `mean/median_transaction_cost_return` | 거래당 비용 영향 |

### holding_analysis 구성요소

| 지표 | 의미 |
| --- | --- |
| `mean/median_holding_days` | 평균·중앙 보유 거래 세션 수 |
| `holding_days_p25/p75/p90` | 보유기간 분포의 백분위 |
| `max_holding_days` | 가장 긴 보유 세션 수 |
| `mean/median_holding_day_return` | 한 보유 세션당 복리 환산 수익률 |

수익률 값은 fraction이다. `0.02`는 `2%`다. `holding_days`라는 기존 열 이름은 달력일이 아니라 미국 거래 세션 거리다.

### Core scorecard의 역할

`scorecard.csv`는 pipeline 분석보다 넓은 실행 진단표다.

- 식별: 프로젝트, family, 전략 코드·버전, experiment/run ID
- 거래 품질: 거래 수, 평균·중앙 수익률, 승률, 평균 이익·손실
- 보유기간: 평균·중앙·백분위·최대 보유 세션
- 비용: gross/net/cost return
- 실행 상태: 동시 포지션, 사용 notional, 거절 후보, 데이터 누락, 미청산 수
- 추적성: comparison key, parameters hash, metrics version, 실행 상태

`average_used_capital` 등은 고정 notional 엔진 진단값이다. NAV·CAGR·MDD·Sharpe나 실제 현금계좌 성과로 해석하지 않는다.

## 6. 보고서만 보면 되는가

### 보고서만으로 충분한 경우

- 실행이 완료됐는지 확인
- 거래 수익률과 보유기간 요약 확인
- 동일 계약의 baseline과 전체 지표 비교
- 데이터 예외 개요 확인

### 원장도 봐야 하는 경우

- 특정 종목의 진입·청산이 맞는지 확인
- 평균을 만든 극단 거래 확인
- 신호가 있었는데 진입하지 않은 이유 확인
- 미청산 포지션과 마지막 가격 확인
- 데이터 누락/상장 전/history 부족 구분
- 전략을 채택·폐기할 근거를 감사

권장 분석 순서:

```text
pipeline_registry.csv
→ pipeline_manifest.json
→ analysis_report.html
→ analysis_summary.json / comparison.csv
→ 필요한 경우 actual_trade_records.csv
→ 신호·체결·거절·예외 원장
```

## 7. Core 원장별 역할

| 파일 | 한 행의 단위 | 질문 |
| --- | --- | --- |
| `trades.parquet` | 완료 또는 미청산 lot 하나 | 실제 모의 포지션 전체가 무엇인가 |
| `actual_trade_records.csv` | 완료 거래 하나 | 완료 거래 수익과 보유기간은 무엇인가 |
| `fills.csv` | 진입/청산 체결 하나 | 어느 날짜·가격·이유로 체결됐는가 |
| `signal_journal.csv/.parquet` | 유효 진입 후보 하나 | 어떤 후보가 채택·거절됐는가 |
| `feature_evaluations.parquet` | ticker-session 조건 평가 하나 | 조건을 통과하지 못한 이유는 무엇인가 |
| `rejected_entry_candidates.csv` | 슬롯 부족 거절 후보 하나 | 포지션 제한으로 놓친 후보는 무엇인가 |
| `open_positions_at_end.csv` | 평가 종료 시 미청산 lot 하나 | 아직 닫히지 않은 포지션은 무엇인가 |
| `data_exceptions.csv` | 데이터 상태 예외 하나 | 상장 전·history 부족·누락이 있었는가 |
| `engine_exceptions.csv` | 엔진 계약 위반 하나 | 잘못된 후보나 불변조건 위반이 있었는가 |
| `run_config.json` | 실행 메타데이터 | 실제 입력·코드·비용·체결 계약은 무엇인가 |
| `schema.json` | 출력 계약 | 각 파일의 열과 단위는 무엇인가 |

## 8. 비교 가능성

compare 모드는 설정에 명시한 `baseline_run_id` 하나만 사용한다. 다음 중 하나라도 다르면 `NON_COMPARABLE`이다.

- 스냅샷
- 체결 모델
- 거래비용 계약

`NON_COMPARABLE`은 실패가 아니라 직접 우열 판정 금지 표시다. 수치를 병렬로 보여줄 수는 있지만 “개선됐다”고 결론내리지 않는다.

## 9. 시스템 범위

- 거래대상: 고정 S&P 500 구성종목 500개
- 벤치마크: 별도 SPY
- 편향: 현재 구성종목의 과거 재생에 따른 생존편향
- 공식 분석: 거래당·보유기간·보유 세션당 수익률과 비용 영향
- 범위 밖: NAV, CAGR, MDD, Sharpe, 현금회계, 기존 일일 운영 전환

새 사용법이나 결과 의미를 바꾸면 `reports/SYSTEM_CHANGES.md`, 관련 README, `CURRENT_STATE.md`를 함께 갱신한다.

## 10. Canonical atom 사후분석

`ATOM_POSTHOC_V1`은 canonical catalog 항목을 1·5·20 NYSE 세션별로 설명하는 별도 경로다.
희소 사건과 boolean true 행은 발생 사건으로, 숫자·범주 상태는 `DERIVED_STATE`로 분석한다.
원수익률, SPY/동일 날짜 유니버스 대비 수익률, MAE/MFE, 국면·연도·집중도, 상하위 사례,
feature 구간, 시간순 내부 모델 진단과 사후 후보 규칙을 저장한다.

후보 최소 표본은 `max(50, ceil(평가 가능 원본 수 × 5%))`이며 feature 결측으로 분모를
줄이지 않는다. 후보는 평균 → 중앙값 → 건수 → rule ID로 정렬하고 원본 평균을 개선하지
못하면 `NO_IMPROVEMENT`다. p10·CVaR10·MAE·집중도 악화는 경고이지 자동 탈락 조건이 아니다.
숫자/범주 상태 후보에는 원 atom 값 조건이 반드시 포함되고 결측은 NOT으로 통과하지 않는다.

모델 fold는 고유 신호일의 연속 5블록이며 학습 수익률 구간이 검증 시작과 겹치지 않도록
purge한다. Ridge/HGB 회귀와 logistic/HGB 분류의 고정 설정을 쓰며, 대규모 모집단에서 profile의
명시적 자원 상한을 넘으면 `RESOURCE_GUARD`로 남기고 관측 통계와 단변량 fallback 후보 탐색은
계속한다. 20세션 calendar-block paired bootstrap은 사후 내부 CI이지 OOS CI가 아니다.

산출물은 `experiments/atom_posthoc_runs/<run_id>/`에 있고 manifest, 체크포인트, 시도 로그,
CSV 14종, 후보 JSON, 전체/atom별 HTML을 포함한다. `--status-run`은 읽기 전용이며 실행 중
`--verify-run`은 `NOT_READY`다. 완료 후 `PASS`는 181개/543 처리 단위와 해시·표본·집계를
검증할 뿐 전략 우수성을 검증하지 않는다.

### 10.1 ATOM_POSTHOC_V2 native feature 보강

`ATOM_POSTHOC_V2`는 V1 전체 run `20260920T091357_2fd3e121b5d4`에서
`COMMON_FEATURES_ONLY`였던 175개 catalog selector만 대상으로 한다. 동명 ID는
`id@storage`로 구분하며 정적 registry가 각 selector를 정확히 한 번 열거한다.

원 저장 native 값과 같은 run의 companion 값을 우선 재사용한다. 절대 가격 수준은 신호일
종가 대비 거리로 바꾸고, 신호일 이후 값과 outcome 열은 feature 입력으로 허용하지 않는다.
`HIGH`는 canonical 저장값 직접 재사용, `MEDIUM`은 원 source·파라미터 재계산과 parity 통과,
`MAPPING_BLOCKED`는 원인 코드·설명이 있는 분석 차단이다. LOW proxy와 공통 feature만으로
후보를 만드는 fallback은 없다.

external boolean은 보존된 indicator 함수와 원 파라미터로 RSI2/14, ADX/DMI, IBS, RVOL,
ROC, EMA/SMA 거리, gap·range 계열 연속값을 재계산한다. 같은 계산에서 나온 boolean을
canonical 저장 열의 전체 행과 exact 비교하며 한 행이라도 다르면 해당 selector를
`PARITY_FAILED`로 차단한다.

V2는 V1의 기간, horizon, 모집단, 수익률, 최소 표본, 모델, seed, bootstrap과 규칙 탐색
계약을 유지한다. native feature는 모델 중요도 순위와 무관하게 후보 탐색 합집합에 포함한다.
완료 시 `v1_comparison.csv`에서 사건 수, 평가 가능 수, 결측 구분, 원수익률,
SPY/유니버스 대비 수익률, MAE/MFE가 같은 selector/horizon의 V1 값과 일치해야 한다.

V2 결과는 `experiments/atom_posthoc_v2_runs/<run_id>/`에 저장된다. mapping registry,
feature lineage, mapping failure, V1 비교표와 HTML이 추가되며 상태·검증·재개 명령은 독립
PowerShell 진입점 `run_atom_posthoc_v2.ps1`을 사용한다. V2 역시 전체기간 사후 내부 진단이며
OOS 증거나 자동 승격 근거가 아니다.

### 10.2 저장 진입 신호의 전략별 청산 사후분석

`STRATEGY_EXIT_POSTHOC_V1`은 canonical external single-name 전략 28개의 저장 매수 사건을
변경하지 않고 청산만 다시 평가한다. 신호일 종가 진입, 원 source의 stop, 1·2·3R 목표와
원 exit signal을 사용한다. stop과 target이 같은 봉에 닿으면 보수적으로 stop이 우선하고,
intraday stop/target은 종가 기반 rule exit보다 먼저 처리한다. 갭 stop/target은 시가를 반영한다.

평균회귀·되돌림 여섯 전략 C1/C2/S10/S15/S17/S20은 registry에 기록된 `b` 맞춤청산 함수를
사용하되 진입 parity가 한 건이라도 다르면 실행을 실패시킨다. S21은 source brief의 5세션
상한을 사용하고 S22는 임의 시간 상한을 두지 않는다. 횡단면 A3/C3/S23/S24는 single-name
R 정의와 맞지 않아 이 pilot에서 제외한다.

첫 profile은 500개 중 seed/hash로 결정한 정확히 167개만 거래하고 SPY는 벤치마크로만 둔다.
V1의 시장/common feature와 V2의 원 indicator·component feature를 함께 모델에 넣으며,
native feature는 규칙 후보 합집합에도 강제로 포함한다. 결과는 독립 거래 사건의 사후 진단이며
포지션 슬롯·현금·비용을 포함한 공식 portfolio pipeline 또는 OOS 검증을 대체하지 않는다.
실행은 `run_strategy_exit_posthoc.ps1`을 사용하고 산출물은
`experiments/strategy_exit_posthoc_runs/<run_id>/`에 저장한다.

### 10.3 나머지 canonical atom 청산분석

`ATOM_EXIT_POSTHOC_V1` registry는 catalog 181개를 완전성 감사용으로 기록한다. 실제 나머지
실행 profile은 앞선 28개 external composite 전략의 component 63개를 제외한 118개다.
모든 feature를 매수 신호로 간주하지 않고 저장 sparse long-entry event 18개만 실행한다. 원 atom에는
가격 stop이 없으므로 신호일에 알 수 있는 ATR(14)의 2배를 fallback risk로 명시하고 1·2·3R을
계산한다. Bollinger 반대 break, channel return-inside, trendbreak-down처럼 저장된 자연스러운
짝 event가 있으면 종가 rule exit로 함께 적용한다.

연속/범주/boolean 상태, composite 전략의 개별 component, 매도전용 event, 횡단면 panel
selection과 상태값 등 100개는 각각 차단 사유를 남기며 거래를 만들지 않는다. 이는 누락이 아니라 의미 왜곡을
막는 계약이다. V1 market/common과 V2 native feature는 실행 가능한 atom의 모델·후보 탐색에
함께 사용한다. 진입 사건은 독립 평가되므로 공식 portfolio pipeline 또는 OOS 검증이 아니다.
