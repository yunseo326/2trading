# Strategy Evaluation — Core Spec (v6, Consolidated for Engine Implementation)

> 이 문서는 `Core Spec v5` + v5 audit(Claude 1차 audit + Codex 2차 audit, 결정 11건)을 **하나로 병합**한 버전이다.
> v5 audit에서 나온 Critical 1건(Strategy Interface pre/post-exit 순환 문제)과 Important 3건은 이번 라운드에서 CLOSED 처리했다. 세부 내역은 문서 끝 "v5 → v6 변경 이력"을 참고.
> **주의:** v5 자체 내장 audit 섹션은 "이번 라운드 Critical 없음"이라고 결론 냈으나, 이는 틀린 결론이었다 — §2/§4의 pre-exit/post-exit 순환 문제를 놓쳤다. v6에서 정정한다.
> 엔진 구현자(Claude Code/Codex)는 **이 v6 문서를 1차 기준**으로 삼는다. v5/그 이전 대화는 참고용으로만 취급한다.
> **문서 갱신 원칙(계속 유지):** 대화에서 뭔가 확정될 때마다 스펙 파일을 그 자리에서 갱신한다. 확정 전까지는 코드에 반영하지 않는다.

---

## 0. 목적
Portfolio 성과가 아닌 **전략 자체의 signal 품질 + 자본 효율**을 평가한다. Research-mode: 현실 체결의 엄밀한 재현이 아니라, 전략 아이디어를 빠르게 상대 비교하기 위한 단순화된 모델.

## 1. Execution Model
- 기본 단위: Daily. Signal 판단과 체결 모두 **당일 Close 기준**으로 단순화.
- **명시적 주의:** 이 단순화는 엄밀히는 look-ahead에 가깝다. "전략 A vs 전략 B 상대 비교"에서는 허용되지만, **절대 수익 추정에는 사용 금지**. Portfolio 단계로 갈 때는 Next-Open 등 실제 execution model로 교체해야 한다. 엔진은 이 가정을 모든 전략에 동일하게 적용해야 한다 (일부만 다르게 처리 금지).
- Intraday / tick / extended-hours는 범위 제외. 일봉으로 검증 어려운 전략은 별도 후보 태그로 표시하고 이번 평가에서 제외.

## 2. Strategy Interface

**역할 분리 원칙:**
- **Strategy**는 "무엇을 사고팔지"만 결정한다.
- **Engine**은 실행 순서, position 제한, 자본 규칙, 기록, 성과 계산을 전담한다.

**Strategy 입력:**
| 필드 | 필수/선택 | 설명 |
|---|---|---|
| `date` | 필수 | 오늘 날짜 (신호 평가 기준일) |
| `market_data` | 필수 | 해당 시점까지 사용 가능한 시장 데이터 (OHLC 등) |
| `open_positions` | 필수 | 오늘 시작 시점(어제 종료 상태) 기준 현재 보유 중인 position 목록 — **pre-exit 상태** (v6, §4 참고. v5에서 "post-exit 상태"로 잘못 서술되어 있던 부분을 Critical로 정정: Strategy가 exit_decisions를 만들기 전이므로 입력은 논리적으로 pre-exit일 수밖에 없다) |
| `strategy_parameters` | 필수 | 전략별 설정값 |
| `regime` | 선택 | Strategy Regime Filter를 쓰는 전략만 사용 (§13 참고) |

**Strategy 메타데이터 (v5 신규 — Warm-up 계산용, 매일 호출과는 별개로 1회성 선언):**
| 필드 | 필수/선택 | 설명 |
|---|---|---|
| `required_lookback_sessions` | **필수** | 이 전략이 지표 계산에 필요로 하는 과거 trading session 수. Warm-up Period 산정에 사용 (§15). |

**Strategy 출력 (v5 변경 — 문제 A 반영):**
| 필드 | 필수/선택 | 설명 |
|---|---|---|
| `entry_candidates` | 필수(없으면 빈 배열) | 오늘 진입 후보 목록 |
| `exit_decisions` | 필수(없으면 빈 배열) | 오늘 청산 결정 목록 |

> ~~top-level `ranking_score`~~ — **삭제 (v5, 문제 A CLOSED).** Ranking score는 candidate 단위 값이므로 `entry_candidates[].rank_score`만 유지한다. top-level과 candidate-level에 같은 정보가 중복 표현되던 문제를 해소.

**Entry candidate 최소 필드:**
| 필드 | 필수/선택 |
|---|---|
| `ticker` | 필수 |
| `signal_id` | 필수 |
| `rank_score` | 필수 |
| `signal_context` | 필수(값은 전략 자유, 최소 빈 dict라도 존재해야 함) |

**Exit decision 최소 필드 (v5 변경 — 문제 B 반영):**
| 필드 | 필수/선택 |
|---|---|
| `position_id` 또는 `ticker` | 필수 (`exit_scope`에 따라 어느 쪽이 필요한지 결정 — §9 참고) |
| `exit_scope` | **선택, 기본값 `LOT`** (§9와 정합성 확보 — v4에서 Interface는 "필수", §8/§9는 "미지정 시 LOT"이라 서로 충돌했던 문제 CLOSED) |
| `exit_reason` | 필수 |

- **Engine 호출 계약:** Engine은 매일 Strategy에게 "오늘 기준으로 유효한 Entry Candidate/Exit Decision을 반환하라"고 요청한다. Strategy는 이미 유효성 필터링이 끝난 결과만 반환한다 — Engine은 과거 signal을 별도로 보관/연장하지 않는다.

## 3. Signal Validity — 책임 소재
- `signal_validity`(신호 유효기간)는 **Strategy의 책임**이다. Engine은 관여하지 않는다.
- `SAME_DAY_ONLY`, `3_TRADING_DAYS`, `WHILE_CONDITION_TRUE` 등의 차이는 Strategy 내부에서 처리하며, Engine에는 이런 구분이 노출되지 않는다 — Engine이 보는 것은 "오늘 유효한 candidate 목록"뿐이다.
- **Rejected Signal 처리:** 순위 밖으로 밀려 매수되지 못한 signal에 대해 Engine-level carry-forward 규칙은 두지 않는다. "탈락"이 아니라 "그날 기회를 놓친 것"이며, 다음날 Strategy가 조건을 재계산해 다시 후보로 반환하는지는 전적으로 Strategy 로직에 달려 있다.
- **Rejected Entry Candidate Event 정의 (v6 신규 — 문제 [Important-7] CLOSED, §19 F "Rejected Signals" 지표의 집계 단위 확정):** Scorecard의 해당 지표는 **unique signal 기준이 아니라 날짜별 event 기준**으로 집계한다.
```
Rejected Entry Candidate Event
= 해당 거래일에 Strategy가 유효하다고 반환한 entry_candidate 중,
  position limit(available_slots 부족) 때문에 체결되지 못한 candidate 1건
```
  같은 signal이 signal_validity에 의해 3일 연속 유효 candidate로 반환되고 3일 모두 slot 부족으로 체결되지 못했다면 **3건**으로 집계한다 (1건이 아니다). signal 단위(고유 signal이 놓친 횟수)로 보고 싶다면 `signal_id` 기준으로 별도 분석을 추가할 수 있으나, 이는 v1 필수 지표는 아니다.

## 4. Daily Execution Order (v6 — 문제 [Critical-1] CLOSED: pre/post-exit 순환 구조 제거, Strategy 호출 시점 명시)
```
0. Strategy 호출 (하루 1회만)
   입력: date, market_data, open_positions = pre-exit current open positions (오늘 시작 시점 보유 목록)
   출력: exit_decisions, entry_candidates
1. Exit Decisions 처리
   1a. 각 Exit Decision에 대해 실제 체결 시도
   1b. 성공 → position을 open_positions에서 제거, status 갱신
   1c. 가격 데이터 문제로 체결 불가 (§14 상태값 참고) → position은 open_positions에 그대로 유지
2. Exit 단계가 모두 끝난 뒤, 현재 open_positions를 다시 계산 (post-exit portfolio state)
3. available_slots 계산 (§5 참고 — unconstrained 모드 처리 포함)
4. Entry 처리: 0단계에서 이미 받아둔 entry_candidates를 §9 Ranking 규칙으로 정렬해 available_slots 한도 내에서 체결
```
- **Critical 정정 (v6):** v5는 §2에서 Strategy 입력 `open_positions`를 "post-exit 상태"라고 서술하면서, 같은 호출에서 Strategy가 `exit_decisions`를 반환하도록 요구했다. 이는 순환 구조다 — post-exit 상태는 exit_decisions가 실행된 *이후*에만 존재할 수 있는데, exit_decisions는 그 이전에 Strategy가 만들어야 한다. v6는 Strategy 호출을 **하루 1회**로 유지하되, 입력은 **pre-exit 상태**로 통일한다. Strategy는 entry_candidates만 "후보"로 제시하고, 실제 자본/slot 제약 적용(3~4단계)은 전적으로 Engine이 담당하므로, Strategy가 post-exit 상태를 알아야 할 이유 자체가 없다 (역할 분리 원칙, §2와 정합).
- **핵심 원칙 (유지):** capital slot은 "Exit 예정"이 아니라 **실제로 체결에 성공한 결과**를 기준으로 계산한다. 즉 3단계의 `available_slots`는 1~2단계가 끝난 뒤의 실제 상태를 반영한 값이며, Exit이 데이터 문제로 실패한 경우 그 position은 계속 slot을 점유한 것으로 취급된다.
- **하루 동일 종목 entry-exit 사이클 제한 (§7과 연결):** 이 순서상 오늘 Entry된 position은 같은 날 다시 Exit 대상이 될 수 없다 (Exit 단계가 Entry보다 먼저, 하루에 한 번만 실행되므로). 이로부터 **HoldingDays >= 1이 정상 거래의 불변조건(invariant)**이 된다 (§6 참고).

## 5. Capital (v5 — 문제 F 반영)
| 항목 | 값 |
|---|---|
| Reference capital | $20,000 (고정, 복리 없음) |
| Reference position size | $2,000 (notional — 아래 설명 참고) |
| Max concurrent positions | 파라미터화, 기본값 10 |
| 이전 거래 손익 | 다음 거래 크기에 영향 없음 |

- **Reference/Notional Position Size의 의미 (v5 신규 명시, 문제 F CLOSED):**
  - $2,000은 실제로 그만큼의 주식을 매수한다는 뜻이 아니라, 전략 간 비교를 위한 **가상의 기준 금액(notional)**이다.
  - v1은 정수 주식 배정(정확히 몇 주를 살 수 있는지)이나 fractional share 문제를 다루지 않는다 — 이는 Portfolio Simulation 단계로 미룬다.
  - **주가가 $2,000을 넘는다는 이유만으로 종목을 매매 후보에서 제외하지 않는다.** (예: 주가 $3,000짜리 종목도 "$2,000 notional 만큼 매수했다고 가정"하고 수익률을 계산한다.)
  - `Used Capital = number_of_open_positions × $2,000` (notional 값의 단순 합산)으로 계산한다.
- 핵심 평가는 % return 기준.
- `max_concurrent_positions`는 하드코딩 금지, config parameter로 구현. Unconstrained 모드(제한 없음)로 토글 가능하게 만들되, 기본 실행은 constrained(10)만 돌리고 unconstrained는 필요 시에만 실행.
- **available_slots 계산 (v6 신규 — 문제 [Important-4] CLOSED, unconstrained mode 처리 누락 수정):**
```
if max_concurrent_positions is None:      # unconstrained mode
    available_slots = UNLIMITED           # Entry 단계에서 ranking 순으로 entry_candidates 전부 체결 시도
else:
    available_slots = max_concurrent_positions - len(open_positions)   # post-exit 기준, §4 3단계
```
  v5는 `available_slots = max_concurrent_positions - len(open_positions)`만 정의해, unconstrained 모드(`max_concurrent_positions = None`)에서 계산 자체가 성립하지 않는 결함이 있었다.
- **Peak Used Capital 검증 범위 (v6 신규 — 문제 [Important-4] CLOSED):** §19 F의 `Peak Used Capital ≤ $20,000` 검증은 **constrained mode(기본 10 position)에서만** 적용한다. Unconstrained mode에서는 position 수 제한이 없으므로 Used Capital이 $20,000을 넘는 것이 정상이며 오류가 아니다.

## 6. Holding Day Return (v5 — 문제 C2 CLOSED)
```
HoldingDayReturn = (1 + trade_return)^(1/HoldingDays) - 1
```
- Mean/Median 집계. Holding Days = Entry 체결 session → Exit 체결 session 사이 trading-session 간격.
- **불변조건 (v5 확정):** §4의 실행 순서상 정상적인 completed trade는 반드시 `HoldingDays >= 1`이어야 한다.
- **HoldingDays = 0이 발생하는 경우 (v5 확정, 별도 Same-Day Trade 규칙을 만들지 않음):** 이는 정상 거래로 취급하지 않고 **Engine invariant violation(엔진 불변조건 위반) / implementation error**로 기록한다. 즉 이 상황이 실제로 발생했다면 Engine 구현에 버그가 있다는 신호이지, 처리해야 할 정상 케이스가 아니다. Scorecard 계산에 이 거래가 섞여 들어가서는 안 되며, 별도 에러 로그로 남긴다.
- **trade_return 계산 기준 (v5 — 필드명 변경, 문제 4 CLOSED):**
```
trade_return = split_adjusted_exit_price / split_adjusted_entry_price - 1
```
  `Position.trade_return` 필드로 확정한다 (기존 `Return`이라는 모호한 이름 대신 — 아래 §7 참고).

## 7. Positions
- 제한 대상은 "종목 수"가 아니라 "position(lot) 수".
- 동일 종목 복수 position 허용 (독립 lot).
- 같은 날 Exit 후 같은 종목 재진입 허용 — 단, 하루 동일 종목당 entry-exit 사이클은 최대 1회로 제한 (경계값 진동으로 인한 무한 루프 방지). 초과 시도는 무시하고 로그만 남긴다.
- **동일 종목 집중:**
  - 한 ticker에 10개 position이 전부 몰려도 **Engine은 막지 않는다.** 매매 제한을 추가하지 않는다.
  - 대신 Scorecard 보조지표로 다음 두 지표를 추가한다:
    - `Peak Same-Ticker Positions` (한 ticker가 동시에 보유한 최대 position 수)
    - `Peak Ticker Concentration` (해당 시점 전체 position 중 그 ticker가 차지하는 비율의 최대값)
  - 이 두 지표는 **전략 순위 산정에는 쓰지 않는다.** 진단/경고용으로만 사용.

**Position 필드 (v5 — `trade_return`, `status` 세분화 반영):**
```
Position ID
Ticker
Entry Date
  entry_price_raw
  entry_price_split_adj
Entry Signal / Entry Rank / Entry Context
Entry Regime          (진입 시점 Analysis Regime, §13 참고)
Exit Rule / Exit State
Exit Date
  exit_price_raw
  exit_price_split_adj
Holding Days           (정상 거래는 항상 >= 1 — §6 불변조건)
trade_return           (= split_adjusted_exit_price / split_adjusted_entry_price - 1, §6)
corporate_action_flag  (NONE / SPLIT / OTHER)
status                 (COMPLETED / OPEN_AT_END — §16 참고. DATA_MISSING으로 인한 거래 스킵은 position 자체를 만들지 않음)
```

## 8. Exit Scope (v5 — 문제 6 CLOSED: CUSTOM 제거)
```
LOT         → 조건을 만족한 개별 position만 청산
TICKER_ALL  → 해당 ticker의 모든 position 일괄 청산
```
- ~~CUSTOM~~ — **제거 (v5).** Strategy는 이미 `open_positions`를 입력으로 받으므로, "특정 날짜에 진입한 lot만 청산" · "특정 Entry Context를 가진 lot만 청산" 같은 복잡한 조건도 Strategy 내부에서 판단할 수 있다. Strategy가 대상 `position_id`를 직접 골라 `LOT` exit을 여러 개 반환하면 된다. **Engine은 strategy-specific한 커스텀 청산 의미를 해석하지 않는다** — Engine이 이해해야 하는 Exit Scope는 `LOT`과 `TICKER_ALL` 둘뿐이다.
- **기본값:**
```
default_exit_scope = LOT
```
  전략이 별도로 exit_scope를 지정하지 않으면 Engine은 `LOT`을 적용한다 (§2 Exit decision 필드와 정합성 확보 — 문제 B CLOSED).
- holding-period 기반 exit도 position(lot)별 독립 계산.
- **Exit decision 필드와의 연결(§2):** `exit_scope = LOT`이면 `position_id`가 필요, `TICKER_ALL`이면 `ticker`만으로 충분하다. CUSTOM이 사라졌으므로 "제3의 식별 방식이 필요한 경우"라는 v4의 미정 항목([OPEN] 2번)은 자동 해소된다.

## 9. Ranking (v6 — 문제 [Important-6] CLOSED: 방향성 미정 + 동률 처리 불완전 수정)
- **전역 규칙 (v6 신규):** `rank_score`는 **높을수록 우선순위가 높다** (higher rank_score = higher entry priority). Strategy가 반대 방향 metric(값이 낮을수록 좋은 지표 등)을 쓴다면, Strategy 자신이 이를 "높을수록 좋음" 방향으로 변환해서 반환할 책임이 있다. v5는 이 방향을 명시하지 않아 구현자마다 다르게 해석할 여지가 있었다.
- **동률 처리 순서 (v6 — 4단계로 확장):**
```
1. rank_score (높은 값 우선)
2. Strategy가 정의한 추가 tie-break
3. ticker alphabetical
4. signal_id (v6 신규 — 최종 fallback)
```
  같은 날 같은 ticker에서 두 candidate의 rank_score와 strategy tie-break가 모두 같을 경우(예: 같은 ticker에서 발생한 서로 다른 signal), 3번까지도 동률이 풀리지 않는다. `signal_id`는 최소한 같은 Strategy/같은 Backtest Run 안에서 deterministic하게 식별 가능해야 하며, 동일 candidate 목록 안에서 중복되면 안 된다.
- **NaN/Inf rank_score (v6 신규):** `rank_score`가 NaN 또는 Inf인 candidate는 정상 후보로 ranking에 포함하지 않는다. Invalid candidate로 별도 로그에 기록하고 그날 Entry 평가 대상에서 제외한다 (Data Quality 로그와는 별도 트랙).

## 10. Data Provider
> 특정 데이터 제공자에 엔진을 종속시키지 않기 위한 추상화 계층.

- **DataProvider Interface**를 둔다. 실제 Provider 구현체는 교체 가능해야 한다.
- 한 번의 **Backtest Run** 안에서는 **하나의 Provider만** 사용한다.
- **Provider 자동 fallback은 v1에서 사용하지 않는다** (Provider가 실패해도 다른 Provider로 자동 전환하지 않음).
- **재시도 횟수 정의 (v5 명확화, 문제 D 반영):**
```
max_attempts = 3
```
  즉 **최초 요청을 포함해 총 3번까지** 요청한다 ("최초 요청 + 재시도 3회"가 아니라, 최초 요청이 1회차로 카운트되는 총 3회). 3번째 시도까지 실패하면 `DATA_MISSING`으로 기록한다 (§14 상태값 정의 참고).
- 첫 구현 후보는 Massive/Polygon 계열이지만, Provider 자체는 config로 관리한다.
- `run_config`에 사용한 Provider를 반드시 기록한다.

## 11. Trading Calendar
- Market = US Equities
- Timezone = `America/New_York`
- Regular trading session 기준. Extended-hours는 v1 제외.
- 미국 정규 주식시장 Trading Calendar(NYSE 캘린더)를 사용한다.
- 조기폐장일도 1 trading session으로 계산한다 (시간 길이가 아니라 "거래일 존재 여부"로 카운트).

## 12. 데이터 상태값 (v6 — 문제 [Important-2, Important-3, Nice-to-have-1] CLOSED: 레이어 분리 + INSUFFICIENT_HISTORY 추가)
> v4까지는 "시장 휴장 vs 데이터 누락" 2분법이었으나, Current Universe를 과거 전체 기간에 그대로 적용하는 v1 설계(§17)상 추가 케이스가 필요하다.

- **v6 정정 (Nice-to-have-1 CLOSED):** `MARKET_CLOSED`는 `NOT_YET_LISTED`/`DATA_MISSING`과 동급인 "ticker-date 상태값"이 아니라, 그보다 상위 레이어인 **Calendar-level** 개념이다. Trading Calendar(§11)가 휴장일을 먼저 걸러내면 그 날짜는 애초에 ticker별 처리 자체를 시작하지 않는다. 즉 **저장이 필요한 상태값이 아니라 Calendar 조회 결과**다. 반면 `NOT_YET_LISTED` / `INSUFFICIENT_HISTORY` / `DATA_MISSING`은 **Ticker-Date-level** 상태값으로 실제 거래일 안에서 ticker별로 판정된다.

**Ticker-Date-level 상태값 (거래일로 확정된 날짜에 한해 판정):**

| 상태값 | 의미 | 재시도 여부 | Entry/Exit 평가 대상 | Data Quality(DATA_MISSING) 집계 포함 여부 |
|---|---|---|---|---|
| `NOT_YET_LISTED` | 해당 ticker가 그 날짜엔 아직 상장 전 | **반복하지 않음** | 아니오 | **아니오** |
| `INSUFFICIENT_HISTORY` (v6 신규) | 상장은 됐지만 `required_lookback_sessions`만큼의 valid history가 아직 안 쌓임 | 해당 없음 | 아니오 (Entry 후보 평가 자체를 시작하지 않음) | 아니오 |
| `DATA_MISSING` | 정상적으로 가격이 있어야 하는 날짜인데 Provider가 못 가져옴 | `max_attempts = 3`까지 시도 (§10) | 아니오 (그날은 스킵) | 예 |
| (판정 없음) | 위 셋에 해당하지 않으면 `ELIGIBLE` — Entry/Exit 평가 대상 | — | 예 | — |

- **개념적 전이 순서 (v6 신규, 문제 [Important-3] 일부 완화):**
```
NOT_YET_LISTED → INSUFFICIENT_HISTORY → ELIGIBLE
```
  별도 상태 enum으로 저장할 필요는 없고, ticker별 `history_ready = valid_history_sessions >= strategy.required_lookback_sessions` boolean 하나로 충분하다. `history_ready = false`이면서 상장은 된 상태가 `INSUFFICIENT_HISTORY`다. 이는 Data Quality error가 아니며 `DATA_MISSING` 집계에 포함하지 않는다.
  - **주의 (§13, [Important-3]과 연결):** 이 검사는 Engine이 "데이터가 충분히 쌓였는가"만 확인하는 것이며, Strategy가 선언한 `required_lookback_sessions` 값 자체가 실제 지표 계산에 충분한지(과소 선언 여부)는 여전히 검증하지 못한다. 이 부분은 Strategy-Engine 간 contract로 남긴다 (§13 참고, 완전히 CLOSED된 문제 아님).
- **`NOT_YET_LISTED` 판별 방법 및 출처 (v6 — 문제 [Important-2] CLOSED):** `first valid price date`를 listing date로 자동 간주하지 않는다. DataProvider Interface(§10)에 다음 security metadata 필드를 요구한다:
```
security_metadata:
    listing_date
    delisting_date (optional)
    listing_date_source   # "PROVIDER" | "INFERRED"
```
  Provider가 공식 listing metadata(예: Massive Ticker Overview의 `list_date`)를 제공하면 그것을 우선 사용한다. Provider가 listing date를 제공하지 않는 경우에만 first valid price date로 fallback 추정하되, 이때는 반드시 `listing_date_source = INFERRED`로 기록하고 로그/리포트에 경고를 남긴다. Engine이 조용히 "첫 가격이 나타난 날 = 상장일"이라고 가정해서는 안 된다 (거래정지로 인한 데이터 공백과 구분 불가능해지기 때문).
- **DATA_MISSING 처리 (기존 규칙 유지):**
  1. Provider에 재요청, `max_attempts = 3`까지 (§10과 동일 규칙 공유)
  2. 여전히 없으면 `DATA_MISSING`
  3. 그날 해당 종목: 신규 Entry **금지**, Exit 체결도 **하지 않음**, 기존 Position은 **유지** (전날 가격을 임의로 채워 매매하지 않는다)
  4. 다음 valid trading session에서 다시 처리
- **Holding Days 처리:** 거래정지/DATA_MISSING 기간에도 자본은 묶여 있으므로, Holding Days는 그 기간 동안도 계속 진행되는 것으로 본다.
- **v2 확장 대비:** v2에서는 delisting까지 다루므로, 이후 `NO_LONGER_LISTED` / `DELISTED` 상태값을 추가할 수 있도록 이 3분류 체계를 확장 가능한 형태로 설계한다. v1에서는 사용하지 않는다.

## 13. Warm-up Period (v5 — 문제 5 CLOSED: lookback 선언 주체 확정)
> Warm-up Period(지표 계산용 준비기간, 실제 거래 성과 집계에는 포함하지 않음)
- 지표 계산에 필요한 과거 데이터는 실제 평가 시작일 이전부터 로드한다.
- **계산식 (v5 — 필드명 확정):**
```
required_warmup = max(
    strategy.required_lookback_sessions,      # §2 Strategy 메타데이터
    regime_required_lookback_sessions,         # 아래 참고
    기타 필요한 lookback
)
```
- **Regime Model v1의 lookback (v5 신규 확정):** 현재 200DMA와 "20 trading sessions 전" 200DMA가 모두 필요하므로:
```
regime_required_lookback_sessions = 220
```
- Warm-up 기간에는 거래하지 않는다 (Entry/Exit 모두 없음). **거래가 없으므로 이 기간에는 Position 자체가 생성되지 않고, 따라서 Position의 `Entry Regime` 필드도 생성되지 않는다** (v4에서 "Warm-up 중엔 Regime이 UNKNOWN이 된다"고 암묵적으로 연결했던 서술은 부정확했음 — §13 CLOSED, §14 Regime 정의와 함께 수정).

## 14. Regime (v5 — 문제 E, G 반영)
```
Benchmark = SPY
```
- **역할 분리:**
  - **Analysis Regime (기본값):** 사후 분석/매매일지 라벨링용. 매매 결정에 영향 없음. 분류 모델을 바꿔 다시 라벨링할 수 있어야 한다 (후순위 분석이므로).
  - **Strategy Regime Filter:** 전략이 명시적으로 사용하는 경우에만 진입/청산 조건의 일부로 사용 가능. 이 경우 반드시 **당시 시점까지의 정보만으로** 사전에 계산해야 함 (look-ahead 방지).
- **Regime 전환 시점 처리:** 거래의 Regime 분류는 **Entry 시점 기준으로 고정**한다. 보유 중 Regime이 바뀌어도 해당 거래는 계속 Entry 시점 Regime으로 집계된다.
- **Regime Model v1 (project default):**
  > 이 분류 기준은 금융권 공식 표준이 아니라 **이 프로젝트의 default regime model**이다. ADX/변동성 등을 포함한 Regime Model v2로 교체 가능하게 설계한다.
```
BULL:
  SPY Close > SPY 200DMA
  AND 현재 200DMA > 20 trading sessions 전 200DMA

BEAR:
  SPY Close < SPY 200DMA
  AND 현재 200DMA < 20 trading sessions 전 200DMA

SIDEWAYS:
  위 BULL/BEAR 조건에 모두 해당하지 않는 나머지
  (SPY Close == SPY 200DMA인 경계값도 여기 포함 — 아래 참고)

UNKNOWN:
  평가 기간 중 SPY 데이터 부족 / 필요한 Regime 데이터 누락 / Regime 계산 실패로
  정상적으로 분류할 수 없는 경우
```
- **경계값 처리 (v5 확정, 문제 G CLOSED):** `SPY Close == SPY 200DMA`인 경우 SIDEWAYS로 분류되는 것을 **의도된 규칙으로 확정**한다 (우연한 부작용이 아님).
- **UNKNOWN의 의미 재정의 (v5 확정, 문제 E/H CLOSED):** UNKNOWN은 "Warm-up 기간이라서"가 아니라, **평가 기간 도중** SPY 데이터가 없거나 Regime 계산에 필요한 정보가 누락되어 정상 분류가 불가능한 경우를 가리킨다. Warm-up 기간에는 애초에 거래가 없으므로(§13) Position도, 그에 딸린 `Entry Regime` 값도 생성되지 않는다 — "UNKNOWN으로 표시된다"가 아니라 "해당 필드 자체가 존재하지 않는다."
- **UNKNOWN과 거래 가능 여부의 관계 (v6 신규 — 문제 [Nice-to-have-4] CLOSED):** Analysis Regime = UNKNOWN 자체는 Engine의 Entry/Exit 처리를 차단하지 않는다. Analysis Regime은 기본적으로 사후 분석/라벨링용이기 때문이다. 다만 Strategy가 §14 Strategy Regime Filter를 실제 매매 조건으로 사용하는 경우, UNKNOWN을 어떻게 처리할지(예: 거래 보류)는 **Strategy 자체 로직의 책임**이며 Engine이 대신 판단하지 않는다.

## 15. Corporate Actions
- split은 사전에 구조화된 데이터로 반영한다. 사후 이상치 탐지를 1차 로직으로 쓰지 않는다.
- 가격 데이터는 raw와 split-adjusted를 **둘 다** 저장:
```
raw_open / raw_high / raw_low / raw_close
split_adj_open / split_adj_high / split_adj_low / split_adj_close
split_factor
split_event
```
- 사용 기준:
  - 절대가격 조건(예: "$20 이하 종목만 매수") → **raw price**
  - 이동평균·비율·수익률 계산(§6 trade_return 포함) → **split-adjusted price**
- **배당 보정(dividend-adjusted / total return) 가격은 기본적으로 쓰지 않는다.** 전략이 명시적으로 배당을 요구할 때만 예외.
- `corporate_action_flag`(§7)는 폐기하지 않고, 사전 반영 이후에도 남는 이상치를 걸러내는 **2차 안전망**으로 유지한다.
- 데이터 제공자는 §10 DataProvider Interface를 통해 확보한다.

## 16. Backtest 종료 시 열린 Position (v5 — 문제 3 CLOSED)
- 백테스트 종료일까지 Exit되지 않은 position은 **강제 청산하지 않는다.**
- **최종 status (v5 확정 — 별도 최종 상태를 만들지 않음):** 원인과 관계없이 (전략이 단순히 청산 안 함 / 종료 시점 DATA_MISSING이었음 등 무엇이든) 종료 시 열려 있으면 동일하게:
```
status = OPEN_AT_END
```
  DATA_MISSING 이력이 있었는지 여부는 `status` 필드가 아니라 **Data Quality 로그/집계에서 별도로** 기록한다 (status를 세분화해 상태값을 늘리지 않는다).
- **집계 제외 규칙:**
  - Total Completed Trades에서 **제외**
  - Return / HoldingDayReturn 통계에서 **제외**
  - `Open Positions at End`로 별도 기록 (개수 및 목록)

## 17. Universe & Survivorship Bias
- **v1 기본 Universe:**
```
Current S&P 500 constituents
- ETF 제외, 개별 주식 기준
- 실행 시점(run 시작 시점)의 구성 종목 snapshot을 저장
```
- `run_config`에 반드시 기록:
```
universe_name
universe_as_of_date
universe_symbols
```
- **IPO/상장 이력 문제 (v5 신규 — 문제 C와 연결):** Current Universe(현재 S&P 500)를 과거 전체 기간에 그대로 적용하면, 일부 ticker는 백테스트 시작 시점에 아직 상장되지 않았을 수 있다. 이 기간은 `NOT_YET_LISTED`로 별도 처리하며(§12), Provider 오류(`DATA_MISSING`)로 잘못 집계되지 않도록 한다. 각 ticker의 usable history 시작일을 미리 확인해두는 전처리가 필요하다.
- **Broader universe가 필요한 전략 (선택 메타데이터):** S&P 500 밖에서 의미가 큰 전략(소형주, 급등주 등)은 `requires_broad_universe = true`로 표시할 수 있다.
- **Survivorship Bias 경고:**
  - v1 결과는 survivorship bias뿐 아니라 "당시엔 존재했지만 지금은 없는 종목"을 아예 후보에서 제외하므로 실제보다 낙관적으로 보일 수 있다.
  - v1 리포트에는 반드시 **`SCREENING ONLY`**라고 명확히 표시한다.
  - v1 결과는 최종 결론이 아니라 **전략 후보 선별용**이다.
  - point-in-time universe + delisted를 사용한 v2 재검증 없이는 전략을 최종 확정하지 않는다.
- v2: 사용자가 명시적으로 지시할 때만 point-in-time universe + delisted 포함으로 전환 (자동 전환 없음). 이때 `NO_LONGER_LISTED`/`DELISTED` 상태값 확장이 필요하다 (§12 참고).

## 18. Trades / Year
```
Trades/Year = Total completed trades ÷ Backtest duration (years, 전체 calendar span)
```
- 종목별 상장일이 달라도 종목별로 분모를 따로 계산하지 않음.
- **분모 경계 케이스 (v6 — 문제 [Nice-to-have-2] CLOSED):** `Backtest duration`이 1 calendar year 미만이어도 Trades/Year는 **계산을 막지 않는다**. 다만 report.html/scorecard에 `SHORT_BACKTEST_WARNING` 플래그를 표시한다 (예: "3개월 데이터로 연율화한 값(Trades/Year = 84)"). 계산 자체를 차단하거나 값을 숨기지는 않는다.
- **주의(캐리 포워드):** Universe 크기가 백테스트 기간 중 변하면 이 수치에 "기회량 변화"가 녹아든다. v1은 이 왜곡을 감수한다. 보정된 버전(`Signals per 100 stocks per year`)은 §19에 보조지표로만 후순위 추가.

## 19. Strategy Scorecard
### A. Capital Efficiency — Mean/Median Holding Day Return, Mean/Median Holding Days
### B. Opportunity Frequency — Trades/Year, Total Trades
### C. 거래 단위 보조지표 — Mean/Median trade_return, Win Rate, Avg Win/Loss, Top 5% Contribution
### D. Regime별 분석 — Regime마다 Trades, Mean/Median Holding Day Return, Mean/Median trade_return, Win Rate (표본 적은 Regime 고성과는 신뢰 안 함)
### E. 연도별 분석 (보조 diagnostic)
### F. 자본 사용량 — Average/Peak Concurrent Positions, Average/Peak Used Capital (notional 기준, Peak ≤ $20,000 검증), Rejected Signals, Peak Same-Ticker Positions, Peak Ticker Concentration
### G. Data Quality — DATA_MISSING 발생 횟수/종목 (NOT_YET_LISTED/MARKET_CLOSED는 제외 — §12), Open Positions at End 개수

- **empty set / division by zero 처리 (v6 — 문제 [Important-1] CLOSED):** "거래 0건"과 "0% 수익"은 다른 의미이므로 섞어 표시하지 않는다.
  - **셀 수 있는 값 (표본이 없어도 정의 가능, 0으로 표시):** Total Trades, Trades/Year, Average/Peak Concurrent Positions, Used Capital.
  - **표본 평균/비율 (표본이 없으면 정의 불가, null/NaN으로 표시):** Mean/Median trade_return, Mean/Median HoldingDayReturn, Win Rate, Average Win/Average Loss, Top 5% Contribution.
  - 기계가 읽는 파일(`scorecard.csv` 등)은 `null`/`NaN`, `report.html`은 사람이 읽기 쉽게 `N/A`로 표시한다.
  - **Regime별 분석(§19 D)도 동일 규칙을 적용한다:** 특정 Regime의 표본 수가 0이면(winner=0, loser=0인 subgroup 포함) 그 subgroup의 평균/비율 지표는 N/A로 표시하고, 값이 존재하는 다른 subgroup의 계산에는 영향을 주지 않는다.

## 20. Output Schema
| 파일 | 용도 |
|---|---|
| `trades.parquet` | 거래 원본 기록 |
| `scorecard.csv` | 전략 요약 결과 |
| `run_config.json` | 사용한 설정값 (Provider, Universe snapshot, max_concurrent_positions 등 이 문서에서 "run_config에 기록"이라고 명시한 모든 항목) |
| `report.html` | 사람이 보는 최종 리포트 |

- 중간 분석 결과용 파일 추가는 가능하지만 **최소화**한다.
- **[OPEN] 스키마 세부 정의 없음:** 4개 파일 각각의 컬럼/필드 스펙은 아직 정의되지 않았다. §7 Position 필드가 `trades.parquet`의 컬럼 후보이지만, 이를 그대로 확정한다는 명시적 결정은 아직 없다.

## 21. 최종 비교 4축
1. Edge 강도 — Mean/Median Holding Day Return
2. Edge 빈도 — Trades/Year
3. 신뢰도 — Total Trades
4. 실전 활용성 — Rejected Signals / Capital Usage

> v1 스코어카드 결과는 **1차 필터링**일 뿐 최종 결론이 아니다 (§17). v2(point-in-time universe) 재검증 없이 전략을 확정하지 않는다.

## 22. 이번 단계 제외 항목
CAGR, MDD, Sharpe, Calmar, 복리효과, Cost Stress, Slippage Stress, 정밀 환율환산, 실시간/Tick/L2 데이터, 정수 주식 배정

---

## v4 → v5 변경 이력 (CLOSED 처리된 항목)

| v4 항목 | 결정 | 반영 위치 |
|---|---|---|
| C1 (Exit 실패와 slot 계산 순서) | post-exit portfolio state를 Entry 입력으로 사용 | §4 |
| C2 (HoldingDays=0) | Engine invariant violation으로 기록, 정상 케이스로 취급 안 함 | §6 |
| I1 (종료 시 DATA_MISSING position 상태) | 별도 상태 안 만듦, OPEN_AT_END로 통일 + Data Quality 로그에서 별도 추적 | §16 |
| I2 (Position.Return 등치 확인) | `trade_return` 필드로 명명 확정 | §6, §7 |
| I3 (Warm-up lookback 선언 주체) | Strategy Interface에 `required_lookback_sessions` 필수 필드 추가, Regime lookback = 220 확정 | §2, §13 |
| I4 (CUSTOM Exit Scope 필드 미비) | CUSTOM 자체를 제거, LOT/TICKER_ALL만 유지 | §8 |
| A (ranking_score 중복) | top-level 삭제, candidate-level만 유지 | §2 |
| B (exit_scope 필수/기본값 충돌) | optional + default LOT으로 통일 | §2, §8 |
| C (IPO 이전 기간과 DATA_MISSING 혼동) | MARKET_CLOSED/NOT_YET_LISTED/DATA_MISSING 3분화 | §12, §17 |
| D (재시도 횟수 모호성) | `max_attempts = 3` (최초 요청 포함 총 3회)로 통일 | §10, §12 |
| E (UNKNOWN Regime과 Warm-up 혼동) | UNKNOWN은 평가 기간 중 데이터 문제 전용, Warm-up 중엔 Position/Entry Regime 자체가 없음 | §13, §14 |
| F (Reference position $2,000 의미) | notional 기준금액으로 명시, 주가 상한 아님 | §5 |
| G (Regime 경계값) | SPY Close == 200DMA → SIDEWAYS를 의도된 규칙으로 확정 | §14 |
| H (Warm-up + UNKNOWN 문구) | Glossary 동기화 (별도 파일) | §13, §14 |

---

## v5 → v6 변경 이력 (CLOSED 처리된 항목)

| v5 audit 항목 | 결정 | 반영 위치 |
|---|---|---|
| **Critical-1** (§2 open_positions "post-exit" 서술과 exit_decisions 출력 요구가 순환 구조 — v5 자체 audit이 "Critical 없음"으로 결론 낸 것은 오판이었음) | Strategy 입력을 pre-exit 상태로 통일, 호출은 하루 1회 유지 | §2, §4 |
| J1 (Total Trades=0 empty-set 처리 미정) | 카운트형 지표는 0, 표본평균/비율형 지표는 null/NaN(HTML은 N/A). Regime subgroup도 동일 규칙 | §19 |
| J2 (NOT_YET_LISTED 판정 출처 불명확) | DataProvider Interface에 `listing_date`/`delisting_date`/`listing_date_source` 필드 추가. first valid price 자동 추정 금지, fallback 시 INFERRED로 명시 | §10, §12 |
| J3 (required_lookback_sessions 검증 불가) | Strategy-Engine 간 contract로 유지하되, Engine은 최소한 실제 history 존재 여부(`history_ready`)는 검사하도록 `INSUFFICIENT_HISTORY` 상태 추가. 선언값 자체의 정확성 검증은 여전히 불가능함을 명시 | §12, §13 |
| Important-4 (unconstrained mode에서 available_slots 계산식 undefined, Peak Used Capital 검증이 constrained 전제) | `max_concurrent_positions is None` 분기 추가, Peak Used Capital 검증은 constrained mode 한정 | §5 |
| Important-6 (rank_score 방향 미정, 동률 처리 3단계로 불충분) | "높을수록 우선" 전역 규칙 확정, tie-break에 signal_id 4단계 추가, NaN/Inf rank_score는 invalid candidate 처리 | §9 |
| Important-7 (Rejected Signals 집계 단위 미정 — unique signal vs event) | "Rejected Entry Candidate Event"로 확정 (날짜별 event 기준, signal 하나가 여러 날 반려되면 그만큼 카운트) | §3, §19 |
| Nice-to-have-1 (MARKET_CLOSED를 다른 두 상태값과 동급으로 표현) | Calendar-level(MARKET_CLOSED) vs Ticker-Date-level(NOT_YET_LISTED/INSUFFICIENT_HISTORY/DATA_MISSING/ELIGIBLE) 레이어 분리 | §12 |
| Nice-to-have-2 (짧은 backtest duration Trades/Year 경고 여부) | 계산은 막지 않고 `SHORT_BACKTEST_WARNING` 표시 | §18 |
| Nice-to-have-4 (Regime UNKNOWN이 거래 가능 여부에 영향 주는지 불명확) | UNKNOWN 자체는 Entry/Exit을 차단하지 않음을 명시. Strategy Regime Filter 사용 시 UNKNOWN 처리는 Strategy 책임 | §14 |
| Nice-to-have-3 (Output Schema 세부 컬럼 미정) | 이번 라운드는 Core Logic 문제만 닫음. **여전히 `[OPEN]`** — 다음 audit에서 `trades.parquet`/`scorecard.csv`/`run_config.json` 최소 필드 확정 예정 | §20 |

---

## Audit 결과 (v6 대상, 심각도별)

> v5는 자체 audit 섹션에서 "이번 라운드 Critical 없음"이라고 결론 냈으나, 이는 §2/§4의 pre-exit/post-exit 순환 구조를 놓친 오판이었다(2차 audit에서 발견). v6는 그 Critical 1건과 Important 3건(J1~J3), Nice-to-have 3건(N1, N2, N4)을 모두 CLOSED 처리했다. 아래는 v6 시점에도 남아 있는 항목이다.

### Critical
- 남아 있는 Critical 항목 없음. (단, 이 결론이 v5에서도 동일하게 나왔다가 틀렸던 전례가 있으므로, 다음 audit에서는 특히 §4 실행 순서·§8 Exit Scope 충돌·상태 전이 쪽을 우선적으로 다시 의심할 것.)

### Important
- 이번 라운드에서 남은 Important 항목 없음. (J1~J3, Important-4/6/7 모두 CLOSED — 위 표 참고)

### Nice-to-have
- **[N3] Output Schema 세부 컬럼 스펙 미정** (§20) — 여전히 `[OPEN]`. `trades.parquet`, `scorecard.csv`, `run_config.json`의 최소 필수 필드를 다음 라운드에서 확정해야 한다.
- **[N5] `required_lookback_sessions` 과소 선언 검증 불가 문제는 부분적으로만 완화됨** (§13) — Engine이 "데이터가 존재하는지"는 검사하지만 "선언값이 실제로 충분한지"는 여전히 검증 못 함. Strategy 신뢰 기반 contract로 남겨두는 것이 최종 결정인지, 추후 검증 장치(예: 최소 lookback 하한선 강제)를 둘지는 재논의 필요.

### 다시 결정해야 하는 것 (모아보기)
1. Output Schema 세부 컬럼 정의 — §20, **[N3]**
2. `required_lookback_sessions` 과소 선언에 대한 추가 안전장치를 둘지 여부(현재는 Strategy 신뢰 기반 contract로 확정) — §13, **[N5]**

### 다음 audit에서 특히 확인해야 할 것 (구현 직전 최종 점검용)
- 하루 Strategy 호출 순서에서 pre-exit/post-exit state 충돌이 §4 수정으로 완전히 해소됐는지 (코드 레벨에서도 재검증 필요)
- Entry Candidate → Ranking → Accepted/Rejected → Position 생성 흐름이 모든 경우에 deterministic한지 (signal_id tie-break 포함)
- Exit Decision이 중복되거나 LOT/TICKER_ALL이 동시에 같은 position을 가리킬 때의 처리 규칙 (v6에서도 명시적으로 다루지 않음 — 다음 라운드 후보)
- NOT_YET_LISTED → INSUFFICIENT_HISTORY → ELIGIBLE 전환이 실제 신규 상장 ticker에 대해 올바르게 동작하는지
- constrained/unconstrained 양쪽에서 division/None/limit 관련 예외 처리
- Total Trades=0뿐 아니라 subgroup(winner=0, loser=0, 특정 regime trades=0) 단위의 empty-set 처리
- Rejected Entry Candidate Event 집계 중복 여부
- NaN/Inf/null 가격 또는 rank_score 유입 시 처리
- run 종료 경계조건 (OPEN_AT_END 집계 등)
