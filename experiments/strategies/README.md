# strategies — 전략 규칙 설정

전략 JSON은 “검증된 atom을 어떻게 거래 규칙으로 사용할지”만 정의한다. Notion 대응 역할은 experiment hypothesis와 config다.

## 사용자가 주문할 항목

```text
진입 조건
청산 조건
랭킹 점수와 방향
최대 보유 세션
최대 동시 포지션
동일 티커 중복 여부
왕복 비용
비교 baseline 또는 self
```

## 핵심 규칙 예제

```json
"parameters": {
  "entry": {"all": [{"atom":"A"}, {"atom":"B"}]},
  "exit": {"atom":"C"},
  "rank_atom": "A",
  "rank_sign": 1,
  "max_holding_sessions": 20,
  "feature_max_age_sessions": 0,
  "allow_multiple_lots_per_ticker": false
},
"backtest": {
  "start_date": "2015-01-02",
  "end_date": "2025-12-31",
  "max_concurrent_positions": 10,
  "execution_model": "SAME_DAY_CLOSE_RESEARCH_ONLY",
  "round_trip_cost_rate": 0.002
}
```

`all`, `any`, `not`을 중첩할 수 있다. `rank_sign=1`은 큰 점수 우선, `-1`은 작은 점수 우선이다. 청산 atom과 최대 보유기간은 먼저 충족되는 조건으로 청산한다.

## 금지

- `atom_inputs`를 직접 작성하지 않는다.
- 특정 `signal_atoms/<run_id>` 경로를 고정하지 않는다.
- atom 계산 로직을 strategy JSON에 복제하지 않는다.
- 같은 strategy code/version의 의미를 조용히 변경하지 않는다.

자연어 주문 템플릿과 결과 해석은 루트 `README.md`와 `docs/strategy_evaluation/SYSTEM_GUIDE.md`를 참고한다.
