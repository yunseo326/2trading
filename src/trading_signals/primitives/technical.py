"""
features/technical.py
======================
OHLCV에서 계산하는 기술적 선행지표 (RSI, 일목균형표).

둘 다 표준 **trailing**(오른쪽 정렬) rolling/ewm 연산이라 구조적으로 인과적이다 —
시점 t의 값은 t까지의 데이터만으로 정해지고, t 이후 데이터를 잘라내도 절대 바뀌지
않는다(`strategy/trendlines_with_breaks.py:find_pivots`의 중앙정렬 rolling과는
다르다 — 그쪽은 `.shift()` 보정이 있어야 인과적이 된다).

일목균형표 주의사항
-------------------
차트에서는 관례적으로 Senkou Span A/B를 **26봉 앞으로 시프트해서** 그린다("지금
보이는 구름은 26봉 전 데이터로 그린 것"). 여기서는 그 반대로, 해당 봉 시점까지의
High/Low만으로 계산한 "그 시점의 구름값"을 시프트 없이 그대로 쓴다. 이게 T-1
피처로서 가장 최신의, 완전히 인과적인 구름값이다. 나중에 "차트와 똑같이 보이게
하자"며 순방향 시프트를 넣으면 오히려 미래 정보가 섞여 들어오니 절대 넣지 말 것.
"""

from __future__ import annotations

import numpy as np
import pandas as pd


def compute_rsi(df: pd.DataFrame, period: int = 14, source_col: str = "Close") -> pd.Series:
    """Wilder RSI.

    `ewm(alpha=1/period, adjust=False)`는 매 출력이 직전 출력 + 현재 입력에만
    의존하는 재귀식(Wilder의 원래 평활법과 동일, 단순 EMA의 alpha=2/(period+1)와는
    다름)이라 구조적으로 인과적이다.

    엣지 케이스: avg_loss==0(손실 없음)이면 RSI=100. avg_gain==avg_loss==0
    (완전 횡보)이면 0/0이라 정의되지 않으므로 중립값 50으로 채운다.
    """
    price = df[source_col].astype(float)
    delta = price.diff()
    gain = delta.clip(lower=0.0)
    loss = -delta.clip(upper=0.0)

    avg_gain = gain.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()
    avg_loss = loss.ewm(alpha=1.0 / period, min_periods=period, adjust=False).mean()

    rs = avg_gain / avg_loss.replace(0.0, np.nan)
    rsi = 100.0 - 100.0 / (1.0 + rs)
    rsi = rsi.where(avg_loss != 0.0, 100.0)
    rsi = rsi.mask((avg_gain == 0.0) & (avg_loss == 0.0), 50.0)
    rsi.name = f"rsi_{period}"
    return rsi


def compute_ichimoku_raw(
    df: pd.DataFrame, tenkan: int = 9, kijun: int = 26, senkou_b: int = 52
) -> pd.DataFrame:
    """Tenkan/Kijun/Senkou A/B를 순방향 시프트 없이 계산한다.

    각 라인은 "최근 N봉 고가·저가의 중간값"(trailing, 현재 봉 포함) — 표준
    정의 그대로이며 시프트가 전혀 없으므로 df와 같은 인덱스 길이로 반환된다.
    """
    high = df["High"].astype(float)
    low = df["Low"].astype(float)

    def mid(length: int) -> pd.Series:
        return (high.rolling(length).max() + low.rolling(length).min()) / 2.0

    tenkan_line = mid(tenkan)
    kijun_line = mid(kijun)
    senkou_a = (tenkan_line + kijun_line) / 2.0
    senkou_b_line = mid(senkou_b)

    return pd.DataFrame(
        {
            "tenkan": tenkan_line.to_numpy(),
            "kijun": kijun_line.to_numpy(),
            "senkou_a": senkou_a.to_numpy(),
            "senkou_b": senkou_b_line.to_numpy(),
        }
    )


def ichimoku_features(
    df: pd.DataFrame,
    ichi: pd.DataFrame,
    cloud_pos_clip: tuple[float, float] = (-50.0, 150.0),
) -> pd.DataFrame:
    """`compute_ichimoku_raw()` 결과에서 실제 분석에 쓸 파생 피처를 뽑는다.

    Chikou span(후행스팬)은 본질적으로 Close[t] vs Close[t-26]인 모멘텀 피처라
    일목균형표 고유의 정보가 아니므로 이번엔 포함하지 않는다.
    """
    close = df["Close"].astype(float).to_numpy()
    tenkan = ichi["tenkan"].to_numpy()
    kijun = ichi["kijun"].to_numpy()
    senkou_a = ichi["senkou_a"].to_numpy()
    senkou_b = ichi["senkou_b"].to_numpy()

    cloud_top = np.maximum(senkou_a, senkou_b)
    cloud_bottom = np.minimum(senkou_a, senkou_b)
    cloud_valid = ~(np.isnan(cloud_top) | np.isnan(cloud_bottom))

    price_vs_cloud = np.where(
        cloud_valid & (close > cloud_top), "above",
        np.where(cloud_valid & (close < cloud_bottom), "below",
                 np.where(cloud_valid, "inside", None)),
    )

    cloud_width = cloud_top - cloud_bottom
    cloud_pos_pct = np.where(
        cloud_valid & (cloud_width != 0),
        (close - cloud_bottom) / np.where(cloud_width != 0, cloud_width, np.nan) * 100.0,
        np.nan,
    )
    cloud_pos_pct = np.clip(cloud_pos_pct, cloud_pos_clip[0], cloud_pos_clip[1])

    tk_valid = ~(np.isnan(tenkan) | np.isnan(kijun))
    diff = tenkan - kijun
    tenkan_kijun_state = np.where(
        tk_valid & (diff > 0), "bull",
        np.where(tk_valid & (diff < 0), "bear",
                 np.where(tk_valid, "flat", None)),
    )
    tenkan_kijun_diff_pct = np.where(
        tk_valid & (kijun != 0), diff / np.where(kijun != 0, kijun, np.nan) * 100.0, np.nan
    )

    return pd.DataFrame(
        {
            "cloud_top": cloud_top,
            "cloud_bottom": cloud_bottom,
            "price_vs_cloud": price_vs_cloud,
            "cloud_pos_pct": cloud_pos_pct,
            "tenkan_kijun_state": tenkan_kijun_state,
            "tenkan_kijun_diff_pct": tenkan_kijun_diff_pct,
        }
    )

