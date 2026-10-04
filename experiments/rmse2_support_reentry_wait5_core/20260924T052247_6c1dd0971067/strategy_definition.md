# RMSE2 lower break then frozen-support reclaim within 5 sessions

가설: Waiting for price to breach and then reclaim the causal support known on the RMSE2 lower-break date improves trade and holding-session returns relative to entering on the RMSE2 break itself

변경: Delay entry until the first close back above the frozen break-date support within 5 later market sessions; retain the RMSE2 return-inside exit, 20-session safety cap, 10-position capacity, no duplicate ticker, same-day close execution and 0.2% round-trip cost

검증 계획: Generate the causal sequential entry atom on the frozen 2015-2025 snapshot and compare it with Core run 20260923T075137_8b43dfe9bfa8 under the same execution, cost and position contract

실행 설정 원본: definition.json / run_config.json

신호일 종가 체결, 고정 2000달러 notional, 동일 티커 복수 lot 허용.
rank_score 내림차순 → strategy tie-break → ticker → signal_id.
왕복 수수료 0.2000% (진입/청산 균등 배분), 슬리피지 0, 장중 ATR 손절 없음, 배당 보정 제외, 신호 유효기간은 전략이 관리. SCREENING ONLY.
