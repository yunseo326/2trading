from __future__ import annotations

import numpy as np
import pandas as pd

import build_best5_aug28_holdings as holdings
import build_daily_best5_dashboard as dashboard


def _price_frame() -> pd.DataFrame:
    index = pd.bdate_range("2026-05-14", "2026-09-02")
    close = np.linspace(100.0, 120.0, len(index))
    return pd.DataFrame(
        {
            "Open": close - 1,
            "High": close + 2,
            "Low": close - 2,
            "Close": close,
            "Volume": np.full(len(index), 1_000_000.0),
        },
        index=index,
    )


def test_latest_s8_signal_is_pending_without_fabricated_entry(monkeypatch):
    prices = _price_frame()
    signals = pd.DataFrame(
        {
            "S8": False,
            "S3": False,
            "S13": False,
            "atr": 4.0,
            "s3_box_bottom": 90.0,
        },
        index=prices.index,
    )
    signals.loc[prices.index[-1], "S8"] = True
    monkeypatch.setattr(holdings, "price", lambda ticker: prices)
    monkeypatch.setattr(holdings.top5, "signals", lambda frame: signals)
    monkeypatch.setattr(holdings.top5, "standalone_trades", lambda *args: [])
    monkeypatch.setattr(holdings, "END", prices.index[-1])

    result = holdings.top_rows(["TEST"])["_pending"]

    assert len(result) == 1
    row = result.iloc[0]
    assert row.strategy == "S8"
    assert row.state == "다음 거래일 시가 대기"
    assert pd.isna(row.entry_price)
    assert pd.isna(row.target)
    assert row.event_date == prices.index[-1]


def test_pending_table_marks_entry_and_target_unknown(monkeypatch):
    prices = _price_frame()
    monkeypatch.setattr(dashboard, "price", lambda ticker: prices)
    rows = dashboard.select_pending(
        [{
            "strategy": "S8",
            "ticker": "TEST",
            "event_date": prices.index[-1],
            "entry_date": "",
            "entry_price": None,
            "stop": 105.0,
            "target": None,
            "selection_score": 3.2,
            "state": "다음 거래일 시가 대기",
        }]
    )

    html = dashboard.table(rows, "다음 거래일 시가 대기 후보")

    assert "2026-09-02 → 다음 거래일" in html
    assert "<th>진입 대비 수익률</th>" in html
    assert "<th>상태</th>" not in html
    assert '<td class="">–</td>' in html
    assert "120.00" in html


def test_table_shows_current_return_from_entry_price():
    row = {
        "strategy": "S8",
        "strategy_label": "S8 변동성 돌파",
        "ticker": "TEST",
        "name": "Test Corp",
        "entry_date": "2026-09-01",
        "entry_price": 100.0,
        "current": 110.0,
        "entry_return_pct": 10.0,
        "target_progress_pct": None,
        "remaining_exit_bars": 50,
    }

    html = dashboard.table([row], "보유 종목")

    assert '<td class="pos">+10.0%</td>' in html
    assert "<th>상태</th>" not in html


def test_replay_portfolios_keeps_open_rows_from_every_strategy(monkeypatch):
    end = pd.Timestamp("2026-09-02")
    frames = {}
    for code, _, _ in dashboard.SPECS:
        row = {
            "ticker": f"{code}_TICKER",
            "event_date": end - pd.Timedelta(days=1),
            "entry_date": end,
            "entry_price": 100.0,
            "exit_date": end,
            "exit_reason": "horizon" if code != "RMSE2" else "horizon_forced_data_end",
            "return_pct": 0.0,
            "selection_score": 1.0,
            "dev_pct": 1.0,
            "data_truncated": code == "RMSE2",
        }
        frames[code] = pd.DataFrame([row])

    def fake_replay(code, label, frame, cap, priority):
        row = frame.iloc[0]
        return ([{
            "strategy": code,
            "ticker": row.ticker,
            "exit_date": str(pd.Timestamp(row.exit_date).date()),
        }], {})

    monkeypatch.setattr(dashboard, "replay", fake_replay)

    accepted, current = dashboard.replay_portfolios(frames, end)

    assert {row["strategy"] for row in accepted} == {"S8", "RMSE2", "S3", "S13"}
    assert {row["strategy"] for row in current} == {"S8", "RMSE2", "S3", "S13"}
