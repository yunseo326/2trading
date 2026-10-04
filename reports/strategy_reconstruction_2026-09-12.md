# 과거 주식 전략 원형 복원

작성 기준일: 2026-09-12  
범위: `C:\Users\SAMSUNG\2trading`의 코드, `progress.md`, `question.md`, 결과 CSV/Parquet, HTML 보고서 및 이 프로젝트와 직접 연결된 과거 Codex 작업 기록  
목적: 전략 개선이 아니라 실제 기록에 남은 규칙·실험 방식의 원형 복원

## 판독 원칙

- 코드와 결과 파일을 최우선 근거로 사용하고, `progress.md`와 과거 대화는 실험 의도·버전 경계를 보완하는 근거로 사용했다.
- 같은 이름이라도 룩어헤드 수정, 체결 엔진 변경, 순위 변경, 손절·익절 변경, 워크포워드 변경이 있으면 별도 버전으로 분리했다.
- `screen`, 단순 선행수익 통계, 사후 스트레스 분석은 실제 매매 백테스트와 구분했다.
- 기록에 없는 값은 `UNKNOWN`으로 표시했다.
- 아래 성과값은 서로 기간·비용·NAV 계산법이 다를 수 있으므로 다른 행끼리 직접 비교하면 안 된다.
- 대부분의 장기 실험은 “현재 S&P 500 구성종목”을 과거로 소급했다. 이는 생존자 편향이 있는 유니버스이며 당시 구성종목 복원은 하지 않았다.

## Strategy Index

| ID | Strategy | Version | Test Status | Timeframe | 핵심 아이디어 |
|---|---|---|---|---|---|
| S01 | Machine Learning Regression Trend 월봉 스크리너 | v1 | PARTIALLY_TESTED | Monthly | 7년 로그 RANSAC 추세·RMSE 채널 위치 |
| S02 | Trendlines with Breaks | v0 backpaint | PARTIALLY_TESTED | Daily | 피벗 추세선 돌파 시각화; 룩어헤드 발견으로 폐기 |
| S03 | Trendlines with Breaks 정추세 | v1 realtime | TESTED | Daily | break_up 매수, break_down 매도 |
| S04 | Trendlines with Breaks 역추세 | v1 realtime | TESTED | Daily | break_down 매수, break_up 매도 |
| S05 | RANSAC/ATR Channel Below Mean Reversion | v1 natural exit | TESTED | Daily | 하단 이탈 후 채널 복귀 |
| S06 | RANSAC/ATR Channel Above Continuation | v1 trail only | TESTED | Daily | 상단 이탈 후 추세 지속 |
| S07 | Bollinger Below Mean Reversion | v1 | TESTED | Daily | 20일 볼린저 하단 이탈 후 복귀 |
| S08 | Bollinger Above Continuation | v1 | TESTED | Daily | 20일 볼린저 상단 이탈 후 지속 |
| S09 | Below Mean Reversion + ATR Fixed Stop | v2 risk-managed | TESTED | Daily | 하단 평균회귀에 2 ATR 고정손절 추가 |
| S10 | Above Continuation + ATR Target | v2 risk-managed | TESTED | Daily | 2 ATR 트레일 + 3 ATR 고정익절 |
| S11 | Channel AND Bollinger | v1/v2 | TESTED | Daily | RANSAC/ATR 이탈과 같은 방향 볼린저 상태의 교집합 |
| S12 | RMSE×2 + 선행지표 조합 62개 | v1 train/test, v2 full execution | TESTED | Daily | 채널 이탈에 RSI·일목·계절성·S/R·피보나치·실적 필터 |
| S13 | RMSE Touch / Pullback / Double Pattern | v1 | TESTED | Daily | RMSE×1.5 접촉 대리와 눌림목·더블패턴 |
| S14 | A1 20일 Donchian 돌파 | imported v1 | TESTED | Daily | 20일 신고가 돌파 |
| S15 | S8 Larry Williams 변동성 돌파 | v1 FIFO, v2 ATR rank, current | TESTED | Daily | 전일 범위의 50%를 넘는 종가 돌파 |
| S16 | S13 NR7 돌파 | current | TESTED | Daily | NR7 다음 날 전일 고가 돌파 |
| S17 | S17 Fibonacci 눌림목 반등 | imported v1 | TESTED | Daily | 50일 38.2~61.8% 되돌림 반등 |
| S18 | S3 Darvas Box 돌파 | v1 FIFO, v2 ATR rank, current | TESTED | Daily | 20일 박스 상단 돌파, 박스 하단 포함 손절 |
| S19 | Top5 × Channel AND/OR | v1 | TESTED | Daily | A1/S8/S13/S3 상단, S17 하단 채널과 결합 |
| S20 | Best5 selection portfolio | consensus v1 / max-CAGR v2 / current v3 | TESTED | Daily | 여러 전략을 독립 슬롯 포트폴리오로 운영 |
| S21 | RMSE2 | v1 strength, v2 noncausal volume, v3 causal volume/current | TESTED | Daily | RMSE×2 하단 평균회귀, 강도 우선 |
| S22 | S8·S3 ATR replacement | exploratory v1 | TESTED | Daily | 강한 신규 ATR% 후보로 최약 보유 교체 |
| S23 | Best5 rotation + stop walk-forward | v1 | TESTED | Daily | 교체·손절 조합을 확장형 OOS로 선택 |
| S24 | S8 reverse design | v1 grid / v2 purged WF | TESTED | Daily | 목표 R·기간·후보 유효기간·상태청산 역설계 |
| S25 | S8 continuous exit walk-forward | v1 | TESTED | Daily | 연말 강제 현금화 없이 목표·기간 선택을 연속 이월 |
| S26 | S8 AI ranking overlays | target / win / return | TESTED | Daily | 목표도달·승률·수익률 예측으로 후보 순위화 |
| S27 | S8 + S3 diversification/overlap portfolios | v1/v2 | TESTED | Daily | 50:50 슬리브 및 동일종목 중복 노출 검증 |
| S28 | 신규 연구 후보군 | planned | PLANNED_ONLY | Daily 중심 | 상대모멘텀·잔차 평균회귀·PEAD·퀄리티+모멘텀 등 |

---

## S01. Machine Learning Regression Trend 월봉 스크리너 v1

1. **Strategy Name**: Machine Learning Regression Trend (RANSAC, 로그 스케일) 월봉 SP500 스크리너.
2. **Strategy Idea / Hypothesis**: 월봉 로그가격에 강건 회귀선을 적합하고 RMSE 채널 상·하단 밖의 종목과 추세 방향을 찾는 스크리닝. 매매 규칙은 아니었다.
3. **Universe**: 실행 당시 Wikipedia에서 받은 S&P 500 503개. 정상 500, 예외 FDXF/HONA/Q 3개.
4. **Data / Timeframe**: yfinance 월봉, 최근 7년, `use_full_range=True`; 5~10년 적용 가능 코드는 있었지만 전체 S&P 500 실제 실행 기록은 7년이다.
5. **Entry Signal**: NONE. 출력 상태만 `above / inside / below`; 회귀는 로그가격, RANSAC, RMSE×2 채널.
6. **Ranking / Selection**: 스크리너에서 추세·채널위치·최근 outlier, RMSE/ATR 이탈 횟수·정도·시가총액 정렬. 실제 포트폴리오 선택은 NONE.
7. **Entry Method**: UNKNOWN/NONE.
8. **Exit Rule**: UNKNOWN/NONE.
9. **Holding Period**: NONE.
10. **Position / Capital Rules**: NONE.
11. **Re-entry**: UNKNOWN.
12. **Filters**: 섹터/추세/채널위치/최근월 outlier UI 필터. 기본 RANSAC 값: `width_mult=2`, `use_log=True`, `min_inliers=10`, auto threshold×1, max_iter 10,000, seed 42.
13. **Market Regime**: 사용 안 함.
14. **Performance Metrics**: 수익률이 아니라 성공/예외 수, 상승/하락 추세 수, 채널 위치 수. 417 상승, 83 하락, inside 402, below 53, above 45.
15. **Actual Test Status**: PARTIALLY_TESTED — 전체 스크리닝 완료, 매매 백테스트 아님.
16. **Known Problems / Limitations**: 현재 구성종목, 신규상장 데이터 부족; sklearn/Pine 동점·난수 차이 가능; Auto threshold가 전체 로드 히스토리를 사용.
17. **Source / Evidence**: `progress.md:3-37`, `config.py:23-69`, `test_ml_regression_monthly.py:37-99`, `screen_sp500_monthly.py:29-30`, `results/sp500_ml_regression_monthly_2026-08-23.*`.

## S02. Trendlines with Breaks v0 backpaint

1. **Strategy Name**: Trendlines with Breaks [LuxAlgo] v0 backpaint.
2. **Strategy Idea / Hypothesis**: 피벗 고점·저점에서 연장한 추세선의 상·하향 돌파.
3. **Universe**: AAPL, NVDA.
4. **Data / Timeframe**: 일봉 2년, 2024-08-22~2026-08-21, 501봉.
5. **Entry Signal**: 시각화상 `break_up`; `length=14`, `mult=1`, `calc_method=atr`, `backpaint=True`.
6. **Ranking / Selection**: NONE.
7. **Entry Method**: 실제 체결 없음.
8. **Exit Rule**: 실제 체결 없음; `break_down` 표시만 존재.
9. **Holding Period**: UNKNOWN.
10. **Position / Capital Rules**: NONE.
11. **Re-entry**: UNKNOWN.
12. **Filters**: NONE.
13. **Market Regime**: 사용 안 함.
14. **Performance Metrics**: 신호 개수만 확인 — AAPL up 10/down 12, NVDA up 10/down 10.
15. **Actual Test Status**: PARTIALLY_TESTED.
16. **Known Problems / Limitations**: 중앙정렬 피벗이 미래 `length`봉을 사용했는데 피벗 시점에 이미 안 것으로 처리한 룩어헤드. `backpaint` 설정도 계산에는 쓰이지 않는 죽은 값이었다. 백테스트 전에 폐기.
17. **Source / Evidence**: `progress.md:127-151`, `strategy/trendlines_with_breaks.py`, `plot_trendline_breaks.py`.

## S03. Trendlines with Breaks 정추세 v1 realtime

1. **Strategy Name**: 정추세(break_up 매수/break_down 매도).
2. **Strategy Idea / Hypothesis**: 확정된 추세선 상향돌파를 추종하고 하향돌파에서 청산.
3. **Universe**: AAPL, NVDA만.
4. **Data / Timeframe**: 일봉 5년.
5. **Entry Signal**: `build_trendlines_realtime`의 `break_up=True`; 피벗을 14봉 지연시켜 룩어헤드 제거.
6. **Ranking / Selection**: NONE; 종목별 독립 실행.
7. **Entry Method**: 신호 다음 거래일 시가.
8. **Exit Rule**: (a) `break_down` 다음 거래일 시가, (b) 진입가−2×신호일 ATR(14) 고정손절. 같은 경로에서는 손절 우선; 갭은 시가.
9. **Holding Period**: 조건부, 고정 최대기간 기록 없음.
10. **Position / Capital Rules**: 롱온리; 독립 거래수익 복리. 종목 수/금액 포트폴리오 규칙은 없음.
11. **Re-entry**: 청산 후 후속 신호 재진입 가능; 동시 중복보유 없음.
12. **Filters**: NONE.
13. **Market Regime**: 사용 안 함.
14. **Performance Metrics**: 배수/CAGR/승률/평균승패/거래단위 MDD/Buy&Hold. AAPL 1.34배, CAGR 6.0%, 승률 58.3%; NVDA 6.85배, CAGR 47.1%, 승률 38.5%.
15. **Actual Test Status**: TESTED.
16. **Known Problems / Limitations**: 2종목만 시험, 비용 0, 거래단위 MDD, 최근 14봉 신호 공백은 피벗 확정 지연의 구조적 결과.
17. **Source / Evidence**: `progress.md:150-174`, `backtest.py:36-96`, `results/backtest_trendlines_*_trend_2026-08-23.csv`.

## S04. Trendlines with Breaks 역추세 v1 realtime

1. **Strategy Name**: 역추세(break_down 매수/break_up 매도).
2. **Strategy Idea / Hypothesis**: 하향돌파를 과매도로 보고 반등을 매수.
3. **Universe**: AAPL, NVDA.
4. **Data / Timeframe**: 일봉 5년.
5. **Entry Signal**: 룩어헤드 제거 `break_down=True`.
6. **Ranking / Selection**: NONE.
7. **Entry Method**: 신호 다음 거래일 시가.
8. **Exit Rule**: `break_up` 다음 거래일 시가 또는 진입가−2×ATR(14) 고정손절.
9. **Holding Period**: 조건부; 최대기간 UNKNOWN.
10. **Position / Capital Rules**: S03과 동일.
11. **Re-entry**: 청산 후 가능; 피라미딩 없음.
12. **Filters**: NONE.
13. **Market Regime**: 사용 안 함.
14. **Performance Metrics**: AAPL 1.26배/CAGR 4.7%/승률 47.1%; NVDA 0.95배/CAGR -1.1%/승률 58.3%.
15. **Actual Test Status**: TESTED.
16. **Known Problems / Limitations**: 2종목, 비용 0, Buy&Hold 열세.
17. **Source / Evidence**: S03과 동일, `results/backtest_trendlines_*_reverse_2026-08-23.csv`.

## S05. RANSAC/ATR Channel Below Mean Reversion v1

1. **Strategy Name**: Channel below 반등 베팅 / 현재 RMSE×2 버전은 `RMSE2`.
2. **Strategy Idea / Hypothesis**: 장기 추세채널 하단을 처음 벗어난 종목이 채널 안으로 되돌아온다는 평균회귀.
3. **Universe**: 실행 당시 현재 S&P 500 약 500종목.
4. **Data / Timeframe**: 일봉 10년 캐시; 기본 실제 실행은 대략 2016~2026. 장기 재실행은 2010-01-01~2026-08-10, 가격 가능 495종목.
5. **Entry Signal**: rolling RANSAC 로그채널, 250봉 창, 21봉마다 재적합, `channel ∈ {RMSE, 평균 log-ATR}`, `mult ∈ {1.5,2.0}`. 전봉 inside에서 당일 종가가 하단 밖으로 전이.
6. **Ranking / Selection**: 트레이드 단위 NONE. 포트폴리오 A=같은 날 티커 알파벳순, B=`abs(dev_pct)` 큰 순, C=알파벳순/현금한도. 장기 공정비교에서는 5·10슬롯 FIFO/자연강도.
7. **Entry Method**: 신호 다음 거래일 시가.
8. **Exit Rule**: 채널 안 첫 복귀가 확정된 다음 거래일 시가; 60봉 안에 복귀가 없으면 60번째 봉 종가. 고정손절 없음.
9. **Holding Period**: 조건부, 최대 60봉.
10. **Position / Capital Rules**: 초기 A 20×5%, B 20×5%, C 슬롯무제한×2%; 시작 100,000, 가용자본 기준 복리. 후속 공정비교 5×20% 또는 10×10%, 동일티커 동시 1개.
11. **Re-entry**: 청산 뒤 새 이벤트 재진입 허용. 초기 엔진은 명시적 동일티커 제한이 없었고, 공정비교부터 `unique_ticker=True`.
12. **Filters**: channel/mult/rolling 모드 외 없음.
13. **Market Regime**: 매매조건으로 사용 안 함; 후속 사후분석만 존재.
14. **Performance Metrics**: 거래수/승률/평균·중앙 수익/보유봉/강제청산률, 포트폴리오 배수/CAGR/MDD/동시보유. 기본 전체 77,629건, 승률 75.83%, 평균 +1.16%. 초기 포트폴리오 A 5.15배/CAGR 20.0%/청산시점 MDD -18.2%. 2023~2026 동일티커 제한 A는 CAGR 26.1%/MDD -8.2%(레거시 근사). 2010~2026 RMSE×2 5슬롯 FIFO는 CAGR 21.61%/MDD -25.89%.
15. **Actual Test Status**: TESTED.
16. **Known Problems / Limitations**: 초기 MDD는 일별 MTM이 아니라 청산시점 근사. 비용·슬리피지 0. 현재 구성종목 생존자 편향. 여러 channel/mult를 한꺼번에 합친 초기 포트폴리오는 같은 경제적 신호의 중복 가능.
17. **Source / Evidence**: `progress.md:530-565,673-701,1086-1109,1220-1236`; `events/channel.py:150-330`; `backtest_channel_events.py:9-170`; `portfolio_backtest.py`; 관련 `results/*channel*summary.csv`.

## S06. RANSAC/ATR Channel Above Continuation v1

1. **Strategy Name**: Channel above 지속 베팅.
2. **Strategy Idea / Hypothesis**: 장기 채널 상단 돌파 뒤 추세가 지속된다는 모멘텀.
3. **Universe**: S05와 동일.
4. **Data / Timeframe**: S05와 동일.
5. **Entry Signal**: S05의 같은 채널에서 inside→above 전이.
6. **Ranking / Selection**: S05와 동일.
7. **Entry Method**: 다음 거래일 시가.
8. **Exit Rule**: ATR(14)×2 트레일링 스톱. 신호일 ATR로 초기 stop; 종가 최고치가 갱신된 뒤 다음 봉부터 `peak_close−2×당시 ATR`로 상향. 최대 60봉/데이터 끝에서는 종가.
9. **Holding Period**: 조건부, 최대 60봉.
10. **Position / Capital Rules**: S05와 동일.
11. **Re-entry**: S05와 동일.
12. **Filters**: NONE beyond channel settings.
13. **Market Regime**: 사용 안 함.
14. **Performance Metrics**: 기본 62,583건, 승률 39.43%, 평균 +0.39%, 중앙 -1.33%. 초기 최고 B 2.04배/CAGR 8.3%/레거시 MDD -32.0%.
15. **Actual Test Status**: TESTED.
16. **Known Problems / Limitations**: S05와 동일; 트레일만 쓴 v1은 이익 반납이 관찰됨.
17. **Source / Evidence**: `progress.md:541-557,681-701`; `backtest_channel_events.py:186-244`; `results/channel_backtest_above_summary.csv`.

## S07-S08. Bollinger 대조 전략 v1

1. **Strategy Name**: S07 Bollinger below mean reversion; S08 Bollinger above continuation.
2. **Strategy Idea / Hypothesis**: 전통적 단기 표준편차 밴드를 RANSAC 장기채널의 대조군으로 사용.
3. **Universe**: 현재 S&P 500 503종목.
4. **Data / Timeframe**: 일봉 약 10년.
5. **Entry Signal**: 로그공간 SMA20 ± {1.5,2.0}×STD20, inside→outside 전이. S07=below, S08=above.
6. **Ranking / Selection**: A/B/C 정책은 S05와 동일.
7. **Entry Method**: 다음 거래일 시가.
8. **Exit Rule**: S07은 밴드 안 복귀 다음 시가/60봉 종가. S08은 2 ATR 트레일/60봉 종가.
9. **Holding Period**: 최대 60봉.
10. **Position / Capital Rules**: A/B/C.
11. **Re-entry**: 후속 이벤트 재진입 가능; 초기 동일티커 중복 제한 없음.
12. **Filters**: mult 1.5/2.0.
13. **Market Regime**: 사용 안 함.
14. **Performance Metrics**: S07 83,233건, 승률 61.77%, 평균 +0.17%; 초기 최고 B 5.41배/CAGR 18.6%/레거시 MDD -41.0%. S08 104,910건, 승률 39.74%, 평균 +0.49%; 초기 최고 C 1.90배/CAGR 6.7%/MDD -24.1%.
15. **Actual Test Status**: TESTED.
16. **Known Problems / Limitations**: 이벤트가 많지만 트레이드당 엣지가 약하고 MDD가 큼; 비용 0, 초기 MDD 근사.
17. **Source / Evidence**: `progress.md:704-755`; `events/bollinger.py`; `build_bollinger_events.py`; `results/bollinger_backtest_*_summary.csv`.

## S09-S10. Channel 위험관리 v2

1. **Strategy Name**: S09 below + 2 ATR fixed stop; S10 above + 3 ATR take profit.
2. **Strategy Idea / Hypothesis**: S09는 실패한 평균회귀를 조기 차단, S10은 추세 수익 반납 전에 고정익절.
3. **Universe**: S05/S06과 동일.
4. **Data / Timeframe**: 일봉 약 10년; RMSE/ATR×1.5/2.0 각각.
5. **Entry Signal**: 부모 전략과 동일.
6. **Ranking / Selection**: A/B/C.
7. **Entry Method**: 다음 시가.
8. **Exit Rule**: S09=`entry−2×signal ATR(14)` 고정손절을 자연청산보다 우선. S10=기존 2 ATR 트레일 + `entry+3×signal ATR` 고정목표; 같은 봉 stop/target이면 stop 우선.
9. **Holding Period**: 최대 60봉.
10. **Position / Capital Rules**: A/B/C.
11. **Re-entry**: 부모 전략과 동일.
12. **Filters**: 없음.
13. **Market Regime**: 없음.
14. **Performance Metrics**: Channel below A가 CAGR 20.0→11.3%, MDD -18.2→-38.1%로 악화. Channel above B는 CAGR 8.3→15.4%, MDD -32.0→-27.7%로 개선. Bollinger와 AND에도 같은 오버레이를 실제 적용했고 below는 악화, above는 대체로 개선.
15. **Actual Test Status**: TESTED.
16. **Known Problems / Limitations**: 정확한 배수 2/3은 사용자에게 배수까지 묻지 않고 기존 값과 일관되게 당시 구현자가 정한 값. 비용 0, 초기 MDD 근사.
17. **Source / Evidence**: `progress.md:757-806,986-1020`; `backtest_channel_events.py:108-244`; `results/*riskmgd*summary.csv`.

## S11. Channel AND Bollinger v1/v2

1. **Strategy Name**: Channel + Bollinger AND.
2. **Strategy Idea / Hypothesis**: RANSAC/ATR 채널 이탈일에 20일 볼린저도 같은 방향 밖이면 더 강한 신호로 채택.
3. **Universe**: 현재 S&P 500.
4. **Data / Timeframe**: 일봉 약 10년.
5. **Entry Signal**: RANSAC 채널은 당일 새 전이여야 함 AND 같은 mult의 볼린저는 같은 방향 outside 상태. 볼린저는 그날 새 전이일일 필요 없음.
6. **Ranking / Selection**: A/B/C.
7. **Entry Method**: 다음 시가.
8. **Exit Rule**: v1 below 복귀/above 2 ATR trail; v2 below +2 ATR stop/above +3 ATR target.
9. **Holding Period**: 최대 60봉.
10. **Position / Capital Rules**: A/B/C.
11. **Re-entry**: 후속 이벤트 가능.
12. **Filters**: AND 자체가 필터.
13. **Market Regime**: 없음.
14. **Performance Metrics**: 140,254 채널 이벤트 중 50,900(36.3%) 채택. v1 below 평균 +1.34% vs 채널 +1.16%였지만 A CAGR 13.5% vs 20.0%. v1 above는 트레이드 성과 거의 동일. v2 above는 전 정책 개선, below 악화.
15. **Actual Test Status**: TESTED.
16. **Known Problems / Limitations**: 필터가 거래 질을 조금 높여도 빈 슬롯 증가로 CAGR 저하; AND 방식은 당시 질문 없이 정해 고지한 구현 결정.
17. **Source / Evidence**: `progress.md:808-850,986-1020`; `combine_channel_bollinger.py`; `results/channel_bollinger_and*_summary.csv`.

## S12. RMSE×2 + 선행지표 조합 62개

1. **Strategy Name**: `combo_00`~`combo_61` (개별 목록은 부록 A).
2. **Strategy Idea / Hypothesis**: RMSE×2 이탈 신호를 당시 train 구간에서 유리했던 2~3개 상태의 AND 조합으로 선별.
3. **Universe**: 현재 S&P 500.
4. **Data / Timeframe**: 일봉. 원자조건 선택 train=2016~2022, test=2023~2026. 실제 62개 체결 백테스트=2023~2026. 이후 2010~2026 재집계.
5. **Entry Signal**: RMSE×2 rolling inside→below/above AND 조합 원자조건. 원자 임계값은 부록 B에 기록.
6. **Ranking / Selection**: 2023~2026 전체 실행은 A/B/C 및 동일티커 1개. 장기는 5/10슬롯×FIFO/자연강도.
7. **Entry Method**: 다음 거래일 시가.
8. **Exit Rule**: below=채널 복귀 다음 시가/60봉 종가; above=2 ATR trail+3 ATR target/60봉. stop-target 동시 stop 우선.
9. **Holding Period**: 최대 60봉.
10. **Position / Capital Rules**: A/B/C; 장기 5×20%/10×10%, 시작 100,000, 복리, 동일티커 동시 1개.
11. **Re-entry**: 청산 뒤 허용; 피라미딩 없음.
12. **Filters**: RSI, 일목구름, 전환선/기준선, 월 계절성, 수평 S/R, 피보나치, 실적거리의 2·3개 조합. 이중패턴 원자도 정의됐지만 최소표본 카탈로그 62개에는 최종 포함되지 않음.
13. **Market Regime**: 매매조건 아님.
14. **Performance Metrics**: train/test 평균수익·승률·ticker-cluster bootstrap CI; 실제 거래 평균/승률; CAGR/MDD. 최초 OOS 통과는 above 4개였으나 실제 포트폴리오 CAGR은 기준선보다 낮음. 62개 전부 실행 최고는 below 일목+전환/기준 CAGR 22.2%/MDD -6.1%(2023~2026 레거시 엔진), 무필터 below 26.1%보다 낮음.
15. **Actual Test Status**: TESTED — 62×3=186회 및 장기 카탈로그에서 재시험.
16. **Known Problems / Limitations**: 원자 임계값이 2016~2022에 맞춰져 clean pre/post 구간에서 62/62가 기준선을 못 이김. 위치 인덱스 기반 `combo_45` 키가 CSV 재생성 시 의미가 바뀔 수 있는 백로그. 초기 MDD 근사, 비용 0.
17. **Source / Evidence**: `progress.md:1021-1085,1148-1169,1557-1603`; `results/feature_combinations_metadata.json`; `results/feature_combinations_oos.csv`; `results/all_feature_combinations_*`; `fair_strategy_ranking.py:26-66`.

## S13. RMSE Touch / Pullback / Double Pattern v1

1. **Strategy Name**: `touch_below`, `touch_pullback`, `touch_double_bottom`, `touch_pullback_double`; 상단 `double_top` 조합도 별도 단기 실험.
2. **Strategy Idea / Hypothesis**: 극단 RMSE×2 이탈 대신 더 안쪽 경계 접촉과 가격구조 합류로 진입 품질을 높임.
3. **Universe**: 현재 S&P 500.
4. **Data / Timeframe**: 일봉, 주 비교 2023~2026; 장기 2010~2026 재집계.
5. **Entry Signal**: `touch_below`=RMSE×1.5 하단을 종가가 처음 통과 AND 초과 이탈폭≤10%. `pullback`=최근 120봉 피보나치 38.2~61.8%. `double_bottom/top`=지연 확정 피벗 패턴.
6. **Ranking / Selection**: A/B/C; 장기 5/10 FIFO/자연강도.
7. **Entry Method**: 다음 시가.
8. **Exit Rule**: 아래는 채널 복귀/60봉; 위는 2 ATR trail+3 ATR target/60봉.
9. **Holding Period**: 최대 60봉.
10. **Position / Capital Rules**: 공통 채널 포트폴리오 규칙.
11. **Re-entry**: 청산 후 허용; 공정비교 피라미딩 없음.
12. **Filters**: 피보나치/더블패턴.
13. **Market Regime**: 없음.
14. **Performance Metrics**: 2023~2026 최고정책: touch 21.6%/-10.6%, +pullback 11.7%/-10.1%, +double bottom 6.2%/-1.0%, 둘 다 1.6%/-0.7%; above double top 0.3%/-2.5%.
15. **Actual Test Status**: TESTED.
16. **Known Problems / Limitations**: “접촉”은 일중 실제 접촉이 아니라 RMSE×1.5 종가 전이의 보수적 대리. 패턴은 신호 수가 매우 작음.
17. **Source / Evidence**: `progress.md:1110-1147`; `fair_strategy_ranking.py:42-55`; `results/all_strategies_2010_2026_*`.

## S14-S18. imported Top5 원형

공통 규칙: 현재 S&P 500, 일봉; 다음 거래일 시가 진입; 신호일 종가에서 `stop_base = Close − max(2.5×ATR14, 2.5%×Close)`; 목표=`entry + RR×(entry−stop)`; stop과 target을 일중 High/Low로 검사하고 stop 우선; 갭 stop=`min(Open, stop)`, 갭 target=`max(Open,target)`; 최대 60봉 뒤 종가. 비용 0인 초기·공정 카탈로그와 편도 0.10%인 후속 daily-MTM 연구가 모두 존재한다.

### S14 A1

1. **Strategy Name**: A1 20일 Donchian 돌파.
2. **Strategy Idea / Hypothesis**: 20일 신고가 돌파 모멘텀.
3. **Universe**: 현재 S&P 500.
4. **Data / Timeframe**: 일봉; 2016~2026 및 2010-01-01~2026-08-10.
5. **Entry Signal**: `Close_t > max(High_{t-20:t-1})`.
6. **Ranking / Selection**: 초기 FIFO; 후속 자연강도는 전략별 계산 파일에 존재. 정확한 A1 강도식은 본 보고서가 확인한 코드 조각만으로는 UNKNOWN.
7. **Entry Method**: 다음 시가.
8. **Exit Rule**: 공통 stop, 4R target, 60봉.
9. **Holding Period**: 최대 60봉.
10. **Position / Capital Rules**: 5×20% 또는 10×10%; 별도 1% 손절위험 배분 실험.
11. **Re-entry**: 청산 후 가능; 동일티커 동시 1개.
12. **Filters**: NONE.
13. **Market Regime**: 없음.
14. **Performance Metrics**: 2023~2026 단독 CAGR 17.2%; 장기 공정 합의순위 23위.
15. **Actual Test Status**: TESTED.
16. **Known Problems / Limitations**: S3와 진입신호 동일, stop만 다름. 현재 구성종목 편향.
17. **Source / Evidence**: `backtest_top5_channel_combinations.py:16-100`; `progress.md:1170-1236`; `results/top5_a1_2010_2026_trades.parquet`.

### S15 S8

1. **Strategy Name**: S8 Larry Williams 변동성 돌파.
2. **Strategy Idea / Hypothesis**: 당일 종가가 시가에서 전일 범위의 절반 이상 상승한 강한 변동성 돌파.
3. **Universe**: 현재 S&P 500; 가격오염 확인 MNST는 2026-09 이후 연구에서 공통 제외.
4. **Data / Timeframe**: 일봉; 2010-01-01~2026-08-31, 일부 결과 2016~2026.
5. **Entry Signal**: `Close_t > Open_t + 0.5×(High_{t-1}−Low_{t-1})`, ATR14 존재.
6. **Ranking / Selection**: v1 FIFO/입력순서; v2·현행 같은 진입일 `ATR14/Close×100` 내림차순.
7. **Entry Method**: 다음 거래일 시가.
8. **Exit Rule**: 공통 stop, 4R, 60거래일. 현행 연구에서는 무교체.
9. **Holding Period**: 최대 60거래일.
10. **Position / Capital Rules**: 현행 최대 10, 각 당일 시가 NAV 10%, 복리. 비용 없는 버전과 편도 0.10% 버전 존재.
11. **Re-entry**: 자연청산 뒤 가능; 동일티커 동시 1개; 피라미딩 없음.
12. **Filters**: ATR14 존재. 현재 별도 시장필터 없음.
13. **Market Regime**: 매매조건 아님. 강세연도 의존은 사후 스트레스에서 확인.
14. **Performance Metrics**: 2016~2026 편도 0.10% 비교에서 CAGR 39.84%, MDD -48.41%; 수락거래 평균 +6.38%, 중앙 -4.93%, 승률 46.23%. 다른 엔진/기간 값도 존재하므로 이 값은 해당 비교에만 유효.
15. **Actual Test Status**: TESTED; 현재 일일 파이프라인에 사용.
16. **Known Problems / Limitations**: 큰 승자와 2020/2023/2025 기여가 큼; 현재 구성종목 편향; 데이터 조정 오류 MNST.
17. **Source / Evidence**: `progress.md:1329-1393,1629-1703,2184-2269`; `backtest_top5_channel_combinations.py:38-100`; `results/top5_s8_2010_2026_trades.parquet`.

### S16 S13

1. **Strategy Name**: S13 NR7 돌파.
2. **Strategy Idea / Hypothesis**: 최근 7일 중 가장 좁은 범위 다음 날의 상방 돌파.
3. **Universe**: 현재 S&P 500.
4. **Data / Timeframe**: 일봉 2010~2026 및 부분구간.
5. **Entry Signal**: 전일 `range_{t-1} <= min(range_{t-7:t-1})` AND `Close_t > High_{t-1}`.
6. **Ranking / Selection**: 현행 `(Close_t/High_{t-1}−1)×100` 내림차순, 하루 최대 10.
7. **Entry Method**: 다음 시가.
8. **Exit Rule**: 공통 stop, 2R, 60거래일.
9. **Holding Period**: 최대 60거래일.
10. **Position / Capital Rules**: 최대 10×10%, 독립자본.
11. **Re-entry**: 청산 후 가능; 동시 동일티커 1개.
12. **Filters**: NR7, ATR 존재.
13. **Market Regime**: 없음.
14. **Performance Metrics**: 2023~2026 단독 28.2%/-9.9%; 장기 5슬롯 FIFO 19.24%/-29.62%; 2016~2026 비용반영 비교 21.28%/-36.64%.
15. **Actual Test Status**: TESTED; 현재 사용.
16. **Known Problems / Limitations**: 하위기간 불안정(2016~20 30.0%, 2021~23 -2.3%, 2024~26 15.6%).
17. **Source / Evidence**: 같은 Top5 코드/진행기록 및 `results/top5_s13_2010_2026_trades.parquet`.

### S17 S17

1. **Strategy Name**: S17 Fibonacci 눌림목 반등.
2. **Strategy Idea / Hypothesis**: 50일 스윙 범위의 38.2~61.8% 되돌림 구간에서 양봉 반등.
3. **Universe**: 현재 S&P 500.
4. **Data / Timeframe**: 일봉 2010~2026 및 부분구간.
5. **Entry Signal**: `Low<=level382 AND Low>=level618 AND Close>Open AND Close>level618`, 여기서 level은 당일까지 포함한 rolling 50 high/low로 계산.
6. **Ranking / Selection**: FIFO 및 자연강도; 정확한 자연강도 공식은 본 코드 조각에서 UNKNOWN.
7. **Entry Method**: 다음 시가.
8. **Exit Rule**: 공통 stop, 3R, 60봉.
9. **Holding Period**: 최대 60봉.
10. **Position / Capital Rules**: 5×20%/10×10% 및 1% risk sizing 별도.
11. **Re-entry**: 청산 후 가능; 중복 동시 1개.
12. **Filters**: Fibonacci zone와 양봉.
13. **Market Regime**: 없음.
14. **Performance Metrics**: 2023~2026 단독 CAGR 17.6%; 장기 equal sizing 5슬롯 강도순 14.16%/-22.23%; 1% risk sizing 5슬롯 9.26%/-16.22%.
15. **Actual Test Status**: TESTED.
16. **Known Problems / Limitations**: rolling high/low가 당일을 포함한다. 원본 외부 `trading` 전략과 완전 동일성은 당시 재확인했다고 기록되어 있으나 외부 저장소는 이번 범위에서 재감사하지 않음.
17. **Source / Evidence**: Top5 공통 근거; `results/top5_s17_2010_2026_trades.parquet`.

### S18 S3

1. **Strategy Name**: S3 Darvas Box 돌파.
2. **Strategy Idea / Hypothesis**: 20일 박스 상단 돌파.
3. **Universe**: 현재 S&P 500.
4. **Data / Timeframe**: 일봉 2010~2026.
5. **Entry Signal**: A1과 동일한 `Close > prior20_high`.
6. **Ranking / Selection**: v1 FIFO; v2·현행 ATR% 내림차순, 하루 최대 10.
7. **Entry Method**: 다음 시가.
8. **Exit Rule**: stop=`min(common base stop, prior20_low)`; 3R; 60거래일.
9. **Holding Period**: 최대 60거래일.
10. **Position / Capital Rules**: 최대 10×10%, 복리.
11. **Re-entry**: 청산 후 가능; 동일티커 동시 1개.
12. **Filters**: prior20 high/low, ATR.
13. **Market Regime**: 없음.
14. **Performance Metrics**: 2016~2026 비용반영 CAGR 30.03%, MDD -38.77%; 수락거래 평균 +6.29%, 중앙 +2.18%, 승률 51.95%.
15. **Actual Test Status**: TESTED; 현재 사용.
16. **Known Problems / Limitations**: 진입은 A1과 같고 손절만 달라 독립 신호로 볼 때 중복 큼; S8과 동일일·동일티커 신호 61.21% 중복.
17. **Source / Evidence**: Top5 공통 근거; `progress.md:2184-2300`; `results/top5_s3_2010_2026_trades.parquet`.

## S19. Top5 × Channel AND/OR v1

1. **Strategy Name**: `channel_and_A1/S8/S13/S3/S17`, Top4 ensemble 및 OR 비교군.
2. **Strategy Idea / Hypothesis**: 돌파 전략은 RMSE above, 반등 S17은 RMSE below와 합류시키거나 OR로 기회를 확대.
3. **Universe**: 현재 S&P 500.
4. **Data / Timeframe**: 일봉, 주 실행 2023~2026; 장기 AND 2010~2026.
5. **Entry Signal**: 같은 ticker/event_date의 채널과 Top5 신호 AND. OR는 어느 하나 충족. S17만 below, 나머지 above.
6. **Ranking / Selection**: A/B/C, 후속 5/10 FIFO/자연강도.
7. **Entry Method**: 다음 시가.
8. **Exit Rule**: Top5 단독은 자체 R 목표/stop; AND는 채널 방향별 exit를 사용.
9. **Holding Period**: 최대 60봉.
10. **Position / Capital Rules**: 공통 포트폴리오 정책.
11. **Re-entry**: 청산 후 허용; 공정비교 동시 동일티커 1개.
12. **Filters**: 해당 Top5 신호.
13. **Market Regime**: 없음.
14. **Performance Metrics**: 2023~2026 AND 최고는 돌파 Top4 중 하나 CAGR 8.8%; S17 below AND 2.6%/-1.2%; 단독보다 약함. 장기 합의순위는 channel_and_S8 37위 등.
15. **Actual Test Status**: TESTED.
16. **Known Problems / Limitations**: AND는 신호 희소화, OR는 서로 다른 exit 의미를 결합하는 구현 의존성. 개별 OR 결과표는 요약 파일 확인 필요.
17. **Source / Evidence**: `progress.md:1170-1202`; `backtest_top5_channel_combinations.py:115-170`; `fair_strategy_ranking.py:56-66`.

## S20. Best5 selection portfolio v1/v2/v3

1. **Strategy Name**: Best5.
2. **Strategy Idea / Hypothesis**: 성격이 다른 상위 전략을 각각 독립 슬롯으로 운용.
3. **Universe**: 현재 S&P 500.
4. **Data / Timeframe**: 일봉, 연구 2010~2026; 대시보드는 최근 6개월을 매일 재생하지만 개별 최대보유는 60일.
5. **Entry Signal**: 구성 전략의 원신호.
6. **Ranking / Selection**: v1 합의평균순위 Best5=`RMSE2, below 일목+전환/기준, touch, S13, below 전환/기준+피보나치`. v2 최대 CAGR Best5=`S8, RMSE2, S3, S13, TKFIB`. v3 현재=`S8, RMSE2, S3, S13`; TKFIB 제거.
7. **Entry Method**: 각 전략 다음 시가.
8. **Exit Rule**: 각 구성 전략 고유 rule.
9. **Holding Period**: 최대 60일.
10. **Position / Capital Rules**: 전략별 독립 포트폴리오. v3 S8/S3/S13 10×10%, RMSE2 5×20%.
11. **Re-entry**: 전략 내부 청산 후 가능; 전략 간 같은 티커 중복은 대시보드에서 별도 표시되며 통합자본 규칙은 버전별로 다름.
12. **Filters**: 구성 전략별.
13. **Market Regime**: 없음.
14. **Performance Metrics**: 78개×4 조건 순위/CAGR 범위; 실제 수락거래 journal; daily-MTM; 기대수익/연도·종목 스트레스.
15. **Actual Test Status**: TESTED; v3 현재 사용.
16. **Known Problems / Limitations**: 이름은 Best5지만 v3는 4개. 정적 과거 매매일지는 5전략 이전 우선순위를 보존해 현행과 다름.
17. **Source / Evidence**: `progress.md:1237-1306,1557-1628,2184-2200`; `build_best5_aug28_holdings.py:11-18`; `fair_strategy_ranking.py`.

## S21. RMSE2 v1/v2/v3

1. **Strategy Name**: RMSE2 (RMSE×2.0 below 기준선).
2. **Strategy Idea / Hypothesis**: 장기 RANSAC 추세선 대비 이례적 하락 뒤 채널 복귀.
3. **Universe**: 현재 S&P 500.
4. **Data / Timeframe**: 일봉; rolling 250/refit 21; 2010~2026 및 2016~2026.
5. **Entry Signal**: S05 중 `channel=rmse,mult=2,side=below`.
6. **Ranking / Selection**: v1 `abs(dev_pct)`/FIFO 실험. v2 강도순 후 전체기간 `vol_ratio q90` 후순위(룩어헤드, 폐기). v3 같은 진입일 횡단면 `vol_ratio` 상위 10%를 후순위, 나머지는 `abs(dev_pct)` 큰 순.
7. **Entry Method**: 다음 거래일 시가.
8. **Exit Rule**: 채널 안 첫 복귀 확정 다음 시가; 최대 60봉 종가; 고정손절 없음.
9. **Holding Period**: 최대 60봉.
10. **Position / Capital Rules**: 현재 최대 5×20%, 독립자본, 복리.
11. **Re-entry**: 청산 후 허용; 동시 동일티커 1개.
12. **Filters**: v3 당일 횡단면 거래량 급증 상위 10% 후순위.
13. **Market Regime**: 후속 분석의 MA200 breadth는 사후 특징일 뿐 매매조건 아님.
14. **Performance Metrics**: v2 비인과 CAGR 24.27%, 수정 v3 22.84%, 필터 없음 강도순 17.47%, 당시 FIFO 21.61%(레거시 비교). 2016~2026 편도 0.10% daily-MTM CAGR 29.35%, MDD -38.96%, 수락거래 평균 1.37%, 중앙 1.69%, 승률 74.38%.
15. **Actual Test Status**: TESTED; v3 현재 사용.
16. **Known Problems / Limitations**: v2가 미래 거래량 분포를 참조한 룩어헤드. 현재 구성종목 편향. 종료일 data truncation을 실제 청산으로 처리한 과거 대시보드 버그는 수정됨.
17. **Source / Evidence**: `progress.md:1329-1393,1525-1556,1704-1746`; `build_best5_aug28_holdings.py:61-87`; `results/best5_regime_variants.csv`.

## S22. S8·S3 ATR replacement exploratory v1

1. **Strategy Name**: fixed/dynamic ATR replacement.
2. **Strategy Idea / Hypothesis**: 슬롯이 찼을 때 더 강한 신규 ATR% 후보로 최약 보유를 교체.
3. **Universe**: 현재 S&P 500, MNST 제외.
4. **Data / Timeframe**: 일봉; 2010-01-01~2026-08-31 및 2017-08-30~2026-08-31.
5. **Entry Signal**: S8/S3 원신호.
6. **Ranking / Selection**: 진입 당시 ATR% 고정 또는 직전 종가 ATR% 동적; 신규가 최약보다 0/10/25% 높을 때 교체.
7. **Entry Method**: 신규 후보 entry_date 시가; 교체 매도도 해당일 시가.
8. **Exit Rule**: 기존 자연청산 또는 교체청산.
9. **Holding Period**: 부모 전략 최대 60일, 교체 시 단축.
10. **Position / Capital Rules**: 최대 10×10%, daily MTM, gross와 편도 0.10% net의 동일 경로/수량.
11. **Re-entry**: 가능; 동일티커 중복 제한.
12. **Filters**: MNST 제외.
13. **Market Regime**: 없음.
14. **Performance Metrics**: 예: S8 장기 net 동적10 CAGR 42.63%/MDD -44.29% vs 무교체 32.27%/-48.41%; 그러나 후속 WF에서 우위 미유지.
15. **Actual Test Status**: TESTED, 탐색용; 최종 미채택.
16. **Known Problems / Limitations**: 전기간 최적 선택, 후보/장기가격 절대레벨 불일치 정규화 필요, datetime 단위 버그 수정 후 전량 재실행.
17. **Source / Evidence**: `progress.md:2051-2083`; `backtest_atr_rotation.py`; `results/atr_rotation_*`.

## S23. Best5 rotation + stop walk-forward v1

1. **Strategy Name**: Best5 교체·손절 전략 확장 연구.
2. **Strategy Idea / Hypothesis**: 교체 점수·문턱·gate와 여러 손절 오버레이를 과거 데이터에서 골라 다음 해 적용.
3. **Universe**: 현재 S&P 500; MNST 제외. S8/S3/S13/RMSE2/TKFIB(연구 대조군).
4. **Data / Timeframe**: 일봉 2010~2026; train 2010~2015, test 2016~2026 연도별 expanding OOS.
5. **Entry Signal**: 부모 전략 원신호.
6. **Ranking / Selection**: current/ATR/composite/dynamic 교체점수; hurdle 10/25/50%; 하루 max1/unlimited; any/loser/stale20. 각 해 이전 자료의 median-IQR penalty Calmar 점수로 정책 선택.
7. **Entry Method**: 다음 시가/후보 entry 시가.
8. **Exit Rule**: 자연청산 plus 독립 overlay: hard 5/8/12%, entry ATR 1.5/2/3, Chandelier 2/3/4 ATR, breakeven 1R/2R, 10/20일 nonpositive time, EMA20. 같은 봉 stop 우선, gap은 open.
9. **Holding Period**: 부모 최대 60일 또는 overlay로 단축.
10. **Position / Capital Rules**: S8/S3/S13 10×10%; RMSE2/TKFIB 5×20%; 전략별 독립자본; 편도 0.10%, daily MTM.
11. **Re-entry**: 부모 규칙에 따름; 교체 허용 구성 존재.
12. **Filters**: 전략별 기존 필터, MNST 제외.
13. **Market Regime**: 직접 Bull/Bear 조건 없음. 점수 특징에 가격·추세 상태 사용.
14. **Performance Metrics**: CAGR/MDD/Calmar/underwater/연도 안정성/비용민감도. OOS에서 활성 4전략 모두 새 조합이 안정적으로 기준선 우위 아님; keep_baseline.
15. **Actual Test Status**: TESTED, 최종 미채택.
16. **Known Problems / Limitations**: 357 설정 다중탐색; EMA20 일부 파산; TKFIB는 legacy only.
17. **Source / Evidence**: `progress.md:2084-2120`; `backtest_rotation_stop_walkforward.py:24-88`; `results/rotation_stop_*`.

## S24. S8 reverse design v1/v2

1. **Strategy Name**: S8 역설계·후보 유지·상태청산.
2. **Strategy Idea / Hypothesis**: 첫 도착/FIFO가 최선인지, 목표·기간·후보 유효기간·교체·상태악화 청산을 분리해 검증.
3. **Universe**: S8 현재 S&P 500 후보, MNST 제외.
4. **Data / Timeframe**: 일봉 2010~2026. 최초 train 2010~2015, OOS 2016~2026.
5. **Entry Signal**: S8 원신호.
6. **Ranking / Selection**: 후보 유효 1/3/5/10일, ATR 또는 단순점수, 교체 hurdle 0/10/25%p.
7. **Entry Method**: 다음 시가.
8. **Exit Rule**: 목표 2/3/4/5/6R × horizon 20/40/60/80/120; 상태 exit는 ATR5 -10%, ATR10 -20%, EMA20 이탈, ATR+EMA. 실제 후보는 종가 확인 후 다음 시가; 당일 종가는 `close_ideal` 참고만.
9. **Holding Period**: 20~120 중 선택.
10. **Position / Capital Rules**: 최대 10×10%, 무교체 기준선, 편도 0.10%, daily MTM. v2 OOS 폴드는 해마다 현금 100%로 재시작 후 일수익률 연결.
11. **Re-entry**: 청산 후 허용; variant별 candidate persistence/rotation.
12. **Filters**: 후보·상태 특징 ATR변화, 5/20일 수익률, MA20/50 이격, 20일 DD, volume ratio, 252일 고점거리.
13. **Market Regime**: 명시적 regime rule 없음.
14. **Performance Metrics**: v2 `wf_exit` 43.24%/-40.92%/Calmar 1.057 vs baseline 38.77%/-40.05%/0.968. `wf_selection` 43.95%/-43.16%. 상태청산·Ridge·비선형은 열세. 비용 0/0.1/0.2% 민감도.
15. **Actual Test Status**: TESTED; 목표/기간 OOS 우위는 후속 연속형에서 반전되어 현행 미채택.
16. **Known Problems / Limitations**: 최초 실행에서 시험연도 성과로 그해 설정을 고르는 누수 가능성을 발견해 폐기 후 재작성. 해마다 현금 재설정은 실전 연속보유와 다름.
17. **Source / Evidence**: `progress.md:2132-2183`; `s8_reverse_design.py`; `results/s8_reverse_*`; `reports/s8-reverse-design.html`.

## S25. S8 continuous exit walk-forward v1

1. **Strategy Name**: S8 target/horizon continuous walk-forward.
2. **Strategy Idea / Hypothesis**: 연도 경계 강제 현금화 없이 이전연도 선택 exit를 신규 진입에만 적용.
3. **Universe**: S8 후보.
4. **Data / Timeframe**: 일봉 2016~2026, 이전 연도 자료로 매년 rule 선택.
5. **Entry Signal**: S8.
6. **Ranking / Selection**: 현행 ATR% rank, 1일 validity, 무교체 유지.
7. **Entry Method**: 다음 시가.
8. **Exit Rule**: baseline 4R/60일 vs 이전연도 선택 target/horizon. 열린 포지션은 진입 당시 rule 유지.
9. **Holding Period**: 선택 rule에 따름; 연말 이월.
10. **Position / Capital Rules**: 최대 10×10%, 편도 0.10%, 자본·포지션 연속이월.
11. **Re-entry**: 청산 후 허용, rotation 없음.
12. **Filters**: 부모 S8.
13. **Market Regime**: 없음.
14. **Performance Metrics**: baseline 42.91%/-43.51%/0.986; prior-year selected 38.71%/-46.91%/0.825.
15. **Actual Test Status**: TESTED; 자동 target/horizon 변경 미채택.
16. **Known Problems / Limitations**: 2026 부분연도; 선택 후보가 앞선 탐색 grid에 의존.
17. **Source / Evidence**: `progress.md:2270-2299`; `backtest_s8_exit_continuous.py`; `results/s8_exit_continuous_*`.

## S26. S8 AI ranking overlays

1. **Strategy Name**: S8 target probability / win probability / return regression ranking.
2. **Strategy Idea / Hypothesis**: S8 후보의 신호시점 특징으로 더 좋은 거래를 순위화.
3. **Universe**: S8 후보 419,547건.
4. **Data / Timeframe**: 일봉; train 2010~2019, val 2020~2021, test 2022~2026.
5. **Entry Signal**: S8 원신호는 변경 없음.
6. **Ranking / Selection**: target 모델 P(target); win 모델 P(return>0); return 모델 예측 return. Logistic/GB 분류, Ridge/GB 회귀.
7. **Entry Method**: S8 다음 시가.
8. **Exit Rule**: S8 원래 stop/4R/60일.
9. **Holding Period**: 최대 60일.
10. **Position / Capital Rules**: test에서 cap10×10% 후보 ranking 비교.
11. **Re-entry**: S8과 동일.
12. **Filters**: 신호시점 24 특징. 결과열 제외.
13. **Market Regime**: 시장특징 포함 여부는 코드 상세 재확인 전에는 UNKNOWN; 독립 regime entry는 없음.
14. **Performance Metrics**: target model test logloss가 baseline보다 나쁨, 포트폴리오 14.64~15.47%. Win AUC 0.538, 24.04%; return R² -0.02지만 ranking 47.36%; ATR% 단독 59.77%, 50:50 51.15%. 모두 2022~2026 해당 재생.
15. **Actual Test Status**: TESTED; 모두 미배포.
16. **Known Problems / Limitations**: 첫 분류 실행은 train+val 혼입 실수 후 수정. Target label은 거래품질과 방향이 반대. 개별 예측력 약함, 다중 라벨 탐색.
17. **Source / Evidence**: `progress.md:1629-1703`; `build_s8_probability_model.py`; `build_s8_return_model.py`; `results/s8_*model*`.

## S27. S8 + S3 diversification/overlap v1/v2

1. **Strategy Name**: S8/S3 50:50, same-day dual, two strategy sleeves, one-position, S8-first filler.
2. **Strategy Idea / Hypothesis**: 높은 신호 중복이 강화 신호인지, 독립 슬리브 분산인지 검증.
3. **Universe**: 현재 S&P 500 S8/S3 후보.
4. **Data / Timeframe**: 일봉 2016-01-01~2026-08-31.
5. **Entry Signal**: 각 부모 S8/S3 신호.
6. **Ranking / Selection**: ATR% 우선. same-day dual에는 +1000 priority; S8-first variant도 +1000.
7. **Entry Method**: 다음 시가.
8. **Exit Rule**: 각 전략 고유 stop/target/horizon.
9. **Holding Period**: 최대 60일.
10. **Position / Capital Rules**: (a) 독립 NAV 50:50 매일 재조정, (b) 공동자본 최대10×10%, 같은 날 이중신호만 20%, (c) 전략별 독립 position key로 동일종목 최대20%, (d) 한 종목 한 포지션, (e) S8 우선 S3 보충. 편도 0.10%, daily MTM.
11. **Re-entry**: 청산 후 허용. v2 독립 슬리브는 동일 ticker에 S8/S3 두 포지션 동시 가능, 각 전략 내부 중복은 없음.
12. **Filters**: 부모 전략 외 없음.
13. **Market Regime**: 없음; 연도별 성과는 사후 안정성 분석.
14. **Performance Metrics**: 50:50: 42.46%/-40.93%/1.037 vs S8 45.80%/-45.94%. 공동자본 독립 슬리브 54.13%/-42.40%/1.28 vs S8 47.92%/-42.75%/1.12. 같은날 20%는 51.28%/-49.25%/1.04.
15. **Actual Test Status**: TESTED; 독립슬리브는 결과를 보고 고른 연구후보라 즉시 채택 안 함.
16. **Known Problems / Limitations**: S3 신호 61.21%가 S8과 같은 ticker/date; 결과 후 정책 선택, 별도 고정 OOS 필요.
17. **Source / Evidence**: `progress.md:2270-2331`; `analyze_s3_diversification.py`; `backtest_s8_s3_overlap.py`; `results/s3_diversification_*`, `results/s8_s3_overlap_*`.

## S28. PLANNED_ONLY 후보

1. **Strategy Name**: 아래 C 목록의 임시명들.
2. **Strategy Idea / Hypothesis**: 기존 전략과 겹치지 않는 후속 연구 아이디어.
3. **Universe**: 대체로 미국/S&P 500로 추정되나 명시되지 않은 항목은 UNKNOWN.
4. **Data / Timeframe**: 일봉 중심 제안, 실제 기간 UNKNOWN.
5. **Entry Signal**: 제안 수준. 구현 고정 규칙 없음.
6. **Ranking / Selection**: UNKNOWN.
7. **Entry Method**: UNKNOWN.
8. **Exit Rule**: UNKNOWN.
9. **Holding Period**: UNKNOWN.
10. **Position / Capital Rules**: UNKNOWN.
11. **Re-entry**: UNKNOWN.
12. **Filters**: 제안별 설명 외 UNKNOWN.
13. **Market Regime**: UNKNOWN.
14. **Performance Metrics**: NONE.
15. **Actual Test Status**: PLANNED_ONLY.
16. **Known Problems / Limitations**: 규칙 미확정; 과거 전략에 소급하면 안 됨.
17. **Source / Evidence**: `question.md:34-49`; `build_rmse2_strategy_research.py:318-486`.

---

## 부록 A. 62개 feature-combination 개별 Index

아래 62개는 모두 실제 체결 백테스트까지 실행됐다. 공통 규칙은 S12이고, 차이는 AND 필터 조합뿐이다.

| Catalog key | Side | Filters |
|---|---|---|
| combo_00 | below | RSI + 계절성 + 피보나치 |
| combo_01 | below | RSI + 전환선기준선 + 계절성 |
| combo_02 | below | 계절성 + 수평SR + 실적거리 |
| combo_03 | below | 전환선기준선 + 계절성 + 수평SR |
| combo_04 | below | RSI + 계절성 |
| combo_05 | below | RSI + 일목구름 + 계절성 |
| combo_06 | below | 계절성 + 수평SR + 피보나치 |
| combo_07 | below | 일목구름 + 계절성 + 수평SR |
| combo_08 | below | 계절성 + 수평SR |
| combo_09 | below | 계절성 + 피보나치 + 실적거리 |
| combo_10 | below | RSI + 피보나치 + 실적거리 |
| combo_11 | below | 전환선기준선 + 계절성 + 피보나치 |
| combo_12 | below | 일목구름 + 계절성 + 피보나치 |
| combo_13 | below | 계절성 + 피보나치 |
| combo_14 | below | 수평SR + 피보나치 + 실적거리 |
| combo_15 | below | RSI + 수평SR + 실적거리 |
| combo_16 | below | 전환선기준선 + 수평SR + 실적거리 |
| combo_17 | below | RSI + 전환선기준선 + 실적거리 |
| combo_18 | below | 수평SR + 실적거리 |
| combo_19 | below | 일목구름 + 수평SR + 실적거리 |
| combo_20 | below | 일목구름 + 전환선기준선 + 계절성 |
| combo_21 | below | 전환선기준선 + 계절성 + 실적거리 |
| combo_22 | below | 전환선기준선 + 계절성 |
| combo_23 | below | RSI + 실적거리 |
| combo_24 | below | RSI + 일목구름 + 실적거리 |
| combo_25 | below | 일목구름 + 계절성 |
| combo_26 | below | 일목구름 + 계절성 + 실적거리 |
| combo_27 | below | 전환선기준선 + 피보나치 + 실적거리 |
| combo_28 | below | 전환선기준선 + 수평SR + 피보나치 |
| combo_29 | below | RSI + 수평SR + 피보나치 |
| combo_30 | below | RSI + 전환선기준선 + 피보나치 |
| combo_31 | below | 일목구름 + 수평SR + 피보나치 |
| combo_32 | below | RSI + 전환선기준선 + 수평SR |
| combo_33 | below | 수평SR + 피보나치 |
| combo_34 | below | 일목구름 + 피보나치 + 실적거리 |
| combo_35 | below | 전환선기준선 + 수평SR |
| combo_36 | below | 일목구름 + 전환선기준선 + 수평SR |
| combo_37 | below | RSI + 피보나치 |
| combo_38 | below | RSI + 일목구름 + 피보나치 |
| combo_39 | below | 피보나치 + 실적거리 |
| combo_40 | below | 일목구름 + 수평SR |
| combo_41 | below | 일목구름 + 전환선기준선 + 피보나치 |
| combo_42 | below | 계절성 + 실적거리 |
| combo_43 | below | RSI + 수평SR |
| combo_44 | below | RSI + 일목구름 + 수평SR |
| combo_45 | below | 전환선기준선 + 피보나치 (당시 TKFIB) |
| combo_46 | below | 일목구름 + 피보나치 |
| combo_47 | below | RSI + 전환선기준선 |
| combo_48 | below | RSI + 일목구름 + 전환선기준선 |
| combo_49 | below | 일목구름 + 전환선기준선 + 실적거리 |
| combo_50 | below | 전환선기준선 + 실적거리 |
| combo_51 | below | RSI + 일목구름 |
| combo_52 | below | 일목구름 + 실적거리 |
| combo_53 | below | 일목구름 + 전환선기준선 |
| combo_54 | above | 계절성 + 실적거리 |
| combo_55 | above | 수평SR + 피보나치 |
| combo_56 | above | 전환선기준선 + 실적거리 |
| combo_57 | above | 일목구름 + 수평SR |
| combo_58 | above | 전환선기준선 + 수평SR |
| combo_59 | above | 전환선기준선 + 피보나치 |
| combo_60 | above | 수평SR + 실적거리 |
| combo_61 | above | 피보나치 + 실적거리 |

## 부록 B. 당시 고정된 원자조건

| Atom | Below | Above |
|---|---|---|
| RSI | RSI14 < 30 | 30 ≤ RSI14 ≤ 50 |
| 일목구름 | `price_vs_cloud=below` | `inside` |
| 전환선기준선 | `tenkan_kijun_state=bear` | `bear` |
| 계절성 | month ∈ {3,5,9} | month ∈ {6,10,11} |
| 수평SR | support distance [-229.367,-2.977] | resistance distance [4.789,95.611] |
| 피보나치 | `fib_zone=0-23.6%` | `61.8-78.6%` |
| 이중패턴 | near_double_bottom | near_double_top |
| 실적거리 | 20~60일 (`21~60일`로 설명됨) | 동일 |

중요: 이 임계값은 2016~2022 train에 맞춘 값이다. 후대의 현재 관점에서 수정하지 않았다.

---

## A. 재시험 가능한 전략

- S03, S04 — 두 방향의 실시간 Trendlines with Breaks.
- S05~S11 — 채널/볼린저 below·above와 위험관리·AND 버전.
- S12 — 62개 조합 전부. `feature_combinations_metadata.json`과 부록 A/B로 재현 가능.
- S13 — touch/pullback/double-pattern 네 변형.
- S14~S19 — A1/S8/S13/S17/S3 및 Channel AND; OR는 코드의 당시 생성 규칙을 그대로 사용해야 한다.
- S21 v3 — 현재 RMSE2.
- S22~S27 — ATR 교체, rotation/stop WF, S8 reverse/continuous WF, AI ranking, S8/S3 overlap.

## B. 정보가 부족한 전략

- S01 — 스크리너는 재현 가능하지만 Entry/Exit/자본규칙이 없어 “전략 백테스트”를 하려면 사용자가 새로 결정해야 한다.
- S02 — 의도적으로 폐기된 룩어헤드 버전이며 실제 체결 규칙이 없다.
- S14 A1·S17 S17의 “자연강도” 순위식 — 점수 parquet에는 남아 있으나 이번 감사에서 읽은 원형 코드 조각만으로 수식이 완전 복원되지 않았다. FIFO 버전은 재시험 가능.
- S19 OR 일부 — 실제 실행 사실은 확인되지만 각 OR variant의 충돌 시 exit 선택 세부는 결과/코드를 다시 좁혀 읽어야 완전 독립 구현이 가능하다.
- S20 Best5 v1/v2 — 구성은 복원됐지만 전략 간 공동자본이 아니라 독립자본 화면/스냅숏이 섞여 있어 새 환경에서 하나의 계좌로 재시험하려면 자본 합산 방식을 새로 정해야 한다.

## C. 아이디어만 있었던 전략

- **[임시명] 12-1개월 횡단면 상대모멘텀 / 섹터중립 상대강도**.
- **[임시명] SPY·섹터 ETF 요인 제거 잔차 평균회귀**.
- **[임시명] 실적 서프라이즈·애널리스트 추정치 변화 PEAD**.
- **[임시명] 가치·수익성·재무건전성 + 가격 모멘텀 장기선정**.
- **[임시명] 섹터 잔차 RMSE2** — 60/120일 회귀, 잔차 1.5/2/2.5배, OU 반감기 3~30일 후보가 문서에 제안됐지만 이 프로젝트 결과 파일에는 실제 백테스트가 없다.
- **[임시명] PCA 잔차 RMSE2** — PCA 차원 3/5/10 후보만 제안.
- **[임시명] RMSE2 + 상승 저점 추세선 합류** — 피벗/접촉 후보는 문서 제안이며 기존 `trendlines_with_breaks`·touch 실험과 동일 전략으로 소급하지 않는다.
- **[임시명] RMSE2 + 수평 피벗 지지 재진입** — 군집폭 0.5/1 ATR 후보만 제안.
- **[임시명] 변동성 예산 포트폴리오** — 목표 변동성 10/15/20% 후보만 제안.

## 최종 버전과 실패·중간 버전 구분

- 현재 사용: S15 S8 ATR% rank, S21 RMSE2 causal volume rank, S18 S3 ATR% rank, S16 S13 breakout-strength rank.
- 과거 사용 후 제거: TKFIB=`combo_45_below`; 2026-09-01 제거.
- 테스트했으나 미채택: below ATR stop, Channel/Bollinger AND 기본화, S8 AI 세 모델, ATR rotation 전기간 최적, rotation+stop WF, S8 자동 target/horizon, 상태청산, S8/S3 overlap 확대.
- 오류로 폐기/정정: Trendlines backpaint lookahead, RMSE2 전체표본 거래량 q90, S8 probability 1차 train+val 혼입, S8 reverse 첫 시험연도 선택 누수 가능 실행, 초기 청산시점 MDD를 실제 daily MDD처럼 읽는 방식.

## 핵심 근거 파일

- `progress.md`
- `question.md`
- `strategy/ml_regression_trend.py`, `strategy/trendlines_with_breaks.py`
- `events/channel.py`, `events/bollinger.py`, `events/labels.py`
- `backtest.py`, `backtest_channel_events.py`, `portfolio_backtest.py`
- `backtest_top5_channel_combinations.py`, `fair_strategy_ranking.py`
- `backtest_atr_rotation.py`, `backtest_rotation_stop_walkforward.py`, `s8_reverse_design.py`
- `results/feature_combinations_metadata.json`, `results/fair_strategy_consensus_ranking.csv`
- `reports/comprehensive_report.html`, `reports/best5-catalog-analysis.html`, `reports/s8-reverse-design.html`

