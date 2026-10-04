import pandas as pd
import pytest

from analyze_s8_posthoc import concentration_metrics, price_features


def test_concentration_reports_return_remaining_after_top_removal():
    table, summary = concentration_metrics(pd.Series([.50, .20, .10, -.05, -.05]))
    assert summary["completed_trades"] == 5
    assert summary["net_return_sum_fixed_notional_units"] == pytest.approx(.70)
    top20 = table[table.top_trade_fraction.eq(.20)].iloc[0]
    assert top20.top_trade_count == 1
    assert top20.net_return_sum_after_removal == pytest.approx(.20)
    assert bool(top20.remaining_net_positive)


def test_price_features_use_prior_range_for_s8_threshold():
    dates = pd.date_range("2020-01-01", periods=20)
    frame = pd.DataFrame({"date": dates, "open": 10.0, "high": 11.0, "low": 9.0,
                          "close": 10.8, "volume": 100.0})
    features = price_features(frame)
    last = features.iloc[-1]
    assert last.signal_excess == pytest.approx(10.8 / 11 - 1)
    assert last.prior_range_pct == pytest.approx(2 / 10.8)
    assert last.close_location == pytest.approx(.9)
