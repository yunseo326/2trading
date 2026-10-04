"""고속 재생기가 `portfolio_backtest.simulate_portfolio`와 같은 결과를 내는지 고정한다.

`fast_portfolio.fast_sim`은 카탈로그 사후평가에서 수천 번 호출되므로, 원본과
규칙이 갈리면 그 위에 쌓은 결론이 전부 흔들린다. fifo는 완전 일치를,
score_desc는 동점 정렬 차이만큼의 허용오차를 요구한다.
"""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from fast_portfolio import composite_score, day_rank, fast_sim  # noqa: E402
from portfolio_backtest import PortfolioPolicy, simulate_portfolio  # noqa: E402


def synth_trades(n: int = 400, seed: int = 7, dedup: bool = True) -> pd.DataFrame:
    """겹치는 보유구간과 같은 티커 재신호가 충분히 섞인 합성 후보.

    `dedup=True`면 같은 날 같은 티커 중복행을 지운다. 그런 중복은 두 엔진이
    **서로 다른 행**을 고를 수 있어(pandas 기본 정렬이 안정 정렬이 아님)
    결과가 갈리는데, 그건 규칙 차이가 아니라 동점 처리 차이다.
    """
    rng = np.random.default_rng(seed)
    tickers = [f"T{i:02d}" for i in range(18)]
    entry = pd.Timestamp("2015-01-05") + pd.to_timedelta(rng.integers(0, 900, n), unit="D")
    hold = rng.integers(1, 60, n)
    d = pd.DataFrame({
        "ticker": rng.choice(tickers, n),
        "entry_date": entry,
        "exit_date": entry + pd.to_timedelta(hold, unit="D"),
        "return_pct": rng.normal(1.5, 9.0, n).round(4),
        "selection_score": rng.gamma(2.0, 1.5, n).round(4),
    }).sort_values("entry_date").reset_index(drop=True)
    if dedup:
        d = d.drop_duplicates(["entry_date", "ticker"]).reset_index(drop=True)
    return d


@pytest.mark.parametrize("cap,pct", [(5, 0.20), (10, 0.10), (20, 0.05)])
def test_fifo_matches_reference_exactly(cap, pct):
    d = synth_trades()
    fast = fast_sim(d, cap, pct, "fifo")
    _, ref = simulate_portfolio(d, PortfolioPolicy("x", cap, pct, "fifo"), unique_ticker=True,
                                mark_to_market=False)

    assert fast["accepted"] == ref["n_accepted"]
    assert fast["cagr_pct"] == pytest.approx(ref["cagr_pct"], abs=1e-6)
    assert fast["max_dd_pct"] == pytest.approx(ref["max_dd_pct"], abs=1e-6)
    assert fast["final"] == pytest.approx(ref["final_capital"], rel=1e-9)


def test_same_day_duplicate_tickers_are_the_only_divergence():
    """같은 날 같은 티커 중복이 있으면 갈리고, 없애면 완전히 일치한다.

    이 성질을 고정해 두는 이유: 갈림의 원인이 규칙 차이가 아니라 동점 처리라는
    진단이 맞는지 확인하고, 나중에 진짜 규칙이 어긋나면 위 테스트가 잡게 하기 위함.
    """
    raw = synth_trades(dedup=False)
    assert raw.duplicated(["entry_date", "ticker"]).sum() > 0, "중복이 없으면 이 테스트는 무의미"

    fast_raw = fast_sim(raw, 5, 0.20, "fifo")
    _, ref_raw = simulate_portfolio(raw, PortfolioPolicy("x", 5, 0.20, "fifo"), unique_ticker=True,
                                    mark_to_market=False)
    assert fast_raw["accepted"] != ref_raw["n_accepted"]  # 갈린다

    clean = raw.drop_duplicates(["entry_date", "ticker"]).reset_index(drop=True)
    fast_clean = fast_sim(clean, 5, 0.20, "fifo")
    _, ref_clean = simulate_portfolio(clean, PortfolioPolicy("x", 5, 0.20, "fifo"), unique_ticker=True,
                                      mark_to_market=False)
    assert fast_clean["accepted"] == ref_clean["n_accepted"]
    assert fast_clean["cagr_pct"] == pytest.approx(ref_clean["cagr_pct"], abs=1e-9)


@pytest.mark.parametrize("cap,pct", [(5, 0.20), (10, 0.10)])
def test_score_desc_matches_reference_within_tie_tolerance(cap, pct):
    """동점 후보의 처리 순서만 다를 수 있으므로 CAGR 0.05%p까지 허용한다."""
    d = synth_trades(seed=11)
    fast = fast_sim(d, cap, pct, "score_desc")
    _, ref = simulate_portfolio(d, PortfolioPolicy("x", cap, pct, "score_desc"), unique_ticker=True,
                                mark_to_market=False)

    assert fast["cagr_pct"] == pytest.approx(ref["cagr_pct"], abs=0.05)
    assert abs(fast["accepted"] - ref["n_accepted"]) <= 0.02 * ref["n_accepted"]


def test_unique_ticker_is_always_enforced():
    """보유 중 같은 티커 재신호는 거절되고 거절 사유로 집계돼야 한다."""
    d = pd.DataFrame({
        "ticker": ["AAA", "AAA", "BBB"],
        "entry_date": pd.to_datetime(["2020-01-02", "2020-01-03", "2020-01-03"]),
        "exit_date": pd.to_datetime(["2020-03-01", "2020-02-01", "2020-02-01"]),
        "return_pct": [5.0, 5.0, 5.0],
        "selection_score": [1.0, 9.0, 1.0],
    })
    r = fast_sim(d, cap=10, position_pct=0.10, priority="score_desc")
    assert r["accepted"] == 2
    assert r["rej_dup"] == 1


def test_slot_cap_rejects_when_full():
    entry = pd.to_datetime(["2020-01-02"] * 5)
    d = pd.DataFrame({
        "ticker": list("ABCDE"),
        "entry_date": entry,
        "exit_date": entry + pd.Timedelta(days=30),
        "return_pct": [1.0] * 5,
        "selection_score": [5.0, 4.0, 3.0, 2.0, 1.0],
    })
    r = fast_sim(d, cap=2, position_pct=0.20, priority="score_desc")
    assert r["accepted"] == 2
    assert r["rej_cap"] == 3


def test_score_desc_picks_highest_score_first():
    """슬롯이 하나면 같은 날 최고 점수 후보만 채택돼야 한다."""
    entry = pd.to_datetime(["2020-01-02"] * 3)
    d = pd.DataFrame({
        "ticker": ["LOW", "HIGH", "MID"],
        "entry_date": entry,
        "exit_date": entry + pd.Timedelta(days=10),
        "return_pct": [-10.0, 20.0, 0.0],
        "selection_score": [1.0, 9.0, 5.0],
    })
    r = fast_sim(d, cap=1, position_pct=1.0, priority="score_desc")
    assert r["accepted"] == 1
    assert r["final"] > 100_000.0  # HIGH(+20%)를 골랐어야 한다


def test_empty_input_is_safe():
    d = pd.DataFrame(columns=["ticker", "entry_date", "exit_date", "return_pct", "selection_score"])
    r = fast_sim(d, 5, 0.2, "fifo")
    assert r["accepted"] == 0 and r["final"] == 100_000.0


def test_missing_columns_raise():
    d = pd.DataFrame({"ticker": ["A"], "entry_date": [pd.Timestamp("2020-01-01")]})
    with pytest.raises(KeyError):
        fast_sim(d, 5, 0.2, "fifo")


def test_day_rank_direction_and_composite():
    d = pd.DataFrame({
        "entry_date": pd.to_datetime(["2020-01-02"] * 3),
        "atr_pct": [1.0, 2.0, 3.0],
        "rsi_14": [80.0, 50.0, 20.0],
    })
    high = day_rank(d, "atr_pct", higher_is_better=True)
    assert high.iloc[2] > high.iloc[0]  # 큰 ATR%가 높은 순위

    low = day_rank(d, "rsi_14", higher_is_better=False)
    assert low.iloc[2] > low.iloc[0]  # 낮은 RSI가 높은 순위

    comp = composite_score(d, [("atr_pct", 1), ("rsi_14", -1)])
    assert comp.iloc[2] == pytest.approx(1.0)  # 양쪽 모두 1위
    assert comp.iloc[0] == pytest.approx(1 / 3)
