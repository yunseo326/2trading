# Strategy exit post-hoc runs

저장된 single-name 매수 사건을 보존하고 전략별 stop, 1·2·3R 목표, 고유 exit signal만 다시
평가하는 versioned 결과 경로다. 각 run은 입력·코드 해시, 선택 1/3 유니버스, 진입 parity,
거래 원장, V1 common + V2 native feature 모델·후보 감사표와 완료검증 정보를 보존한다.

이 결과는 독립 신호 사건의 전체기간 사후분석이다. 포트폴리오 슬롯·현금·거래비용을 적용한
공식 Core/pipeline 백테스트나 OOS 성과가 아니다. 실패 run과 checkpoint는 삭제하지 않는다.

```powershell
.\run_strategy_exit_posthoc.ps1 --status-run experiments/strategy_exit_posthoc_runs/<run_id>
.\run_strategy_exit_posthoc.ps1 --verify-run experiments/strategy_exit_posthoc_runs/<run_id>
.\run_strategy_exit_posthoc.ps1 --definition experiments/profiles/strategy_exit_posthoc_pilot_v1.json
```
