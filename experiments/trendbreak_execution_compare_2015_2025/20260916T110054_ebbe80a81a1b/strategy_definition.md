# Trendlines with Breaks — next-open execution, no stop

가설: Identical causal break signals produce materially different results under close and next-open execution

변경: Next-session open execution; 0.2% round-trip fees; no slippage; no intraday ATR stop

검증 계획: Compare against the paired same-close run on the same immutable split-only snapshot, signal rows, universe, dates, and fee rate

실행 설정 원본: definition.json / run_config.json

신호 다음 거래일 시가 체결, 고정 2000달러 notional, 동일 티커 복수 lot 허용.
rank_score 내림차순 → strategy tie-break → ticker → signal_id.
왕복 수수료 0.2000% (진입/청산 균등 배분), 슬리피지 0, 장중 ATR 손절 없음, 배당 보정 제외, 신호 유효기간은 전략이 관리. SCREENING ONLY.
