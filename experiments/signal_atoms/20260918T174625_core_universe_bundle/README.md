# Core 공통 원자 입력 준비 완료

- 기본 계약: 거래대상 500종목과 별도 벤치마크 SPY, 2015-01-01~2025-12-31, NYSE 종가 가용시각.
- basic: 6개 진입 원자, 신호 553,071행.
- expanded: 채널/추세/retouch 이벤트와 기술/패턴 상태, 외부 구성요소 59개와 패널 선택 4개.
  희소 신호 1,569,718행에는 외부 복합 감사 진입이 포함된다.
- panel: 19개 원자, 신호 278,509행.
- atom_catalog.json: sparse 50개 + wide 131개. 독립 전략 수가 아니다.
- core_input_selection.json: 전체 사용 가능 목록. 실제 실험에서는 필요한 항목만 선택한다.
- 원천 예외 FDXF/HONA/HUBB 3건, PCA 초기 준비 구간 예외 3건 보존.
  exceptions.csv의 동일 원천 예외는 실행 family별로 반복 표기돼 있다.
- 외부 32개 새 입력 진입 재조합 exact, 원본 함수 비교 14,000건 불일치 0.
- 관련 테스트 59개 통과, 실제 Core 입력 어댑터 basic/external/panel 읽기 중복 0건.
- 과거 501종목 결과 및 PCA/RMSE 패리티 실패는 보존한다.
- ETF factor는 별도 legacy auto-adjusted 계약이며 manifest에 해시를 기록했다.
- 매매 백테스트·성과 검증·과거 코드 이동은 이번 단계에 포함하지 않았다.
