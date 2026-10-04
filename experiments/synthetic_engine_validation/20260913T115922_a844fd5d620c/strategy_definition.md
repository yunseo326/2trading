# 합성 RMSE + 패턴 조건 검증

가설: 당일 종가 이후에 알려진 패턴은 다음 세션부터 사용되어야 한다

변경: RMSE threshold 2에서 4로 상향. 같은 피처 입력 재사용

검증 계획: 진입 2026-09-09, 청산 2026-09-10, 완료 거래 1건을 기대

실행 설정 원본: definition.json / run_config.json

당일 종가 신호·당일 종가 체결, 고정 2000달러 notional, 동일 티커 복수 lot 허용.
rank_score 내림차순 → strategy tie-break → ticker → signal_id.
비용·슬리피지 0, 배당 보정 제외, 신호 유효기간은 전략이 관리. SCREENING ONLY.
