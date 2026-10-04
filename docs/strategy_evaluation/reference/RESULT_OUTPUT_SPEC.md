# RESULT_OUTPUT_SPEC — Backtest Experiment Output Draft

> 상태: **Audit용 Draft**
>
> 목적: 새 백테스트/전략 실험 결과를 동일한 형식으로 저장하고, 실제 체결 거래를 다시 추적할 수 있게 한다.
>
> 우선순위:
> 1. `Strategy_Evaluation_Core_Spec_v6.md`
> 2. `Strategy_Evaluation_Glossary_v6.md`
> 3. 이 문서
>
> Core Spec 또는 Glossary와 충돌하면 이 문서가 우선하지 않는다.  
> 충돌·중복·미정 정의는 임의로 해석하지 말고 audit 항목으로 남긴다.

---

## 1. 저장 위치와 보존 규칙

새 실험 결과는 다음 폴더에 저장한다.

```text
C:\Users\SAMSUNG\2trading\incoming_experiments\<실험명_버전_날짜>\
```

기존 파일은 수정하거나 덮어쓰지 않는다.

```text
results/expanded_*
```

기존 결과를 재사용할 수 있으면 재사용하되, 원본의 출처를 `source_file`에 기록한다.

---

## 2. 날짜와 거래 단위 정의

### signal_date

전략의 진입 신호가 발생한 거래일.

### entry_date

전략이 실제로 선택되어 Entry가 체결된 거래일.

`signal_date`와 `entry_date`는 의미가 다르므로 별도 필드로 유지한다.

현재 Core Spec v6의 기본 execution model에서는 신호 판단과 체결이 모두 당일 Close 기준이므로 두 날짜가 같을 수 있다.  
향후 Next-Open 등의 execution model로 변경될 수 있으므로 하나의 필드로 합치지 않는다.

### 실제 거래 기록의 범위

`actual_trade_records.csv`에는 **모든 signal이 아니라 전략과 Engine이 실제로 선택하고 체결한 completed round-trip 거래만** 저장한다.

- Entry만 되고 종료일까지 청산되지 않은 position → `open_positions_at_end.csv`
- position limit 때문에 체결되지 않은 candidate → `rejected_entry_candidates.csv`
- 데이터 누락/상태 이상 → `data_exceptions.csv`
- Engine invariant violation 또는 invalid candidate → `engine_exceptions.csv`

---

## 3. 가격과 수익률 정의

Core Spec v6에 따라 raw price와 split-adjusted price를 구분한다.

### trade_return

```text
trade_return
= exit_price_split_adj / entry_price_split_adj - 1
```

raw price로 계산하지 않는다.

### holding_days

```text
holding_days
= trading-session distance(entry_date, exit_date)
```

- 미국 정규 주식시장 Trading Calendar 기준
- 정상적인 completed trade는 항상 `holding_days >= 1`
- `holding_days = 0`이면 정상 거래가 아니라 Engine invariant violation으로 처리하며 결과 통계에서 제외한다.

### holding_day_return

```text
holding_day_return
= (1 + trade_return)^(1 / holding_days) - 1
```

---

# 4. 생성 파일

## 4.1 `strategy_definition.md`

전략/버전별 정의 문서.

최소한 다음 내용을 기록한다.

```text
Experiment / Strategy ID
Strategy Name
Strategy Code
Version
Canonical Version
Market
Universe
Universe As-Of Date
Backtest Start Date
Backtest End Date
Data Provider
Execution Model
Required Lookback Sessions

Signal Condition
Entry Condition
Exit Condition
Signal Validity

Max Concurrent Positions
Same-Ticker Multiple Positions Allowed
Signal / Candidate Selection Order
Rank Score Direction
Tie-Break Rules
Portfolio Policy

Price Basis
Cost
Slippage

Look-Ahead Assumption / Prevention
Survivorship-Bias Treatment
Known Limitations

Source Project
Source Family
Source Files
```

### Look-ahead 기록 시 주의

현재 Core Spec v6의 기본 execution model인

```text
당일 Close로 signal 계산
+
당일 Close 체결
```

은 엄밀한 절대수익 추정용 모델이 아니라 Research-mode 상대 비교용 단순화라는 점을 기록한다.

---

## 4.2 `actual_trade_records.csv`

전략이 실제 선택하고 체결한 **completed round-trip 거래만** 저장한다.

필수 열:

```text
source_project
source_family
strategy_code
strategy_name
version
canonical_version

trade_instance_id
position_id
signal_id

market
ticker

signal_date
entry_date
entry_price_raw
entry_price_split_adj
entry_rank

exit_date
exit_price_raw
exit_price_split_adj
exit_reason

holding_days
trade_return
holding_day_return

portfolio_policy
selection_note

source_file
```

### 규칙

- `trade_return`은 반드시 split-adjusted price 기준으로 계산한다.
- `entry_price_raw`, `exit_price_raw`는 실제 당시 가격 확인 및 절대가격 조건 추적용이다.
- `entry_price_split_adj`, `exit_price_split_adj`는 수익률 계산용이다.
- 완료되지 않은 position은 이 파일에 넣지 않는다.
- 동일 ticker의 여러 lot은 `trade_instance_id` / `position_id`로 구분한다.

---

## 4.3 `strategy_results.csv`

전략·버전당 **한 행**으로 저장한다.

필수 열:

```text
source_project
source_family
strategy_code
strategy_name
canonical_version
market

trade_count
start_date
end_date
trades_per_year

mean_trade_return
median_trade_return

mean_holding_day_return
median_holding_day_return

mean_holding_days
median_holding_days
holding_days_p25
holding_days_p75
holding_days_p90
max_holding_days

top_5pct_contribution

short_backtest_warning

source_file
source_note
```

### Trades / Year

```text
trades_per_year
= total completed trades / backtest duration in calendar years
```

Core Spec v6 기준을 따른다.

- 1 calendar year 미만이어도 계산한다.
- 이 경우 `short_backtest_warning = true`.

### 보유기간 통계

`holding_days`는 `actual_trade_records.csv`의 completed trade만 대상으로 계산한다.

```text
mean_holding_days
median_holding_days
holding_days_p25
holding_days_p75
holding_days_p90
max_holding_days
```

### 거래가 0건인 경우

Core Spec v6의 empty-set 규칙을 따른다.

- `trade_count = 0`
- `trades_per_year = 0`
- Mean / Median / 비율형 지표는 `null`/`NaN`
- 사람이 보는 보고서에서는 `N/A`

### Top 5% Contribution

`Top 5% Contribution`은 Core Spec v6의 Scorecard 항목에는 존재하지만 **정확한 계산식이 아직 명시되어 있지 않다.**

따라서 audit 전에는 임의의 공식을 새로 만들지 않는다.

처리 규칙:

1. 기존 프로젝트에 명시적인 공식이 있으면 그 공식을 사용하고 `source_note`에 출처를 기록한다.
2. 공식이 없다면 `top_5pct_contribution = null`로 두고
   `source_note`에 `TOP_5PCT_FORMULA_UNDEFINED`를 기록한다.
3. audit에서 공식이 확정된 뒤 모든 전략에 동일하게 적용한다.

---

## 4.4 `open_positions_at_end.csv`

백테스트 종료일까지 청산되지 않은 position을 별도로 저장한다.

필수 열:

```text
source_project
source_family
strategy_code
strategy_name
version

position_id
signal_id
market
ticker

signal_date
entry_date
entry_price_raw
entry_price_split_adj

last_backtest_date
last_valid_price_raw
last_valid_price_split_adj

holding_days_to_end
status
exit_pending_reason

source_file
```

`status`는 Core Spec v6에 따라 기본적으로:

```text
OPEN_AT_END
```

Completed trade 통계에는 포함하지 않는다.

---

## 4.5 `rejected_entry_candidates.csv`

Engine의 position limit 때문에 실제 Entry로 체결되지 못한 candidate를 저장한다.

Core Spec v6의 **Rejected Entry Candidate Event** 정의를 따른다.

즉 같은 `signal_id`가 3일 연속 유효 candidate로 반환되고 3일 모두 slot 부족으로 체결되지 않았다면 3개 event로 저장한다.

필수 열:

```text
source_project
source_family
strategy_code
strategy_name
version

market
ticker
date
signal_id
rank_score

available_slots
open_positions_count
rejection_reason

source_file
```

기본 `rejection_reason`:

```text
POSITION_LIMIT
```

NaN/Inf rank score처럼 candidate 자체가 invalid한 경우는 이 파일이 아니라 `engine_exceptions.csv`에 저장한다.

---

## 4.6 `data_exceptions.csv`

정상 거래일의 ticker-level 데이터 상태 문제를 기록한다.

필수 열:

```text
source_project
source_family
strategy_code
strategy_name
version

market
ticker
date

exception_type
attempt_count
listing_date
listing_date_source

action_taken
source_file
note
```

예상되는 `exception_type`:

```text
NOT_YET_LISTED
INSUFFICIENT_HISTORY
DATA_MISSING
```

주의:

- `MARKET_CLOSED`는 ticker-date 데이터 예외가 아니라 Calendar-level 개념이므로 기본적으로 이 CSV에 행으로 저장하지 않는다.
- `NOT_YET_LISTED`와 `INSUFFICIENT_HISTORY`는 Data Quality error가 아니다.
- `DATA_MISSING`만 Core Spec의 Data Quality 집계 대상이다.

---

## 4.7 `engine_exceptions.csv`

데이터 품질 문제와 별개인 Engine/Strategy contract 위반을 기록한다.

필수 열:

```text
source_project
source_family
strategy_code
strategy_name
version

date
market
ticker
signal_id
position_id

exception_type
details
action_taken
source_file
```

예:

```text
HOLDING_DAYS_ZERO
INVALID_RANK_SCORE_NAN
INVALID_RANK_SCORE_INF
DUPLICATE_SIGNAL_ID
ENGINE_INVARIANT_VIOLATION
```

이 행들은 정상 completed trade 통계에 섞지 않는다.

---

# 5. 결과 재현성과 출처

모든 산출물은 가능한 경우 다음을 추적할 수 있어야 한다.

```text
어떤 프로젝트에서 왔는가
→ 어떤 전략 family인가
→ 어떤 strategy/version인가
→ 어떤 원본 파일/실행 결과를 사용했는가
→ 어떤 실제 거래가 summary 지표에 포함됐는가
```

따라서 최소한 다음 필드는 가능한 모든 결과 파일에 유지한다.

```text
source_project
source_family
strategy_code
strategy_name
version 또는 canonical_version
source_file
```

---

# 6. 기존 결과 재사용

기존에 같은 전략/버전의 실제 체결 결과가 존재하면 우선 재사용한다.

단 다음을 검증한다.

```text
전략 정의가 동일한가
Universe가 동일한가
기간이 동일한가
Execution Model이 동일한가
position 제한이 동일한가
가격 기준이 동일한가
signal 선택 순서가 동일한가
```

위 조건이 다르면 같은 전략명이라도 동일한 결과로 간주하지 않는다.

기존 결과가 없을 때만 기존 전략 규칙을 그대로 사용해 재실행한다.

새 엔진을 임의로 만들거나 전략 규칙을 변경하지 않는다.

---

# 7. Audit에서 확인할 미정 항목

현재 이 문서에서 의도적으로 확정하지 않은 항목:

1. `Top 5% Contribution`의 정확한 계산식
2. Core Spec v6 §20의 기존 `trades.parquet / scorecard.csv / run_config.json / report.html`와
   이 문서의 출력 파일을 어떻게 병합할지
3. `actual_trade_records.csv`가 향후 `trades.parquet`를 대체할지, 또는 사람이 확인하기 위한 export 파일로 병행할지
4. `strategy_results.csv`가 향후 `scorecard.csv`를 대체할지, 또는 비교용 집계 파일로 병행할지

Audit에서는 위 항목을 포함해 중복 저장, source of truth 분산, 불필요한 파일 증가 여부를 우선 확인한다.
