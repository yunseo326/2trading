# primitives — atom 계산 원형

여러 atom family가 공유하는 채널, 회귀, Bollinger, 기술지표, 패턴, 섹터/PCA 계산을 보관한다. Notion 대응 역할은 `src/features/` 내부의 재사용 계산 모듈이다.

원칙:

- 미래 관측값을 참조하지 않는다.
- 입력과 출력 index 의미를 유지한다.
- 결측을 임의로 채워 신호를 만들지 않는다.
- primitive 변경은 이를 사용하는 family의 generator code hash를 바꾸므로 기존 atom 재사용을 중단시킨다.
- 변경 시 known-answer와 look-ahead 관련 테스트를 실행한다.

이 폴더에서 전략의 청산·랭킹·포지션·비용을 구현하지 않는다.
