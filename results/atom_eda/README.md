# 이전 Atom EDA 결과 위치

공식 atom EDA 연구 기록은 `experiments/atom_eda_runs/`로 이동했다. 이 폴더는 과거 경로를
참조한 기록을 위한 호환 안내만 남긴다. 새 실행은 `./run_research.ps1 atom-eda`를 사용한다.

<!--

각 하위 폴더는 `ATOM_EDA_V1` 계약으로 생성한 불변 EDA 실행 하나다. 완료된 atom 생성 run이나
pipeline run을 소급 수정하지 않고, 입력 catalog·profile·snapshot·atom 파일 해시를
`manifest.json`에 기록한다.

기본 산출물:

- `analysis_report.html`: 사람용 요약
- `summary.csv`: 종류, 커버리지, 결측, 활성 건수, 집중도
- `yearly.csv`: 연도별 활성/관측 건수
- `distributions.csv`: 값·score 분위수 또는 상태 빈도
- `ticker_concentration.csv`: 상위 종목 발생/관측 비중
- `forward_returns.csv`: 1/5/20 세션 뒤 단순 선행수익률
- `manifest.json`: 입력·코드·출력 해시와 실행 상태

선행수익률은 신호일 split-adjusted 종가부터 고정 NYSE 세션 뒤 종가까지 계산한다. 비용,
포지션 수, 랭킹, 겹치는 사건 제거를 적용하지 않으므로 전략 백테스트나 독립 OOS 성과가 아니다.
현재 S&P 500 구성종목을 과거에 재생하므로 생존편향이 있다.

일부 ID(`trendbreak_up` 등)는 sparse 사건과 wide 상태가 동시에 존재한다. 이 경우 catalog에
표시된 `ID@signals.parquet` 또는 `ID@atom_features.parquet` 선택자를 사용한다.

```powershell
# 일부 atom
./run_research.ps1 atom-eda --atoms donchian20_breakout rsi_14 --horizons 1 5 20

# catalog의 모든 행(동명이 storage도 각각 분석)
./run_research.ps1 atom-eda --all-atoms --horizons 1 5 20
```

-->
