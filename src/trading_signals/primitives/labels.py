"""
events/labels.py
================
이벤트의 "그 뒤에 무슨 일이 있었나"를 매기는 결과 라벨.

**여기서 만드는 값은 전부 미래를 내다본 값이다. 절대 학습 피처로 쓰지 말 것.**
피처는 `features/` 쪽에서 T-1까지의 정보만으로 만든다.

분류 규칙은 `artifact/sp500_screener.html:2280-2296`의 JS와 동일하다:
    horizon 안에 채널 안으로 돌아오면          → reversion
    안 돌아오고 이탈 방향으로 ext_pct 이상 진행 → continuation
    그 외                                      → stall
"""

from __future__ import annotations

import numpy as np

# 이벤트 테이블의 표준 컬럼 순서. channel/trendline 양쪽이 같은 스키마로 모인다.
EVENT_COLUMNS = [
    # ── 식별 ──
    "ticker",
    "date",
    "timeframe",      # 1d | 1mo
    "source",         # channel | trendline
    "channel",        # rmse | atr | (trendline이면 빈 문자열)
    "mult",
    "fit_mode",       # static | rolling | realtime
    "side",           # above | below
    # ── 이벤트 시점 상태 ──
    "bar_idx",        # 시계열로 되돌아가기 위한 조인 키
    "close",
    "trend_price",
    "band_edge",
    "dev_pct",        # 밴드 경계 대비 초과폭(%), 이탈 방향을 +로
    # ── 결과 라벨 (미래 정보) ──
    "outcome",
    "bars_to_reversion",
    "bars_outside",
    "mfe_pct",
    "mae_pct",
]


def label_events(
    close: np.ndarray,
    outside: np.ndarray,
    idx: int,
    side: int,
    horizon: int,
    ext_pct: float,
    fwd_bars: tuple[int, ...],
) -> dict:
    """이벤트 하나의 결과 라벨을 계산한다.

    close   : 종가 배열 (전체 시계열)
    outside : -1/0/+1 채널 이탈 상태 배열
    idx     : 이벤트가 발생한 바 인덱스
    side    : +1(상단 이탈) / -1(하단 이탈)
    horizon : 결과를 관찰할 바 수
    ext_pct : "지속" 판정 임계 (%)
    fwd_bars: 전방 수익률을 잴 바 수들 (예: (5, 10, 20, 60))

    돌아오는 dict에는 outcome / bars_to_reversion / mfe_pct / mae_pct 와
    fwd_ret_<n> 들이 들어 있다.
    """
    n = len(close)
    entry = close[idx]
    end = min(n - 1, idx + horizon)

    # 채널 복귀까지 몇 바 걸렸나 (horizon 안에서만 본다)
    bars_to_reversion = None
    for k in range(idx + 1, end + 1):
        if outside[k] == 0:
            bars_to_reversion = k - idx
            break

    # 이탈 방향을 +로 두고 재는 진행폭
    mfe = 0.0
    mae = 0.0
    for k in range(idx + 1, end + 1):
        move = (close[k] / entry - 1.0) * side
        if move > mfe:
            mfe = move
        if move < mae:
            mae = move

    if bars_to_reversion is not None:
        outcome = "reversion"
    else:
        move = (close[end] / entry - 1.0) * side
        outcome = "continuation" if move >= ext_pct / 100.0 else "stall"

    # 관찰기간 중 채널 **밖에** 머문 총 봉수.
    # `bars_to_reversion`(처음 복귀까지)만으로는 "잠깐 발을 들였다 다시 나간" 경우와
    # "완전히 되돌아온" 경우가 구분되지 않는다. 일봉에서는 31%가 1봉 만에 복귀로
    # 찍히기 때문에 3분류 라벨이 사실상 무의미해지는데, 이 값은 그 사이를 메운다.
    # 사후에 유도할 수 없으므로 여기서 같이 기록한다.
    span = outside[idx : end + 1]
    bars_outside = int(np.count_nonzero(span != 0))

    out = {
        "outcome": outcome,
        "bars_to_reversion": bars_to_reversion,
        "bars_outside": bars_outside,
        "mfe_pct": mfe * 100.0,
        "mae_pct": mae * 100.0,
    }

    # 전방 수익률은 부호를 뒤집지 않는다 (원가격 기준 등락률).
    # 이탈 방향 기준으로 보고 싶으면 side를 곱해서 쓰면 된다.
    for h in fwd_bars:
        k = idx + h
        out[f"fwd_ret_{h}"] = (
            float((close[k] / entry - 1.0) * 100.0) if k <= n - 1 else np.nan
        )

    return out

