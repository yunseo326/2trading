"""
analysis_common.py
===================
`analyze_events_baseline.py`/`analyze_features_p2.py`가 공유하는 통계 헬퍼.

두 스크립트가 P1 기준선과 P2 조건부 결과를 같은 정의(부트스트랩 반복수·RNG시드·
부호규칙)로 계산해야 서로 비교 가능한 숫자가 나온다. 각자 복사해서 쓰면 한쪽만
수정됐을 때 조용히 어긋날 수 있어 여기 하나로 모아둔다.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

# 부트스트랩 반복. 표본이 수만 건이라 2000이면 충분히 안정적이다.
N_BOOT = 2000
RNG = np.random.default_rng(42)


def boot_ci(x: np.ndarray, stat=np.mean, alpha: float = 0.05) -> tuple[float, float]:
    """평균의 부트스트랩 신뢰구간. 표본이 적으면 (nan, nan)."""
    x = x[~np.isnan(x)]
    if len(x) < 30:
        return (np.nan, np.nan)
    idx = RNG.integers(0, len(x), size=(N_BOOT, len(x)))
    stats = stat(x[idx], axis=1)
    return (float(np.quantile(stats, alpha / 2)), float(np.quantile(stats, 1 - alpha / 2)))


def signed(df: pd.DataFrame, col: str) -> pd.Series:
    """전방수익률을 '이탈 방향이 맞았으면 +'가 되도록 부호를 맞춘다."""
    return np.where(df["side"] == "above", df[col], -df[col])
