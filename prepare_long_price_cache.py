"""trading의 장기 가격 캐시를 2trading 전용 max 캐시로 복사한다."""

from pathlib import Path

import pandas as pd


ROOT = Path(__file__).parent
SOURCE = Path(r"C:\Users\SAMSUNG\trading\data_cache")
DEST = ROOT / "cache" / "prices_long"
RESULTS = ROOT / "results"


def main() -> None:
    tickers = sorted(pd.read_csv(RESULTS / "combo_baseline_backtest_above.csv", usecols=["ticker"]).ticker.unique())
    DEST.mkdir(parents=True, exist_ok=True)
    missing = []
    for ticker in tickers:
        matches = sorted(SOURCE.glob(f"US_{ticker}_2006-09-01_*.parquet"))
        if not matches:
            missing.append(ticker)
            continue
        target = DEST / f"{ticker}_1d_max.parquet"
        df = pd.read_parquet(matches[-1])
        df = df.rename(columns={c: str(c).title() for c in df.columns})
        df.index = pd.to_datetime(df.index).tz_localize(None)
        df = df.sort_index().loc[:pd.Timestamp("2026-08-10")]
        df.to_parquet(target)
    (RESULTS / "long_cache_missing.txt").write_text("\n".join(missing), encoding="utf-8")
    print(f"prepared={len(tickers)-len(missing)} missing={len(missing)} dest={DEST}")


if __name__ == "__main__":
    main()
