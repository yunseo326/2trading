"""Top5 전략별 인과적 자연 신호강도를 장기 거래 원장에 부여한다."""

from pathlib import Path

import numpy as np
import pandas as pd

from strategy.trendlines_with_breaks import compute_atr


ROOT = Path(__file__).parent
R = ROOT / "results"
CACHE = ROOT / "cache" / "prices_long"
CODES = ("A1", "S8", "S13", "S17", "S3")


def main() -> None:
    wanted = {}
    for code in CODES:
        d = pd.read_parquet(R / f"top5_{code.lower()}_2010_2026_trades.parquet",
                            columns=["ticker", "event_date"])
        d["event_date"] = pd.to_datetime(d.event_date)
        for ticker, g in d.groupby("ticker"):
            wanted.setdefault(ticker, {})[code] = set(g.event_date)

    rows = []
    for n, (ticker, by_code) in enumerate(wanted.items(), 1):
        path = CACHE / f"{ticker}_1d_max.parquet"
        if not path.exists():
            continue
        df = pd.read_parquet(path).sort_index().rename(columns=lambda c: str(c).title())
        df.index = pd.to_datetime(df.index).tz_localize(None)
        o, h, l, c = (df[x].astype(float) for x in ("Open", "High", "Low", "Close"))
        prior20 = h.rolling(20).max().shift(1)
        atr = compute_atr(df, 14).replace(0, np.nan)
        score = {
            "A1": (c / prior20 - 1) * 100,
            "S3": (c / prior20 - 1) * 100,
            "S8": (c / (o + 0.5 * (h-l).shift(1)) - 1) * 100,
            "S13": (c / h.shift(1) - 1) * 100,
            "S17": ((c - o) / atr) * 100,
        }
        for code, dates in by_code.items():
            for date in dates:
                if date in df.index and np.isfinite(score[code].at[date]):
                    rows.append({"ticker": ticker, "event_date": date, "code": code,
                                 "selection_score": float(score[code].at[date])})
        if n % 100 == 0:
            print(f"scores {n}/{len(wanted)}", flush=True)
    out = pd.DataFrame(rows)
    out.to_parquet(R / "top5_natural_strength_scores.parquet", index=False)
    print(f"rows={len(out):,}")


if __name__ == "__main__":
    main()
