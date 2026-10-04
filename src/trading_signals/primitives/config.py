"""
config.py
=========
Machine Learning Regression Trend(RANSAC, 로그 스케일)와
Trendlines with Breaks 두 인디케이터에서 쓰는 모든 조절값을 한 곳에 모아둔 파일.

각 값이 원본 Pine Script의 어떤 input과 대응하는지 주석에 표시해뒀습니다.
값을 바꿀 때는 이 파일만 수정하면 되고, 계산 로직 파일(ml_regression_trend.py,
trendlines_with_breaks.py)은 건드릴 필요가 없습니다.

주의: 아래 기본값들은 원본 Pine 스크립트의 input 기본값을 그대로 옮긴 것입니다.
실제로 어떤 값이 윤서님 종목/타임프레임에 적합한지는 백테스트로 검증이 필요합니다.
"""

from dataclasses import dataclass


# ─────────────────────────────────────────────────────────────
# 1. Machine Learning Regression Trend (RANSAC, 로그 스케일) 파라미터
#    원본: "Machine Learning Regression Trend [LuxAlgo]" (로그 스케일 수정본)
# ─────────────────────────────────────────────────────────────
@dataclass
class MLRegressionConfig:
    # length : 회귀 계산에 쓸 봉(bar) 개수. Pine의 `length = input.int(100, minval=5)`
    #          use_full_range=True 이면 이 값은 무시됩니다.
    length: int = 100

    # use_full_range : True로 두면 length를 무시하고 데이터 전체(처음~끝)를
    #                  회귀 계산 구간으로 사용합니다.
    #                  주의: 원본 Pine 스크립트에는 없는 옵션이며, 이 인디케이터는
    #                  원래 "직선 하나"만 적합시키는 방식이라 구간이 길어질수록
    #                  여러 추세 국면이 섞여 결과 신뢰도가 떨어질 수 있습니다.
    #                  장기 파동 전체를 한눈에 개관하고 싶을 때 등 제한적으로 쓰는 걸 권장합니다.
    use_full_range: bool = False

    # width_mult : RMSE에 곱해 채널 폭을 정하는 배율. Pine의 `widthMult`
    width_mult: float = 2.0

    # source_col : 회귀에 쓸 가격 컬럼. Pine의 `src = input(close, 'Source')`
    #              'Close', 'Open', 'High', 'Low' 중 선택 (yfinance 컬럼명 기준)
    source_col: str = "Close"

    # use_log : True면 log(price) 기준으로 회귀. 로그 버전 Pine 스크립트에 대응.
    #           False로 두면 원본(선형 가격) 버전으로 동작.
    use_log: bool = True

    # ── RANSAC 관련 ──
    # min_inliers : 최종 모델로 채택하기 위한 최소 inlier 개수. Pine의 `inlineN`
    min_inliers: int = 10

    # error_type : 'auto' (평균 변동성 기반 자동 threshold) 또는 'fixed' (고정값)
    #              Pine의 `errorType`
    error_type: str = "auto"  # 'auto' | 'fixed'

    # min_error : error_type='auto'일 때는 배율(倍率), 'fixed'일 때는 절대값.
    #             Pine의 `minError`
    #             - use_log=True + error_type='fixed'인 경우, 이 값의 단위는
    #               "로그 가격 차이"이며 근사적으로 %변동과 비슷합니다.
    #               (작은 값일 때만 근사가 정확함. 예: 0.02 ≈ 약 2% 변동)
    min_error: float = 1.0

    # max_iter : RANSAC 무작위 반복 최대 횟수. Pine의 `maxIter`
    #            sklearn의 RANSACRegressor(max_trials=...)에 대응
    max_iter: int = 10000

    # random_seed : 재현 가능한 결과를 원하면 정수 지정, 매번 다른 결과를 원하면 None
    #               (Pine 원본에는 없는 개념 - math.random()에 시드 고정 불가하기 때문.
    #                Python 구현에서는 재현성을 위해 추가함)
    random_seed: int | None = 42


# ─────────────────────────────────────────────────────────────
# 2. Trendlines with Breaks 파라미터
#    원본: "Trendlines with Breaks [LuxAlgo]"
# ─────────────────────────────────────────────────────────────
@dataclass
class TrendlinesConfig:
    # length : 피벗(스윙 고점/저점) 감지에 쓰는 좌우 봉 개수.
    #          Pine의 `length = input.int(14, 'Swing Detection Lookback')`
    #          ta.pivothigh(length, length)에서 좌우 대칭으로 사용됨
    length: int = 14

    # mult : 기울기(slope) 값에 곱하는 배율. Pine의 `mult = input.float(1., 'Slope')`
    mult: float = 1.0

    # calc_method : 기울기 계산 방식. Pine의 `calcMethod`
    #               'atr'    : ATR(변동성) 기반
    #               'stdev'  : 표준편차 기반
    #               'linreg' : 선형회귀 기울기 기반
    calc_method: str = "atr"  # 'atr' | 'stdev' | 'linreg'

    # backpaint : True면 피벗이 확정된 과거 시점 기준으로 라인을 그림(시각적으로 깔끔,
    #             그러나 실시간 신호로는 미사용 권장).
    #             False면 현재 봉 기준으로 당겨서 그림(실시간 신호용).
    #             Pine의 `backpaint = input(true, ...)`
    backpaint: bool = True

    # use_full_range : 이 인디케이터는 구조상 원래도 항상 데이터 전체(처음~끝)를
    #                  순회하며 순차적으로 라인을 갱신합니다 (length는 피벗 감지용
    #                  좌우 봉 수일 뿐, 계산 범위를 제한하는 값이 아닙니다).
    #                  즉 이 값은 실제 계산에 영향을 주지 않지만, ML Regression
    #                  Trend와 설정 방식을 통일하고 "지금 전체 범위로 도는 중"임을
    #                  명시적으로 표시하기 위한 용도로 넣어뒀습니다.
    use_full_range: bool = True

    # use_log : True면 log(price) 기준으로 계산. (원본 Pine 스크립트는 로그 미지원,
    #           Python 구현에 추가한 옵션)
    use_log: bool = False


# ─────────────────────────────────────────────────────────────
# 3. 공통 데이터 수집 파라미터 (yfinance)
# ─────────────────────────────────────────────────────────────
@dataclass
class DataConfig:
    ticker: str = "AAPL"
    period: str = "1y"       # yfinance period: '6mo', '1y', '2y', '5y', 'max' 등
    interval: str = "1d"     # '1d', '1wk', '1mo' 등 — 장기 파동 분석엔 '1wk'/'1mo' 권장


# ─────────────────────────────────────────────────────────────
# 4. 멀티 타임프레임 설정 (일봉/주봉/월봉을 한 번에 계산하고 싶을 때)
# ─────────────────────────────────────────────────────────────
# yfinance interval별로 권장되는 period 매핑.
# 주의: yfinance는 일부 (period, interval) 조합에서 에러가 나는 경우가 알려져 있어서
# (예: period='max' + interval='1wk' 조합에서 실패 사례 보고됨), interval마다
# 안전하게 검증된 period를 직접 지정해두는 방식을 씁니다.
# 값을 바꾸고 싶으면 아래 딕셔너리만 수정하면 됩니다.
TIMEFRAME_PERIOD_MAP: dict[str, str] = {
    "1d":  "2y",    # 일봉: 최근 2년
    "1wk": "10y",   # 주봉: 최근 10년
    "1mo": "max",   # 월봉: 전체 히스토리 (월봉은 데이터 개수가 적어 max로 받아도 가벼움)
}

# 여러 타임프레임을 한 번에 계산하고 싶을 때 쓰는 리스트.
# 여기 넣은 interval들이 순서대로 fetch_multi_timeframe_data()에서 처리됩니다.
# 예: ["1d", "1wk", "1mo"]  →  일봉/주봉/월봉 전부
#     ["1mo"]                →  월봉만 (장기 파동 개관용, 계산량 최소화)
MULTI_TIMEFRAME_INTERVALS: list[str] = ["1d", "1wk", "1mo"]


# ─────────────────────────────────────────────────────────────
# 5. RSI 파라미터
# ─────────────────────────────────────────────────────────────
@dataclass
class RSIConfig:
    period: int = 14          # Wilder 표준 기본값
    source_col: str = "Close"


# ─────────────────────────────────────────────────────────────
# 6. 일목균형표(Ichimoku) 파라미터
# ─────────────────────────────────────────────────────────────
@dataclass
class IchimokuConfig:
    tenkan: int = 9
    kijun: int = 26
    senkou_b: int = 52
    # cloud_pos_clip : cloud_pos_pct의 상하한(%). 구름이 얇을 때(senkou_a≈senkou_b)
    #                  분모가 0에 가까워지며 값이 발산하는 것을 막는다.
    cloud_pos_clip: tuple[float, float] = (-50.0, 150.0)


# ─────────────────────────────────────────────────────────────
# 7. 수평 지지/저항 파라미터
# ─────────────────────────────────────────────────────────────
@dataclass
class SRConfig:
    length: int = 14          # 피벗 탐지 좌우 봉수 (find_pivots와 동일 의미)
    lookback: int = 120       # 이보다 오래된 피벗은 낡은 지지/저항으로 보고 무시


# ─────────────────────────────────────────────────────────────
# 8. 피보나치 되돌림 파라미터
# ─────────────────────────────────────────────────────────────
@dataclass
class FibonacciConfig:
    lookback: int = 120       # 스윙 고점/저점을 찾을 trailing 구간(봉수)


# ─────────────────────────────────────────────────────────────
# 9. 더블바텀/더블탑 파라미터
# ─────────────────────────────────────────────────────────────
@dataclass
class DoublePatternConfig:
    tolerance_pct: float = 1.5    # 두 저점(고점) 가격이 이 % 이내면 "비슷하다"로 판정
    min_rebound_pct: float = 3.0  # 두 피벗 사이 반등/눌림이 이 % 이상이어야 패턴 인정
    confirm_window: int = 10      # 패턴 확정 후 이 봉수만큼 "최근 패턴"으로 표시


# ─────────────────────────────────────────────────────────────
# 10. 실적발표 근접도 파라미터
# ─────────────────────────────────────────────────────────────
@dataclass
class EarningsConfig:
    limit: int = 40           # yfinance get_earnings_dates 조회 개수
    max_age_days: int = 7     # 캐시 유효기간 — 실적은 분기 단위라 가격보다 길게


# 기본 설정 인스턴스 (import해서 바로 사용 가능)
ML_REGRESSION_CONFIG = MLRegressionConfig()
TRENDLINES_CONFIG = TrendlinesConfig()
DATA_CONFIG = DataConfig()
RSI_CONFIG = RSIConfig()
ICHIMOKU_CONFIG = IchimokuConfig()
SR_CONFIG = SRConfig()
FIBONACCI_CONFIG = FibonacciConfig()
DOUBLE_PATTERN_CONFIG = DoublePatternConfig()
EARNINGS_CONFIG = EarningsConfig()

