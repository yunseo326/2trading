"""
features/calendar.py
=====================
날짜에서만 뽑는 캘린더 피처.

가격 데이터가 전혀 필요 없다 — 미래 봉의 날짜도 이미 알 수 있는 값이므로
"룩어헤드가 있을 수 있는가"라는 질문 자체가 성립하지 않는 종류의 피처다.
"""

from __future__ import annotations

import pandas as pd


def add_calendar_features(df: pd.DataFrame) -> pd.DataFrame:
    """df(DatetimeIndex)에서 month/quarter/day_of_week를 뽑는다.

    df와 같은 길이, 기본 정수 인덱스(0..n-1)인 DataFrame을 반환한다
    (호출부에서 다른 피처들과 `pd.concat(axis=1)`하기 편하도록).
    """
    idx = df.index
    return pd.DataFrame(
        {
            "month": idx.month.to_numpy(),
            "quarter": idx.quarter.to_numpy(),
            "day_of_week": idx.dayofweek.to_numpy(),  # 0=월 .. 4=금
        }
    )
