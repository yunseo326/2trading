# S17_fibonacci_retracement_bounce — common 20-session Core entry contract

가설: Evaluate the frozen causal entry under the active Core snapshot, execution and cost contract

변경: Exact-parity component entry; deterministic Core tie-break; maximum hold 20 sessions; no duplicate ticker; 10 positions; same-day close; 0.2% round-trip cost; legacy ATR stop/target intentionally excluded

검증 계획: Resolve exact atoms, execute the frozen 2015-2025 Core snapshot, and compare trade and holding metrics with the explicit A1 baseline

실행 설정 원본: definition.json / run_config.json

신호일 종가 체결, 고정 2000달러 notional, 동일 티커 복수 lot 허용.
rank_score 내림차순 → strategy tie-break → ticker → signal_id.
왕복 수수료 0.2000% (진입/청산 균등 배분), 슬리피지 0, 장중 ATR 손절 없음, 배당 보정 제외, 신호 유효기간은 전략이 관리. SCREENING ONLY.
