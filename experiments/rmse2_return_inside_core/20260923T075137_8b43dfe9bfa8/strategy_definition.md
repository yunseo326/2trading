# RMSE2 lower break — return-inside or 20-session exit

가설: The high holding-session return observed post hoc is primarily caused by rapid channel re-entry after an RMSE 2.0 lower break, rather than by long holding periods or the ATR and market filters

변경: Replace the fixed 20-session-only exit in the existing RMSE2 common-contract run with the matching RMSE 2.0 return-inside exit while retaining the 20-session safety cap, 10-position capacity, no duplicate ticker, same-day close execution and 0.2% round-trip cost

검증 계획: Reuse the exact expanded RMSE 2.0 break and return-inside atoms, run the frozen 2015-2025 Core snapshot, and compare trade return, holding sessions and holding-session return with the completed fixed-20-session RMSE2 Core run 20260919T112106_caf826d1ead6

실행 설정 원본: definition.json / run_config.json

신호일 종가 체결, 고정 2000달러 notional, 동일 티커 복수 lot 허용.
rank_score 내림차순 → strategy tie-break → ticker → signal_id.
왕복 수수료 0.2000% (진입/청산 균등 배분), 슬리피지 0, 장중 ATR 손절 없음, 배당 보정 제외, 신호 유효기간은 전략이 관리. SCREENING ONLY.
