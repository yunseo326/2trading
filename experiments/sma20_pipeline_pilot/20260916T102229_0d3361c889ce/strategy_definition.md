# SMA20 pipeline pilot

가설: Close above trailing SMA20 yields same-close candidates without future prices

변경: Technical baseline only; not RMSE2/S3/S8 migration or profitability selection

검증 계획: Check independent SMA calculation, 5-session exits, open lots and slot rejection

실행 설정 원본: definition.json / run_config.json

당일 종가 신호·당일 종가 체결, 고정 2000달러 notional, 동일 티커 복수 lot 허용.
rank_score 내림차순 → strategy tie-break → ticker → signal_id.
비용·슬리피지 0, 배당 보정 제외, 신호 유효기간은 전략이 관리. SCREENING ONLY.
