"""Causal pattern state machines extracted without stop/fill semantics."""
import numpy as np
import pandas as pd

def double_bottom_breakout(df: pd.DataFrame, pivot_order: int = 10, bottom_tolerance_pct: float = 0.03,
                           min_peak_pct: float = 0.03, min_gap_days: int = 10, max_gap_days: int = 120,
                           atr_period: int = 14) -> pd.DataFrame:
    """S19 (2026-07-22, 웹서치 발굴 — Double Bottom, QuantConnect/iQuant 등 다수 소스가
    표준으로 소개하는 pivot-point 기반 패턴 인식, SOURCES.md 참고). 순수 대응형(reactive):
    두 번째 저점이 실제로 확정되고 그 사이 고점("목선", neckline)을 종가가 실제로 돌파한
    날에만 진입 — 목선을 미리 예측하지 않는다.

    피벗 탐지는 룩어헤드 없이 인과적으로 계산한다: day t 시점에 "t-pivot_order일이
    피벗 저점/고점이었는지"를 판단하려면 그 앞뒤로 pivot_order일씩의 데이터가 필요한데,
    day t까지는 [t-2*pivot_order, t] 구간만 알 수 있으므로 그 구간의 최소/최대가
    정확히 t-pivot_order일에서 나왔는지만 확정할 수 있다(그 이후는 아직 모르는 미래).

    패턴 조건: 저점1 확정 -> 그 사이 고점(목선, 저점1 대비 min_peak_pct 이상 높음)
    확정 -> 저점2 확정(저점1과 bottom_tolerance_pct 이내로 비슷한 높이, 저점1로부터
    min_gap_days~max_gap_days 이내 간격) -> 그 이후 종가가 목선을 넘는 첫날 진입.
    스탑 = 두 저점 중 낮은 쪽(자연스러운 무효화 지점)과 ATR/STOP_FLOOR_PCT 하한 중
    더 넓은(먼) 쪽 — S10_turtle_soup_reversal과 동일 관례(스탑이 너무 타이트해지지
    않게 하한을 둠).
    """
    n = len(df)
    close = df["close"].to_numpy()
    low = df["low"].to_numpy()
    high = df["high"].to_numpy()

    window = 2 * pivot_order + 1
    if n < window:
        return pd.Series(False, index=df.index)

    roll_min = df["low"].rolling(window).min().to_numpy()
    roll_max = df["high"].rolling(window).max().to_numpy()
    low_shifted = df["low"].shift(pivot_order).to_numpy()
    high_shifted = df["high"].shift(pivot_order).to_numpy()
    is_pivot_low = low_shifted == roll_min
    is_pivot_high = high_shifted == roll_max

    entry = np.zeros(n, dtype=int)
    stop_price = np.full(n, np.nan)

    trough1_idx = trough1_price = None
    peak_price = None
    trough2_idx = trough2_price = None
    neckline = None
    awaiting_breakout = False

    for t in range(window - 1, n):
        pivot_date_idx = t - pivot_order
        if is_pivot_low[t]:
            p_price = low[pivot_date_idx]
            gap = pivot_date_idx - trough1_idx if trough1_idx is not None else None
            if (trough1_idx is not None and peak_price is not None and not awaiting_breakout
                    and gap is not None and min_gap_days <= gap <= max_gap_days
                    and abs(p_price - trough1_price) / trough1_price <= bottom_tolerance_pct
                    and (peak_price - min(trough1_price, p_price)) / min(trough1_price, p_price) >= min_peak_pct):
                trough2_idx, trough2_price = pivot_date_idx, p_price
                neckline = peak_price
                awaiting_breakout = True
            else:
                trough1_idx, trough1_price = pivot_date_idx, p_price
                peak_price = None
                awaiting_breakout = False
        if is_pivot_high[t] and trough1_idx is not None and not awaiting_breakout:
            p_price = high[pivot_date_idx]
            if peak_price is None or p_price > peak_price:
                peak_price = p_price

        if awaiting_breakout and t > trough2_idx and close[t] > neckline:
            entry[t] = 1
            stop_price[t] = min(trough1_price, trough2_price)
            trough1_idx = trough1_price = peak_price = trough2_idx = trough2_price = neckline = None
            awaiting_breakout = False

    return pd.Series(entry == 1, index=df.index)

def inverse_head_and_shoulders_breakout(df: pd.DataFrame, pivot_order: int = 10,
                                        shoulder_tolerance_pct: float = 0.05,
                                        head_depth_pct: float = 0.03, min_peak_pct: float = 0.02,
                                        min_gap_days: int = 15, max_gap_days: int = 180,
                                        atr_period: int = 14) -> pd.DataFrame:
    """S20 (2026-07-24, 웹서치 발굴 — Inverse Head & Shoulders, QuantConnect/QuantInsti 등
    다수 소스가 소개하는 5점 pivot 구조: 왼쪽어깨(저점1)-목선점1(고점1)-머리(더 낮은
    저점2)-목선점2(고점2)-오른쪽어깨(저점1과 비슷한 높이의 저점3), 이후 종가가 목선을
    돌파하면 진입. `double_bottom_breakout`(S19)의 2점(저점-저점) 구조를 5점으로 확장한
    것 — 피벗 탐지·인과성(룩어헤드 없음) 로직은 동일(SOURCES.md 참고), 상태머신만 확장.

    순수 대응형(reactive): 다섯 번째 피벗(오른쪽 어깨)까지 전부 확정되고 종가가 목선을
    실제로 돌파한 날에만 진입 — 목선 방향을 미리 예측하지 않는다.

    상태 전이(피벗 저점/고점이 새로 확정될 때마다):
      0(저점1 대기) -> 저점1 확정 -> 1(고점1 대기)
      1 -> 고점1이 저점1보다 min_peak_pct 이상 높으면 확정 -> 2(머리 대기)
      2 -> 새 저점이 저점1보다 head_depth_pct 이상 더 낮으면 머리로 확정 -> 3(고점2 대기)
           아니면(충분히 안 낮으면) 이 저점을 새 저점1로 놓고 처음부터 재시작(state=1)
      3 -> 고점2가 머리보다 min_peak_pct 이상 높으면 확정 -> 4(오른쪽어깨 대기)
      4 -> 새 저점이 (a) 머리보다 head_depth_pct 이상 높고 (b) 저점1과
           shoulder_tolerance_pct 이내로 비슷하고 (c) 저점1로부터 min~max_gap_days
           이내면 오른쪽어깨로 확정 -> 5(돌파 대기)
           아니면 이 저점을 새 저점1로 놓고 재시작(state=1)
      5 -> 종가가 목선(=min(고점1,고점2), 더블바텀과 동일하게 보수적으로 낮은 쪽 채택)을
           넘는 첫날 진입, 스탑=오른쪽어깨 저점(자연스러운 무효화 지점, ATR/STOP_FLOOR_PCT
           하한과 비교해 더 넓은 쪽 사용)
    """
    n = len(df)
    close = df["close"].to_numpy()
    low = df["low"].to_numpy()
    high = df["high"].to_numpy()

    window = 2 * pivot_order + 1
    if n < window:
        return pd.Series(False, index=df.index)

    roll_min = df["low"].rolling(window).min().to_numpy()
    roll_max = df["high"].rolling(window).max().to_numpy()
    low_shifted = df["low"].shift(pivot_order).to_numpy()
    high_shifted = df["high"].shift(pivot_order).to_numpy()
    is_pivot_low = low_shifted == roll_min
    is_pivot_high = high_shifted == roll_max

    entry = np.zeros(n, dtype=int)
    stop_price = np.full(n, np.nan)

    state = 0
    shoulder1_idx = shoulder1_price = None
    peak1_price = None
    head_price = None
    peak2_price = None
    shoulder2_idx = shoulder2_price = None
    neckline = None

    def reset_to_new_trough(idx, price):
        return idx, price, None, None, None, None, None, 1

    for t in range(window - 1, n):
        pivot_date_idx = t - pivot_order

        if is_pivot_low[t]:
            p_price = low[pivot_date_idx]
            if state == 0:
                shoulder1_idx, shoulder1_price = pivot_date_idx, p_price
                state = 1
            elif state == 2:  # awaiting head
                if p_price <= shoulder1_price * (1 - head_depth_pct):
                    head_price = p_price
                    state = 3
                else:
                    (shoulder1_idx, shoulder1_price, peak1_price, head_price,
                     peak2_price, shoulder2_price, _, state) = reset_to_new_trough(pivot_date_idx, p_price)
            elif state == 4:  # awaiting right shoulder
                gap = pivot_date_idx - shoulder1_idx
                if (p_price >= head_price * (1 + head_depth_pct)
                        and abs(p_price - shoulder1_price) / shoulder1_price <= shoulder_tolerance_pct
                        and min_gap_days <= gap <= max_gap_days):
                    shoulder2_idx, shoulder2_price = pivot_date_idx, p_price
                    neckline = min(peak1_price, peak2_price)
                    state = 5
                else:
                    (shoulder1_idx, shoulder1_price, peak1_price, head_price,
                     peak2_price, shoulder2_price, _, state) = reset_to_new_trough(pivot_date_idx, p_price)
            # state 1, 3, 5: an extra trough with no intervening peak is ignored
            # (stay in the current wait state rather than restarting on noise)

        if is_pivot_high[t]:
            p_price = high[pivot_date_idx]
            if state == 1 and p_price >= shoulder1_price * (1 + min_peak_pct):
                peak1_price = p_price
                state = 2
            elif state == 3 and head_price is not None and p_price >= head_price * (1 + min_peak_pct):
                peak2_price = p_price
                state = 4

        if state == 5 and t > shoulder2_idx and close[t] > neckline:
            entry[t] = 1
            stop_price[t] = shoulder2_price
            state = 0
            shoulder1_idx = shoulder1_price = peak1_price = head_price = None
            peak2_price = shoulder2_idx = shoulder2_price = neckline = None

    return pd.Series(entry == 1, index=df.index)


