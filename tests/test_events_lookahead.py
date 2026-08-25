"""
test_events_lookahead.py
========================
이탈 이벤트 생성기에 룩어헤드가 없는지 검증한다.

핵심 명제 (접두사 일관성):
    시계열을 시점 t에서 잘라 계산한 결과가, 전체 데이터로 계산한 결과의
    앞부분과 **완전히 같아야** 한다. 하나라도 다르면 시점 t의 값이 t 이후
    데이터에 의존한다는 뜻이고, 그게 곧 룩어헤드다.

`fit_mode="static"`은 정의상 이 성질을 만족하지 않는다(구간 전체를 한 번에
적합하므로). 그래서 static이 실제로 **실패하는지**도 같이 확인한다 —
"룩어헤드가 있다"는 진단이 맞는지 검증하는 셈이다.

실행: pytest tests/test_events_lookahead.py -v
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from events.channel import (  # noqa: E402
    build_series_from_ohlcv,
    log_true_range,
    rolling_log_atr,
    scan_channel_events,
    window_average_atr,
)

WINDOW = 60
REFIT_EVERY = 10
ATR_LENGTH = 14
FWD_BARS = (1, 3, 6, 12)


def synthetic_ohlcv(n: int = 400, seed: int = 7) -> pd.DataFrame:
    """추세 + 노이즈 + 중간에 레짐 전환이 있는 합성 시계열.

    실데이터를 쓰면 네트워크/캐시에 의존하고, 채널을 벗어나는 구간이 있는지도
    보장할 수 없다. 이탈이 반드시 생기도록 후반부에 급락 구간을 심어 둔다.
    """
    rng = np.random.default_rng(seed)
    drift = np.linspace(0.0, 0.6, n)
    shock = np.where(np.arange(n) > int(n * 0.7), -0.45, 0.0)
    log_close = 4.0 + drift + shock + np.cumsum(rng.normal(0, 0.012, n))
    close = np.exp(log_close)

    spread = close * rng.uniform(0.004, 0.02, n)
    high = close + spread
    low = close - spread
    open_ = close * (1 + rng.normal(0, 0.004, n))

    idx = pd.bdate_range("2015-01-01", periods=n)
    return pd.DataFrame(
        {"Open": open_, "High": high, "Low": low, "Close": close,
         "Volume": rng.integers(1e6, 5e6, n)},
        index=idx,
    )


@pytest.fixture(scope="module")
def df() -> pd.DataFrame:
    return synthetic_ohlcv()


def _build(frame: pd.DataFrame, fit_mode: str):
    return build_series_from_ohlcv(
        "TEST", frame, "1d", fit_mode=fit_mode,
        window=WINDOW, refit_every=REFIT_EVERY, atr_length=ATR_LENGTH,
    )


# ─────────────────────────────────────────────────────────────
# 로그 ATR 기본 성질
# ─────────────────────────────────────────────────────────────
def test_log_true_range_first_bar_is_high_low(df):
    tr = log_true_range(df["High"].to_numpy(), df["Low"].to_numpy(), df["Close"].to_numpy())
    assert tr[0] == pytest.approx(np.log(df["High"].iloc[0]) - np.log(df["Low"].iloc[0]))
    assert (tr >= 0).all()


def test_log_true_range_depends_only_on_past(df):
    """TR[i]는 i와 i-1만 쓴다 — 뒤를 잘라도 앞이 안 변해야 한다."""
    full = log_true_range(df["High"].to_numpy(), df["Low"].to_numpy(), df["Close"].to_numpy())
    cut = 200
    part = log_true_range(
        df["High"].to_numpy()[:cut], df["Low"].to_numpy()[:cut], df["Close"].to_numpy()[:cut]
    )
    np.testing.assert_array_equal(full[:cut], part)


def test_rolling_atr_leading_nans(df):
    tr = log_true_range(df["High"].to_numpy(), df["Low"].to_numpy(), df["Close"].to_numpy())
    atr = rolling_log_atr(tr, ATR_LENGTH)
    assert np.isnan(atr[: ATR_LENGTH - 1]).all()
    assert not np.isnan(atr[ATR_LENGTH - 1 :]).any()
    # 정의대로 단순평균인지 한 지점 직접 검산
    i = 100
    assert atr[i] == pytest.approx(tr[i - ATR_LENGTH + 1 : i + 1].mean())


def test_window_average_atr_is_nan_when_too_short():
    tr = np.array([0.01, 0.02, 0.03])
    assert np.isnan(window_average_atr(tr, ATR_LENGTH))


# ─────────────────────────────────────────────────────────────
# 접두사 일관성 = 룩어헤드 없음
# ─────────────────────────────────────────────────────────────
@pytest.mark.parametrize("cut", [150, 233, 300, 399])
def test_rolling_fit_is_prefix_consistent(df, cut):
    """롤링 모드: 잘라서 계산한 값이 전체 계산의 앞부분과 완전히 같아야 한다."""
    full = _build(df, "rolling")
    part = _build(df.iloc[:cut], "rolling")
    assert part is not None

    for field in ("trend_log", "rmse", "atr"):
        a = getattr(full, field)[:cut]
        b = getattr(part, field)
        np.testing.assert_allclose(a, b, rtol=0, atol=0, equal_nan=True,
                                   err_msg=f"{field}가 절단 시점에 따라 달라짐")


@pytest.mark.parametrize("cut", [200, 320])
def test_rolling_events_are_prefix_consistent(df, cut):
    """이벤트 검출 자체도 접두사 일관성을 가져야 한다.

    결과 라벨(outcome/mfe/fwd)은 정의상 미래를 보므로 비교에서 제외하고,
    "언제 어떤 이탈이 있었나"만 본다.
    """
    horizon = 20
    full = scan_channel_events(_build(df, "rolling"), horizon, 10.0, FWD_BARS)
    part = scan_channel_events(_build(df.iloc[:cut], "rolling"), horizon, 10.0, FWD_BARS)

    def keys(events, limit):
        return {
            (e["ticker"], e["channel"], e["mult"], e["side"], e["date"])
            for e in events
            if e["bar_idx"] < limit
        }

    assert keys(full, cut) == keys(part, cut)


def test_static_fit_is_NOT_prefix_consistent(df):
    """static 모드에는 룩어헤드가 있다 — 진단이 맞는지 확인하는 음성 대조군.

    이 테스트가 실패한다면 static이 롤링처럼 동작한다는 뜻이라
    두 모드를 나눈 전제 자체를 다시 봐야 한다.
    """
    cut = 250
    full = _build(df, "static")
    part = _build(df.iloc[:cut], "static")
    assert not np.allclose(full.trend_log[:cut], part.trend_log, equal_nan=True), (
        "static 모드가 접두사 일관성을 가진다 — 룩어헤드 진단을 재검토할 것"
    )


# ─────────────────────────────────────────────────────────────
# 스캐너 규칙
# ─────────────────────────────────────────────────────────────
def test_events_are_transitions_only(df):
    """밖에 머무는 동안 매 바를 세지 않고, 안→밖 전이만 이벤트로 친다."""
    s = _build(df, "rolling")
    events = scan_channel_events(s, 20, 10.0, FWD_BARS)
    assert events, "합성 데이터에서 이탈이 하나도 안 나왔다 — 픽스처를 확인할 것"

    # 같은 설정 안에서 연속된 두 이벤트가 바로 옆 바일 수 없다
    # (사이에 반드시 채널 안으로 돌아온 바가 있어야 하므로).
    by_cfg: dict[tuple, list[int]] = {}
    for e in events:
        by_cfg.setdefault((e["channel"], e["mult"]), []).append(e["bar_idx"])
    for cfg, idxs in by_cfg.items():
        idxs = sorted(idxs)
        gaps = np.diff(idxs)
        assert (gaps >= 2).all(), f"{cfg}에서 연속 바 이벤트가 나옴: {idxs}"


def test_event_side_matches_price_vs_band(df):
    """side와 실제 가격-밴드 관계가 일치하고, dev_pct는 항상 양수여야 한다."""
    s = _build(df, "rolling")
    for e in scan_channel_events(s, 20, 10.0, FWD_BARS):
        if e["side"] == "above":
            assert e["close"] > e["band_edge"]
        else:
            assert e["close"] < e["band_edge"]
        assert e["dev_pct"] > 0, "dev_pct는 이탈 방향을 +로 재므로 양수여야 한다"


def test_outcome_values_are_valid(df):
    s = _build(df, "rolling")
    for e in scan_channel_events(s, 20, 10.0, FWD_BARS):
        assert e["outcome"] in {"reversion", "continuation", "stall"}
        if e["outcome"] == "reversion":
            assert e["bars_to_reversion"] is not None
        else:
            assert e["bars_to_reversion"] is None


def test_no_events_before_first_fit(df):
    """창이 안 찬 구간에는 채널이 없으므로 이벤트도 없어야 한다."""
    s = _build(df, "rolling")
    assert np.isnan(s.trend_log[: WINDOW - 1]).all()
    for e in scan_channel_events(s, 20, 10.0, FWD_BARS):
        assert e["bar_idx"] >= WINDOW - 1
