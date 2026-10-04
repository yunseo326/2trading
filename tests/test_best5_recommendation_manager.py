import pandas as pd

from build_best5_recommendation_manager import entry_terms


def test_pending_entry_does_not_reuse_signal_close():
    prices = pd.DataFrame(
        {"Open": [100.0], "Close": [123.0]},
        index=pd.to_datetime(["2026-09-02"]),
    )

    entry, entry_date, state, target = entry_terms(prices, 0, stop=90.0, rr=4.0)

    assert entry is None
    assert entry_date == ""
    assert state == "다음 거래일 시가 대기"
    assert target is None


def test_confirmed_entry_uses_next_session_open():
    prices = pd.DataFrame(
        {"Open": [100.0, 110.0], "Close": [123.0, 115.0]},
        index=pd.to_datetime(["2026-09-02", "2026-09-03"]),
    )

    entry, entry_date, state, target = entry_terms(prices, 0, stop=90.0, rr=4.0)

    assert entry == 110.0
    assert entry_date == "2026-09-03"
    assert state == "진입가 확정"
    assert target == 190.0
