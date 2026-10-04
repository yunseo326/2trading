# 다른 AI를 위한 전체 유니버스 데이터 설명

## 범위

- 계약: `POSTHOC_ALL_UNIVERSE_V1`
- 실행 ID: `20260922T124005_f7f0f168034c`
- 거래대상: 고정 S&P 500 구성종목 500개. SPY는 벤치마크이며 거래대상이 아니다.
- 편향: 현재 구성종목을 과거에 재생하므로 생존편향이 있다.
- 기간: 2015-01-01~2025-12-31, split-adjusted 가격, 배당·포트폴리오 현금회계 없음.
- 이 결과는 전체기간 사후 사건 분석이며 OOS 성과나 실제 포트폴리오 수익률이 아니다.

## 계산 재사용

기존 167종목 부모 shard의 거래 원장을 그대로 보존하고, 그와 겹치지 않는 333종목만 새로
계산했다. 두 `selected_universe.csv`의 교집합은 0이고 합집합은 정확히 500이다.

## 두 분석 영역

1. `strategy/`: external composite 단일종목 전략 28개. 원 source stop, 1/2/3R, 고유 rule exit.
2. `atom/`: external component 63개를 제외한 canonical selector 118개. 독립 sparse 매수 event
   18개만 실행하고 상태·panel·매도전용 100개는 `MAPPING_BLOCKED`로 기록한다. 원 stop이 없는
   실행 atom은 신호일 ATR(14) 2배를 fallback risk로 사용한다.

## 핵심 파일

- `all_universe_summary.csv`: 두 영역의 438개 처리 단위를 공통 `analysis_domain`, `analysis_id`로 통합.
- `strategy/trades.parquet`, `atom/trades.parquet`: 거래/사건 단위 핵심 원장. `universe_shard`는
  재사용된 `BASE_167` 또는 새로 계산한 `REMAINING_333`이다. 상세 native/common feature 열은
  각 부모·보완 shard의 원본 `trades.parquet`에 보존된다.
- 각 영역 `summary.csv`: 두 shard 거래를 합친 뒤 500종목 기준으로 다시 계산한 기술통계.
- `selected_universe.csv`: 500개 ticker와 어느 shard에서 계산됐는지 기록.
- `mapping_failures.csv`: atom이 거래로 실행되지 않은 의미상 이유.
- 모델·feature importance·candidate rule 파일: 계산 절감을 위해 각 shard에서 얻은 결과를
  `universe_shard`와 함께 보존한 것이다. 500종목 통합 재학습 결과로 해석하면 안 된다.

## 주요 열

- `r_multiple`: 원 stop 또는 명시된 fallback risk 대비 1R/2R/3R 목표.
- `raw_return`: 한 독립 사건의 진입~청산 가격수익률(fraction).
- `spy_excess_return`: 동일 진입/청산일의 SPY 수익률 대비 초과수익.
- `full_universe_return`: 동일 날짜쌍의 500개 구성종목 평균수익률.
- `universe_excess_return`: `raw_return - full_universe_return`로 통합 후 다시 계산.
- `mae`, `mfe`: 보유 중 최대 불리/유리 가격 변동. 포트폴리오 MDD가 아니다.
- `status`: `COMPLETED`, `OPEN_AT_END`, `INVALID_STOP` 등 사건 상태.

## 결합 금지

한 ticker의 동시 신호는 서로 독립 사건이다. 두 영역 거래를 합산해 NAV/CAGR/Sharpe로 만들면
안 된다. 모델 및 후보 규칙도 shard-local이므로 전체 500종목 모델이라고 주장하면 안 된다.
