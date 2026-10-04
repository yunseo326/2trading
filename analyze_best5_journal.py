"""Best5 매매일지 사후분석: 성공 종목 식별과 개선 후보 필터 발굴."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import pandas as pd

from universe import load_sp500_universe

ROOT = Path(__file__).parent
R = ROOT / "results"
LONG = ROOT / "cache" / "prices_long"
OUT = R / "best5_journal_enriched.parquet"


def load_journal() -> pd.DataFrame:
    d = pd.read_csv(R / "best5_accepted_trade_journal.csv", encoding="utf-8-sig")
    for c in ("event_date", "entry_date", "exit_date"):
        d[c] = pd.to_datetime(d[c])
    d["year"] = d.entry_date.dt.year
    d["hold_days"] = (d.exit_date - d.entry_date).dt.days
    d["win"] = d.return_pct > 0
    return d


def price_context() -> pd.DataFrame:
    """모든 티커의 이벤트일 가격 파생지표를 하나의 긴 테이블로 만든다."""
    frames = []
    for path in sorted(LONG.glob("*_1d_max.parquet")):
        ticker = path.name.split("_")[0]
        d = pd.read_parquet(path).sort_index()
        d.index = pd.to_datetime(d.index).tz_localize(None)
        if len(d) < 260:
            continue
        c, h, l, v = d.Close, d.High, d.Low, d.Volume
        tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
        atr = tr.rolling(14).mean()
        ma50, ma200 = c.rolling(50).mean(), c.rolling(200).mean()
        frames.append(pd.DataFrame({
            "ticker": ticker, "date": d.index,
            "close": c.values,
            "atr_pct": (atr / c * 100).values,
            "vs_ma50_pct": (c / ma50 * 100 - 100).values,
            "vs_ma200_pct": (c / ma200 * 100 - 100).values,
            "above_ma200": (c > ma200).values,
            "ret_20d": (c.pct_change(20) * 100).values,
            "ret_60d": (c.pct_change(60) * 100).values,
            "ret_252d": (c.pct_change(252) * 100).values,
            "vol_ratio": (v / v.rolling(20).mean()).values,
            "dist_52w_high_pct": (c / h.rolling(252).max() * 100 - 100).values,
        }))
    px = pd.concat(frames, ignore_index=True)
    return px


def market_regime(px: pd.DataFrame) -> pd.DataFrame:
    g = px.groupby("date")
    reg = pd.DataFrame({
        "breadth_ma200": g.above_ma200.mean() * 100,
        "mkt_ret_20d": g.ret_20d.median(),
        "mkt_ret_60d": g.ret_60d.median(),
    })
    reg["breadth_ma200_chg20"] = reg.breadth_ma200.diff(20)
    return reg.reset_index()


def main() -> None:
    j = load_journal()
    u = load_sp500_universe(prefer_cache=True)[["ticker", "name", "sector", "sub_industry"]]
    px = price_context()
    reg = market_regime(px)
    feat_cols = ["ticker", "date", "rsi_14", "days_since_earnings", "mcap_current",
                 "price_vs_cloud", "cloud_pos_pct", "tenkan_kijun_state", "tenkan_kijun_diff_pct",
                 "dist_to_resistance_pct", "dist_to_support_pct", "fib_pct",
                 "near_double_bottom", "near_double_top", "month", "day_of_week"]
    feat = pd.read_parquet(R / "features_1d_long_2010_2026.parquet")[feat_cols]
    feat["date"] = pd.to_datetime(feat.date)

    m = (j.merge(u, on="ticker", how="left", suffixes=("", "_u"))
          .merge(px, left_on=["ticker", "event_date"], right_on=["ticker", "date"], how="left")
          .drop(columns=["date"])
          .merge(feat, left_on=["ticker", "event_date"], right_on=["ticker", "date"], how="left")
          .drop(columns=["date"])
          .merge(reg, left_on="event_date", right_on="date", how="left")
          .drop(columns=["date"]))
    m.to_parquet(OUT, index=False)
    print(f"rows={len(m):,} cols={m.shape[1]} price_match={m.close.notna().mean():.3f} "
          f"feat_match={m.rsi_14.notna().mean():.3f} regime_match={m.breadth_ma200.notna().mean():.3f}")


if __name__ == "__main__":
    main()
