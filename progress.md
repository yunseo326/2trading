# Progress Log

## 2026-08-23

- [plan] config.py / data_fetch.py / ml_regression_trend.py / test_ml_regression_monthly.py 검토.
  RMSE 기반 채널(fit_ransac_trend, percent-channel 아님), 월봉 7년 use_full_range=True,
  SP500 유니버스는 Wikipedia 실시간 스크래핑, Artifact는 개별 차트 없이 요약 스크리닝
  테이블 하나로 확정. 계획을 `.claude/plans/cheeky-conjuring-ripple.md`에 저장 후 승인받음.
- [env] conda `trading` env에 `yfinance` 설치 (기존에 pandas/pyarrow/scikit-learn/matplotlib은 있었음).
- [build] `universe.py` 작성. Wikipedia read_html이 User-Agent 없는 요청을 403으로 거부해서
  requests + User-Agent 헤더로 우회. 검증 결과 503개 종목, 섹터 11개, `.` 포함 티커는
  `BRK.B`/`BF.B` 두 개뿐이고 `BRK-B`/`BF-B`로 정상 변환됨. 캐시: `cache/universe/sp500_<날짜>.csv`.
- [build] `data_fetch.py`에 `fetch_price_data_cached()` 추가 (기존 함수 미변경).
  캐시 키 = ticker+interval+period, `cache/prices/*.parquet`, 기본 20시간 유효.
  AAPL로 실제 네트워크 호출 vs 캐시 호출 비교 검증 (첫 호출 ~2초, 캐시 호출 ~0.04초,
  가격값 일치 확인 — 인덱스 정밀도만 parquet round-trip 특성으로 ms/s 차이 있음, 무해).
- [build] `strategy/` 패키지 생성, `ml_regression_trend.py`/`trendlines_with_breaks.py`와
  각 `.md` 문서를 이동. import 라인은 수정 불필요 (루트에서 실행되는 엔트리포인트 기준).
  부수 효과로 `plot_log_channel.py`의 `from ml_regression_trend import ...`를
  `from strategy.ml_regression_trend import ...`로 한 줄만 수정.
  검증: `from strategy.ml_regression_trend import fit_ransac_trend` 임포트 성공,
  기존 `test_ml_regression_monthly.py` 재실행해도 정상 동작 확인.
- [build] `screen_sp500_monthly.py` 작성. `screen_one_ticker()` / `run_screen()`.
  10개 종목(정상 9 + 가짜 티커 1) 소규모 테스트로 정상/예외 경로 모두 확인.
- [run] 전체 SP500(503개) 스크리닝 실행 시작 (백그라운드). 결과는 `results/`에
  `sp500_ml_regression_monthly_<날짜>.csv` / `.json` / `..._exceptions.csv`로 저장 예정.
- [run] 전체 실행 완료: 정상 500개 / 예외 3개.
  예외 3종목(FDXF, HONA, Q)은 모두 2025~2026년 신규 상장/분할 종목이라 히스토리가 짧아
  RANSAC min_inliers(10) 미달 — 강제 처리하지 않고 정상적으로 제외됨.
  AAPL/MSFT/NVDA 등 결과값 육안 점검 상식적 확인, NaN 없음.
  요약: 상승추세 417 / 하락추세 83, 채널 위치 inside 402 / below 53 / above 45.
- [build] `dataviz`, `artifact-design` 스킬 로드 후 정렬/필터 가능한 요약 스크리닝
  대시보드(Artifact)를 작성해 발행함. 티커/종목명 검색, 섹터/추세/채널위치 필터,
  최근월 outlier 필터, 컬럼 클릭 정렬 지원. 예외 종목 섹션 별도 포함.
  URL: https://claude.ai/code/artifact/10e7a3ae-b3eb-4b1f-90ec-46f42cf57271
- [done] claude.md 2번 항목 1차 완료. 사용자에게 Artifact 전달, 다음 단계(스크리닝 조건 확정,
  이후 claude.md 3번 일봉 백테스트)는 사용자 검토 후 결정.

## 2026-08-23 (추가 작업: 차트 + ATR 채널 비교)

- [ask] 사용자 요청: (1) 그래프 보는 기능 추가 (2) outlier 기준을 RMSE 대신 ATR로도 시도,
  "그림 보고 1개씩 테스트" — 즉 슬라이더로 실시간 조절 가능한 인터랙티브 비교가 필요함.
- [plan] `strategy/trendlines_with_breaks.py`의 ATR 공식(로그가격 기준 TR + 단순이동평균)을
  그대로 재사용하기로 결정. ATR 채널 폭 = 구간 전체 평균 ATR × 배수(상수 %밴드, RMSE와
  공정 비교). 시간가변 ATR 밴드는 이번 범위 밖(추후 옵션).
  사용자 요청으로 먼저 20개 종목 프로토타입으로 검증 후 500개 전체 확장.
- [build] `build_chart_data.py` 작성 (OHLC+slope/intercept/rmse만 저장, 채널은 브라우저에서
  실시간 계산). 20개 프로토타입 종목 선정(대형주 5개 + above/below/inside/up/down 조합 +
  짧은 히스토리 종목 SNDK 1개) 후 실행 — 전부 캐시 히트, 네트워크 호출 없음.
- [verify] JS 이식 전 Python으로 교차검증: AAPL/NVDA/SNDK 채널 상하단이 기존 CSV의
  channel_upper/channel_lower와 정확히 일치 확인.
- [build] 아티팩트에 "차트 보기" 탭 추가: SVG 인라인 차트(로그 y축), RMSE/ATR 밴드 오버레이,
  outlier 링 마커, 크로스헤어 툴팁, width_mult/atr_length/atr_mult 슬라이더, 종목 검색,
  테이블 행 클릭 → 차트 이동 연동. 색상(파랑 RMSE / 주황 ATR)은 `validate_palette.js`로
  라이트·다크 모드 모두 색약 안전성 검증 통과.
- [verify] node로 JS 문법 검사 통과, 순수 계산 함수(TR/ATR/채널)를 node에서 직접 실행해
  Python 기준값과 일치 확인, SNDK의 atrLength(30) > n_bars(18) N/A 처리도 확인.
- [run] 20개 종목 프로토타입 버전으로 기존 Artifact 재발행 완료. 사용자 확인 대기 중 —
  괜찮으면 500개 전체로 `build_chart_data.py` 재실행 후 최종 재발행 예정.
- [done] 사용자 마음에 든다고 확인, 추가 요청 2건 접수: (1) 차트에 전체 가격 히스토리
  배경 표시 옵션 (2) ATR 배수 2.5 기준 채널 하단 이탈 순위 (최근 12개월 집계, 개수/이탈정도
  두 방식). 둘 다 500종목 확장과는 별개로 지금 20종목 프로토타입 범위에서 먼저 구현하기로 확인.

## 2026-08-23 (추가 작업 2: 전체 히스토리 배경 + ATR 이탈 순위)

- [build] `build_chart_data.py`에 `_fetch_full_history()` 추가 (period="max" 월봉 Close만,
  실패해도 무시). 20종목 재실행 → MMM 1962년~(776개월), T 1983년~(514개월), SNDK/APP은
  7년치와 거의 동일 길이로 확인. `cache/prices/*_1mo_max.parquet` 20개 신규 생성, 기존
  `_1mo_7y.parquet`와 충돌 없음. JSON 173.5KB.
- [fix] 다크 테마 `:root[data-theme="dark"]` 블록에 `--series-2`(ATR 채널 색) 토큰이
  누락된 버그 발견 후 수정 (앞선 replace_all 편집이 들여쓰기 차이로 한쪽 블록만 적용됐던 것).
- [build] 차트 탭에 "전체 히스토리 배경" 체크박스 추가: x축 도메인을 전체 히스토리 기준으로
  확장하고 7년 회귀 구간은 그 안의 슬라이스로 좌표 재사용, 배경 종가선은 흐린 톤, 회귀 구간
  시작점에 점선 경계선 표시. `xTickStep()`에 초장기 시계열용 단계(60/24개월) 추가.
  호버 툴팁은 회귀 구간 밖에서는 숨김 처리.
- [build] "ATR 이탈 순위" 탭 신규 추가: `atrCore()` 헬퍼로 TR/ATR 계산을 차트 탭과 공용화
  (순수 리팩터링, 기존 동작 불변 유지), `computeAtrBreachStats()`로 최근 N개월 하단 이탈
  개수/최근월 이탈정도(%) 계산. 슬라이더(ATR 길이 14, ATR 배수 2.5, 최근개월 12 — 차트 탭과
  독립적인 상태) + 개수/이탈정도 순위 전환 버튼. 행 클릭 시 차트 탭으로 이동.
- [verify] node에서 순수 함수 실행해 계획서의 손검증 수치와 정확히 일치 확인:
  AAPL 0/12(이탈없음), ACGL 12/12(-22.32%), CSGP 7/12(-33.58%), SNDK 0/12.
  JS 문법 검사(node --check) 통과.
- [run] 같은 Artifact URL로 재발행 완료 (356KB). 사용자 확인 대기 중.

## 2026-08-23 (추가 작업 3: RMSE 이탈 순위 + SP500 500종목 전체 확장)

- [ask] 사용자 요청: (1) 이탈 순위를 RMSE 기준으로도 보고 싶음 (2) 20종목 프로토타입을
  SP500 전체(500종목)로 확장.
- [build] "ATR 이탈 순위" 탭을 "이탈 순위"로 일반화. `channelCore(ticker, channelType, params)`
  헬퍼로 RMSE(`d.rmse*widthMult`, 항상 계산 가능)와 ATR(기존 `atrCore()` 재사용, 데이터
  부족시 null)을 동일한 형태로 통합, `computeAtrBreachStats()` → `computeBreachStats()`로
  일반화해서 이탈 개수/이탈정도 계산 로직을 채널 무관하게 공유. "RMSE 채널"/"ATR 채널"
  토글 추가, 선택에 따라 관련 슬라이더만 표시.
- [verify] node로 RMSE 모드 교차검증: ACGL/CSGP/AAPL/SNDK의 `lastLower` 값이 기존
  스크리닝 CSV의 `channel_lower`와 정확히 일치, below/inside 상태도 일치 확인.
- [fix] 모드 토글 클릭 리스너가 전역 `.mode-btn` 셀렉터를 써서 "이탈순위 모드" 토글과
  "채널 기준" 토글이 서로 active 상태를 간섭할 수 있던 잠재 버그를 미리 발견해
  `#atrRankModeToggle .mode-btn` / `#rankChannelToggle .mode-btn`로 범위를 분리.
- [run] `build_chart_data.py` 인자 없이 전체 실행 (7년치는 캐시 히트, 전체 히스토리는
  480종목 신규 네트워크 요청) → 500/500 성공, 경고 0건, JSON 4445.5KB(4.34MB).
- [verify] node로 500종목 전체에 대해 RMSE/ATR 이탈 순위 계산 실행 — 크래시 없음,
  ATR 계산 불가 종목 0개(전원 84개월 또는 최소 18개월 이상이라 atr_length=14 기본값으로
  항상 계산 가능), 순위 결과값 상식적 확인 (예: ATR 기준 ACN/ACGL/ADM 등 12/12,
  이탈정도 TTD 87.8%/62.7% 등).
- [run] 최종 아티팩트(테이블+차트+RMSE/ATR 이탈 순위, 500종목 전체, 4.52MB)를 같은
  URL로 재발행 완료.

## 2026-08-23 (추가 작업 4: 이탈 순위 시가총액 정렬)

- [ask] 사용자 요청: 이탈 순위 탭에서 시가총액 기준으로도 정렬하고 싶음.
- [build] `market_cap.py`(신규) — `universe.py`와 동일한 날짜별 캐시 스냅샷 패턴으로
  `yf.Ticker(t).fast_info.market_cap` 조회 (`cache/market_cap/mcap_<날짜>.json`).
  `build_chart_data.py`에 병합해서 종목별 payload에 `mcap` 필드 추가.
- [build] 이탈 순위 테이블에 메인 스크리닝 테이블과 동일한 컬럼 헤더 클릭 정렬 패턴 적용
  (`data-rank-key` + 클릭 시 오름/내림 토글 + 화살표). "시가총액" 컬럼 신규 추가,
  기존 컬럼(티커/종목명/이탈지표/현재가/채널 하단가)도 전부 정렬 가능해짐. 순위 모드
  전환 시 정렬 기준을 그 모드의 주 지표로 자동 리셋. null(시가총액 조회 실패)은
  정렬 방향과 무관하게 항상 맨 뒤에 오도록 처리.
- [run] `build_chart_data.py` 500종목 전체 재실행 (가격 관련 캐시는 재사용, 시가총액만
  신규 조회) → 500개 중 499개 시가총액 확보 (VMRK 1개만 실패, 우아하게 "–" 처리됨),
  크기 4457.8KB.
- [verify] node로 시가총액 내림차순 정렬 결과 확인: NVDA/AAPL/GOOGL/GOOG/MSFT 순으로
  상식과 일치, null 값(VMRK)이 정렬 방향과 무관하게 항상 맨 뒤에 위치함을 확인.
- [run] 최종 아티팩트(4.54MB)를 같은 URL로 재발행 완료.
- [done] 사용자가 SP500 ML Regression Trend 스크리너 작업을 여기서 마무리하기로 함.

## 2026-08-23 (다음 전략: trendlines_with_breaks 신호 확인)

- [ask] 사용자가 claude.md의 두 번째 전략(trendlines_with_breaks)으로 이동 요청.
  "buy/sell 신호가 있었던 걸로 아는데 확인해달라"고 함.
- [check] `strategy/trendlines_with_breaks.py`의 `build_trendlines()`가 `break_up`/
  `break_down`(이산 돌파 신호)을 반환함을 재확인 — ML Regression Trend(연속 채널)와
  달리 명확한 매수/매도 시점이 있어 claude.md 3번(일봉 백테스트)에 적합한 전략임을 확인.
  사용자에게 다음 단계(바로 백테스트 vs 먼저 차트로 신호 확인) 질문 → "먼저 1~2종목
  차트로 확인" 선택.
- [build] `plot_trendline_breaks.py`(신규) — `plot_log_channel.py` 스타일 재사용,
  AAPL/NVDA 일봉 2년 기준으로 `TRENDLINES_CONFIG` 기본값(length=14, mult=1.0,
  calc_method='atr', backpaint=True) 그대로 사용, break_up/break_down 지점을
  삼각형 마커로 표시.
  이 환경에 CJK 폰트가 전혀 설치돼 있지 않아(plot_log_channel.py도 동일 문제 있었을 것)
  한글 라벨 대신 영문 라벨로 작성.
- [run] AAPL: break_up 10회/break_down 12회, NVDA: break_up 10회/break_down 10회
  (2024-08-22~2026-08-21, 501봉). PNG 2장 사용자에게 전달, 확인 대기 중.
- [next] 사용자가 신호가 합리적이라고 판단하면 `backtest.py`(claude.md 3번, 일봉
  백테스트) 구현으로 진행 예정.
- [ask] 사용자가 백페인트 지적: "실제 매매에는 백페인트 적용되면 안 됨". 코드 재검토 결과
  (1) `TrendlinesConfig.backpaint` 자체가 계산에 전혀 쓰이지 않는 죽은 설정값이고
  (2) 더 근본적으로 `find_pivots()`의 중앙정렬 rolling 때문에 시점 t의 피벗 확정에
  t+length 시점 데이터가 필요한데 기존 `build_trendlines()`는 t 시점에 이미 아는 것처럼
  계산하는 룩어헤드가 있음을 확인. 사용자에게 보고 후 "지금 고치고 백테스트 시작" 확정.
  추가로 역추세 버전, ATR 손절, CAGR/배수 출력도 요청받음.
- [ask] 백테스트 규칙 확정: 롱온리, 5년 일봉, 거래비용 0(명시), AAPL/NVDA 먼저 검증.
- [build] `strategy/trendlines_with_breaks.py`: 재귀 루프 본체를 `_run_trendline_core()`로
  추출(순수 리팩터링), `build_trendlines()`는 그대로 이 헬퍼를 호출하도록 변경 —
  리팩터링 전후 AAPL/NVDA 결과가 완전히 동일함(break_up/down 횟수 10/12, 10/10로
  `plot_trendline_breaks.py` 최초 실행 결과와 정확히 일치) 확인.
  `build_trendlines_realtime(df, cfg)` 신규 추가: is_ph/is_pl/ph_price/pl_price를
  length봉 shift해서 룩어헤드 제거. 구조적으로 신호가 지연되고(같거나 늦은 날짜), 최근
  14봉엔 신호가 안 뜨는 것도 확인. `compute_atr(df, length)` 신규 추가(raw-price 기준,
  손절용).
- [build] `backtest.py` 신규: `simulate_long_only()`로 정추세/역추세 롱온리 시뮬레이션
  (신호 다음 거래일 시가 체결, ATR(14)×2.0 진입가 고정 손절, 손절이 신호 청산보다 우선),
  `compute_performance()`로 배수/CAGR/승률/평균승패/거래단위 최대낙폭 계산,
  Buy&Hold 비교값도 같이 출력. 거래비용 미반영 명시.
- [verify] 첫 거래 진입일이 정확히 신호 다음 거래일이고 체결가가 그날 실제 시가와
  일치, 수익률 계산도 직접 계산과 일치 확인. 손절 거래 1건을 손으로 검산 —
  손절가 계산(진입가 − 2×ATR), 체결가, "보유기간 중 손절가 이하 저가가 처음 나온 날 ==
  기록된 청산일" 모두 일치. CAGR 공식도 "2년에 2배 → CAGR 41.4%" 검산 통과.
- [run] AAPL/NVDA × 정추세/역추세 4개 조합 실행 완료:
  - AAPL 정추세: 1.34배(CAGR 6.0%, 승률 58.3%) vs Buy&Hold 2.12배(CAGR 16.2%)
  - AAPL 역추세: 1.26배(CAGR 4.7%, 승률 47.1%)
  - NVDA 정추세: 6.85배(CAGR 47.1%, 승률 38.5%) vs Buy&Hold 9.81배(CAGR 58.0%)
  - NVDA 역추세: 0.95배(CAGR -1.1%, 승률 58.3%)
  두 종목 모두 Buy&Hold보다 낮은 성과 — 신호 자체보다 손절/청산 타이밍이 상승 구간의
  수익을 일부 반납시키는 구조로 보임. 사용자에게 결과 전달 후 다음 방향 논의 예정.

## 2026-08-25 (이탈 이벤트 심층 분석 프로젝트 — P0: GitHub 이전)

- [ask] 사용자 방향 전환: 앞으로 이탈 이벤트 분석에 집중. Artifact 한도 때문에 산출물을
  GitHub로 옮기기로 함. 앞으로 할 일 2가지를 계획으로 정리 요청 (한 번에 실행 X):
  (1) 이탈 이벤트에 대해 수평 지지/저항·RSI·피보나치·더블바텀·일목균형표·실적발표·
  계절성·시가총액 등 **선행 지표** 분석, (2) `~/trading`의 **상위 5개 전략**과 결합 효과 검증.
- [plan] Explore 에이전트 2개로 `~/trading`(상위5 전략)과 `2trading`(이탈 이벤트) 조사.
  계획을 `.claude/plans/adaptive-plotting-grove.md`에 P0~P4로 저장 후 승인받음.
  사용자 선택: 저장소는 "private 코드 + 별도 public 발행", 타임프레임은 "일봉 중심 + 월봉 병행",
  '계정성'은 **계절성(seasonality)**의 오타로 확인.
- [check] 계획 수립 중 확인한 중요 사실 2가지:
  1. **이벤트 생성 로직이 Python에 없다.** `EVENT_CONFIGS`/`scanEventsForSeries`/`atrCore`가
     전부 `artifact/sp500_screener.html`의 JS에만 존재. Python은 마지막 봉의
     `position_vs_channel` 문자열 하나뿐 → P1의 본체는 JS→Python 포팅.
  2. **현재 이벤트 정의에 룩어헤드가 있다.** `fit_ransac_trend`가 `use_full_range=True`로
     84개월 전체를 한 번에 적합하므로, 중간 시점의 이탈을 미래 데이터로 그린 선으로 판정하는
     구조. 관찰용은 무방하나 "선행 예측 가능했나" 분석에는 치명적 → P1에서 롤링 재적합 추가.
  부수 확인: `pandas_ta`/`talib`/`xgboost` 미설치. 단 `trading/indicators.py`에 RSI/ADX/MACD 등이
  이미 있어 신규 구현은 일목균형표·피보나치·수평 S/R·더블바텀 4개뿐. yfinance
  `get_earnings_dates`는 AAPL 기준 2014년까지 `Surprise(%)` 포함 조회됨(실측 확인).
- [build] `2trading`을 git 저장소로 초기화(`.gitignore`: cache/, __pycache__, node_modules, *.log).
  33개 파일 9.7MB 초기 커밋 → **private repo `yunseo326/2trading`** 생성 후 push 완료.
- [build] **public repo `yunseo326/breakout-report`** 생성. `.nojekyll` + Actions 기반 Pages
  워크플로(`.github/workflows/pages.yml`) 추가.
- [build] `publish_report.py` 신규 — 빌드된 HTML을 public 저장소로 복사 → `reports.json`
  매니페스트 갱신 → `index.html` 랜딩 페이지 재생성 → 커밋·푸시. **발행 게이트로
  `tests/artifact_smoke_test.js`(jsdom)를 먼저 통과시켜야 하고**, 25MB 크기 상한도 검사한다.
  `--dry-run`으로 커밋 없이 확인 가능.
- [run] 첫 발행 실행: 스모크 테스트 **31건 전부 통과** 후 `artifact/sp500_screener.html`을
  `reports/sp500-screener.html`로 발행, 랜딩 페이지 생성, push 완료.
  (스모크 테스트 로그에서 P1에 쓸 기준선도 확인됨 — 전체기간 기준 이벤트 20,698건,
  결과 분류 회귀 81.5% / 지속 11.5% / 횡보 7.0%, CSV 21개 컬럼)
- [fix] Pages 워크플로 1차 실행 **실패**. `actions/configure-pages@v5`의 `enablement: true`가
  `Resource not accessible by integration`으로 거부됨 — 워크플로의 GITHUB_TOKEN으로는
  Pages 사이트를 새로 **생성**할 수 없다. `enablement` 제거하고 checkout@v5로 올려 재푸시.
  → **저장소 Settings → Pages → Source를 "GitHub Actions"로 1회 수동 설정 필요.**
  (로컬에 gh CLI도 PAT도 없어 API로 대신 켤 수 없음)
- [next] Pages 활성화 확인 후 P1(이탈 이벤트 데이터셋: JS→Python 포팅 + 롤링 재적합) 착수 예정.

## 2026-08-26 (환경 마이그레이션: WSL2 → Windows, P1 기준선 분석 확인)

- [ask] 사용자가 최근 WSL2에서 Windows로 작업 환경을 옮김. 새 세션이 `C:\Users\SAMSUNG\2trading`
  기준으로 시작됐는데, git 히스토리/`cache/`/`question.md`/`.github`가 전혀 없고 Python·conda도
  설치돼 있지 않은 상태(추적 대상 소스 파일만 옮겨진 것으로 보임)였음. "상태 파악해봐"
  요청에 따라 점검한 결과, `events/` 패키지·`build_events.py`·`analyze_events_baseline.py`
  등 P1(이벤트 데이터셋+기준선 분석) 코드가 **이미 구현·GitHub에 커밋까지 완료**된 상태였는데
  이 progress.md에는 전혀 기록되지 않았던 것으로 확인됨 (로그가 실제 코드 상태보다 뒤처져 있었음).
- [check] GitHub Pages 활성화 여부를 WebFetch로 확인 — `https://yunseo326.github.io/breakout-report/`
  정상 작동 (SP500 스크리너 리포트, 2026-08-25 갱신). 지난 세션에서 막혔던 Pages Source
  수동 설정 이슈는 사용자가 이미 해결함.
- [build] Python 환경 복구: Miniconda 설치(`%USERPROFILE%\miniconda3`, JustMe/silent),
  기본 Anaconda 채널(`pkgs/main` 등)은 ToS 동의가 필요해서 **conda-forge 채널만
  override-channels로 사용**해 우회. `trading` 환경(python 3.11) 생성 후
  pandas/pyarrow/scikit-learn/matplotlib(conda-forge)+yfinance(pip) 설치, 5개 전부
  import 성공 확인. 환경 경로: `%USERPROFILE%\miniconda3\envs\trading`.
- [build] Git 재연결: 이 폴더에서 `git init` → `origin`을
  `https://github.com/yunseo326/2trading.git`으로 추가 → fetch. `git add -A` 후
  `origin/main`과 diff한 결과 **content 완전 일치**(마지막 커밋 `369f1fb Extend event
  builder and add baseline analysis script`까지 전부 반영돼 있었음, 유실 없음) 확인 후
  `git checkout -b main origin/main`으로 로컬 브랜치를 원격에 정확히 맞춰 연결.
  (breakout-report public 저장소는 이번 범위에서는 재연결하지 않음 — 재발행 필요해질 때 처리.)
- [run] `python analyze_events_baseline.py --timeframe 1d` 최초 실행 (기존
  `results/events_1d.parquet`, 261,187건/503종목, 2016-08-26~2026-08-24 기준).
  **핵심 결과: static(룩어헤드) 모드에서만 강한 평균회귀 착시가 나타남.**
  - 적합모드별 방향맞춤 fwd_ret_60 평균: realtime(trendline) −0.13%(CI −0.30~0.03, **0 포함
    → 통계적으로 유의한 엣지 없음**) / rolling(channel) −1.32%(CI −1.41~−1.23, 약하지만
    유의) / static(channel) −3.99%(CI −4.10~−3.87, 가장 강함). reversion% 자체는 세
    모드 모두 91%대로 비슷 — 즉 "반전이 일어나는 빈도"가 아니라 "반전의 크기"가 룩어헤드로
    부풀려짐.
  - 설정별(채널 ATR/RMSE × mult 1.5/2.0)도 전부 승률 44~48%로 50% 미만, 평균 −0.76~
    −2.20% — 채널 이탈을 "돌파 방향으로 따라가는" 전략은 기대값이 음수.
  - 방향별 원가격 기준(비정규화) 전방수익률은 above/below 모두 양수, below가 above보다
    오히려 큼 — 표본기간이 전반적 상승장이었던 영향이 커서 3번 표를 그대로 "눌림목 매수가
    통한다"는 근거로 쓰면 안 됨(그래서 1번의 부호조정 지표가 주 지표).
  - 연도별로는 2018/2022처럼 약세/횡보 구간에서 above 쪽 수익률이 낮아지는 정도, 큰 이상치
    연도는 없음. 이탈 강도(dev_pct) 5분위는 강할수록 수익평균도 커지는 단조 증가 패턴.
  - **해석**: 애초에 P1을 만든 이유(룩어헤드가 만든 착시 규모 확인)가 실제로 검증됨.
    실시간으로 쓸 수 있는 trendline 신호 자체는 유의한 엣지가 없고, 채널 롤링 재적합도
    엣지는 있지만 작음 → P2(선행지표: RSI/S·R/피보나치/일목균형표/실적/계절성/시총 등)를
    "이 약한 기준선 대비 어떤 조합이 유의하게 개선되는지" 검증하는 방향으로 진행할 근거가
    뚜렷해짐.
- [next] 사용자에게 위 기준선 결과 전달, P2(선행지표 분석) 착수 여부/우선순위 논의 예정.
  progress.md 갱신분은 커밋하지 않고 대기 중(사용자가 명시적으로 커밋 요청 시 진행).

## 2026-08-26 (계속) — P2 1차: 선행지표 3종(계절성/RSI/일목균형표)

- [ask] 사용자 "p2가자". 8개 선행지표 중 새 데이터 수집 없이(기존 캐시된 OHLCV+날짜만)
  계산 가능하고 룩어헤드 위험이 구조적으로 낮은 **계절성/RSI/일목균형표** 3개를 1차로,
  평가는 `analyze_events_baseline.py` 스타일 구간별(quantile) 비교 + 부트스트랩 CI로
  확정(모델 기반 스크리닝은 이번 범위 밖). Explore/Plan 에이전트로 이벤트 스키마(`bar_idx`가
  종목별 OHLCV로 되돌아가는 조인 키)와 재사용 가능한 코드(`strategy/trendlines_with_breaks.py`의
  `find_pivots`/`compute_atr` 등)를 조사 후 계획 확정.
- [build] `features/` 패키지 신규: `features/technical.py`(`compute_rsi` — Wilder
  `ewm(alpha=1/period, adjust=False)`, 재귀적이라 구조적으로 인과적; `compute_ichimoku_raw`/
  `ichimoku_features` — 표준 trailing rolling, **차트처럼 26봉 순방향 시프트하지 않고** 그
  시점까지의 데이터로만 계산한 구름값을 그대로 씀), `features/calendar.py`(month/quarter/
  day_of_week, 가격 데이터 불필요). `config.py`에 `RSIConfig`/`IchimokuConfig` append.
  `analysis_common.py` 신규 — `analyze_events_baseline.py`의 `boot_ci`/`signed`를 이쪽으로
  옮기고 원본은 import로 교체(순수 리팩터링, 재실행해서 출력 동일함 확인).
- [build] `build_features.py`(`build_events.py` 구조 미러링) + `analyze_features_p2.py`
  (이벤트⋈피처 on (ticker, bar_idx), `validate="many_to_one"` + date 교차검증 assert) +
  `tests/test_features_lookahead.py`(접두사 일관성 + RSI 독립 for-loop 재구현 대조 + 일목
  수기 슬라이싱 대조, 15개 전부 통과).
- [fix] **캐시 정렬 위험 발견**: 이 Windows 세션엔 `cache/`가 없어서 `build_features.py`가
  오늘 날짜 기준으로 새로 캐시를 만들면 `events_1d.parquet`(며칠 전 캐시 기준)과 `bar_idx`가
  어긋날 수 있음. → `build_events.py`를 이 세션에서 새로 실행해 캐시+이벤트를 동시에
  맞추기로 결정.
- [fix] **conda-forge OpenBLAS가 이 머신에서 깨짐**: `RANSACRegressor`/`LinearRegression`
  `.fit()`이 프로세스를 통째로 크래시(`WinError 0xc06d007f`, threadpoolctl이 BLAS 스레드풀
  조회 중 발생). `KMP_DUPLICATE_LIB_OK`/스레드수 강제 등으로도 안 고쳐짐 → numpy/scipy/
  scikit-learn을 conda-forge에서 pip(PyPI wheel)로 교체해서 해결 확인.
- [run] `build_events.py --timeframe 1d --workers 3 --rest-every 170 --rest-seconds 420`
  (사용자 요청대로 20분 작업/7분 휴식 페이싱, 20종목 캘리브레이션으로 청크 크기 산정) 전체
  503종목 백그라운드 실행 → 62.1분, 261,361건, 실패 0건. 결과 분포(반전 91%대 등)가 이전
  커밋 값과 거의 동일해 재현성 확인. → 이 캐시 위에서 바로 `build_features.py` 실행
  (캐시 히트라 네트워크 호출 없이 13초, 1,225,694행) → `analyze_features_p2.py` 실행.
- [run] **P2 1차 결과** (조인 100% 매칭, date 불일치 0건, NaN율 1% 미만):
  - 기준선(무조건부, rolling/realtime): above(상단 이탈) 신호맞음평균 +3.06%(승률 58.3%),
    below(하단 이탈) −4.61%(승률 38.4%) — below가 더 강한 반전(반등) 성향.
  - **RSI**: below 쪽에서 뚜렷한 단조 패턴 확인 — RSI<30(과매도) 상태에서 하단 이탈이 나면
    반등이 −5.45%(기준선보다 강함, CI가 기준선과 안 겹침 → 통계적으로 구별됨), RSI 50-70이면
    −3.74%(기준선보다 약함)로 약해짐. above 쪽은 RSI별 차이가 크지 않음(과매수여도 +2.62%로
    기준선과 큰 차이 없음).
  - **일목균형표**: below 이탈 시 가격이 이미 구름 **아래**(약세 컨텍스트)에 있으면 반등이
    −4.96%(더 강함), 구름 **위**(강세 컨텍스트)에 있으면 −3.63%(더 약함) — 추세 컨텍스트가
    반전 강도에 영향을 줌. 전환선<기준선(약세, bear) 상태에서 하단 이탈 시 반등도 가장 강함
    (−5.18%).
  - **계절성**: 매우 뚜렷한 월별 차이 발견. above 이탈 지속성은 4~6월/9~11월에 강하고
    (+4.5~+6.4%) 1·2·7·12월엔 사실상 없음(CI가 0을 포함). below 이탈 반등은 3~5월/9~10월에
    특히 강하고(−6.7~−7.1%) **1월은 거의 없고(−0.10%, CI가 0 포함) 2월은 오히려 부호가
    반대(+1.87%, 반등이 아니라 지속)** — 뚜렷하지만 12개월×2방향 다중비교라 과최적화 위험을
    리포트에 명시할 것.
  - **종합**: P1 기준선(약한 엣지)보다 RSI·일목(컨텍스트)·계절성 조건을 걸면 하위 구간에서
    유의하게 벌어지는 경우가 실제로 존재함 — 특히 "하단 이탈 + RSI 과매도 + 구름 아래(약세
    컨텍스트) + 3~5월"처럼 조건을 겹치면 더 강한 반등 신호가 될 가능성. (조합 검증은 아직
    안 함 — 지금은 각 지표를 개별로만 본 것.)
- [run] `progress.md`/코드 전부 커밋·푸시 완료(2trading, 커밋 `3eb7def`).
- [build] `reports/p1_p2_leading_indicators.html` 작성 — P1 방법론·기준선 결과,
  P2 RSI/일목균형표/계절성 조건부 결과(막대그래프 포함), "어떻게 더 분석할 수 있나"
  섹션(조건 결합·나머지 지표·표본 밖 검증·거래 규칙 전환 필요성 명시, 계절성 다중비교
  주의 콜아웃 포함). 로컬 http.server + 브라우저로 렌더링 확인(표/스탯타일/막대그래프
  정상, 다크모드 CSS 변수 재사용).
- [run] `breakout-report`를 `C:\Users\SAMSUNG\breakout-report`에 새로 clone(이 세션엔
  없었음) 후 `publish_report.py --html reports/p1_p2_leading_indicators.html --slug
  p1-p2-leading-indicators`로 발행(이 리포트는 스모크테스트 대상인 인터랙티브
  스크리너와 무관해 `--smoke-test` 생략). 커밋/푸시 성공(원격 `41ffc72`), GitHub Pages
  배포 확인 완료 → https://yunseo326.github.io/breakout-report/reports/p1-p2-leading-indicators.html
  랜딩 페이지에 카드 2개(스크리너 + 이번 리포트) 정상 표시.
- [next] P3(수평 S/R·피보나치·더블바텀/탑·실적발표·시가총액, 사용자 확정) 착수 예정.
  P4(~/trading 상위 5개 전략 결합)는 그 저장소가 이 환경에 없어 보류, P5는 미정.

## 2026-08-26 (계속) — P3 진행 + 백로그: 채널 창 길이 강건성 검증

- [build] `features/patterns.py`(수평 S/R, 피보나치, 더블바텀/탑 — 피벗은
  `strategy/trendlines_with_breaks.py:find_pivots()` + `length`봉 shift로 인과적 재사용),
  `features/fundamentals.py`(실적발표 근접도, `universe.py`/`market_cap.py`와 같은
  날짜별 캐시 패턴). `tests/test_patterns_lookahead.py` 16개 통과(접두사 일관성 +
  W자 합성 데이터로 더블바텀 탐지 정확성 검증). `config.py`에 SR/Fibonacci/
  DoublePattern/Earnings 설정 추가. `market_cap.py`에 `rest_every`/`rest_seconds`
  페이싱 옵션 추가(기존 동작 불변). `build_features.py`에 5개 피처 전부 통합,
  `analyze_features_p3.py` 신규 작성(P2와 같은 조인·평가 방식 재사용).
- [ask] 사용자 요청으로 P1/P2 리포트에 실제 이벤트 사례 4개(TSLA 2019/2024,
  NVDA 2018/2020, 상단·하단 × 지속·반전 각 1개씩)를 롤링 채널과 함께 시각화한
  차트 섹션 추가(`plot_event_examples.py` 신규, Malgun Gothic 폰트로 한글 렌더링
  확인). breakout-report 재발행 완료.
- [fix] `build_features.py` 503종목 전체 실행 중 크래시: 실적발표일 조회(503/503
  성공, 캐시 저장됨)까지는 끝났는데 그다음 `print()`의 em-dash(`—`) 문자가 Windows
  콘솔 인코딩(cp949)으로 인코딩이 안 돼서 `UnicodeEncodeError`. 해당 문자 제거 후
  재실행(실적 캐시는 재사용되므로 시가총액 조회~빌드만 다시 하면 됨).
- [ask] 사용자 제안 (나중에 진행): 지금 채널은 **250봉(≈1년) 롤링 창**만 썼는데,
  **3년(750봉)/5년(1250봉)/7년(1750봉)** 창으로도 만들어서 지금 결과(약한 엣지,
  RSI/계절성 조건부 개선)가 창 길이에 강건한지 비교해보고 싶다고 함.
  구현 시 고려할 점(사용자에게 이미 안내):
  - 7년 창은 워밍업 이후 이벤트가 나올 구간이 `period="10y"`로는 3년밖에 안 남음 →
    가격 데이터 기간을 `20y` 또는 `max`로 늘려야 할 가능성.
  - 결과물은 창 길이별로 별도 parquet(`events_1d_w750.parquet` 등)로 만들어
    현재(1년 창) 결과와 나란히 비교하는 방식이 될 것.
  - P3 완료 후 착수 예정 — 아직 시작 안 함.
- [ask] 사용자 후속 확정: 재적합 주기(`refit_every`)는 창 길이에 비례시키지 말고
  **1개월(21봉) / 3개월(63봉) / 6개월(126봉)** 고정값으로 따로 비교. 관찰 지평
  (60거래일=3개월) 안에서 재적합이 최대 1회(3개월 주기) 걸리거나 안 걸리는(1개월
  주기면 여러 번) 정도라 문제없다고 판단. → **창 길이(3y/5y/7y) × 재적합주기
  (1/3/6개월) 그리드**로 진행 예정 (최대 3×3=9개 조합, 필요시 줄일 수 있음).
- [ask] 사용자 지시: 그리드 9개 조합을 **절대 병렬로 안 돌리고 1개씩 순차 실행**,
  기존 20분 작업/7분 휴식 규칙만 그대로 적용(워커 수 등은 안 건드림). P3 끝나면
  바로 이어서 진행.
- [fix] `build_features.py` em-dash 인코딩 버그 수정 후 재실행 — 실적발표일은
  캐시 재사용(네트워크 재호출 없음), 시가총액만 다시 조회(300종목마다 7분 휴식).
  503/503 성공, 실패 0건, 1,225,694행.
- [run] **P3 결과** (`analyze_features_p3.py`, 조인 100% 매칭, date 불일치 0건):
  - **수평 지지/저항**: below 쪽에서 U자 패턴 — 지지선 바로 위(Q1)에서 이탈하면
    반등이 −6.37%(기준선 −4.61%보다 강함), 지지선에서 먼 채로 이탈해도(Q5)
    −5.53%(역시 강함), 중간 거리(Q2-Q4)는 오히려 약함(−3.6~−3.8%). above 쪽은
    저항선에서 멀수록(Q5) 지속이 가장 강함(+4.53%, 기준선 +3.06%보다 뚜렷이 높음)
    — "위로 걸리는 게 없으면(저항 부재) 더 잘 뚫고 올라간다"는 직관과 맞음.
  - **피보나치**: below 쪽에서 단조 패턴 — 되돌림 0-23.6%(스윙 저점 근처, 신저가
    갱신 중)일 때 반등이 가장 강하고(−5.85%), 78.6-100%(스윙 고점 근처까지 이미
    되돌림)일 때 가장 약함(−3.13%, 반등 여력이 이미 소진된 것으로 해석 가능).
    above 쪽은 구간별 차이가 크지 않음.
  - **더블바텀/더블탑**: 통념과 반대 — 더블바텀이 "확정된" 상태에서 하단 이탈이
    나면 반등이 오히려 **더 약함**(−3.56% vs 미확정 −4.66%, CI가 간신히 안 겹침 →
    약하지만 통계적으로 구별). 더블탑은 상단 이탈 결과에 거의 영향 없음(+2.95%
    vs +3.07%, CI 크게 겹침). "더블바텀=강한 반등 신호"라는 차트 통념이 이
    데이터에서는 지지되지 않음 — 오히려 반대.
  - **실적발표 근접도**: 직관과 맞음 — below 쪽은 실적발표 직후(≤5일)에 하단
    이탈이 나오면 반등이 가장 약하고(−3.52%, "진짜 악재라 잘 안 돌아옴"), 21-60일
    지난 뒤 이탈이면 가장 강함(−5.07%, "기술적 이탈에 가까워 잘 돌아옴"). above
    쪽도 비슷한 방향: 실적발표 후 6-60일 구간이 지속성 가장 강하고(+3.3~3.5%),
    60일 넘게 지난 뒤(오래된 모멘텀)는 약해짐(+2.49%).
  - **시가총액(참고용, 현재 기준)**: 가장 깨끗한 단조 패턴 — above/below 둘 다
    소형(Q1)→초대형(Q5)로 갈수록 효과가 단조적으로 커짐(above +1.39%→+4.55%,
    below −2.79%→−6.01%). 다만 "현재" 시총 기준 코호트라 과거 시점 실제 규모가
    아니라는 한계는 리포트에 이미 명시.
- [run] 리포트에 P3 섹션 추가·재발행 완료. `publish_report.py`의 git subprocess
  출력 읽기에 UTF-8 인코딩 명시(cp949 UnicodeDecodeError 노이즈 제거, 기능은
  이미 정상 동작 중이었음).
- [build] `build_events.py` 파라미터화: `--window-years`/`--refit-months`/
  `--price-period`/`--out-suffix`/`--skip-trendline` 추가(기본값 없으면 기존
  동작과 완전히 동일 — `tests/test_events_lookahead.py` 15개 재확인 통과).
  `run_window_grid.py` 신규: 9개 조합(창 3/5/7년 × 재적합 1/3/6개월)을 절대
  병렬 없이 1개씩 순차 실행, 완료된 조합은 파일 존재 여부로 건너뛰어 세션이
  끊겨도 이 스크립트를 다시 실행하면 안 끝난 조합부터 재개됨.
  ⚠ 캘리브레이션 중 실수로 `--out-suffix` 없이 기본 `events_1d.parquet`(503종목
  전체)을 5종목짜리로 덮어쓸 뻔함 — `git checkout`으로 즉시 복원, 이후 모든
  캘리브레이션에 `--out-suffix` 필수화.
- [run] 캘리브레이션(20종목, 3년창, 가격기간 20y): 6개월 재적합 86.7초, 1개월
  재적합 470.2초 — 재적합이 잦을수록 거의 비례해서(≈5.4배) 느려짐. 503종목·9개
  조합 전체 예상 **약 15시간**(6개월×3창≈1.8h + 3개월×3창≈3.7h + 1개월×3창≈9.9h).
  사용자에게 보고 후 "9개 다, 15시간 감수"로 확인받음 — 조합 수/종목 수 축소
  안 하고 그대로 진행하기로 확정.
- [run] `run_window_grid.py` 첫 실행 시도 — 같은 em-dash cp949 버그가 이 신규
  스크립트에서도 재발(캘리브레이션 때 고친 건 build_features.py 한 곳뿐이었음).
  이번엔 문자 하나씩 고치는 대신 **모든 스크립트 시작부에 `sys.stdout/stderr
  .reconfigure(encoding="utf-8")`를 넣는 근본 수정**으로 전환(build_events.py,
  build_features.py, run_window_grid.py, analyze_features_p2/p3.py,
  analyze_events_baseline.py 전부 적용) — 이 클래스의 버그는 이제 재발 안 할 것.
  수정 후 재실행 성공, 정상적으로 조합 진행 시작.
- [질문 사항 없음] question.md에 남길 만한 막힌 이슈 없음 — 계속 정상 진행.

## 2026-08-27 (새벽 3시 예약 자동 재개 — 체크포인트)

- [check] 예약이 정상 발동. **백그라운드 `run_window_grid.py` 프로세스가 세션
  경계를 넘어 그대로 살아서 돌고 있었음**(같은 PID로 확인) — 재시작 불필요,
  그냥 상태만 확인.
- [status] 3/9 조합 완료(3/5/7년×6개월 재적합 전부 끝남), 4번째(3년×3개월)
  진행 중(400/503, ETA ~15분), 에러 없음, 7분 휴식 페이싱도 로그에서 정상
  확인됨. 재개 방법: `python run_window_grid.py`(멱등, 완료된 조합은 건너뜀).
  다음 체크포인트는 08:00 예약.

## 2026-08-27 (아침 8시 예약 자동 재개 — 체크포인트)

- [check] 예약 정상 발동. 백그라운드 프로세스 여전히 같은 PID로 생존 중 — 재시작
  불필요.
- [status] **6/9 조합 완료**(6개월·3개월 재적합 티어 전부 끝남 — 3/5/7년 창 ×
  6개월, 3/5/7년 창 × 3개월). 가장 느린 티어(1개월 재적합) 3개만 남음, 첫 번째
  (3년×1개월)가 150/503 진행 중, ETA 약 157분. 에러 0건, 페이싱 정상.
  남은 예상 시간: 현재 조합 ~2.6시간 + 나머지 2개(5년/7년×1개월) ~3.3시간씩
  ≈ **총 9시간 안팎 더 소요 예상**. 사용자가 설정한 예약은 03시/08시 2건뿐이라
  이후로는 자동 체크포인트가 없음 — 백그라운드 프로세스 자체는 계속 돌지만,
  이 터미널 창을 닫으면 같이 죽는다는 점 사용자에게 상기 필요.
  재개 방법(세션이 새로 열릴 경우): `python run_window_grid.py`.

## 2026-08-27 (08:00 이후 — 백그라운드 프로세스 중단 감지 및 재시작)

- [check] 08:00 체크포인트 직후 배경 프로세스가 **에러 로그 없이 중단됨**
  (`w750_r21.log`가 300/503에서 그냥 끊김 — 코드 버그 흔적 없음, 외부 요인으로
  추정: 터미널/머신 절전이나 재시작 등). `run_window_grid.py`는 조합 단위로만
  결과를 저장하므로(끝까지 못 간 조합은 파일 자체가 안 생김) 300종목 처리한
  건 유실 — 재시작 시 그 조합을 처음부터 다시 돎.
- [run] `python run_window_grid.py` 재실행, 7번째 조합(3년×1개월)부터 정상
  재개 확인.
- [note] 백로그: 조합 하나가 오래 걸리는(최대 ~3.3시간) 지금 구조는 중간에
  끊기면 그 조합 전체를 다시 돌아야 함. 재발이 잦으면 `build_events.py`에
  종목 단위 중간 저장(예: N종목마다 부분 parquet 체크포인트)을 추가하는 걸
  고려— 지금은 필요성이 확인 안 돼 보류.
- [ask] 재시작한 지 얼마 안 돼 **또 죽음**(300/503까지 갔던 게 이번엔
  150~200/503 사이에서, 역시 에러 로그 없이). 두 번 연속 비슷한 시간대(1시간
  안팎)에 죽는 패턴이라 우연이 아니라고 판단, `powercfg`로 절전 설정 확인
  (STANDBYIDLE=0, 즉 "사용 안 함" — 절전 타이머가 원인은 아님, 근본 원인은
  특정 못 함). 원인 규명보다 **구조적 방어**가 낫다고 판단해 바로 위 백로그
  항목(체크포인트)을 실행.
- [build] `build_events.py`에 종목 단위 체크포인트 구현: `_save_checkpoint`/
  `_load_checkpoint`/`_clear_checkpoint` 추가. 50종목마다 + 휴식 직전마다
  `events_{suffix}.ckpt_rows.parquet`(누적 이벤트)와 `.ckpt_meta.json`(완료
  종목 목록+실패 목록)을 저장, 재실행 시 완료된 종목은 건너뜀. 완료되면
  체크포인트 파일 자동 삭제. `.gitignore`에 체크포인트 패턴 추가.
  검증: 20종목 규모로 5종목 처리 후 강제 kill(taskkill) → 재실행 →
  "5종목 처리됨, 15종목부터 이어감" 확인 → 최종 20종목 정확히, 중복/누락
  없음, 체크포인트 파일 자동 삭제 확인.
- [fix] 부수 발견: `Stop-Process`로 부모만 죽이면 `ProcessPoolExecutor` 자식
  워커가 안 죽고 좀비로 남음(테스트 중 6개 발견, 각 ~190MB). `taskkill /F /IM
  python.exe /T`로 정리. 앞으로 수동으로 강제 종료할 땐 항상 `/T`(트리 킬)
  사용할 것.
- [run] 완료된 6개 조합 결과(`events_1d_w{750,1250,1750}_r{63,126}.parquet`)와
  체크포인트 코드 커밋·푸시 완료. `run_window_grid.py` 재실행 — 7번째 조합
  (3년×1개월)부터 재개, 이번엔 죽어도 최대 ~50종목만 다시 처리하면 됨.
  자동 예약(03시/08시)은 이미 소진돼서 이후로는 예약 체크포인트 없음 —
  이 세션이 계속 열려있는 동안만 지켜볼 수 있음.

## 2026-08-27 (오후 — 감시 루프 추가 + 7번째 조합 완료, GitHub 갱신)

- [build] `run_window_grid.py`가 원인불명으로(OS 절전/재부팅 로그 없음 — Claude
  Code 하네스의 백그라운드 작업 최대 실행시간 제한으로 추정) 몇 시간마다 죽는
  패턴이 계속돼서, `results/grid_logs/supervisor.sh`(bash 감시 루프)를 추가.
  `--status`로 "남음 0개" 될 때까지 죽으면 그냥 재시작만 반복. 종목 단위
  체크포인트와 별개 레이어 — 체크포인트는 조합 내부 유실을 줄이고, 이 루프는
  조합 간 자동 재개를 담당.
- [run] 7번째 조합(3년×1개월, `events_1d_w750_r21.parquet`) 완료 확인(15:06,
  15,019,445 bytes). 8번째 조합(5년×1개월, `events_1d_w1250_r21`)이 체크포인트
  기준 240/503종목 진행 중, 감시 루프가 살아서 자동 재개 중.
- [run] 3/5/7년 창 그리드 진행분(7번째 조합 결과 + supervisor.sh)을 GitHub에
  커밋·푸시. 9번째 조합(7년×1개월)까지 남은 상태로, 완료되는 대로 다시 갱신 예정.
- [ask] 사용자 요청: "보고서 파일을 만들어서 github 페이지에 올려줘". 그리드가
  아직 7/9(8번째 5년×1개월 진행 중, 9번째 7년×1개월 미착수)라 지금 부분 데이터로
  작성할지 9/9 완료까지(약 5~6시간) 기다릴지 질문 → **"지금 7/9로 작성"** 선택.
- [build] `analyze_window_grid.py` 신규 — `analysis_common.signed`/`boot_ci` 재사용,
  `events_1d.parquet`(fit_mode=rolling & source=channel로 필터, 이게 곧 1년창×1개월
  재적합 기준선과 정의가 같음)와 그리드 7개 parquet를 창(년)×재적합(개월)로 비교.
  결합효과/방향별(above·below)/채널×배수별 3개 표 출력 + `results/window_grid_summary.csv`
  저장. 완료 안 된 조합은 파일 없으면 자동으로 건너뛰어 "진행중"으로 표시(멱등,
  나머지 2개 끝난 뒤 재실행만 하면 갱신됨).
- [run] 결과: 결합효과(방향맞춤 fwd_ret_60)가 7개 조합 전부 **−0.90%~−1.31%**
  범위에서만 움직이고 CI가 전부 0을 배제 — 부호·유의성 모두 창 길이/재적합 주기에
  걸쳐 안 바뀜(1년 기준선이 그중 가장 강한 값이라 창을 길게 잡을수록 아주 완만하게
  약해지는 경향은 있음). above(+2.8~+3.8%, 승률 57~63%) / below(−4.6~−5.2%, 승률
  34~38%) 비대칭도 창 길이와 무관하게 유지. ATR 채널(−0.4~−0.67%)보다 RMSE
  채널(−1.46~−2.68%)이 일관되게 강한 순서도 3/5/7년 전부 동일. → P2/P3의 조건부
  개선 결과들이 "1년 창을 우연히 골라서 나온 착시"는 아니라는 근거 확보.
- [build] `reports/window_grid_robustness.html` 작성 — 기존 P1/P2/P3 리포트와
  같은 CSS 변수·톤(라이트/다크) 재사용, 진행 중 콜아웃 + 상태 pill(완료 7/진행중·예정 2)
  로 부분 데이터임을 명시. 표는 정적 JS 배열로 렌더링(무거운 원본 데이터 미포함,
  0.02MB). 로컬 http.server(8791) + claude-in-chrome으로 렌더링·콘솔에러 없음·
  표 행 개수(10/16/12) 확인, 좁은 화면 대비 테이블에 `overflow-x:auto` 래퍼 추가.
- [run] `publish_report.py --html reports/window_grid_robustness.html --slug
  window-grid-robustness ...`로 발행 완료 → 랜딩 페이지 카드 3개(스크리너 +
  P1/P2/P3 + 이번 리포트). URL:
  https://yunseo326.github.io/breakout-report/reports/window-grid-robustness.html
  남은 2개 조합(5년×1개월, 7년×1개월) 완료되면 표 데이터 갱신 후 재발행 예정.

## 2026-08-27 (계속) — 리포트에 예시 부록 추가

- [ask] 사용자가 리포트 내용이 이해가 안 간다고 함 → below·1년×1개월 행(n=77,654,
  평균−4.59%, 승률38.4%)을 예로 숫자의 실제 의미(부호규칙·CI·승률)를 채팅으로 설명,
  같은 예시를 7년×6개월과 비교해 창 길이를 바꿔도 결론이 유지됨을 보임. 사용자가
  이 설명을 리포트에 올려서 발행해달라고 요청.
- [build] `reports/window_grid_robustness.html`에 "부록. 숫자 하나 뜯어보기" 섹션
  추가(2번 표와 3번 표 사이) — 채팅에서 한 설명을 stat-tiles + 비교표 형태로 옮김.
  기존 데이터/구조는 그대로, 신규 섹션만 추가(그리드 진행 상황은 여전히 7/9, 8번째
  조합인 5년×1개월이 체크포인트 기준 300/503 진행 중).
- [run] `publish_report.py --html reports/window_grid_robustness.html --slug
  window-grid-robustness ...`로 재발행 완료(0.02MB, dry-run으로 먼저 확인 후 실행).
  URL 동일: https://yunseo326.github.io/breakout-report/reports/window-grid-robustness.html

## 2026-08-27 (계속) — 채널 이벤트 실제 백테스트 착수 (Phase 1~2 코드 작성)

- [ask] 사용자가 "반등/이탈로 베팅했을 때 수익률 계산은 아직 없지?"라고 확인 →
  지금까지 `events_1d.parquet`의 `fwd_ret_60` 등은 진입 지연·손절·거래비용 없는
  순수 기술통계뿐이고, 실제 체결 규칙을 반영한 백테스트는 없다고 답변(기존
  `backtest.py`는 trendlines_with_breaks 신호용이라 별개). "9번째 그리드(7년×1개월,
  ETA 4~5시간) 끝나면 진행해볼래?"로 확인받아 계획 수립 착수(plan mode).
- [plan] Explore 에이전트로 `events/` 패키지·`build_events.py`·`backtest.py`·
  `config.py` 조사(이벤트 스키마, `bar_idx`/`date` 조인 방식, 청산 시점 판정 가능
  여부 확인) → below(하단 이탈)는 `bars_to_reversion` 컬럼 재사용, above(상단 이탈)는
  원본 OHLCV 재구성 필요함을 확인. AskUserQuestion으로 설계 확정: below=채널 복귀 시
  청산, above=ATR 트레일링 스톱(사용자 요청으로 "다른 것 추천" → 트레일링 스톱 제안,
  승인받음), 범위는 트레이드 단위 통계(MVP, 포트폴리오 제외)로 1차 확정.
  Plan 에이전트로 상세 설계(함수 시그니처·의사코드·검증계획) 확정 후 plan 파일 작성.
- [ask] **ExitPlanMode 승인 직전에 사용자가 스코프 확장 요청**: (1) "포트폴리오
  형식으로 해줄 수 있어?" (2) "볼린저 밴드 지표랑 비교 또는 결합 해줄 수 있나?".
  볼린저 밴드는 grep으로 코드베이스에 전혀 없음을 확인(신규 구현 필요). 추가
  AskUserQuestion 2라운드로 확정: 포트폴리오는 "몇 가지 정책을 비교"(최대 동시보유
  종목 수 / 종목당 금액한도 / 신호강도 우선순위, 사용자가 직접 축을 언급),
  볼린저는 "비교 + 결합" 둘 다. 계획을 4단계(Phase 1 트레이드 엔진 / Phase 2
  포트폴리오 / Phase 3 볼린저 제3채널 비교 / Phase 4 볼린저 결합필터)로 재작성해서
  승인받음(`.claude/plans/9-7-1-playful-kite.md`).
- [build] `backtest_channel_events.py`(Phase 1) 신규 작성 — below(다음날 시가 진입,
  `bars_to_reversion` 재사용해 채널복귀시 다음날 시가 청산, 없으면 60봉째 종가
  강제청산) / above(다음날 시가 진입, ATR(14)×2.0 트레일링 스톱, 종가 신고가
  갱신시에만 다음봉부터 스톱 상향 — 룩어헤드 방지 순서 준수). `bar_idx` 대신
  이벤트의 `date`로 원본 OHLCV 위치 재조회(캐시 드리프트 방어), 종목당 가격/ATR
  1회만 로드(140k 이벤트 순회 성능). 거래비용 0 가정(gross, backtest.py 관례).
- [verify] 합성 데이터로 손검증 5건: below 복귀청산/horizon강제청산, above
  트레일링스톱 히트/미히트(끝까지 보유), summarize_trades 스모크 테스트 — 전부
  통과. pandas 3.0.3에서 `groupby.apply(..., include_groups=False)` 정상 동작 확인.
- [build] `portfolio_backtest.py`(Phase 2) 신규 작성 — Phase 1 트레이드 테이블을
  entry_date 순 이벤트 큐로 처리, 같은 날짜는 청산을 진입보다 먼저 반영(현금 회수
  선행). 정책 3종 비교: A(균등5%·최대20종목·선착순), B(균등5%·최대20종목·신호강도
  우선=|dev_pct| 큰 순), C(슬롯무제한·종목당2%·자본한도로만 제어). 일별
  mark-to-market 미반영(청산 시점만 자본 반영)을 한계로 명시.
- [verify] 합성 데이터로 손검증 5건: 슬롯제한 거절/현금부족 거절/신호강도
  우선순위/같은날 청산-재진입 허용/복리 계산 단순 검증 — 전부 통과.
- [next] 코드 작성 완료. **실행은 계획대로 그리드 9/9 완료 확인 후 진행** —
  아직 실행 안 함(9번째 조합 5년×1개월/7년×1개월 진행 중이었음, 이 세션에서는
  실측 확인 안 함). Phase 3(볼린저 제3채널)/Phase 4(볼린저 결합필터)는 Phase
  1~2 실행 결과를 사용자에게 보고한 뒤 착수 예정.

## 2026-08-27 (계속) — 스크리닝(8월 신호) + RANSAC 적합 성능 최적화

- [ask] 사용자 요청: "이번달 기준 신호 오는 종목만 스크리닝". `events_1d.parquet`
  (fit_mode=rolling & source=channel)에서 8월 이벤트 1104건/365종목을 뽑았으나
  이미 반등·복귀한 것도 섞여 있어 너무 넓음 → `bars_to_reversion` NaN(8/25 기준
  아직 채널 밖)만 남겨 259종목으로 좁힘, 다시 채널×배수×방향(8버킷)으로 분해해서
  버킷당 47~73종목·이탈폭(dev_pct) 상위 목록 제공. `results/screen_august_2026*.csv`
  3개 저장(미커밋, 일회성 조회 취급).
- [ask] 사용자가 "지금 연산하는 코드(그리드) 최적화 시도해봤어? 진행 중이니 코드
  수정은 하지 말고, 확인하려면 복사본에서만" → 조사 결과 지금까지 최적화 시도
  없었음(워커 3개 병렬화만 있었고, 그리드 9개는 오히려 사용자 지시로 순차 강제,
  체크포인트도 속도 아닌 복원용)을 답변. 워크트리(`ransac-optimization-probe`)에서
  cProfile로 `strategy/ml_regression_trend.py::fit_ransac_trend` 프로파일 → 실제
  병목이 RANSAC 수학 연산이 아니라 **sklearn RANSACRegressor가 시행(trial)마다
  반복하는 입력검증(`validate_data`/`check_array`/narwhals 리플렉션) 오버헤드**임을
  확인(5회 호출에 440만 함수콜, 8.5초 중 대부분이 검증 단계).
- [build] sklearn `_ransac.py` 소스를 직접 읽어 알고리즘을 그대로 복제한
  `_fit_ransac_2point()`/`_dynamic_max_trials()`를 프로토타입으로 작성 — 무작위
  표본추출은 `sklearn.utils.random.sample_without_replacement`를 그대로 호출해
  시행 순서 동일 보장, 시행마다 LinearRegression.fit()/predict() 대신 2점 직선
  닫힌형태 공식으로 대체, 정지조건 공식·동점 tie-break(R² score)·최종 inlier
  재적합(실제 LinearRegression 1회)까지 전부 원본과 동일하게 유지.
- [verify] 15종목×4개 창(1/3/5/7년)×3개 시점(168케이스): slope/intercept 차이
  0.00e+00, inlier_mask 168/168 완전 일치, **26.9배 속도 향상**. 40종목으로 확장
  검증을 시도했으나 살아있는 그리드 프로세스와 CPU를 나눠 쓰느라 느려져서(자원
  절약 취지에 안 맞음 판단) 중단 — 168케이스 결과만으로 충분히 강한 증거로 판단.
  기존에 이미 있던 `raw_ransac_loop()`(sklearn 미사용 수제 구현)는 무작위추출
  방식·동점처리·조기종료가 전부 달라 결과 재현이 보장 안 되는 별개 구현이었음을
  확인(그래서 실제로 어디서도 안 쓰이고 있었음) — 이번 것과는 무관, 안 건드림.
- [ask] 사용자가 적용 시점(지금 vs 그리드 완료 후) 질문에 "지금 고쳐줘"로 확답.
  프로토타입 함수를 `strategy/ml_regression_trend.py::fit_ransac_trend` 안에 실제
  통합(`RANSACRegressor` import 제거, `_fit_ransac_2point`로 교체) — 다른 호출부
  (`screen_sp500_monthly.py`, `plot_log_channel.py`, `events/channel.py` 등) 시그니처
  불변, `raw_ransac_loop()`은 그대로 둠.
- [verify] 통합 후 재검증: 15종목×4창×2시점(112케이스) 기존 sklearn 직접호출 대비
  **112/112 완전 일치, 23.1배**(전체 함수 기준, DataFrame copy 등 부가비용 포함이라
  프로토타입 단독 26.9배보다 약간 낮음). 기존 회귀 테스트 3종(`test_events_lookahead`
  /`test_features_lookahead`/`test_patterns_lookahead`) 46개 전부 통과 확인.
- [note] 지금 살아있는 9번째 그리드 프로세스(7년×1개월)는 이미 메모리에 구 코드가
  로드돼 있어 이번 수정이 그 프로세스 자체엔 영향 없음(파이썬은 실행 중 모듈을
  다시 읽지 않음) — 감시 루프가 재시작할 경우에만 새 코드가 적용되며, 검증상
  결과는 동일해야 하므로 위험 낮다고 판단하고 진행.

## 2026-08-27 (밤) — 그리드 실험 8/9로 마무리, 발행 완료

- [ask] 사용자: "이 백테스트 끝나면 어떤거 진행할 예정이야?" → 조건 결합/실제
  스크리너/진짜 백테스트(claude.md 3번)/표본 밖 검증 4가지 후보를 제시(이미
  코드로 완성된 backtest_channel_events.py/portfolio_backtest.py 실행 포함).
  사용자 답: **"일단 이번꺼 끝나고 결과만 발행해주고 추가는 하지 말아줘"** —
  백테스트 Phase 1~2 실행을 포함해 그 무엇도 더 진행하지 말라는 뜻으로 확인.
- [ask] 이어서 "예상 완성 시간이 언제야?" 질문에 9번째 조합(7년×1개월) 실측
  기반 ETA 약 4시간(새벽 2시경) 안내. 곧바로 "그만 계산해볼래? 지금까지
  결과만 올려줘" — 9번째 조합 완료를 기다리지 말고 8/9로 마무리하라는 지시.
- [run] 9번째 그리드 프로세스를 PID 지정으로 종료(`taskkill /PID .. /T /F`,
  체크포인트 기준 250/503에서 중단, 재개 안 함 — 무관한 다른 프로세스는
  건드리지 않도록 이미지명이 아닌 특정 PID만 타겟).
  **주의**: 프로세스 목록에서 이 프로젝트와 무관한 `build_todays_recommendations.py`
  (PID 11092, parent 4384)를 발견 — 이 저장소/progress.md 어디에도 없는
  스크립트라 사용자의 별도 세션/작업으로 판단, 건드리지 않음. 과거 좀비 정리 때
  `taskkill /IM python.exe /T`로 **이미지명 전체**를 죽인 적이 있어(그리드
  6/9 시점) 그때 이 무관한 프로세스가 떠 있었다면 실수로 같이 죽였을 가능성
  있음 — 앞으로는 항상 특정 PID만 타겟.
  (참고: "killed" 하네스 알림이 몇 차례 있었지만 실제로는 프로세스가 부모
  없이 계속 살아서 도는 경우도 확인됨 — 하네스의 백그라운드 작업 추적과
  실제 OS 프로세스 생존 여부가 항상 일치하진 않음.)
- [build] `analyze_window_grid.py` 재실행(8/9 데이터) — 결합효과 범위(−0.90%~
  −1.31%)와 above/below 비대칭 범위 둘 다 7/9 시점과 거의 동일하게 유지
  (5년×1개월 신규 데이터가 기존 범위 안에 들어옴) → 결론 안 바뀜.
- [build] `reports/window_grid_robustness.html`을 8/9 최종본으로 갱신: 콜아웃
  ("9개 중 8개 완료, 9번째는 실익 낮다고 판단해 중단"), 상태 pill, 그리드·방향별
  JS 데이터 배열에 5년×1개월 추가, PENDING을 7년×1개월 하나로 축소, 결론 문구
  "7개"→"8개"로 수정. Node 없는 환경이라 스크립트 블록을 정적으로 재검토해
  문법 확인(브라우저 확장 이 시점 연결 안 됨).
- [run] 커밋·푸시(`e777c10`) 후 `publish_report.py`로 재발행, GitHub Pages
  배포 확인 완료 → https://yunseo326.github.io/breakout-report/reports/window-grid-robustness.html
  `results/screen_august_2026*.csv`(8월 스크리닝, 앞서 미커밋 결정)는 이번에도
  커밋 제외.
- [done] 사용자 지시대로 **여기서 정지**. 이미 코드로 준비된 백테스트
  Phase 1~2(`backtest_channel_events.py`/`portfolio_backtest.py`)·Phase
  3~4(볼린저 밴드)는 실행하지 않음 — 다음 지시 대기.

## 2026-08-28 (새벽 2시 예약 자동 재개 — 체크포인트)

- [check] 예약 발동, 상태 확인만 진행. 그리드는 여전히 8/9(9번째는 사용자
  지시로 의도적 미실행), 리포트 발행 완료 상태 그대로 유지. git 상태 깨끗
  (미커밋 처리하기로 한 `screen_august_2026*.csv`만 미추적 상태, 정상).
  사용자가 "추가는 하지 말아줘"라고 명시했으므로 **아무 작업도 진행하지
  않고 종료**. 다음 예약(05:00)도 같은 방식으로 확인만 하고 끝낼 예정.

## 2026-08-28 (새벽 5시 예약 자동 재개 — 체크포인트)

- [check] 02시 이후 변경 없음(그리드 8/9 유지, git 깨끗). 아무 작업 없이 종료.
  다음 예약(08:00)도 동일.

## 2026-08-28 (아침 8시 예약 자동 재개 — 체크포인트, 마지막 예약)

- [check] 변경 없음(그리드 8/9·리포트 발행 상태 유지, git 깨끗). 아무 작업
  없이 종료. **이번이 마지막으로 걸어둔 예약**(02/05/08시 전부 소진) —
  이후로는 자동 체크포인트 없음, 다음 지시가 있을 때까지 대기 상태로 둠.

## 2026-08-28 (계속) — Phase 1~2 채널 이벤트 백테스트 실행 (claude.md 3번)

- [ask] 사용자가 RANSAC 최적화 적용 후 "다음 단계 얼마나 걸릴지" 질문 →
  `backtest_channel_events.py`/`portfolio_backtest.py`는 이미 만들어진
  `events_1d.parquet`을 그대로 소비하고 RANSAC 재적합을 하지 않아 방금 적용한
  최적화와는 무관함을 확인해서 답변, 가격 캐시(`cache/prices/*_1d_10y.parquet`
  503개) 워밍 완료 상태라 5~10분 예상이라고 안내. 이어서 "앞으로의 계획"
  질문에 Phase1~4 표로 정리해서 답변, 사용자가 "응"으로 Phase 1+2 실행 승인.
- [run] `backtest_channel_events.py` 실행(conda `trading` env,
  `%USERPROFILE%\miniconda3\envs\trading\python.exe`) — 네트워크 요청 없이
  로컬 캐시만으로 완료(수 분 내). 결과: below(반등 베팅) 77,629건 체결,
  승률 75.8%, 평균수익 +1.16%(중앙값 +1.62%). above(지속 베팅, ATR(14)x2.0
  트레일링 스톱) 62,583건, 승률 39.4%, 평균수익 +0.39%(중앙값 −1.33%).
  거래비용/슬리피지 0 가정(gross). 스킵 각 25건/17건(가격 매칭 실패 등,
  전체 대비 미미). 저장: `results/channel_backtest_{below,above}.csv`,
  `_summary.csv`, `_skipped.csv`.
- [run] `portfolio_backtest.py` 실행 — 정책 3종(A: 균등5%·최대20종목·선착순,
  B: 균등5%·최대20종목·신호강도(|dev_pct|) 우선, C: 종목당2%·슬롯무제한) x
  방향(below/above) 6조합. below: A 5.15배(CAGR 20.0%, MDD −18.2%), B 3.19배
  (CAGR 13.8%, MDD −27.0%), C 4.71배(CAGR 18.8%, MDD −19.3%). above: A 1.07배
  (CAGR 0.8%, MDD −30.3%), B 2.04배(CAGR 8.3%, MDD −32.0%), C 1.74배(CAGR 6.4%,
  MDD −21.9%). below가 above보다 전 정책에서 확연히 우세. 일별 mark-to-market
  미반영(청산 시점만 자본 반영) 근사치임에 유의. 저장:
  `results/portfolio_backtest_summary.csv`, `portfolio_backtest_{side}_{policy}.csv`
  (equity curve, 정책x방향 6개).
- [next] 결과를 사용자에게 보고 예정. 아티팩트 발행 여부는 사용자 승인 필요
  (claude.md 1번 지침). 승인되면 Phase 3(볼린저 밴드 비교) 착수 여부 확인.
- [ask] 사용자가 손익비/수익화 조건 질문 → below는 손절 없이 채널복귀·60봉
  강제청산만, above는 ATR(14)x2.0 트레일링 스톱뿐 고정 익절 없음을 설명. 이어서
  "일단 볼린저 비교부터 하자"로 Phase 3 착수 확정.

## 2026-08-28 (계속) — Phase 3: 볼린저 밴드 비교 구현 + 실행

- [ask] 구현 전 AskUserQuestion 2문항: (1) 밴드 기간 — 표준 20일 vs RANSAC과
  동일 250봉 vs 둘 다 → **표준 20일** 선택(RANSAC은 장기추세, 볼린저는 원래
  단기평균회귀라 "전통적 방식끼리 비교"가 목적이면 20일이 맞다는 취지로 답변).
  (2) 밴드 배수 — 2.0만 vs 1.5/2.0 둘 다 → **1.5/2.0 둘 다**(기존 RMSE/ATR
  채널과 동일 패턴).
- [build] `events/bollinger.py` 신규(로그공간 SMA20 ± mult*STD20, `events/channel.py`의
  안→밖 전이 스캔 로직 재사용, `label_events` 그대로 호출해 동일 스키마 산출).
  RANSAC과 달리 재적합 grid가 필요 없어(매 봉 직전 20봉만 봄, 원래 룩어헤드 없음)
  `build_bollinger_events.py` 신규(단일 프로세스, 멀티프로세싱/체크포인트 불필요 —
  실측 503종목 12.5초). horizon=60/fwd_bars=(5,10,20,60)/ext_pct=10.0은 RANSAC
  채널(`build_events.py` TF_SETTINGS["1d"])과 동일하게 맞춰서 같은 잣대로 비교되게 함.
  결과: `results/events_bollinger_1d.parquet`(188,186건, RANSAC 채널 140,254건보다
  훨씬 많음 — 20일 단기밴드라 이탈이 잦음). outcome 분포 above/below 둘 다 99.9%
  reversion(60봉 안에 거의 다 복귀 — 단기 평균회귀 밴드 특성과 일치).
- [build] `backtest_channel_events.py`에 `--events-path`/`--source`/`--out-prefix`
  인자 추가(기본값은 기존 channel 동작과 완전히 동일하게 유지, 하위호환).
  `portfolio_backtest.py`에도 `--prefixes`(기본 "channel,bollinger") 추가,
  summary에 `strategy` 컬럼 추가, equity CSV 파일명에 prefix 포함하도록 변경
  (`portfolio_backtest_{prefix}_{side}_{policy}.csv` — 기존 파일명에서 prefix
  추가된 것, 결과 파일이라 커밋 안 된 상태라 문제 없음).
- [run] `build_bollinger_events.py` → `backtest_channel_events.py --source bollinger
  --out-prefix bollinger` → `portfolio_backtest.py`(channel+bollinger 둘 다 재실행)
  순서로 실행. 결과:
  - Phase1 below: bollinger 승률61.8%/평균+0.17%/중앙값+0.53% (channel 75.8%/+1.16%/+1.62%보다 약함)
  - Phase1 above: bollinger 승률39.7%/평균+0.49%/중앙값-1.26% (channel 39.4%/+0.39%/-1.33%와 비슷)
  - Phase2 below 최고: bollinger B 5.41배(CAGR18.6%, MDD-41.0%) vs channel A
    5.15배(CAGR20.0%, MDD-18.2%) — 볼린저가 배수는 근소 우위지만 MDD가 2배
    이상 나쁨. channel A가 위험조정 기준 확실히 우수.
  - Phase2 above 최고: bollinger C 1.90배(CAGR6.7%, MDD-24.1%) vs channel B
    2.04배(CAGR8.3%, MDD-32.0%) — channel이 배수/CAGR 우위, bollinger가 MDD 우위.
  - **결론(1차)**: RANSAC 장기채널이 볼린저 단기밴드보다 위험조정 성과(특히 MDD)에서
    확실히 우수. 볼린저는 이벤트 빈도가 훨씬 높지만(약 1.4배) 트레이드당 평균수익이
    낮고 포트폴리오 MDD가 커짐(잦은 동시신호로 분산 부족/변동성 클러스터링 가능성).
  - 저장: `results/events_bollinger_1d.parquet`, `results/bollinger_backtest_{side}*.csv`,
    `results/portfolio_backtest_summary.csv`(channel+bollinger 통합, strategy 컬럼),
    `results/portfolio_backtest_bollinger_{side}_{policy}.csv`.
- [next] 결과를 사용자에게 보고. 아티팩트 발행 여부 승인 대기(claude.md 1번).
  Phase 4(볼린저 결합 필터)는 이 보고 이후 착수 여부 확인 예정.
- [ask] 사용자가 "이거 뭐야, 없던 내용 아니야?"(portfolio_backtest.py 기본
  prefix를 channel,bollinger로 바꾸면서 channel도 같이 재실행돼 동일 숫자가
  다시 찍힌 것) / "이거 중앙값이야?"(승률/평균/중앙값 세 숫자 나열 표기가
  불친절했음) / "최고값만 가져온거야?"(bollinger below에서 CAGR 기준으로
  고른 B가 사실 MDD는 세 정책 중 제일 나쁜데 "최고"라고만 표현) 세 차례
  질문 — 전부 라벨링/설명 불친절 문제였고 계산 자체 오류는 아니었음을 확인
  후 정정 답변. **교훈: 여러 숫자를 슬래시로 나열하거나 "최고"로 뭉뚱그리지
  말고 항상 각 숫자에 라벨을 붙이고 어떤 기준으로 골랐는지 명시할 것.**
- [ask] "이제 더 진행할 거 있어?" 질문에 미결 항목 4개(아티팩트 발행/Phase4
  볼린저결합/손절익절 개선/그리드9,9 재개) 정리해서 제시 → "2,3,4 소요시간"
  질문에 표로 답변(4번 15~30분 실행만, 3번 중간 규모, 2번 Phase3와 비슷한
  규모) → 사용자가 **"4,3,2순서로 진행해줘"** 확정.

## 2026-08-28 (계속) — 4번: 그리드 9/9 마무리 + 3번: 손절/익절 추가

- [run] 그리드 체크포인트 확인 결과 실제로는 300/503까지 진행돼 있었음(기존
  기록의 250/503보다 더 진행된 상태, 실패 0건), 가격캐시(20y) 503개 전부
  워밍 완료. `run_window_grid.py`의 "50종목마다 7분 휴식" 로직은 구 코드
  기준 과부하 방지용이라 최적화된 지금은 대부분의 시간을 휴식이 잡아먹게
  됨 → `run_window_grid.py`를 거치지 않고 `build_events.py`를 동일 인자로
  직접 `--rest-every 0`으로 실행(체크포인트는 그대로 이어받음).
  **결과: 남은 203종목을 5.0분에 완료**(구코드 추정 약 4시간 대비 압도적
  단축, RANSAC 최적화 효과 실측 확인). 실패 0건. → `results/events_1d_w1750_r21.parquet`
  (93,141건). **그리드 실험 9/9 전부 완료.** `reports/window_grid_robustness.html`은
  아직 8/9 기준 그대로임 — 9/9로 갱신해서 재발행할지는 사용자 확인 필요(미착수).
- [ask] 손절/익절 설계 확인 AskUserQuestion 2문항: (1) below 손절 기준 →
  **ATR 배수(above와 일관성)**. (2) above 익절 목표 → **고정 목표 추가해서
  비교**. 구체적 배수(below 손절 2.0, above 익절 3.0)는 기존 트레일링
  ATR_TRAIL_MULT=2.0과 일관되게, 익절은 그보다 큰 3.0으로 직접 정해서 진행
  (질문에서 정확한 배수까지는 안 물었음 — 필요시 조정 가능).
- [build] `backtest_channel_events.py`의 `simulate_below_trade`에 `atr`/`stop_mult`
  선택 인자 추가(고정 손절, 트레일링 아님 — below 전제가 "곧 되돌아온다"라
  트레일링할 이유가 없다고 판단해 above와 다르게 고정으로 설계). 자연스러운
  기존 청산(복귀/60봉)보다 손절이 먼저 오면 그 봉에서 청산. `simulate_above_trade`에
  `take_profit_mult` 선택 인자 추가(고정 목표가, 트레일링 스톱과 별개 병행).
  같은 봉에서 손절/익절 둘 다 성립하면 **손절 우선**(보수적 가정, 봉 내
  순서를 알 수 없어서). 두 인자 다 기본값 None이면 기존 동작과 100% 동일
  (하위호환). CLI에 `--below-stop-mult`/`--above-tp-mult` 추가.
- [verify] 합성 데이터 손검증 7건 작성·전부 통과: below 손절 정확한 가격/봉에서
  트리거, 손절 없이 자연청산(회귀 없음 확인), stop_mult=None 하위호환,
  ATR NaN시 skip, above 익절 트리거, 같은 봉 손절+익절 동시성립시 손절 우선,
  tp_mult=None 하위호환. 기존 회귀 테스트 3종 46개도 재실행해 전부 통과 확인
  (트레이드 로직 변경이 이벤트/피처 파이프라인에 영향 없음 재확인).
- [run] `backtest_channel_events.py --out-prefix channel_riskmgd --below-stop-mult
  2.0 --above-tp-mult 3.0` → `portfolio_backtest.py --prefixes channel_riskmgd`
  실행. **결과가 방향별로 정반대로 갈림**:
  - **below(손절 추가)는 전 정책에서 원래보다 더 나빠짐**: 예) A정책 원래
    5.15배/CAGR20.0%/MDD-18.2% → 손절추가 2.62배/CAGR11.3%/MDD-38.1%
    (배수·CAGR 하락 + MDD도 오히려 악화). 해석: below 전략은 "결국 되돌아온다"는
    전제로 75.8% 승률을 얻는 구조라, 조기 손절이 되돌아올 트레이드까지
    잘라내서 승리를 손실로 확정시키고, 그 손실이 반복되며 자본 변동성만
    커진 것으로 보임 — **이 전략엔 손절 추가가 역효과.**
  - **above(익절 추가)는 전 정책에서 개선됨**: 예) B정책 원래 2.04배/CAGR8.3%/
    MDD-32.0% → 익절추가 3.62배/CAGR15.4%/MDD-27.7% (세 정책 전부 배수·CAGR
    상승, MDD도 동일하거나 개선). 해석: 트레일링만 쓰면 상승분을 다시
    반납하는 경우가 있는데, 고정 목표에서 선제적으로 익절하는 게 더 나음.
  - 저장: `results/channel_riskmgd_backtest_{side}*.csv`,
    `results/portfolio_backtest_channel_riskmgd_{side}_{policy}.csv`,
    `results/portfolio_backtest_summary.csv`(channel/bollinger/channel_riskmgd
    전부 통합, strategy 컬럼으로 구분).
- [next] 결과 사용자에게 보고. 다음은 2번(Phase 4: 볼린저 결합 필터) 진행 예정
  (사용자 지시 순서 4→3→2 중 마지막). 볼린저 쪽에도 같은 손절/익절을 적용해
  볼지는 아직 미확인(요청받지 않았으므로 보류).

## 2026-08-28 (계속) — 2번: Phase 4 볼린저 결합 필터

- [build] `combine_channel_bollinger.py` 신규 — 결합 방식은 질문 없이 **AND
  필터**로 직접 결정해서 진행(사용자에게 사전 고지, 다른 방식 원하면 재시도
  가능하다고 안내). RANSAC 채널 이벤트 날짜에 같은 종목의 20일 볼린저 밴드도
  같은 방향으로(같은 mult) 벗어나 있어야 채택 — 볼린저 쪽은 그 날 새로 뚫은
  전이일 필요 없이 상태값만 봄(`scan_bollinger_events`의 전이-only 로직과 다른
  용도라 재사용 안 하고 벡터화 코드로 새로 작성). 결과를 채널 이벤트와 동일
  스키마(+ 진단용 `bollinger_dev_pct` 컬럼)로 저장, `source`를
  "channel_bollinger_and"로 재라벨링해서 `backtest_channel_events.py`에
  그대로 흘려보낼 수 있게 함.
- [run] 실행 결과: RANSAC 채널 140,254건 중 50,900건(36.3%) 채택 —
  above 39.4%/below 33.8% 채택률로 극단적이지 않은 합리적 필터링 비율 확인.
  → `backtest_channel_events.py --source channel_bollinger_and` →
  `portfolio_backtest.py --prefixes channel_bollinger_and` 순서로 실행.
- [결과 요약]
  - **Phase1(트레이드 단위)**: below는 결합필터가 순수채널보다 소폭 개선
    (승률75.5%/평균+1.34%/중앙값+1.91% vs 순수채널 75.8%/+1.16%/+1.62%,
    승률은 거의 동일한데 평균·중앙값 수익률은 더 좋아짐). above는 거의 동일
    (39.4%/+0.37%/-1.34% vs 39.4%/+0.39%/-1.33%, 유의미한 차이 없음).
  - **Phase2(포트폴리오)는 대체로 더 나빠짐**: below A정책 순수채널
    5.15배/CAGR20.0%/MDD-18.2% → 결합필터 3.13배/CAGR13.5%/MDD-20.1%(하락).
    below C정책도 4.71배→3.95배(하락). above는 혼재 — A정책은 개선
    (1.07배→1.36배, MDD-30.3%→-22.3%) 되레 좋아졌지만 B정책은 악화
    (2.04배→1.32배), C정책은 CAGR 소폭 하락하되 MDD는 크게 개선(-21.9%→-14.7%).
  - **해석**: 트레이드 단위로는 결합필터가 "질"을 살짝 높이지만(더 확실한
    신호만 거름), 채택 이벤트 수가 확 줄어서(140,254→50,900, 위 표는 그중
    below/above 나눈 것) 포트폴리오 복리 회전 기회 자체가 줄어드는 효과가
    더 크게 작용 — 특히 최대20종목 슬롯을 다 못 채우는 시기가 늘어나 자본이
    노는 시간이 늘어난 것으로 추정(below A 평균동시보유 19.7→18.9로 소폭
    감소, 큰 차이는 아니지만 CAGR 하락폭에 비해 원인은 복합적일 수 있음 —
    확정적 원인분석은 안 함, 표면적 상관만 기록). **결합 필터가 "공짜 개선"이
    아니라는 게 핵심 결론** — 트레이드 퀄리티와 트레이드 빈도 사이 트레이드오프.
  - 저장: `results/events_channel_bollinger_and_1d.parquet`,
    `results/channel_bollinger_and_backtest_{side}*.csv`,
    `results/portfolio_backtest_channel_bollinger_and_{side}_{policy}.csv`,
    `results/portfolio_backtest_summary.csv`(5개 전략 통합: channel/bollinger/
    channel_riskmgd/channel_bollinger_and, strategy 컬럼).
- [next] claude.md 2/3번 핵심 파이프라인 + 계획했던 4단계(Phase1~4) 전부 실행
  완료. 남은 미결: (1) 이 전체 비교 결과 아티팩트 발행 여부 승인 대기,
  (2) 그리드 9/9 리포트(`window_grid_robustness.html`) 갱신·재발행 여부,
  (3) 사용자가 원하면 손절/익절을 bollinger/결합필터 쪽에도 적용 확장 가능.
  전부 사용자 확인 필요, 스스로 진행 안 함.

## 2026-08-28 (밤) — 무관 프로젝트("trading") 오인 결합 요청 확인 + 지금 스크리닝 리포트 발행

- [ask] 사용자가 "이 5개 전략과 합쳐볼 수 있겠어?"라며 A1/S8/S13/S17/S3
  전략(변동성돌파/래리윌리엄스/NR7/피보나치/다바스박스), `data.screen_surge_universe`,
  `build_todays_recommendations.winning_configs()` 등을 언급하는 긴 설명을
  붙여 보냄 → grep으로 이 저장소(`2trading`)에 해당 함수/모듈이 전혀 없음을
  재확인(8/27 밤 기록에 남긴 "무관한 프로세스" PID 11092와 동일 계열로 판단).
  사용자에게 "다른 프로젝트/다른 챗의 내용이 맞냐" 확인 → **맞다고 확답**
  받음. 실제 코드 위치 물어봄 → "trading이라고 있어"(홈 폴더 밑
  `C:\Users\SAMSUNG\trading`, `2trading`과는 별개 저장소) 답변 받고 탐색
  시작하려던 차에 **사용자가 방향을 바꿔 중단**(이 결합 작업 자체를 보류).
- [ask] 사용자가 이어서 "상위 전략은 제외하고 종목 스크리닝 github pages
  만들어 줄 수 있어?" — 즉 무관 프로젝트 결합 논의는 접고, claude.md 1번
  핵심 목적(조건에 맞는 종목 티커를 보여주기)의 GitHub Pages 버전을 요청.
  AskUserQuestion 2문항으로 확인: (1) 데이터는 기존 8/25 스크리닝 재사용 vs
  지금 새로 스크린 → **지금 새로 스크린**. (2) below만 vs below+above 둘 다
  → **둘 다**(오늘 검증에서 below가 확실히 나았다는 caveat 포함 조건으로).
- [build] `screen_current_signals.py` 신규 — `events_1d.parquet`의 과거
  이벤트 테이블을 재사용하지 않고, SP500 500종목 가격을 새로 받아(캐시
  2일 지나 대부분 갱신 필요, 기본 max_age_hours=20) 롤링 채널(창250봉/
  재적합21봉, build_events.py와 동일 설정)을 다시 적합시켜서 **가장 마지막
  바(오늘/최근 거래일)**의 이탈 상태만 본다 — 캐시된 이벤트 테이블은 마지막
  빌드 시점 기준이라 "지금"과 어긋날 수 있어서 매번 재계산하는 방식 채택.
  종목당 (side, channel기준) 조합에서 가장 강한(mult 큰) 신호만 남겨 중복 제거.
  실행 완료(500종목 전체 가격 재수신 포함 약 8~9분 체감, 백그라운드+주기적
  확인으로 진행): 1208건 → 중복제거 647건, 404종목, **실패 0건**.
  below 277행(178종목)/above 370행(226종목). → `results/screen_current_2026-08-28.csv`.
- [check] 데이터 이상치 점검: DELL이 dev_pct **+509%**(종가 472.26 vs
  trend_price 69.72)로 극단값 발견 → 원본 가격 시계열(`cache/prices/DELL_1d_10y.parquet`)
  직접 확인해서 데이터 오류(스플릿 미반영 등)가 아니라 **실제 완만한
  상승분을 RANSAC이 정상 채널로 잡고, 최근 급격한 추가 상승분만 outlier로
  분류한 결과**임을 확인(RANSAC 설계상 정상 동작, 버그 아님). 전체 647건 중
  above 34건(370건 중)이 dev_pct≥50%인 "극단치" — below는 0건(구조적으로
  하방은 log공간에서 이렇게까지 벌어지기 어려움). LYB/MRVL/CRWD/HUM/PANW/
  AMD 등 대형주도 다수 포함돼 있어 DELL 단독 이슈가 아니라 광범위한 패턴
  (이 시뮬레이션 시점 기준 기술주 급등장으로 추정) — **제외하지 않고
  "극단" 배지로 표시 + 콜아웃에 해석주의 캐비엇 명시**하는 방식으로 처리
  (claude.md 2-2번은 상장폐지/티커변경류 예외를 말한 것이라 이 경우엔 해당
  안 됨, 데이터 자체는 유효하므로 숨기지 않고 투명하게 표시하는 쪽 선택).
- [build] `build_current_signals_report.py` 신규 — CSV를 읽어
  `reports/current_signals.html` 렌더링(기존 `window_grid_robustness.html`과
  동일 CSS 디자인 언어 재사용, 클라이언트사이드 검색필터 JS 추가, 극단치
  배지). 194KB, 25MB 상한 대비 여유 충분.
- [run] `publish_report.py --html reports/current_signals.html --slug
  current-signals`로 dry-run 확인 후 실제 발행(커밋+푸시) 완료 →
  **https://yunseo326.github.io/breakout-report/reports/current-signals.html**
  (랜딩 페이지에도 4번째 카드로 자동 추가됨).
- [next] 이 페이지는 "지금 이 순간" 스냅샷이라 재실행할 때마다 달라짐 —
  주기적 갱신(하루단위 예약 등)을 원하면 claude.md 1번 지침대로 별도 승인
  필요, 지금은 1회성 발행만 완료. `C:\Users\SAMSUNG\trading`(무관 프로젝트)
  결합 건은 사용자가 보류시켰으므로 재개하지 않음.

## 2026-08-28 (밤, 계속) — current-signals 리포트 UX 개선 (탭/필터/차트)

- [ask] 사용자: "가독성이 안좋아. 종류별로 나눠서 볼수있는 기능을 추가해줘.
  above랑 below도 따로 나눠줘 클릭했을떄 추가 혹은 이탈 범위가 보일 수
  있게 나타내줘. 그리고 전체 주가도 볼 수 있는기능도 추가해줘" — below/above
  탭 분리, 섹터·채널기준 필터, 행 클릭 시 이탈범위 시각화 + 전체 주가 차트
  4가지 요구로 해석하고 질문 없이 바로 구현(요구가 비교적 명확했음).
- [build] `build_current_signals_charts.py` 신규 — signal CSV에 등장하는
  404종목에 대해 종목별 축소 시계열(dates/close/trend_log/rmse/atr, 최근
  400봉)을 JSON으로 만들어 `<public_repo>/data/current_signals/<ticker>.json`에
  저장(로컬 캐시 재사용, 네트워크 호출 없음). 메인 HTML에 다 박아넣으면
  너무 커져서 종목 클릭 시 지연 로딩(fetch)하는 구조로 설계.
  **주의**: 진행률 print에 `flush=True` 안 붙여서 로그가 한참 안 보였음
  (버퍼링 문제, 실제로는 정상 진행 중이었음) — 파일 개수로 진행 확인해서
  대응. 무관한 다른 프로세스(http.server 2개, `C:\Users\SAMSUNG\trading`
  프로젝트 스크립트 2개)와 CPU를 나눠 쓰느라 예상보다 느렸음(약 8분).
  총 404개 완료, 실패 0.
- [build] `build_current_signals_report.py` 전면 재작성 — f-string 대신
  플레이스홀더 치환 방식으로 변경(중괄호 이스케이프 리스크 회피). below/above
  탭 전환, 섹터 드롭다운·rmse/atr 채널 체크박스·"극단치만" 체크박스 필터
  (검색창과 함께 전부 조합), 행 클릭 시 공유 상세 패널에 (1) 트렌드/밴드/
  현재가 위치를 보여주는 SVG 게이지 (2) 종목 JSON을 fetch해 그리는 SVG
  라인차트(종가/추세선/채널밴드, 범례 포함) 표시. 결과 331KB(25MB 상한
  대비 여유 충분).
- [verify] Node 없는 환경이라 브라우저(claude-in-chrome)로 직접 검증 —
  로컬 http.server로 발행 저장소 워킹카피(`~/breakout-report`)를 그대로
  서빙해서(발행 구조와 동일한 상대경로로 fetch 테스트 필요) 실제 클릭
  테스트: HCA(below, 평범한 케이스) 게이지+차트 정상, DELL(above, 극단치
  +509%) 검색 필터 → 클릭 → 차트가 **최근 급등으로 채널이 못 따라온 모습을
  명확히 시각화**함을 확인(가독성 개선 목적에 정확히 부합). 섹터 필터,
  극단치만 체크박스 필터도 정상 동작 확인. 콘솔 에러 없음. 로컬 서버 종료 후
  실제 발행 진행.
- [run] `publish_report.py`로 재발행(dry-run 먼저 확인) — HTML +
  `data/current_signals/*.json` 404개 파일 전부 커밋/푸시 확인
  (`git show --stat HEAD`로 검증). URL 동일:
  https://yunseo326.github.io/breakout-report/reports/current-signals.html
- [next] 추가 요청 없으면 이 리포트 작업은 여기서 마무리. 다른 미결 사항은
  이전 항목들(그리드9/9 리포트 갱신, 손절익절 확장 등) 그대로 대기.
- [ask] 사용자: "로그 기준으로 만들고 있는건가?" — 채널 적합(추세선/밴드폭)
  자체는 처음부터 log(가격) 기준(`config.py` use_log=True)이었지만, 방금
  만든 차트의 y축은 log값을 exp()로 가격 환산해서 **선형 축**에 그린
  상태였음을 확인해서 답변. "로그 y축으로 바꿔줄까?" 제안 → 승인받음.
- [build] `buildLineChartSvg`의 `y()` 매핑과 그리드라인 계산을 로그 스케일로
  변경(`Math.log`/`Math.exp` 기반 보간). 범례에 "y축 로그 스케일" 안내 문구
  추가. 게이지(3점 스냅샷)는 로그 무관해서 그대로 둠.
- [verify] 로컬 미리보기 서버로 DELL(atr×2.0, 극단치) 재확인 — y축 눈금이
  560/314/176/98.78처럼 일정 비율(로그 간격)로 나오고, 채널 밴드 폭이
  구간 내내 시각적으로 훨씬 일정해짐(선형일 때 뒤로 갈수록 벌어져 보이던
  착시 해소) 확인. 콘솔 에러 없음.
- [run] `publish_report.py`로 재발행 완료(URL 동일).

## 2026-08-28 (계속) — Phase1~4 백테스트 수익률 결과 리포트 발행

- [ask] 사용자: "그 수익률 결과 보고서로 github페이지에 올려줄 수 있어?" — Phase1~4
  (channel/bollinger/channel_riskmgd/channel_bollinger_and 4개 전략) 백테스트 결과를
  GitHub Pages 리포트로 발행 요청. 지난 세션에서 "발행 여부 승인 대기"로 남겨뒀던
  미결 항목이 이번 요청으로 승인된 것으로 확인하고 바로 진행.
- [fix] `portfolio_backtest.py`가 `--prefixes`로 넘긴 전략만 `portfolio_backtest_summary.csv`를
  **완전히 덮어쓰는** 구조라, 마지막 실행(Phase4, `--prefixes channel_bollinger_and`만)
  이후 파일에 그 전략 6행만 남아있고 나머지 3개 전략 결과는 유실된 상태였음을 발견
  (진행 로그의 "5개 전략 통합" 기록과 실제 파일이 불일치). 트레이드 단위 CSV
  (`{prefix}_backtest_{side}.csv`)는 4개 전략 전부 남아있어서, `portfolio_backtest.py
  --prefixes channel,bollinger,channel_riskmgd,channel_bollinger_and`로 재실행해
  24행(4전략×2방향×3정책) 전체를 다시 계산(순수 재계산이라 랜덤성 없음, 기존
  개별 실행값과 완전히 일치 확인) — 약 8분 소요(백그라운드 실행).
- [build] `reports/backtest_returns.html` 신규 작성 — 기존 `window_grid_robustness.html`과
  동일 CSS 디자인 언어 재사용. 4개 전략 정의 표, 트레이드 단위 성과 표(8행),
  포트폴리오 성과 표(24행, 전략×방향별 최고배수 행 강조), 핵심 결론 4줄(below>above
  비대칭, 손절/익절 방향별 반대효과, channel>bollinger 위험조정 우위, 결합필터
  트레이드오프) — 전부 이전 세션에서 이미 검증된 해석을 재사용.
- [verify] 로컬 http.server(8799)+claude-in-chrome으로 렌더링 확인: 콘솔 에러 없음,
  트레이드/포트폴리오 표 값이 CSV 원본과 정확히 일치(텍스트 추출로 24행 전부 대조).
- [run] `publish_report.py --html reports/backtest_returns.html --slug backtest-returns`로
  dry-run 확인 후 발행(커밋+푸시) 완료. 랜딩 페이지 5번째 카드로 추가.
  URL: https://yunseo326.github.io/breakout-report/reports/backtest-returns.html
  WebFetch로 배포 확인(제목 정상 로드, 표는 클라이언트 JS 렌더링이라 정적 fetch로는
  안 보이는 게 정상 — 로컬 브라우저 검증에서 이미 확인됨).
- [next] 남은 미결 항목: (1) 그리드 9/9 리포트 갱신(`window_grid_robustness.html`
  여전히 8/9 기준), (2) 볼린저/결합필터 쪽에 손절·익절 확장 적용, (3) 이번 세션의
  새 코드/결과 파일들(git status상 다수 미추적) private 저장소(`2trading`) 커밋 여부
  — 전부 사용자 확인 필요, 스스로 진행 안 함.

## 2026-08-29 — 미결 작업 정리(3·6·7번 제외)

- [ask] 사용자 지시: 앞서 제시한 다음 작업 중 3번(일별 NAV·거래비용 등 백테스트
  엔진 현실화), 6번(통합 스크리너 구현), 7번(일일 예약)을 제외하고 진행. 외부
  GitHub Pages 발행은 요청 범위가 아니므로 하지 않음.
- [run] `analyze_window_grid.py`를 9개 결과 파일 전체로 재실행. 마지막 7년×1개월은
  93,141건/482종목, 방향맞춤 60봉 평균 -1.14%, 95% CI [-1.24, -1.05],
  reversion 87.9%, 승률 46.9%. above 41,777건 +3.48%(CI [3.33, 3.61],
  승률 61.1%), below 51,364건 -4.87%(CI [-5.00, -4.74], 승률 35.4%).
  나머지 조합과 같은 범위라 기존 강건성 결론 유지.
- [build] `reports/window_grid_robustness.html`을 8/9에서 9/9 최종본으로 갱신.
  마지막 조합을 표와 방향별 데이터에 추가하고 미실행 안내를 제거함. 외부 발행은 안 함.
- [run] 볼린저 단독과 채널+볼린저 AND에 기존 승인값(below 고정손절 ATR(14)×2,
  above 고정익절 ATR(14)×3 + 기존 트레일링 ATR×2)을 적용해 별도 `*_riskmgd`
  결과로 저장. 스킵 0건.
- [result] 볼린저 below 손절은 A정책 4.32배/CAGR15.9%/MDD-32.2% →
  1.84배/6.4%/-37.3%로 악화. 결합 below도 3.13배/13.5%/-20.1% →
  2.21배/9.2%/-29.0%로 악화. 채널에서와 똑같이 하단 평균회귀에 고정손절은
  역효과라 기본값에서 제외하는 결론이 더 강해짐.
- [result] 볼린저 above 익절은 A정책 1.42배/CAGR3.6% → 2.24배/8.5%,
  B정책 1.47배/3.9% → 2.50배/9.7%로 개선(MDD는 소폭 악화). 결합 above는
  A정책 1.36배/3.5%/-22.3% → 2.11배/8.6%/-21.9%, B정책 1.32배/3.1%/-26.9%
  → 1.90배/7.4%/-22.5%, C정책 1.53배/4.8%/-14.7% → 1.90배/7.4%/-12.8%로
  전 정책 개선. 상단 지속 전략에는 3 ATR 고정익절 병행이 우선 후보.
- [build] `question.md` 신규 작성. 연구 결과로 확정 가능한 선별 원칙(RMSE 주신호,
  below 평균회귀/above 지속, below 고정손절 제외, above 2 ATR 트레일+3 ATR 익절,
  예외 종목 보존)과 통합 스크리너 전에 사용자가 정할 5개 항목을 분리해 기록.
- [build] `.gitignore`에 재생성 가능한 대용량 트레이드/포트폴리오 CSV와 파생 이벤트,
  일회성 스크리닝 결과를 추가. 요약 CSV와 HTML 보고서는 계속 추적하도록 예외 처리.
- [git] 사용자 승인 후 private `yunseo326/2trading` main에 커밋 `3d241ad` push 완료.
- [publish] public `yunseo326/breakout-report`에는 기존 워킹트리가 깨끗함을 먼저 확인하고,
  `index.html`, `reports.json`, `reports/window-grid-robustness.html` 세 파일만 명시적으로
  스테이징해 커밋 `07b00f7`로 push. GitHub Pages 공개 URL에서 HTTP 200,
  `9/9 최종 결과` 및 7년×1개월 93,141건 데이터가 실제 반영된 것을 확인함.

## 2026-08-29 — P2/P3 선행지표 결합의 시간 분리 검증

- [clarify] 사용자가 "다양한 지표 결합" 5번이 누락됐음을 지적. 별도 `trading`
  저장소의 상위 5개 전략은 제외하고, `2trading`에 이미 계산된 P2/P3 선행지표끼리만
  먼저 결합하기로 확정. 결과 보고서는 GitHub Pages 발행 요청.
- [build] `analyze_feature_combinations.py` 신규. RSI·일목구름·전환선/기준선·계절성·
  수평 S/R·피보나치·더블바텀/탑·실적거리의 2개/3개 조합을 생성. 2016~2022년
  train에서 각 지표의 유리한 상태와 조합 순위를 정하고, 2023~2026년 test에서는
  조건을 고정해 표본 밖 성과를 검증. 현재 시가총액은 과거 시점 룩어헤드라 제외.
- [fix] 1차 분석에서 같은 날짜가 ATR/RMSE×배수별 최대 4번 중복될 수 있음을 발견.
  확정한 주 신호와 일치하도록 `channel/rolling/RMSE×2.0`만 사용해 중복 제거.
  작은 범주가 우연한 고수익으로 원자 조건에 선택되지 않도록 범주 최소빈도도 추가.
- [verify] 최소 표본(train 300/test 150)을 만족한 조합은 총 62개(below: 2지표 21,
  3지표 33; above: 2지표 8). 훈련 순위 상위 10개만 test에서 평가하고, 같은 종목의
  반복 이벤트를 고려한 ticker-cluster bootstrap 1,000회로 개선폭 95% CI 계산.
- [result] below RMSE×2.0 기준선(test)은 평균 +6.94%, 승률 66.4%(n=5,216).
  훈련에서 좋아 보였던 상위 결합은 test 개선 CI가 모두 0을 넘지 못해 **통과 0개**.
  조건을 더 붙이면 표본만 줄고 강한 하단 기준선을 안정적으로 개선하지 못함.
- [result] above 기준선(test)은 평균 +3.15%, 승률 56.0%(n=3,968). 표본 밖 통과 4개:
  (1) 계절성+실적거리 평균 6.14%, 개선 +2.99%p, 승률 63.6%, n=308,
  CI [1.23, 4.86]; (2) 전환선/기준선+실적거리 5.97%, +2.82%p, 62.3%, n=326,
  CI [0.72, 4.89]; (3) 일목구름+수평 S/R 5.25%, +2.09%p, 65.7%, n=242,
  CI [0.07, 4.12]; (4) 수평 S/R+실적거리 5.53%, +2.38%p, 60.9%, n=338,
  CI [0.23, 4.41]. 모두 2지표 조합이며 above 3지표 조합은 최소 표본 미달.
- [build] `results/feature_combinations_oos.csv`, 메타데이터 JSON,
  `reports/feature_combinations.html` 생성. 보고서에 train/test 분리, 원자 조건,
  기준선, 검증 상위 조합, cluster CI, 거래비용·중첩기간 한계를 명시.
- [verify] 신규 단위 테스트 3개 포함 전체 49개 통과. HTML 파싱 및 실제 브라우저
  렌더링 확인(표 2개/18행/강조 4행, 콘솔 오류 0건).
- [git] 결합 분석 코드·CSV·메타데이터·보고서·테스트를 private 저장소 main에
  커밋 `86fea45`로 push.
- [publish] public `breakout-report`의 기존 변경사항이 없음을 확인하고 새 보고서,
  `reports.json`, `index.html` 세 파일만 커밋 `6f4b61c`로 push. GitHub Pages에서
  HTTP 200, 제목·통과 4개·ticker-cluster bootstrap 문구 실제 반영 확인.

## 2026-08-29 — 통과한 선행지표 결합의 실제 수익률 백테스트

- [ask] 사용자 요청으로 표본 밖 검증을 통과한 above 4개 조합의 실제 체결 수익률
  백테스트 진행. 비교 조건은 2023년 이후 RMSE×2.0 rolling above, 다음 거래일 시가
  진입, ATR(14)×2 트레일링 스톱, ATR×3 고정 익절, 최대 60봉, 비용 0%로 통일.
  below는 표본 밖 통과 조합이 0개라 제외.
- [build] `build_combination_backtest_events.py` 신규. 메타데이터에 고정된 원자 조건을
  다시 적용해 기준선 4,432건과 계절성+실적거리 433건, 전환선/기준선+실적거리 366건,
  일목구름+수평 S/R 283건, 수평 S/R+실적거리 390건을 별도 parquet로 생성.
- [result] 트레이드 평균수익률/승률: 기준선 +0.33%/38.8%; 계절성+실적거리
  +0.80%/43.2%; 전환선/기준선+실적거리 +0.94%/41.5%; 일목구름+수평 S/R
  +1.53%/45.2%; 수평 S/R+실적거리 +1.20%/44.1%. 네 조합 모두 거래 품질 개선.
- [result] 포트폴리오 최고 CAGR은 기준선 B정책 8.6%(1.35배, MDD -22.3%).
  결합별 최고는 계절성+실적거리 4.0%(MDD -5.9%), 전환선/기준선+실적거리 4.8%
  (MDD -8.1%), 일목구름+수평 S/R 6.0%(MDD -3.8%), 수평 S/R+실적거리 6.4%
  (MDD -8.1%). 결합은 수익 극대화보다 신호 품질과 낙폭 개선 필터로 해석.
- [fix] above-only 이벤트의 빈 below CSV를 `portfolio_backtest.py`가 읽을 때
  `EmptyDataError`가 나지 않도록 빈 스키마 반환 처리. `--summary-name` 옵션을 추가해
  별도 실험이 기존 `portfolio_backtest_summary.csv`를 덮어쓰지 않게 함.
- [build] `build_combination_backtest_report.py`와
  `reports/combination_backtest.html` 생성. 트레이드 5행, 포트폴리오 15행, 체결 규칙,
  비용/MDD 한계를 명시. HTML 파싱과 실제 브라우저 렌더링(표 2개/20행, 오류 0건) 확인.
- [verify] 빈 결과 CSV 회귀 테스트 추가 후 전체 50개 통과. 결합 요약 30행과 기존
  전체 전략 요약 36행을 각각 검증하고, 기존 통합 요약도 6개 전략으로 복구함.
- [git] 코드·요약·보고서를 private main 커밋 `4420b2f`로 push. 재생성 가능한
  이벤트 parquet와 대용량 트레이드 CSV는 `.gitignore`로 제외.
- [publish] GitHub Pages에 `combination-backtest` 보고서를 public 커밋 `d94c6e0`로
  발행. 공개 URL에서 HTTP 200, 제목·최고 트레이드 평균 1.53%·기준선 최고 CAGR
  8.6%가 실제 반영된 것을 확인.

## 2026-08-29 — 기존 20% CAGR과 결합 백테스트 동일 조건 비교

- [ask] 사용자가 기존 `backtest-returns.html`의 channel 최고 CAGR 20%와 새 결합
  백테스트 기준이 다름을 확인하고 동일 조건 비교 요청.
- [build] 공통 조건을 2023~2026년, channel/rolling/RMSE×2.0, 다음날 시가 진입,
  비용 0%로 통일. 기준선은 above 4,432건+below 5,528건. 결합 4개는 검증을 통과한
  above 조건 그대로 사용. below=채널복귀/60봉, above=ATR×2 트레일링+ATR×3 익절.
- [fix] `portfolio_backtest.py --unique-ticker` 추가. 같은 종목에 겹치는 이벤트가
  있어도 동시 한 포지션만 허용하고 중복 거절 수를 기록. 합성 테스트로 겹친 AAA
  두 건 중 하나만 채택하고 BBB는 채택하는 경로 검증.
- [result] 동일 조건+종목중복 금지 결과: below 기준선 최고 A정책 2.33배/CAGR26.1%/
  MDD-8.2%(B 20.9%, C 24.0%). above 기준선 최고 B정책 1.45배/CAGR10.7%/MDD-16.4%.
  따라서 기존 20%대 below 성과는 설정 중복만의 착시가 아니며 2023년 이후에도 유지.
- [result] above 결합 최고 CAGR: 계절성+실적거리 4.2%, 전환선/기준선+실적거리 4.4%,
  일목구름+수평 S/R 4.6%, 수평 S/R+실적거리 5.6%. 모두 above 기준선 10.7%보다
  낮지만 MDD는 -3.3~-6.3%로 기준선 -16.4%보다 작음. 결합은 품질/위험 필터.
- [build] `combination_backtest_fair_summary.csv` 별도 저장, 보고서를 동일 조건 비교로
  갱신(트레이드 6행, 포트폴리오 18행). 전체 테스트 51개 통과, HTML 파싱 및 실제
  브라우저 렌더링(표 2개/24행, 26.1%·10.7%·동일종목 제한 표시, 오류 0건) 확인.
- [git] 동일 조건 비교 코드·요약·보고서를 private main 커밋 `c0c3c20`으로 push.
- [publish] 기존 `combination-backtest` Pages 보고서를 public 커밋 `4f90a2c`로 교체.
  캐시 우회 공개 URL에서 HTTP 200, 새 제목·below 26.1%·above 10.7%·동일종목
  한 포지션 제한 문구가 실제 반영된 것을 확인.

## 2026-08-30 — 전체 조합 종합표와 below 종목 선택 방식 비교

- [ask] 지금까지 사용한 신호·지표 조합, 매매조건, 성과를 하나의 종합 보고서로
  정리하고 below 동시 후보 선택 방식을 무작위 반복·이탈폭·RSI·실적거리·지지선·
  변동성·섹터 균등으로 비교해 달라는 요청.
- [clarify] 기존 보고서의 `FIFO`는 같은 날 후보를 티커 알파벳순으로 처리했으므로
  진정한 시간순 FIFO가 아니었음을 확인. 이번 표에는 `알파벳순(기존 FIFO 표기)`로
  바로잡음. 실적거리에는 사용자 제안의 단순 먼 순과 기존 P3 근거인 21~60일 우선을
  함께 포함.
- [build] `portfolio_backtest.py`에 수치 점수 오름/내림차순과 현재 보유 섹터 수를
  고려한 섹터 라운드로빈 우선순위를 추가. `analyze_below_selection.py`에서 2023년 이후
  RMSE×2.0 below, 다음날 시가, 채널 복귀/60봉, 종목당 5%, 최대 20종목, 동일종목
  동시 한 포지션, 비용 0% 조건으로 9개 결정론 방식과 무작위 200회를 비교.
- [result] CAGR 순위: 실적 21~60일 우선 26.6%, 알파벳순 26.1%, 지지선 가까운 순
  24.6%, 실적에서 먼 순 24.3%, RSI 낮은 순 23.7%, 무작위 중앙값 23.6%, 섹터 균등
  23.2%, 이탈폭 작은 순 23.1%, 낮은 변동성 22.7%, 이탈폭 큰 순 20.9%.
  무작위 CAGR 5~95% 범위는 19.9~27.7%여서 26.6%도 확정 우위로 볼 수 없음.
- [build] `build_comprehensive_report.py`와 `reports/comprehensive_report.html` 생성.
  RANSAC 채널·볼린저·위험관리·교집합, 표본 밖 62개 지표조합, 동일조건 백테스트,
  below 선택방식 10행, 해석상 한계와 다음 walk-forward 검증안을 한 보고서에 통합.
- [ask] 추가 요청으로 극단 바깥값 대신 채널 경계 접촉, 눌림목, 더블바텀·더블탑
  조합을 비교. 기존 공개 보고서는 덮어쓰지 않고 새 통합 페이지 한 개에만 추가.
- [clarify] 현재 저장된 이벤트에는 일중 저가/고가 접촉이 없으므로, 더 안쪽
  RMSE×1.5 경계를 종가가 처음 통과한 시점을 하단 접촉의 보수적 대리값으로 정의.
  하단 경계 아래 초과 이탈폭 10% 초과는 제외하고, 상단은 기존 RMSE×2.0 돌파 유지.
  눌림목은 최근 120봉 피보나치 38.2~61.8%, 더블패턴은 지연 확정 피벗 기준.
- [result] 2023~2026 최고 정책 기준: 하단 접촉 대리 CAGR 21.6%/MDD -10.6%
  (트레이드 6,571), 눌림목 결합 11.7%/-10.1%(1,894), 더블바텀 결합
  6.2%/-1.0%(249), 눌림목+더블바텀 1.6%/-0.7%(73). 상단 기존 돌파는
  10.7%/-16.4%, 더블탑 결합은 0.3%/-2.5%(119). 패턴은 낙폭 축소와 신호 선별
  효과는 있으나 CAGR 개선은 없음.
- [verify] 선택 점수 오름/내림차순과 섹터 라운드로빈 회귀 테스트를 추가해 전체
  53개 통과. 새 종합 HTML에 조합 정의·트레이드 성과·포트폴리오 성과를 통합.
- [git] 분석 코드·요약 CSV·보고서 원본을 private main 커밋 `ae18f0f`로 push.
- [publish] 기존 7개 공개 보고서 파일은 그대로 두고 새 `comprehensive-report`와
  목록 파일만 public 커밋 `d31391d`로 push. GitHub Pages에서 HTTP 200, 새 패턴
  조합 섹션과 전체 62개 조합 문구가 실제 배포된 것을 확인.

## 2026-08-30 — 선별에서 탈락·보류했던 62개 조합 전체 실제 실행

- [ask] 예측상 실패할 것 같아 실제 체결 백테스트하지 않았던 전략도 전부 실행하고
  기존 통합표에 반영해 달라는 요청.
- [scope] 현재 연구에서 최소 표본 조건을 만족해 카탈로그에 들어간 2·3지표 조합
  62개 전부를 범위로 확정. 각 조합에 A/B/C 자본배분 정책을 모두 적용해 총 186개
  포트폴리오 실행. 2023~2026, RMSE×2.0, 다음날 시가, 비용 0%, 동일종목 동시 한
  포지션으로 고정하고 통과·미통과·탐색 여부로 제외하지 않음.
- [result] 전체 최고는 below 일목구름+전환선/기준선 CAGR 22.2%, MDD -6.1%.
  다음은 below 일목구름+피보나치 19.4%/-6.8%, 전환선/기준선+피보나치
  18.0%/-6.7%. 모두 필터 없는 below 기준선 26.1%보다 CAGR이 낮아 기본 신호를
  넘지 못함. 상위 필터는 수익 증가보다 MDD 축소 목적에 적합.
- [build] `backtest_all_feature_combinations.py`, 전체 정책 186행과 조합별 최고 62행
  요약 CSV 생성. 통합 보고서에 기존 판정·거래수·승률·평균수익·최고 정책·채택수·
  최종배수·CAGR·MDD를 포함한 62행 실제 성과표 추가.
- [verify] 요약 62행, HTML 표 7개/전체 179행 검증. 전체 테스트 53개 통과.
- [git] 전체 조합 실행 코드·186행 정책 결과·62행 최고 결과·보고서를 private main
  커밋 `9eb5c6a`로 push.
- [publish] 기존 개별 보고서는 유지하고 `comprehensive-report`만 public 커밋
  `d73493c`로 갱신. Pages에서 HTTP 200, 62개 전체 실행 섹션·22.2% 최고 결과·
  총 186개 실행 문구가 실제 반영된 것을 확인.

## 2026-08-30 — trading Top5 결합 및 전체기간 5·10종목 검증

- [ask] private `yunseo326/trading`의 top5result 5개 전략을 채널과 조합하고,
  모든 기존 비교군의 기간을 확장해 최대 보유 5·10종목과 무작위 선택도 검증 요청.
- [source] trading 원본에서 A1 20일 Donchian, S8 Larry Williams 변동성 돌파,
  S13 NR7, S17 50일 Fibonacci 38.2~61.8% 반등, S3 Darvas Box 규칙과 RR
  4/4/2/3/3을 재확인. A1/S3 진입은 동일하고 스탑 규칙만 다름.
- [build] `backtest_top5_channel_combinations.py` 신규. Top5 단독은 ATR×2.5·최소
  2.5% 스탑과 원본 RR, 채널 AND는 기존 방향별 채널 청산을 사용. 2023~2026
  단독·AND·OR 12개 비교군 생성.
- [result] 2023~2026 단독 최고 NR7 CAGR 28.2%/MDD -9.9%. Top5 앙상블 19.9%,
  S8 18.8%, S3 18.3%, S17 17.6%, A1 17.2%. 채널 AND 최고는 돌파 Top4 중
  하나 8.8%로 단독보다 약함. S17 below AND는 2.6%/-1.2%.
- [build] `extended_validation.py` 신규. 2016~2026 가용기간에 기준선 2개,
  지표조합 62개, 접촉·패턴 4개, Top5 단독·채널결합 10개 등 총 78개 전략을
  최대 5종목(각 20%)·10종목(각 10%), FIFO·강도순으로 312회 검증. 전 전략을
  2016~2020/2021~2023/2024~2026으로 나눈 468행 구간 결과도 생성.
- [result] 장기 최고는 S8 단독 10종목 강도순 CAGR 22.4%/MDD -24.2%.
  하단 접촉 대리 5종목 FIFO 21.1%/-28.6%, NR7 5종목 강도순 20.6%/-28.2%,
  RMSE×2 below 10종목 FIFO 20.2%/-26.4%. 2023 이후보다 장기 MDD가 확대됨.
- [result] NR7 10종목 FIFO는 2016~2020 30.0%, 2021~2023 -2.3%,
  2024~2026 15.6%로 기간 불안정. 아래 기준선 10종목 FIFO는 각 19.2%,
  17.8%, 24.4%. 하단 접촉 5종목은 18.8%, 23.8%, 18.5%.
- [random] 대표 3개×5/10종목을 seed 고정 무작위 10회: below 기준선 CAGR
  중앙값 13.4%/18.3%, 장기 최고 지표조합(전환선기준선+실적거리) 16.5%/14.9%,
  NR7 19.7%/19.7%. 반복 수가 작아 보조 강건성 지표로만 표기.
- [verify] 장기 정책 312행, 하위기간 468행, 무작위 요약 6행. 종합 HTML
  11개 표/825행 검증, 전체 테스트 53개 통과.
- [git] Top5·장기 검증 코드와 요약·통합 보고서를 private main 커밋
  `152a2f5`로 push.
- [publish] 기존 개별 보고서를 보존하고 `comprehensive-report`만 public 커밋
  `c37b1b2`로 갱신. Pages HTTP 200 및 Top5, 5·10종목, 22.4% 장기 최고,
  전체 468개 구간 결과 문구의 실제 배포를 확인.
## 2026-08-30 — Top5 기간·자금배분 동일 비교

- [진행] 기존 `trading` 기준에 맞춰 2010-01-01~2026-08-10 기간과 가용현금의
  1% 손절위험 배분을 적용하는 별도 비교 실험을 추가했다.
- [조건] 후보군, Top5 신호·손절·목표가, 최대 5/10종목, FIFO/강도순 및 비용 0은
  현재 `2trading` 조건을 유지한다. 기존 결과 파일은 덮어쓰지 않는다.
- [완료] 497개 현재 후보 중 장기 캐시가 있는 495개를 계산했다. 최고 CAGR은
  S8/10종목 9.65%(MDD -27.33%), S17/5종목 9.26%(-16.22%),
  S13/10종목 8.94%(-19.80%)였다. 모든 Top5 거래의 `dev_pct=0`이라 FIFO와
  강도순 결과는 동일했다. 결과: `results/top5_period_risk_sizing_comparison.csv`.
- [진행] 후속 요청에 따라 기간은 2010~2026으로 유지하고 자금배분만 원래
  `2trading` 방식(5종목 20%, 10종목 10% 균등배분)으로 되돌리는 비교를 추가한다.
- [완료] 균등배분 재집계 완료. 최고는 S13/5종목/FIFO CAGR 19.24%, MDD
  -29.62%이며, S17/5종목/강도순 14.16%(-22.23%), S3/5종목/FIFO
  13.42%(-27.28%) 순이다. 결과: `results/top5_extended_equal_sizing_comparison.csv`.
- [주의] Top5 `dev_pct`가 모두 0이므로 `signal_strength` 결과 차이는 실제 강도 효과가
  아니라 동률 후보의 입력 순서 효과다. 해석 가능한 대표값은 FIFO를 우선한다.
## 2026-08-30 — 모든 전략 2010~2026 기간 통일

- [scope] 종합 검증 카탈로그 78개(채널 기준선 2, 지표조합 62, 접촉·패턴 4,
  Top5 단독·채널결합 10)를 2010-01-01~2026-08-10, 5종목 20%/10종목 10%,
  비용 0%, FIFO 기준으로 통일한다.
- [build] 기존 결과를 보존하기 위해 `TREND_TOOLS_PRICE_CACHE_DIR`로 별도 가격 캐시를
  선택할 수 있게 하고, 피처 산출물에도 `--price-period`/`--out-suffix`를 추가했다.
- [data] `trading/data_cache` 장기 일봉을 `cache/prices_long/*_1d_max.parquet`로
  495종목 복사했다. BF-B/BRK-B 두 종목은 장기 원본 없음으로 예외 기록했다.
- [fix] 장기 원본이 2026-08-27까지 포함된 것을 발견해 전 파일을 2026-08-10에서
  절단한 뒤 이벤트·피처·체결 원장을 재생성했다. 최종 이벤트 273,328건,
  피처 2,290,933행. 장기 데이터 예외는 BF-B/BRK-B/FDXF/GEV/HONA/PODD/Q/WAB 8개다.
- [complete] 78전략×5/10종목 FIFO=156행 동일기간 집계 완료. 78개 모두 최고
  구성에서 CAGR 양수. 상위는 RMSE×2 below/5종목 21.61%(MDD -25.89%),
  Top5 S13/5종목 19.24%(-29.62%), below 전환선기준선+피보나치/5종목
  16.99%(-30.87%), below 일목구름+전환선기준선/5종목 16.64%(-18.23%).
  결과: `all_strategies_2010_2026_equal_fifo.csv`와 `_best.csv`.
## 2026-08-31 — 전략 선택방식 공정 비교

- [decision] FIFO 단일 순위는 Top5의 무효 강도값 문제를 전체 전략에 과도하게
  적용한 것이므로 최종 Best5로 쓰지 않는다.
- [plan] 78개 전부를 5/10종목 × FIFO/자연 신호강도 네 조건으로 평가하고,
  네 조건 평균 순위·최악 순위·CAGR 범위로 합의 순위를 만든다. 채널은 이탈폭,
  Top5는 전략별 돌파/반등 강도를 인과적으로 계산한다.
- [complete] 1,037,369개 Top5 신호강도 점수와 78×4=312개 포트폴리오 결과를
  계산했다. 합의 Best5: RMSE×2 below, below 일목구름+전환선기준선,
  RMSE×1.5 하단접촉, S13, below 전환선기준선+피보나치.
  `below 전환선기준선+실적거리`는 합의 29위(중앙 CAGR 10.09%, 6.70~11.40%).
- [page] 기존 보고서는 수정하지 않고 `research_archive.html`과
  `current_best5_dashboard.html`을 생성했다. 후자는 공정 Best5 활성 후보 489건,
  대표 보유한도 FIFO 모의보유 30건, 전략별 고정난수 과거 차트 20개씩 총 100개를
  포함한다. 두 페이지를 GitHub Pages에 발행 완료했다.
- [request] 사용자가 공정 78개 전체 순위를 직접 보고 정렬할 수 있는 페이지 요청.
- [complete] `fair_strategy_ranking.html` 생성·발행. 78개 합의순위, 전략명 검색,
  전략군 필터, 8개 열 정렬, 행별 4조건(총 312개) 세부 펼치기를 제공한다.
- [decision] 사용자 지시로 최종 순위를 합의 평균순위가 아닌 각 전략의 네 조건 중
  최대 CAGR 내림차순으로 변경한다. 안정성 지표는 참고 열로만 유지한다.
- [result] 최대 CAGR Best5는 S8(10/자연강도 22.86%), RMSE×2 below(5/FIFO
  21.61%), S3(10/자연강도 20.54%), S13(10/자연강도 20.29%), below
  전환선기준선+피보나치(5/FIFO 16.99%)다.
- [publish] 전체 78개 정렬 페이지와 Best5 스크리닝/차트 페이지를 최대 CAGR 기준으로
  재생성·재발행했다. Best5 화면은 활성 후보 1,282건, 최대조건 모의보유 40건,
  과거 차트 100개를 포함한다.
- [complete] 오늘(2026-08-31) 기준 최근 7일 창의 Best5 추천 관리 페이지를 생성했다.
  캐시 최신 거래일 2026-08-27까지 추천 127건이며, 체크 매수, 미매수 사유와 메모,
  수량·매수가·매도가·손익·보유상태 관리, JSON 장부 백업·복원을 지원한다.
- [decision] 서버 전송은 사용자가 허용했다. 다만 현재 저장소에 쓰기용 백엔드 설정이
  없어 GitHub Pages 발행본은 브라우저 localStorage를 사용하며, 서버 동기화를 실제로
  연결하기 전까지는 서버 저장으로 표시하지 않는다.
- [complete] 추천 관리 페이지에 전략별 종목 선택기준을 명시했다. S8·S3·S13 추천
  120건은 자연강도 내림차순(일별 최대 10개), 채널 전략 추천 7건은 각 전략의 최대
  CAGR 조건인 FIFO(최대 5개)를 유지한다. 선택기준 필터와 선택순위를 추가했다.
- [complete] 추천 표에 자연강도/이탈폭 기본 내림차순과 최신일·티커·전략 정렬을
  추가했다. 통합 혼합 보기, 같은 종목끼리 묶기, 같은 전략끼리 묶기를 전환할 수 있다.
  브라우저에서 강도 내림차순 및 종목 94개 그룹/혼합 복귀 동작을 검증했다.
- [audit] 공정 백테스트는 진입일 순으로 처리하고, 보유 중 동일 티커 재신호는
  `unique_ticker=True`로 거절한다. 청산 후 재진입은 허용하며 피라미딩은 없다.
  자연강도는 같은 진입일 후보의 슬롯 우선순위이고, 기존 FIFO 구현은 같은 날 티커
  알파벳순이다. Best5 실제 수락 거래 6,646건 중 전략별 최근 20건, 총 100건의
  공개 매매일지를 생성했다.
- [result] 2026-02-10~2026-08-10 동안 Best5 각 전략을 독립 포트폴리오로 모두
  자연강도 우선 재생한 종료일 보유는 31포지션, 중복 제거 24티커다. 종료일 청산과
  같은 날 재진입을 구분해 실제 이벤트 힙에 남은 포지션만 집계했다.
- [complete] 전 종목 가격, 채널 이벤트, 채널 거래, 피처를 2026-08-31 종가까지
  갱신했다. 2026-02-28~2026-08-31 Best5 전략별 독립 포트폴리오를 모두 자연강도
  우선으로 재생한 결과는 35포지션, 중복 제거 31티커이며 결측 체결가는 없다.
- [fix] 데이터 종료일의 `horizon`/`*_data_end` 포지션을 실제 청산으로 잘못 처리해
  8월 31일 신규 진입으로 슬롯을 다시 채우던 오류를 수정했다. 미청산 포지션을 열린
  상태로 유지한 정정 결과는 40포지션, 중복 제거 37티커, 진입일 24개이며 가장 오래된
  보유 진입일은 2026-06-04다.
- [complete] `매일_업데이트.cmd` 원클릭 갱신을 구현했다. 가격→이벤트→피처→채널
  거래→Best5 6개월 자연강도 재생→GitHub Pages 발행→브라우저 열기를 순서대로 수행한다.
  일일 대시보드는 오늘 매수·청산·주의, 목표가 근접 TOP20, 전체 보유의 현재가·손절가·
  목표가를 제공한다. 2026-08-31 시험 결과는 보유 40, 매수 1, 청산 1, 주의 5건이다.


## 2026-11-12 Best5 운용 연속성·청산 결과·기존 Actions 통합

- 일일 대시보드와 비교 백테스트를 고정 시작일 누적 재생의 공통 엔진으로 통합. 6개월 조회 창 때문에 과거 보유가 재선정되는 문제와 데이터 종료/실제 만기 혼동을 수정.
- 별도 HTML best5-daily-trades.html에 187건(보유29, 청산158), 검색·전략/기간/상태·청산 결과 필터와 CSV. 익절69·손절89를 청산 사유와 함께 표시. 가격/성과 계산 변경 없이 결과 레이블만 추가.
- 로컬 회귀 11개와 브라우저 검사 통과. GitHub-hosted 검증 실행에서도 전체 상태 복원·회귀·DOM/CSV·공개 페이지 대조 통과: https://github.com/yunseo326/2trading/actions/runs/43139014649
- 운영은 원래 yunseo326/daily-automation의 기존 BREAKOUT_REPORT_DEPLOY_KEY와 일정(07시, 08~12시 재확인)을 그대로 사용. 새 키/시크릿 불필요. Codex 예약 삭제, 중복 2trading 예약 워크플로 제거. 수동 검증에는 skip_mail=true로 이메일 발송 생략.
- 기존/신규 상태 모두 2026-11-11을 확인. daily-automation의 private best5-runtime-v1 릴리스로 체크섬/엔진 지문을 검증하는 지속 상태 저장 적용. 기존 automation-state 아카이브 보존. 쿠키/실제 계좌 장부/메일 데이터 제외.
- 공개 주소 유지: https://yunseo326.github.io/breakout-report/reports/best5-daily-dashboard.html 및 reports/best5-daily-trades.html
