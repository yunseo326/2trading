# 무료 공급자 초기 감사 — 2026-09-15

범위: 현재 S&P 500, 2015~2025와 지표 준비기간, raw/split-only OHLC, 분할 이력,
독립 NYSE 정규장 세션 및 종료시각. 이 문서는 모든 무료 공급자가 불가능하다는 결론이 아니다.
일부 공급자는 문서 검토만 했고 Yahoo만 실제 샘플을 받았다. 아직 Primary 활성화 후보는 없다.

| 공급자 | 확인한 근거 | 현재 차단 사유 | 해제에 필요한 것 |
|---|---|---|---|
| 기존 Yahoo 캐시 | AAPL 캐시의 OHLCV 5열, 수집 코드 auto_adjust=True | raw 가격·분할 이력 없음 | 새로운 원본 응답 수집·검증. 기존 캐시에서 임의 역산하지 않음 |
| Yahoo/yfinance 신규 수집 | auto_adjust=False, actions=True, repair=False로 AAPL·TSLA·SPY 각 12행 수신 | 수신 성공은 raw 계약 검증이 아님. 조정 기준 및 전체 분할 이력과 원시 가격 대조 미완료 | 전체 조정 기준일과 분할 사슬 확인, 독립 raw 가격 대조, 전체 기간·유니버스 품질 검사 |
| Alpha Vantage | 공식 문서상 raw 일봉 full은 premium, DAILY_ADJUSTED도 premium | 무료 full 일봉 경로가 2015~2025 범위 요건 미충족 | 무료 제공 범위 변경 또는 별도 공급자. 유료 구매하지 않음 |
| Twelve Data | Basic 무료 존재, 문서에 none/splits 보정 선택과 splits endpoint 존재 | 무료 계정에서 전체 기간·필요 endpoint 접근 검증 안 됨. 분할 자료는 fundamentals 페이지의 Grow/Venture 범주에 표시 | 무료 권한으로 가격 보정별·분할 자료 샘플 검증. API 키 없이 접근 가능하다고 가정하지 않음 |
| NYSE 공식 캘린더 | 정규장·조기폐장과 연도별 공식 자료 | 2015~2025+준비기간 전체 세션 생성·예외일 대조 미완료 | 독립 캘린더 라이브러리와 공식 과거 휴장·조기폐장 자료 대조 |

## 실제 Yahoo 샘플

data/provider_audit/20260915/에 CSV 원본과 sample_fetch_status.json을 보존했다.
요청 범위는 2020-08-20~2020-09-05(종료 미포함), yfinance 1.7.0.
- AAPL 2020-08-28 Close 124.80750274658203, 08-31 Close 129.0399932861328, split event 4.
- TSLA 2020-08-28 Close 147.55999755859375, 08-31 Close 166.10667419433594, split event 5.
- Adj Close는 배당·분할 보정이 포함되므로 split-only로 사용하지 않는다.
- auto_adjust=False 자체가 raw 가격을 보장한다고 처리하지 않았다.
- 샘플에 없는 이후 분할까지 과거 가격에 반영될 가능성을 검토해야 하므로 해당 샘플의 split만 역산해 raw로 저장하지 않았다.
- 티커 변경·상장폐지 자동 연결, 누락 가격 채우기, 가격 보정 오류 자동 repair는 하지 않았다.

## 출처

- [Alpha Vantage API 문서](https://www.alphavantage.co/documentation/): TIME_SERIES_DAILY outputsize 및 DAILY_ADJUSTED.
- [Twelve Data 가격표](https://twelvedata.com/pricing): Basic 무료와 하루 800 credits 표시. 실제 권한은 샘플로 확인 필요.
- [Twelve Data API](https://twelvedata.com/docs), [Fundamentals](https://twelvedata.com/fundamentals): 보정 옵션·분할 endpoint.
- [Yahoo adjusted close 설명](https://help.yahoo.com/kb/SLN28256.html): 배당·분할 보정 의미.
- [NYSE 공식 거래시간·캘린더](https://www.nyse.com/trade/hours-calendars), [2025 공식 캘린더](https://www.nyse.com/publicdocs/ICE_NYSE_2025_Yearly_Trading_Calendar.pdf).

## 2026-09-15 후속 검증

- NYSE 2014-01-01~2025-12-31 3,018개 세션을 생성했다. `pandas_market_calendars:NYSE`와
  `exchange_calendars:XNYS`의 날짜 및 조기폐장 시각이 모두 일치했고, 2018-12-05와
  2025-01-09 임시 휴장 및 대표 조기폐장 앵커도 통과했다.
- Yahoo ordinary OHLC는 split-only, `Adj Close`는 배당+분할 조정 계열로 분리했다.
  별도 `get_actions(period="max")`의 전체 분할 사슬로 당시 nominal raw OHLC를 복원한다.
- AAPL의 전체 5개, TSLA의 전체 2개 분할 이벤트가 history actions와 일치했다.
  2020-08-28 nominal close 복원값 AAPL 499.23001, TSLA 2213.39996은 공개 앵커
  499.23, 2213.40과 각각 0.05달러 이내로 일치했다.
- SPY 무분할 actions의 빈 인덱스 처리 결함을 수정한 뒤 AAPL·TSLA·SPY 9,054행을
  재수신했고 세 종목 모두 평가기간 누락 0, 준비기간 252세션으로 READY를 통과했다.
- 현재 S&P 500 고정 목록 전체 수집 결과는 가격 1,454,998행, 성공 502종목(SPY 포함),
  공급자 가격 없음 FDXF/HONA 2건이었다. 일괄 preflight에서 HUBB 2021-05-05의 시가가
  저가보다 낮은 공급자 OHLC 오류 1행을 발견했다. 값을 고치거나 해당 행만 지우지 않고
  HUBB 전체를 예외 처리했다.
- 최종 eligible Primary는 가격 1,451,980행, 거래대상 500종목과 별도 SPY 가격 계열, 예외 3종목이며
  `data/snapshots/6e377cefccd89dab345409d9210cd3060198554250d04ccc21455039fdeeb22f/`
  에 내용 해시로 고정했다. 2015~2025와 준비기간 preflight는 READY_FOR_PILOT다.

구현과 재실행 명령은 `strategy_evaluation/primary_data.py`에 있다. 이 스냅샷은
2026-09-15 현재 구성종목을 과거 전체 기간에 적용하므로 point-in-time 구성종목이나
생존편향 제거 자료가 아니다. 예외 티커의 별칭·상장폐지 이력을 자동 연결하지 않았다.
