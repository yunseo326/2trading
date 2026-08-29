목적 : trendlines_with_breaks 와 ml_regression_trend 를 구현해서 내가 원하는 조건에 부합하면 종목티커를 보여주는게 목적이야.
	실시간은 아니고 최종목적이기때문에 아티팩트나 하루단위 예약은 사용자가 승인하면 진행하고, 진행한다면 꼭 알려줘.
2. 제일 먼저 하고 싶은건 test_ml_regression_monthly 를 이용해서 월봉기준 5~10년의 기간동안에 적용해서 sp500 종목에 어떻게 진행되는지 알고싶어. 
	2-1. 결과물은 아티팩트로 보고싶어. 
	2-2. sp500을 진행하는 과정에서 상장폐지, 티커변경 등 예외적인 상황은 진행하지 말고 예외로 남겨줘
3. 하루단위로 데이터를 진행시키면서 백테스트했을때 수익률이 어느정도인지 알고싶어. 

과정을 기록하는 progress.md를 만들어 기록한다.
추가적인 작성을 진행시 사용자에게 요청하고 진행하며, 물어볼 수 없을때에는 question.md에 남겨둔다

파일체계
trend_tools/
├── config.py                      (기존)
├── data_fetch.py                  (기존, 캐싱 함수만 추가 권장)
├── strategy
│	├── ml_regression_trend.py         (기존)
│	├── trendlines_with_breaks.py      (기존)
│
├── universe.py                    ← 신규: SP500 티커 리스트 로딩
├── backtest.py                    ← 신규: 신호→포지션→수익률 계산 엔진 (AGENTS.md 3번)
├── progress.md
├── question.md
├── cache/                         ← 신규: 다운로드한 가격 데이터 로컬 캐싱 (parquet/csv)
└── results/                       ← 신규: 스크리닝/백테스트 결과 출력물
