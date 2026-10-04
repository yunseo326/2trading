# TRENDBREAK_TREND 공통 엔진 거래 의미 대조

동일한 `build_trendlines_realtime`의 `break_up`/`break_down`을 사용했다. 신호의 인과성은
유지되지만 체결 의미는 동일하지 않다.

| 구분 | 기존 원장 | Core 연결판 |
|---|---|---|
| 진입 | 신호 다음 세션 시가 | 신호 당일 종가 |
| 신호 청산 | 반대 신호 다음 세션 시가 | 반대 신호 당일 종가 |
| 손절 | 진입가-2×ATR14, 장중 low·gap 반영 | 지원하지 않음 |
| 동시 lot | 종목별 flat일 때만 진입 | 어댑터에서 종목별 1 lot로 제한 |
| 가격 기준 | 과거 저장 당시 dividend-adjusted cache | 검증된 split-only OHLC |

따라서 Core 실행의 수익률은 기존 전략 재현값이 아니며, 신호·슬롯·원장 연결 검증용
`CORE_CLOSE_PROXY` 별도 버전이다. next-open 주문과 장중 stop 체결을 공통 엔진 계약에
추가하기 전에는 기존 `TRENDBREAK_TREND`를 Core 성과로 승격하지 않는다.
