# 전체 500종목 사후분석 데이터 — 다른 AI를 위한 안내

이 연구는 두 독립 분석 영역을 함께 제공한다. `strategy`는 external 복합 단일종목 전략
28개이고, `atom`은 앞선 28개 전략의 구성조건 63개를 제외한 canonical selector 118개다.
둘을 하나의 거래전략으로 합친 것이 아니라 공통 키 `analysis_domain`/`analysis_id`로 검색할 수
있게 묶는다. 총 처리 단위는 `(28 + 118) × 1·2·3R = 438`이다.

## 재사용과 보완

부모 run의 167종목 선택 집합은 서로 정확히 같다. 전체 500종목 실행기는 이 167종목의
완료 거래 원장과 계산 결과를 수정하지 않고 재사용한다. 이 집합의 여집합 333종목만 새로
계산한다. 부모 run은 아래와 같다.

- Strategy: `experiments/strategy_exit_posthoc_runs/20260922T012441_f649f7c5df91`
- Atom: `experiments/atom_exit_posthoc_runs/20260922T065123_48fe6ae5b6d1`

`--preflight`는 부모 run의 완료검증, 동일 167종목, 평가기간·seed·1/2/3R 일치와 500종목
여집합을 확인한다. 완료 run의 `selected_universe.csv`에는 모든 ticker의 `BASE_167` 또는
`REMAINING_333` 출처가 있다.

## 전략과 atom의 청산 의미

- Strategy 28개: 보존된 매수 신호, 원 source stop, 1·2·3R 목표, 존재하는 전략 고유 exit.
- Atom 118개: 독립 sparse 매수 event 18개만 거래로 평가한다. 원 stop이 없어 신호일
  `ATR(14) × 2`를 명시적 fallback risk로 쓴다. 저장된 반대/복귀 event가 있으면 rule exit.
- 나머지 atom 100개는 feature 상태·panel·매도 전용으로 `MAPPING_BLOCKED`를 기록한다.
  이것을 실패 거래 또는 수익률 0으로 해석하면 안 된다.

## 파일과 열

- `all_universe_summary.csv`: 438단위 통합 색인과 전체 500종목 기술통계.
- `strategy/summary.csv`, `atom/summary.csv`: 각 영역의 병합 후 재계산 요약.
- `strategy/trades.parquet`, `atom/trades.parquet`: 독립 사건별 핵심 원장. 부모와 보완
  shard의 전체 feature 포함 원장은 각 child/parent run에 남는다.
- `strategy/entry_parity.csv`: strategy 저장/재계산 진입 parity 합계.
- `atom/mapping_failures.csv`: 실행되지 않은 atom과 사유.
- `feature_importance.csv`, `candidate_rules.csv`, `rule_search_audit.csv`: 부모 167종목 또는
  보완 333종목에서 각각 얻은 shard-local 결과. `universe_shard`로 출처가 표시된다.
  이 파일은 500종목 통합 재학습·통합 규칙 최적화 결과가 아니다.

`raw_return`은 거래별 가격수익률 fraction이다. `spy_excess_return`은 동일 진입/청산일 SPY
대비이고 `universe_excess_return`은 통합 후 500개 종목의 동일 날짜쌍 평균수익률을 다시
구해 차감한 값이다. `mae`/`mfe`는 개별 보유 사건의 불리/유리 가격 변동이지 포트폴리오
MDD가 아니다. 미청산 `OPEN_AT_END`는 완료 거래 평균에서 제외한다.

현재 S&P 500 구성종목을 과거에 재생하므로 생존편향이 있다. 사건이 동시 발생해도 포지션
수·현금·비용을 적용하지 않았다. NAV/CAGR/Sharpe나 OOS 성과로 해석하지 말 것.
