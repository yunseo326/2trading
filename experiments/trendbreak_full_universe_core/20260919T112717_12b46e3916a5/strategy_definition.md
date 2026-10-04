# Trendlines with Breaks — full-universe close execution, no stop

가설: Causal trendbreak-up entries and trendbreak-down exits can be evaluated over the frozen 500-stock universe under the active Core execution contract

변경: Pipeline-managed causal up/down break atoms; maximum 10 positions; no duplicate ticker; same-day close; 0.2% round-trip cost; no intraday ATR stop

검증 계획: Reuse exact expanded atoms on the Core snapshot, verify full-universe execution and compare trade and holding metrics with the explicit A1 baseline

실행 설정 원본: definition.json / run_config.json

신호일 종가 체결, 고정 2000달러 notional, 동일 티커 복수 lot 허용.
rank_score 내림차순 → strategy tie-break → ticker → signal_id.
왕복 수수료 0.2000% (진입/청산 균등 배분), 슬리피지 0, 장중 ATR 손절 없음, 배당 보정 제외, 신호 유효기간은 전략이 관리. SCREENING ONLY.
