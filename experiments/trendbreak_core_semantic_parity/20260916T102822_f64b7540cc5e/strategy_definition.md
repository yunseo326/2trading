# Trendlines with Breaks trend — Core close proxy

가설: The causal realtime break signals can traverse Core v6 while execution differences remain explicit

변경: Same signal function; legacy next-open and ATR14x2 intraday stop are intentionally not relabeled as Core close fills

검증 계획: Compare AAPL/NVDA signal dates and trade semantics with persisted and recomputed legacy ledgers; do not compare returns as equivalent

실행 설정 원본: definition.json / run_config.json

당일 종가 신호·당일 종가 체결, 고정 2000달러 notional, 동일 티커 복수 lot 허용.
rank_score 내림차순 → strategy tie-break → ticker → signal_id.
비용·슬리피지 0, 배당 보정 제외, 신호 유효기간은 전략이 관리. SCREENING ONLY.
