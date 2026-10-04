import numpy as np
import pandas as pd

from backtest_atr_rotation import RotationPolicy, prepare_candidates, simulate_rotation
from portfolio_backtest import PortfolioPolicy, simulate_portfolio


def prices(close, atr):
    idx = pd.bdate_range("2024-01-01", periods=len(close))
    values = np.asarray(close, dtype=float)
    return pd.DataFrame({
        "Open": values, "High": values * 1.01, "Low": values * .99,
        "Close": values, "AtrPct": np.asarray(atr, dtype=float),
    }, index=idx)


def trade(ticker, entry, exit_, atr, ret=0.0):
    px = 100.0
    return {
        "ticker": ticker, "event_date": pd.Timestamp(entry) - pd.offsets.BDay(1),
        "entry_date": pd.Timestamp(entry), "exit_date": pd.Timestamp(exit_),
        "entry_price": px, "exit_price": px * (1 + ret / 100),
        "return_pct": ret, "exit_reason": "horizon", "atr_pct": atr,
    }


def test_baseline_does_not_replace_full_portfolio():
    d = pd.DataFrame([
        trade("AAA", "2024-01-02", "2024-01-08", 1.0),
        trade("BBB", "2024-01-03", "2024-01-08", 9.0),
    ])
    p = {"AAA": prices([100] * 6, [1] * 6), "BBB": prices([100] * 6, [9] * 6)}
    _, log, s = simulate_rotation(d, p, RotationPolicy("base", "baseline"), max_positions=1)
    assert s["n_entries"] == 1
    assert s["n_forced_rotations"] == 0
    assert "rotation_exit" not in set(log.action)


def test_fixed_entry_atr_replaces_weak_holding_at_open():
    d = pd.DataFrame([
        trade("AAA", "2024-01-02", "2024-01-08", 1.0),
        trade("BBB", "2024-01-03", "2024-01-08", 2.0),
    ])
    p = {"AAA": prices([100] * 6, [8] * 6), "BBB": prices([100] * 6, [2] * 6)}
    _, log, s = simulate_rotation(d, p, RotationPolicy("fixed", "fixed"), max_positions=1)
    assert s["n_forced_rotations"] == 1
    rotation = log[log.action == "rotation_exit"].iloc[0]
    assert rotation.ticker == "AAA" and rotation.paired_ticker == "BBB"


def test_dynamic_atr_uses_latest_prior_close_and_keeps_now_stronger_holding():
    d = pd.DataFrame([
        trade("AAA", "2024-01-02", "2024-01-08", 1.0),
        trade("BBB", "2024-01-03", "2024-01-08", 2.0),
    ])
    p = {"AAA": prices([100] * 6, [1, 8, 8, 8, 8, 8]),
         "BBB": prices([100] * 6, [2] * 6)}
    _, _, s = simulate_rotation(d, p, RotationPolicy("dynamic", "dynamic"), max_positions=1)
    assert s["n_forced_rotations"] == 0


def test_threshold_and_transaction_cost_are_applied():
    d = pd.DataFrame([
        trade("AAA", "2024-01-02", "2024-01-08", 2.0),
        trade("BBB", "2024-01-03", "2024-01-08", 2.4),
    ])
    p = {"AAA": prices([100] * 6, [2] * 6), "BBB": prices([100] * 6, [2.4] * 6)}
    _, _, strict = simulate_rotation(
        d, p, RotationPolicy("t25", "fixed", .25), max_positions=1, one_way_cost=.001,
    )
    _, log, loose = simulate_rotation(
        d, p, RotationPolicy("t10", "fixed", .10), max_positions=1, one_way_cost=.001,
    )
    assert strict["n_forced_rotations"] == 0
    assert loose["n_forced_rotations"] == 1
    assert loose["total_cost"] == log.cost.sum() and loose["total_cost"] > 0


def test_duplicate_ticker_and_position_constraints_hold():
    d = pd.DataFrame([
        trade("AAA", "2024-01-02", "2024-01-08", 1.0),
        trade("AAA", "2024-01-03", "2024-01-08", 9.0),
        trade("BBB", "2024-01-03", "2024-01-08", 8.0),
    ])
    p = {"AAA": prices([100] * 6, [1] * 6), "BBB": prices([100] * 6, [8] * 6)}
    eq, _, s = simulate_rotation(d, p, RotationPolicy("fixed", "fixed"), max_positions=1)
    assert s["n_rejected_duplicate"] == 1
    assert eq.open_count.max() <= 1
    assert eq.cash.min() >= -1e-8


def test_baseline_matches_existing_daily_mtm_engine():
    d = pd.DataFrame([
        trade("AAA", "2024-01-02", "2024-01-05", 3.0, 10.0),
        trade("BBB", "2024-01-03", "2024-01-08", 2.0, -5.0),
    ])
    d["selection_score"] = d["atr_pct"]
    # 두 엔진의 입력 가격축이 일치하는 정상 케이스에서 현행 무교체 로직을 재현한다.
    p = {"AAA": prices([100, 100, 100, 110, 110, 110], [3] * 6),
         "BBB": prices([100, 100, 100, 97, 96, 95], [2] * 6)}
    ours, _, _ = simulate_rotation(
        d, p, RotationPolicy("base", "baseline"), max_positions=2, position_pct=.5,
    )
    existing, _ = simulate_portfolio(
        d, PortfolioPolicy("base", 2, .5, "score_desc"),
        unique_ticker=True, price_data=p,
    )
    assert ours.nav.iloc[-1] == existing.nav.iloc[-1]


def test_mnst_is_excluded_from_every_candidate_sample():
    d = pd.DataFrame([
        {**trade("MNST", "2024-01-02", "2024-01-05", 9.0), "code": "S8"},
        {**trade("AAA", "2024-01-02", "2024-01-05", 1.0), "code": "S8"},
    ])
    result = prepare_candidates(d, pd.Timestamp("2024-01-01"), pd.Timestamp("2024-01-31"))
    assert result.ticker.tolist() == ["AAA"]


def test_adjusted_cache_level_is_scaled_to_candidate_entry_price():
    d = pd.DataFrame([trade("AAA", "2024-01-02", "2024-01-08", 2.0, 0.0)])
    # 후보 체결가는 100이지만 조정주가 캐시는 50 레벨이다. 가격이 변하지
    # 않았으므로 절대 레벨 차이가 손익을 만들면 안 된다.
    p = {"AAA": prices([50] * 6, [2] * 6)}
    eq, _, summary = simulate_rotation(
        d, p, RotationPolicy("base", "baseline"), max_positions=1,
    )
    assert np.isclose(eq.nav.iloc[0], 100_000.0)
    assert np.isclose(summary["final_nav"], 100_000.0)


def test_cost_overlay_keeps_trade_path_and_only_reduces_nav():
    d = pd.DataFrame([
        trade("AAA", "2024-01-02", "2024-01-08", 1.0, 1.0),
        trade("BBB", "2024-01-03", "2024-01-08", 3.0, 2.0),
    ])
    p = {"AAA": prices([100] * 6, [1] * 6), "BBB": prices([100] * 6, [3] * 6)}
    _, gross_log, gross = simulate_rotation(
        d, p, RotationPolicy("fixed", "fixed"), max_positions=1,
    )
    _, net_log, net = simulate_rotation(
        d, p, RotationPolicy("fixed", "fixed"), max_positions=1, one_way_cost=.001,
    )
    assert gross_log[["action", "ticker"]].equals(net_log[["action", "ticker"]])
    assert gross["n_forced_rotations"] == net["n_forced_rotations"]
    assert net["final_nav"] < gross["final_nav"]


def test_microsecond_price_index_marks_the_correct_day():
    d = pd.DataFrame([trade("AAA", "2024-01-02", "2024-01-08", 2.0, 0.0)])
    frame = prices([100, 100, 90, 90, 90, 90], [2] * 6)
    frame.index = frame.index.as_unit("us")
    eq, _, _ = simulate_rotation(d, {"AAA": frame}, RotationPolicy("base", "baseline"))
    jan3 = eq.loc[eq.date == pd.Timestamp("2024-01-03"), "nav"].iloc[0]
    assert np.isclose(jan3, 99_000.0)


def test_position_key_can_allow_two_strategies_in_same_ticker():
    base = trade("AAA", "2024-01-02", "2024-01-08", 2.0, 1.0)
    d = pd.DataFrame([
        {**base, "code": "S8", "position_key": "S8|AAA"},
        {**base, "code": "S3", "position_key": "S3|AAA"},
    ])
    p = {"AAA": prices([100] * 6, [2] * 6)}
    _, log, summary = simulate_rotation(
        d, p, RotationPolicy("base", "baseline"), max_positions=2,
        position_pct=.5, position_key_col="position_key",
    )
    assert summary["n_entries"] == 2
    assert set(log.loc[log.action.eq("entry"), "source_strategy"]) == {"S8", "S3"}


def test_custom_candidate_score_prioritizes_dual_signal():
    d = pd.DataFrame([
        {**trade("AAA", "2024-01-02", "2024-01-08", 9.0), "priority_score": 9.0},
        {**trade("BBB", "2024-01-02", "2024-01-08", 2.0), "priority_score": 1002.0,
         "dual_signal": True},
    ])
    p = {"AAA": prices([100] * 6, [9] * 6), "BBB": prices([100] * 6, [2] * 6)}
    _, log, summary = simulate_rotation(
        d, p, RotationPolicy("base", "baseline"), max_positions=1,
        candidate_score_col="priority_score",
    )
    assert summary["n_entries"] == 1
    assert log.loc[log.action.eq("entry"), "ticker"].iloc[0] == "BBB"


def test_same_day_dual_exception_does_not_allow_later_overlap():
    first = trade("AAA", "2024-01-02", "2024-01-08", 3.0)
    later = trade("AAA", "2024-01-03", "2024-01-08", 9.0)
    d = pd.DataFrame([
        {**first, "code": "S8", "dual_signal": True},
        {**first, "code": "S3", "dual_signal": True},
        {**later, "code": "S3", "dual_signal": False},
    ])
    p = {"AAA": prices([100] * 6, [3] * 6)}
    _, log, summary = simulate_rotation(
        d, p, RotationPolicy("base", "baseline"), max_positions=3,
        position_pct=.3, allow_same_day_dual=True,
    )
    entries = log[log.action.eq("entry")]
    assert summary["n_entries"] == 2
    assert entries.date.nunique() == 1
