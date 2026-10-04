# Core 원자 신호 공통 유니버스 V1

## 데이터 기준

`experiments/profiles/atom_universe_v1.json`이 새 원자 연구의 기본 계약이다.
Core 고정 스냅샷의 거래대상 500종목과 별도 벤치마크 SPY, 2015-01-01~2025-12-31을 사용한다.
스냅샷 전체 이력을 계산 준비 구간으로 사용하고 저장 기간만 필터링한다.
NYSE 세션 종가 시각에 신호가 사용 가능하며 결측·unavailable를 채우지 않는다.
현재 구성종목을 과거에 적용하므로 생존편향이 있다.

FDXF/HONA 데이터 부족과 HUBB 가격 계약 위반은 예외로 남긴다.
과거 staging 501종목 결과는 감사 자료로 유지하며 이 계약의 결과와 동일 버전의
패리티를 주장하지 않는다. 과거 PCA/RMSE 패리티 실패도 해제하지 않는다.

## 생성 계층

- basic: 6개 독립 진입 이벤트, `signals.parquet`.
- expanded: 채널/추세선/retouch 이벤트와 기술/패턴 wide 상태,
  외부 59개 boolean 구성요소와 4개 패널 선택 원자.
- panel: 잔차/PCA/섹터 19개 이벤트·선택 원자와 연속 wide 값.

외부 `external__*` 복합 진입은 패리티 oracle로 보존하지만 새 원자 목록에서는 제외한다.
다른 계층 사이의 유사 원자를 자동으로 통합하지 않는다.
일부 외부 구성요소는 상태 전이 또는 복합 predicate를 보존한 전략별 원자다.
모든 원자가 더 분해 불가능한 단일 scalar 조건이라는 뜻은 아니다.

패널 계산의 섹터 매핑과 ETF factor 가격은 보조 입력이다. ETF 캐시는 과거
auto-adjusted 가격 계약이며 주식 split-only 계약과 다르다. factor 해시를 따로
보존하고 이를 같은 공급자·같은 조정 방식의 완전 통일이라고 해석하지 않는다.
해시만 기록된 factor 캐시는 향후 파일 이동 전에 별도 보존해야 한다.

## 산출물 검증 및 인덱싱

`python -m trading_signals.universe_bundle --basic <run> --expanded <run> --panel <run>`
으로 세 실행의 스냅샷·기간·유니버스·키·가용시각을 검증한다.

번들에는 `manifest.json`, `atom_catalog.json`, `core_input_selection.json`,
`exceptions.csv`를 저장한다. 개별 생성 ID는 유지하고 번들이 참조한다.
Core 입력 선택 파일은 사용할 수 있는 전체 목록이다. 백테스트에서는 필요한
원자와 wide 컬럼만 선택해야 하며 모든 컬럼을 long 형식으로 읽지 않는다.

원자 catalog의 준비 기간은 규칙별 계산 결과의 유효성으로 판정한다.
첫 관측일 또는 최초 신호일을 준비 기간의 고정 거래일 수로 오인하지 않는다.
각 sparse 행의 버전·파라미터, wide 계산 소스와 코드 해시가 계산 정의의 근거다.
새 청산·체결·랭킹·포트폴리오 실행과 통합 CLI는 이 단계에 포함하지 않는다.
