# Strategy Evaluation — Glossary & 개념 보충 설명 (v6)

> `Core_Spec_v6.md`에서 쓰이는 핵심 용어. 코드 식별자는 영어 원문 유지, 설명은 한국어.
> Claude/Codex가 서로 다른 해석을 하지 않도록 동일 기준으로 사용할 것.
> v5 대비 변경/신규 용어에는 (v6 변경) 또는 (v6 신규) 표시.

## 아키텍처 / 역할 관련

**Strategy Interface (전략 인터페이스)**
Strategy가 Engine과 주고받는 입력/출력 형태를 정의한 규격. Strategy는 "무엇을 사고팔지"만 결정하고, 나머지(실행 순서, position 제한, 자본 규칙, 기록, 성과 계산)는 Engine이 담당한다. 출력에서 top-level `ranking_score`를 제거하고 `entry_candidates[].rank_score`만 남겼다 (같은 정보의 중복 표현 제거). `exit_scope`는 필수에서 선택(기본값 `LOT`)으로 변경했다. 메타데이터로 `required_lookback_sessions`(필수)가 추가됐다. **(v6 변경 — Critical 수정)** 입력 `open_positions`는 **pre-exit 상태**다. v5는 이를 "post-exit 상태"라고 서술했는데, Strategy가 그 호출에서 `exit_decisions`를 만들어야 하는 것과 모순되는 순환 구조였다 (post-exit 상태는 exit_decisions 실행 이후에만 존재 가능). Strategy 호출은 하루 1회를 유지하고, 실제 post-exit 상태 계산과 slot 제약 적용은 전적으로 Engine이 그 다음 단계에서 담당한다. (Core Spec §2, §4)

**required_lookback_sessions (필요 lookback 세션 수, v5 신규)**
Strategy가 자신의 지표 계산에 필요로 하는 과거 trading session 수를 스스로 선언하는 값. Strategy Interface의 필수 메타데이터. Engine은 이 값을 Regime 등 다른 lookback 요구사항과 함께 `max()`로 묶어 Warm-up Period(§13)를 산정한다.

**DataProvider Interface (데이터 제공자 인터페이스)**
특정 데이터 제공업체(Massive/Polygon 등)에 엔진 코드가 종속되지 않도록 만든 추상화 계층. 실제 Provider는 이 Interface를 구현한 Adapter 형태로 교체 가능해야 한다. 한 Backtest Run에서는 하나의 Provider만 사용하며, v1에서는 Provider 간 자동 fallback을 지원하지 않는다. (Core Spec §10)

**Adapter (어댑터)**
DataProvider Interface를 특정 실제 서비스(예: Polygon API)에 맞게 구현한 구체 클래스/모듈.

**Schema (스키마)**
데이터 구조의 형식적 정의. 이 프로젝트에서는 주로 Output Schema(§20)의 각 파일(`trades.parquet` 등) 내부 컬럼 구성을 가리킨다. v5 시점에도 파일 존재 여부만 확정, 세부 컬럼 스펙은 `[OPEN]`.

**Config Parameter (설정 파라미터)**
코드에 하드코딩하지 않고 실행 시점에 값을 바꿀 수 있도록 외부화한 설정값. 예: `max_concurrent_positions`, 사용할 Data Provider 이름.

**Backtest Run (백테스트 실행)**
하나의 설정값 조합(Provider, Universe, 파라미터 등)으로 처음부터 끝까지 실행한 백테스트 한 번의 단위.

## 데이터 관련

**raw_price (당시 실제 가격)**
그 날 실제로 시장에서 거래된 가격. 절대금액 기준 조건("주가 $20 이하")에 사용.

**split_adjusted_price (액면분할 보정 가격)**
과거 액면분할로 인한 인위적 가격 급변을 제거해, 과거-현재 가격을 비교 가능하게 만든 가격. 배당은 보정하지 않음. 이동평균/비율/trade_return 계산에 사용.

**dividend_adjusted / total_return_price (배당 보정 가격, 사용 안 함)**
split과 배당을 모두 보정한 가격. **기본적으로 사용하지 않는다.** 전략이 명시적으로 배당을 요구할 때만 예외.

**MARKET_CLOSED (시장 휴장, v6 재정의 — 레이어 분리)**
Trading Calendar(§11) 상 그 날짜가 애초에 거래일이 아닌 상태. **(v6 변경)** `NOT_YET_LISTED`/`DATA_MISSING`과 동급인 ticker-date 상태값이 아니라, 그보다 상위인 **Calendar-level** 개념이다. Trading Calendar가 이 날짜를 먼저 걸러내므로 ticker별 처리 자체가 시작되지 않는다 — 별도 상태값으로 "저장"할 필요 없이 Calendar 조회 결과로 취급한다. 정상적인 상태이며, 재시도 대상도 Data Quality 집계 대상도 아니다. (Core Spec §12)

**NOT_YET_LISTED (아직 상장 전)**
해당 ticker가 그 날짜 시점에 아직 상장되지 않아 데이터가 없는 상태. **Ticker-Date-level** 상태값 (MARKET_CLOSED와 레이어가 다름 — 위 참고). Current Universe(현재 S&P 500 스냅샷)를 과거 전체 기간에 그대로 적용하는 v1 설계(§17)에서 필연적으로 발생한다. `DATA_MISSING`과 달리 **Provider 오류가 아니므로** 재시도를 반복하지 않으며, Entry/Exit 평가 대상도 아니고, Data Quality의 DATA_MISSING 집계에도 포함하지 않는다. **(v6 변경)** 판별 시 `first valid price date`를 listing date로 자동 간주하지 않는다. DataProvider Interface의 `listing_date`(공식 metadata, 예: Massive Ticker Overview의 `list_date`)를 우선 사용하고, Provider가 이를 제공하지 않을 때만 first valid price date로 fallback 추정하며 이때는 `listing_date_source = INFERRED`로 명시하고 경고를 남긴다. (Core Spec §10, §12, §17)

**INSUFFICIENT_HISTORY (v6 신규)**
상장은 됐지만(`NOT_YET_LISTED`는 아니지만) 아직 Strategy가 선언한 `required_lookback_sessions`만큼의 valid history가 쌓이지 않아 Entry 후보 평가를 시작할 수 없는 상태. Ticker-Date-level 상태값이며, `history_ready = valid_history_sessions >= strategy.required_lookback_sessions`로 판별한다. Data Quality error가 아니고 `DATA_MISSING` 집계에도 포함하지 않는다. 개념적 전이 순서: `NOT_YET_LISTED → INSUFFICIENT_HISTORY → ELIGIBLE`. 다만 이는 "데이터가 충분히 있는가"만 확인하는 것이며, Strategy가 선언한 `required_lookback_sessions` 값 자체가 실제 지표 계산에 정말 충분한지(과소 선언 여부)는 여전히 검증하지 못한다 — 이 부분은 Strategy-Engine 간 contract로 남는다. (Core Spec §12, §13)

**DATA_MISSING**
정상적으로 가격 데이터가 있어야 하는 거래일인데, Provider가 최대 재시도(`max_attempts = 3`, 최초 요청 포함 총 3회 — v5에서 명확화) 후에도 데이터를 가져오지 못한 상태. 해당 ticker/date는 그날 거래(Entry/Exit 모두)에서 제외(pass)하되, 전체 백테스트는 중단하지 않는다. 기존 보유 position은 그대로 유지된다. **(v5 변경)** MARKET_CLOSED, NOT_YET_LISTED와 명확히 구분되는 세 번째 상태값으로 재정의됐다. v2에서는 `NO_LONGER_LISTED`/`DELISTED`가 이 체계에 추가될 예정.

**max_attempts (v5 신규 — 기존 "최대 3회 재시도" 표현 대체)**
```
max_attempts = 3
```
데이터 요청 시 **최초 요청을 포함해 총 3번까지** 시도한다는 의미로 통일된 표현. "최초 요청 + 재시도 3회(총 4회)"가 아님에 주의.

**Trading Calendar (거래일 캘린더)**
어떤 날짜가 실제 거래일인지 정의하는 달력 체계. 미국 정규 주식시장(US Equities, `America/New_York` 기준) 캘린더를 사용하며, 조기폐장일도 1 trading session으로 계산한다.

**point_in_time_universe (과거 시점 실제 투자 가능 종목 목록)**
특정 과거 날짜에 실제로 거래 가능했던 종목 집합. 상장폐지된 종목, 그 시점엔 아직 상장 안 된 종목 처리가 핵심. v2 단계에서만 사용.

**Current Universe (현재 시점 유니버스)**
v1에서 사용하는 종목 집합. 이 프로젝트의 v1 기본값은 **실행 시점(run 시작 시점)의 S&P 500 구성종목**(ETF 제외, 개별 주식만)이다. 이를 과거 전체 기간에 그대로 적용하기 때문에 `NOT_YET_LISTED` 케이스가 필연적으로 발생한다 (v5에서 이 인과관계 명시).

**Universe Snapshot (유니버스 스냅샷)**
Current Universe를 실행 시점에 고정해 기록해 둔 것. `universe_name`, `universe_as_of_date`, `universe_symbols`로 `run_config`에 반드시 저장한다.

**survivorship_bias (생존자 편향)**
현재까지 살아남은 종목만 사용해서 과거 전략 성과가 실제보다 좋게 보이는 편향. v1 리포트에는 반드시 `SCREENING ONLY`라고 표시하고, 최종 결론이 아니라 전략 후보 선별용으로만 취급한다.

**look-ahead bias (미래 정보 사용 편향)**
계산 시점에 실제로는 알 수 없었던 미래 정보를 사용하는 것. "당일 종가로 signal 계산 + 당일 종가로 체결" 단순화는 엄밀히는 여기 해당하지만, 모든 전략에 동일하게 적용하면 **상대 비교** 용도로는 허용된다 (절대 수익 추정에는 금지).

**Warm-up Period (준비 기간)**
지표 계산에 필요한 과거 데이터를 미리 확보하기 위한 기간으로, 실제 거래 성과 집계에는 포함하지 않는다.
```
required_warmup = max(strategy.required_lookback_sessions, regime_required_lookback_sessions, ...)
```
**(v5 변경)** Regime Model v1의 lookback은 `regime_required_lookback_sessions = 220` (200DMA + 20 trading sessions 전 200DMA 비교용)으로 확정됐다. Warm-up 기간에는 거래하지 않으며, **이 기간에는 Position 자체가 생성되지 않으므로 Entry Regime 값도 존재하지 않는다** (v4에서 "Warm-up 중엔 UNKNOWN"이라고 서술했던 부분은 부정확했음 — v5에서 정정. UNKNOWN은 평가 기간 중 데이터 문제 전용 개념).

## Position / 거래 관련

**position (lot)**
개별 매수 단위. 같은 종목을 여러 날 나눠 산 경우, 각각 독립된 position(lot)으로 취급. "종목 수"와 "position 수"는 다른 개념.

**signal_validity (신호 유효기간)**
매수 신호가 발생한 뒤 언제까지 그 신호가 유효한지. 이는 **Strategy의 책임**이며 Engine은 관여하지 않는다. Engine은 매일 "오늘 기준으로 유효한 candidate"만 Strategy로부터 전달받는다.

**Rejected Entry Candidate Event (v6 — 집계 단위 확정, 기존 "rejected_signal" 대체)**
10 position(또는 unconstrained가 아닌 경우 설정된 한도) 초과로 순위 밖으로 밀려 체결되지 못한 entry_candidate. Engine-level의 별도 carry-forward 규칙은 두지 않는다. **(v6 확정)** Scorecard 집계 단위는 **unique signal이 아니라 날짜별 event**다 — 같은 signal이 signal_validity에 의해 3일 연속 후보로 반환되고 3일 모두 slot 부족으로 못 샀다면 **3건**으로 집계한다. 고유 signal 단위 분석이 필요하면 `signal_id`로 후순위 별도 분석을 추가할 수 있다.

**rank_score 방향 및 tie-break (v6 신규 — 전역 규칙 확정)**
전역 규칙: **rank_score는 높을수록 entry priority가 높다.** 반대 방향 지표를 쓰는 Strategy는 스스로 변환해서 반환해야 한다. 동률 처리는 `rank_score → strategy tie-break → ticker alphabetical → signal_id` 4단계로 확정했다 (v5는 3단계까지만 있어 같은 ticker에서 발생한 두 signal의 동률을 풀 수 없었다). `signal_id`는 같은 Strategy/Backtest Run 내에서 candidate list 안에 중복되지 않아야 한다. NaN/Inf rank_score는 정상 후보로 받지 않고 invalid candidate로 로그 처리한다. (Core Spec §9)

**exit_scope (청산 범위, v5 변경)**
```
LOT         → 개별 position만 청산
TICKER_ALL  → 해당 ticker의 모든 position 일괄 청산
```
~~CUSTOM~~ **(v5에서 제거)** — Strategy가 이미 `open_positions`를 입력받으므로, 복잡한 청산 조건은 Strategy 내부에서 판단한 뒤 구체적인 `position_id` 여러 개를 `LOT` exit으로 반환하는 방식으로 처리한다. Engine은 strategy-specific한 커스텀 의미를 해석하지 않는다. 전략이 지정하지 않으면 기본값은 `LOT` (Strategy Interface에서도 선택 필드로 통일).

**max_concurrent_positions (동시 보유 포지션 한도)**
동시에 보유 가능한 position(lot) 수의 상한. 기본 10, config parameter로 구현.

**available_slots (v6 — unconstrained mode 분기 추가)**
```
if max_concurrent_positions is None:
    available_slots = UNLIMITED
else:
    available_slots = max_concurrent_positions - len(open_positions)
```
Exit 단계가 모두 끝난 뒤(post-exit portfolio state 기준)의 실제 open_positions 개수로 계산한 값. Entry 처리는 이 값 한도 내에서만 이뤄진다. "Exit 예정"이 아니라 "실제로 체결에 성공한 Exit 결과"만 반영한다는 점이 핵심. **(v6 변경)** v5는 `max_concurrent_positions = None`(unconstrained mode)일 때 이 계산식이 성립하지 않는 결함이 있었다 — v6에서 분기 추가로 수정. 이에 따라 `Peak Used Capital ≤ Reference Capital($20,000)` 검증도 **constrained mode에서만** 적용하도록 범위를 명확히 했다 (unconstrained에서는 초과가 정상).

**OPEN_AT_END**
백테스트 종료일까지 Exit되지 않은 position에 부여하는 상태값. 강제 청산하지 않으며, Total Completed Trades·통계에서 제외되고 `Open Positions at End`로 별도 집계된다. **(v5 명확화)** 종료 시점에 DATA_MISSING이었든 전략이 단순히 청산하지 않았든, 원인과 무관하게 동일하게 `OPEN_AT_END`로 기록한다 — 원인 구분은 status 필드가 아니라 Data Quality 로그에서 별도로 추적한다.

**Engine invariant violation (v5 신규)**
Engine 설계상 발생해서는 안 되는 상태가 실제로 발생한 경우를 가리키는 표현. 예: `HoldingDays = 0`인 completed trade. 이런 경우는 정상적으로 처리해야 할 케이스가 아니라 **구현 버그의 신호**로 취급하며, 별도 에러 로그로 남기고 Scorecard 통계에는 포함하지 않는다.

**Peak Same-Ticker Positions**
백테스트 전체 기간 중, 한 ticker가 동시에 보유한 position 개수의 최댓값. 진단용 보조지표.

**Peak Ticker Concentration**
어느 시점이든, 전체 보유 position 중 한 ticker가 차지하는 비율의 최댓값. 진단/경고용으로만 사용하며 전략 순위 산정에는 쓰지 않는다.

**Reference / Notional Position Size (v5 신규 명시)**
$2,000이라는 값은 실제 매수 금액이 아니라, 전략 간 비교를 위한 **가상의 기준 금액**이다. v1은 정수 주식 배정이나 fractional share 문제를 다루지 않으므로, 주가가 $2,000을 넘는다는 이유만으로 종목을 매매 후보에서 제외하지 않는다. `Used Capital = number_of_open_positions × $2,000`으로 notional 값을 계산한다. 실제 정수 주식 매수 가능 여부는 Portfolio Simulation 단계에서 다룬다.

## Regime 관련

**entry_regime (진입 시점 시장 국면)**
포지션이 진입된 시점의 Analysis Regime. 거래 기록에 고정 라벨로 붙는다. 보유 중 Regime이 바뀌어도 이 값은 바뀌지 않는다.

**Analysis Regime vs Strategy Regime Filter (두 가지 용도 구분)**
- Analysis Regime: 사후 분석용 라벨. 매매 결정에 영향 없음. 기본값.
- Strategy Regime Filter: 전략이 명시적으로 사용하는 경우. 반드시 **당시 시점까지의 정보만으로** 사전에 계산해야 함 (look-ahead 방지).

**Regime Model v1 (project default)**
이 프로젝트가 기본으로 채택한 BULL/BEAR/SIDEWAYS/UNKNOWN 분류 기준. 금융권의 절대적 공식 표준이 아니라 이 프로젝트만의 default 모델. lookback 요구사항은 `regime_required_lookback_sessions = 220`.

**UNKNOWN (v5 재정의, v6 보강)**
평가 기간 **중** SPY 데이터 부족, 필요한 Regime 데이터 누락, Regime 계산 실패 등으로 정상적으로 분류할 수 없는 경우에만 사용한다. **Warm-up 기간과는 무관한 개념이다** — Warm-up 중에는 애초에 거래(및 그에 딸린 Entry Regime 필드)가 생성되지 않으므로 "UNKNOWN으로 표시된다"는 표현 자체가 성립하지 않는다 (v4의 서술을 v5에서 정정). **(v6 신규)** Analysis Regime = UNKNOWN 자체는 Engine의 Entry/Exit 처리를 차단하지 않는다 (Analysis Regime은 기본적으로 진단/사후분석용). Strategy가 Strategy Regime Filter로 UNKNOWN을 실제 매매 조건에 쓰는 경우의 처리는 Strategy 자체 책임.

**Regime 경계값 (v5 확정)**
`SPY Close == SPY 200DMA`인 경우, BULL/BEAR 조건 어느 쪽도 충족하지 않으므로 SIDEWAYS로 분류된다. 이는 **의도된 규칙**으로 확정되었다 (우연한 부작용이 아님).

## Corporate Action 관련

**corporate_action_flag**
거래 레코드에 붙는 안전망 플래그 (NONE/SPLIT/OTHER). split을 사전에 데이터로 반영하는 게 1차 방법이고, 이 플래그는 그래도 남는 이상치를 잡아내는 2차 안전망.

**trade_return (v5 — 필드명 확정, 기존 `TradeReturn`/`Position.Return`을 대체)**
```
trade_return = split_adjusted_exit_price / split_adjusted_entry_price - 1
```
거래 하나의 수익률. raw price가 아니라 **split-adjusted price**로 계산한다. Position 레코드의 필드명으로 `trade_return`을 사용한다 (기존 `Return`이라는 모호한 이름 대신 — 어떤 수익률인지 명확히 하기 위함).

## 기타

**Trades/Year (연간 거래 빈도)**
`Total completed trades ÷ Backtest duration(년)`. 분모는 전체 백테스트 기간(calendar span) 기준. Universe 크기가 기간 중 바뀌면 왜곡될 수 있음 (알려진 한계). **(v6 확정)** Backtest duration이 1 calendar year 미만이어도 계산 자체는 막지 않는다. 다만 `SHORT_BACKTEST_WARNING` 플래그를 report/scorecard에 표시해, 1년 미만 데이터를 연율화한 값임을 경고한다.

**HoldingDayReturn (보유일 환산 수익률, v5 — 불변조건 명시)**
```
HoldingDayReturn = (1 + trade_return)^(1/HoldingDays) - 1
```
거래 수익률을 보유 기간으로 나눠, 서로 다른 보유 기간의 거래를 비교 가능하게 만든 지표. **불변조건: 정상적인 completed trade는 항상 `HoldingDays >= 1`이다** (Daily Execution Order상 당일 진입-당일 청산이 구조적으로 불가능하기 때문). `HoldingDays = 0`이 발생하면 이는 정상 케이스가 아니라 **Engine invariant violation**으로 처리한다 (Same-Day Trade라는 별도 카테고리를 만들지 않음).
