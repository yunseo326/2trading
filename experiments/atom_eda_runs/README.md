# Atom EDA 공식 연구 기록

각 하위 폴더는 `ATOM_EDA_V1` 계약으로 생성한 불변 atom EDA 실행 하나다. 완료된 atom 생성
run이나 pipeline run을 수정하지 않고, 입력 catalog·profile·snapshot·atom 파일 해시와 분석
코드를 `manifest.json`에 기록한다. `registry.csv`는 manifest에서 재생성하는 검색 색인이다.

주요 파일:

- `analysis_report.html`: 사람용 요약
- `summary.csv`: 종류, 커버리지, 결측, 활성 건수, 집중도
- `yearly.csv`: 연도별 활성/관측 건수
- `distributions.csv`: 값·score 분위수 또는 상태 빈도
- `ticker_concentration.csv`: 상위 종목 발생/관측 비중
- `forward_returns.csv`: 1/5/20 세션 뒤 단순 선행수익률
- `manifest.json`: 입력·코드·출력 해시와 실행 상태

선행수익률은 신호일 split-adjusted 종가부터 고정 NYSE 세션 뒤 종가까지 계산한다. 비용,
포지션 수, 랭킹, 겹치는 사건 제거를 적용하지 않으므로 전략 백테스트나 독립 OOS 성과가 아니다.

```powershell
./run_research.ps1 atom-eda --all-atoms --horizons 1 5 20
./run_research.ps1 atom-eda-index
```

일부 ID는 sparse 사건과 wide 상태가 동시에 있어 `ID@signals.parquet` 또는
`ID@atom_features.parquet`처럼 storage까지 지정해야 한다.
