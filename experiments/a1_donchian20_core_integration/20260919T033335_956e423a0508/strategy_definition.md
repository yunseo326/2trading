# A1 20-session Donchian breakout — Core integration baseline

가설: The frozen donchian20_breakout atom can complete the full Core path without look-ahead or input-contract violations

변경: First full-universe single-atom integration run; stored atom score ranks entries; maximum hold is 20 sessions; same-day close execution; 0.2% round-trip cost

검증 계획: Run the frozen 2015-2025 Core snapshot, verify snapshot and atom hashes, inspect entry/exit timing and fees, preserve all rejected candidates and exceptions, and confirm deterministic output on a repeat run before combination research

실행 설정 원본: definition.json / run_config.json

신호일 종가 체결, 고정 2000달러 notional, 동일 티커 복수 lot 허용.
rank_score 내림차순 → strategy tie-break → ticker → signal_id.
왕복 수수료 0.2000% (진입/청산 균등 배분), 슬리피지 0, 장중 ATR 손절 없음, 배당 보정 제외, 신호 유효기간은 전략이 관리. SCREENING ONLY.
