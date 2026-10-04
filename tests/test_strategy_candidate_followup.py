import pandas as pd

from strategy_evaluation.strategy_candidate_followup import _metrics


def test_metrics_use_geometric_holding_session_return_and_cost():
    rows = pd.DataFrame({
        "status": ["COMPLETED", "OPEN_AT_END"],
        "raw_return": [0.102, None],
        "holding_sessions": [2, None],
    })
    got = _metrics(rows)
    assert got["trade_count"] == 1
    assert abs(got["mean_net_return"] - 0.1) < 1e-12
    assert abs(got["mean_holding_session_return_net"] - ((1.1 ** 0.5) - 1)) < 1e-12
