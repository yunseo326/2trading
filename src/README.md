# src — 재사용 가능한 신호 계산 코드

3줄 요약:

- `src/`는 여러 전략에서 재사용할 canonical 계산 코드를 둔다.
- 현재 공식 하위 패키지는 `trading_signals/`이며 atom 생성과 패리티 검증을 담당한다.
- 청산·랭킹·포지션·비용은 이곳에 섞지 않고 `strategy_evaluation/`의 전략 설정에서 처리한다.

Notion 대응 역할: `src/features/`와 재사용 feature code.

## 사용 원칙

- 새 계산식은 기존 atom catalog에 같은 의미가 없는지 먼저 확인한다.
- 미래 데이터를 사용하지 않고 `available_at`을 명시한다.
- 버전과 파라미터를 결과에 기록한다.
- 공통 primitive를 재사용하고 전략마다 계산 코드를 복사하지 않는다.
- 계산 의미나 dependency가 바뀌면 코드 해시가 달라져 기존 atom은 자동 재사용되지 않는다.

세부 파일과 family 설명은 `src/trading_signals/README.md`를 따른다.
