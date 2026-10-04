"""Regression coverage for offline primitive migration."""
import ast
from pathlib import Path

import numpy as np
import pandas as pd

from src.trading_signals.primitives import config, technical, trendlines
from config import TrendlinesConfig as OriginalTrendlinesConfig
from features.technical import compute_rsi as original_rsi
from strategy.trendlines_with_breaks import build_trendlines_realtime as original_trendlines
from src.trading_signals.primitives import research
from strategy import research_strategies as original_research


def test_new_pipeline_has_no_root_strategy_feature_event_imports():
    root = Path(__file__).resolve().parents[1]
    forbidden = {"strategy", "events", "features", "config", "data_fetch", "backtest"}
    for folder in (root / "src", root / "strategy_evaluation"):
        for path in folder.rglob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                    assert node.module.split(".")[0] not in forbidden, str(path)
                elif isinstance(node, ast.Import):
                    assert not {a.name.split(".")[0] for a in node.names} & forbidden, str(path)


def test_migrated_trendlines_and_rsi_match_original_calculations():
    rng = np.random.default_rng(17)
    dates = pd.bdate_range("2023-01-02", periods=300)
    close = 100 * np.exp(np.cumsum(rng.normal(0, .02, len(dates))))
    frame = pd.DataFrame({"Open": close * .999, "High": close * 1.02,
                          "Low": close * .98, "Close": close,
                          "Volume": 1_000_000}, index=dates)
    pd.testing.assert_series_equal(technical.compute_rsi(frame), original_rsi(frame))
    for method in ("atr", "stdev", "linreg"):
        migrated = trendlines.build_trendlines_realtime(frame, config.TrendlinesConfig(calc_method=method, backpaint=False))
        original = original_trendlines(frame, OriginalTrendlinesConfig(calc_method=method, backpaint=False))
        pd.testing.assert_frame_equal(migrated, original)


def test_migrated_panel_residuals_match_original_calculations():
    rng = np.random.default_rng(24)
    dates = pd.bdate_range("2023-01-02", periods=100)
    stocks = pd.DataFrame(rng.normal(0, .02, (100, 5)), index=dates, columns=list("ABCDE"))
    market = pd.Series(rng.normal(0, .01, 100), index=dates)
    sectors = pd.DataFrame({"Technology": rng.normal(0, .01, 100)}, index=dates)
    mapping = {ticker: "Technology" for ticker in stocks}
    pd.testing.assert_frame_equal(
        research.causal_factor_residuals(stocks, market, sectors, mapping, 20),
        original_research.causal_factor_residuals(stocks, market, sectors, mapping, 20))
    migrated, migrated_exceptions = research.causal_pca_residuals(stocks, 20, 3, min_universe=4)
    original, original_exceptions = original_research.causal_pca_residuals(stocks, 20, 3, min_universe=4)
    pd.testing.assert_frame_equal(migrated, original)
    assert migrated_exceptions == original_exceptions
    assert migrated.notna().any().any()
