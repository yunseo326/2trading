# A1 Donchian20 AND Bollinger upper breakout — Bollinger lower/max-hold exit

가설: Requiring a same-session Bollinger upper break can filter A1 entries while the lower-band exit or 20-session cap supplies a fully declarative exit

변경: A1 Donchian20 AND Bollinger upper entry; Bollinger lower break OR 20-session maximum exit; Donchian score ranking; fixed 10 lots; same-day close execution; 0.2% round-trip cost

검증 계획: Verify exact same-session AND semantics, confirm feature exits and maximum-hold exits independently, compare the completed trade ledger with the single-atom A1 integration baseline, and preserve all rejected candidates and exceptions

실행 설정 원본: definition.json / run_config.json

신호일 종가 체결, 고정 2000달러 notional, 동일 티커 복수 lot 허용.
rank_score 내림차순 → strategy tie-break → ticker → signal_id.
왕복 수수료 0.2000% (진입/청산 균등 배분), 슬리피지 0, 장중 ATR 손절 없음, 배당 보정 제외, 신호 유효기간은 전략이 관리. SCREENING ONLY.
