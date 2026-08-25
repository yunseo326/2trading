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
