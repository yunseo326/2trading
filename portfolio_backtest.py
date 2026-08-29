"""
portfolio_backtest.py
=============
`backtest_channel_events.py`가 만든 트레이드 테이블(`results/channel_backtest_below.csv`
/ `_above.csv`)을 입력받아, 500종목에서 동시다발적으로 뜨는 신호를 실제 계좌처럼
자본 배분해서 시뮬레이션한다.

각 트레이드는 이미 entry_date/exit_date/return_pct가 확정돼 있다(포트폴리오 상태와
무관하게 손익 자체는 고정) — 이 레이어가 결정하는 건 "그 신호를 실제로 받아들였는가"
(슬롯/자본이 있었는가)와 "얼마를 배분했는가"뿐이다.

**한계**: 일별 미실현 손익(mark-to-market)은 반영하지 않는다. 포지션이 열려있는
동안의 자본은 진입 시 배분한 금액으로 고정해두고, 청산 시점에만 실현 손익을
자본에 반영하는 근사치다(진짜 일별 NAV가 필요하면 별도 확장이 필요).

세 가지 정책을 비교한다:
    A. 균등비중(5%) · 최대 20종목 동시보유 · 선착순(같은 날짜면 티커 순)
    B. 균등비중(5%) · 최대 20종목 동시보유 · 신호강도 우선(dev_pct 큰 순)
    C. 슬롯 무제한 · 종목당 2% · 자본이 허용하는 한 계속 진입
"""

from __future__ import annotations

import argparse
import heapq
import sys
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

RESULTS_DIR = Path(__file__).parent / "results"
STARTING_CAPITAL = 100_000.0


@dataclass(frozen=True)
class PortfolioPolicy:
    name: str
    max_positions: int | None  # None = 무제한(자본 한도로만 제어)
    position_pct: float  # 종목당 배분 비율(진입 시점 현재 자본 대비)
    priority: str  # "fifo" | "signal_strength"


POLICIES: tuple[PortfolioPolicy, ...] = (
    PortfolioPolicy("A_equal20_fifo", max_positions=20, position_pct=0.05, priority="fifo"),
    PortfolioPolicy("B_equal20_strength", max_positions=20, position_pct=0.05, priority="signal_strength"),
    PortfolioPolicy("C_uncapped_2pct", max_positions=None, position_pct=0.02, priority="fifo"),
)


def load_trades(path: Path) -> pd.DataFrame:
    try:
        df = pd.read_csv(path, parse_dates=["event_date", "entry_date", "exit_date"])
    except pd.errors.EmptyDataError:
        return pd.DataFrame(columns=["event_date", "entry_date", "exit_date", "return_pct"])
    df = df.dropna(subset=["entry_date", "exit_date", "return_pct"]).copy()
    return df


def simulate_portfolio(
    trades: pd.DataFrame,
    policy: PortfolioPolicy,
    starting_capital: float = STARTING_CAPITAL,
    unique_ticker: bool = False,
) -> tuple[pd.DataFrame, dict]:
    """trades를 entry_date 순으로 처리하는 이벤트 구동 시뮬레이션.

    같은 날짜에 여러 후보가 슬롯/자본을 다투면 policy.priority로 정렬한 뒤 순서대로
    채운다. 같은 날짜의 청산은 그 날짜의 신규 진입 처리보다 먼저 반영해서(현금 회수가
    먼저), 청산으로 생긴 여유 자본을 같은 날 새 진입에 쓸 수 있게 한다.
    """
    if trades.empty:
        return pd.DataFrame(columns=["date", "capital", "open_count"]), {
            "n_candidates": 0, "n_accepted": 0, "n_rejected": 0,
            "n_rejected_duplicate": 0,
            "final_capital": starting_capital, "total_return_pct": 0.0,
            "cagr_pct": float("nan"), "max_dd_pct": 0.0,
            "max_concurrent_positions": 0, "avg_concurrent_positions": 0.0,
        }

    trades = trades.sort_values("entry_date")
    candidates_by_date = {d: g for d, g in trades.groupby("entry_date", sort=True)}
    all_entry_dates = sorted(candidates_by_date.keys())

    capital = starting_capital
    cash = starting_capital
    open_count = 0
    open_heap: list[tuple[pd.Timestamp, float, float, int, str, str]] = []
    active_tickers: set[str] = set()
    active_sectors: dict[str, int] = {}

    equity_points: list[tuple[pd.Timestamp, float]] = [(all_entry_dates[0], capital)]
    position_timeline: list[tuple[pd.Timestamp, int]] = [(all_entry_dates[0], 0)]
    n_accepted = 0
    n_rejected = 0
    n_rejected_duplicate = 0
    max_concurrent = 0
    seq = 0

    def _settle_exits_up_to(cutoff: pd.Timestamp) -> None:
        nonlocal capital, cash, open_count
        while open_heap and open_heap[0][0] <= cutoff:
            exit_date, size, ret_pct, _, ticker, sector = heapq.heappop(open_heap)
            pnl = size * ret_pct / 100.0
            capital += pnl
            cash += size + pnl
            open_count -= 1
            active_tickers.discard(ticker)
            active_sectors[sector] = max(0, active_sectors.get(sector, 1) - 1)
            equity_points.append((exit_date, capital))
            position_timeline.append((exit_date, open_count))

    for d in all_entry_dates:
        _settle_exits_up_to(d)

        day_candidates = candidates_by_date[d].copy()
        if policy.priority == "signal_strength":
            day_candidates["_prio"] = day_candidates["dev_pct"].abs()
            day_candidates = day_candidates.sort_values("_prio", ascending=False)
        elif policy.priority == "score_asc":
            day_candidates = day_candidates.sort_values(
                ["selection_score", "ticker"], ascending=[True, True], na_position="last"
            )
        elif policy.priority == "score_desc":
            day_candidates = day_candidates.sort_values(
                ["selection_score", "ticker"], ascending=[False, True], na_position="last"
            )
        elif policy.priority == "sector_round_robin":
            day_candidates["_active_sector"] = day_candidates["sector"].fillna("Unknown").map(
                lambda x: active_sectors.get(str(x), 0)
            )
            day_candidates["_sector_rank"] = day_candidates.groupby(
                "sector", dropna=False
            ).cumcount()
            day_candidates = day_candidates.sort_values(
                ["_active_sector", "_sector_rank", "sector", "ticker"], na_position="last"
            )
        else:  # fifo: 티커 알파벳 순으로 결정론적 처리
            day_candidates = day_candidates.sort_values("ticker")

        for _, tr in day_candidates.iterrows():
            position_size = capital * policy.position_pct
            ticker = str(tr["ticker"])
            sector = str(tr.get("sector", "Unknown"))
            if unique_ticker and ticker in active_tickers:
                n_rejected += 1
                n_rejected_duplicate += 1
                continue
            if policy.max_positions is not None and open_count >= policy.max_positions:
                n_rejected += 1
                continue
            if cash < position_size:
                n_rejected += 1
                continue

            cash -= position_size
            open_count += 1
            max_concurrent = max(max_concurrent, open_count)
            seq += 1
            heapq.heappush(
                open_heap, (tr["exit_date"], position_size, tr["return_pct"], seq, ticker, sector)
            )
            active_tickers.add(ticker)
            active_sectors[sector] = active_sectors.get(sector, 0) + 1
            position_timeline.append((tr["entry_date"], open_count))
            n_accepted += 1

    # 남은 포지션 전부 청산 (마지막 진입일 이후에 청산되는 것들)
    _settle_exits_up_to(pd.Timestamp.max)

    equity_df = pd.DataFrame(equity_points, columns=["date", "capital"]).drop_duplicates(
        subset="date", keep="last"
    )
    equity_curve = equity_df["capital"].to_numpy()
    running_max = np.maximum.accumulate(equity_curve)
    drawdown = (equity_curve - running_max) / running_max
    max_dd_pct = float(drawdown.min() * 100.0) if len(equity_curve) > 1 else 0.0

    start_date, end_date = all_entry_dates[0], equity_df["date"].iloc[-1]
    years = (end_date - start_date).days / 365.25
    final_capital = float(equity_df["capital"].iloc[-1])
    total_return_pct = (final_capital / starting_capital - 1.0) * 100.0
    cagr_pct = (
        (final_capital / starting_capital) ** (1 / years) - 1.0
    ) * 100.0 if years > 0 and final_capital > 0 else float("nan")

    avg_concurrent = _time_weighted_avg(position_timeline)

    summary = {
        "n_candidates": int(len(trades)),
        "n_accepted": n_accepted,
        "n_rejected": n_rejected,
        "n_rejected_duplicate": n_rejected_duplicate,
        "final_capital": final_capital,
        "total_return_pct": total_return_pct,
        "cagr_pct": cagr_pct,
        "max_dd_pct": max_dd_pct,
        "max_concurrent_positions": max_concurrent,
        "avg_concurrent_positions": avg_concurrent,
    }
    equity_df["open_count"] = np.nan  # 참고용 컬럼(정밀 매핑은 안 함, position_timeline이 정확한 값)
    return equity_df, summary


def _time_weighted_avg(timeline: list[tuple[pd.Timestamp, int]]) -> float:
    if len(timeline) < 2:
        return 0.0
    timeline = sorted(timeline)
    total_days = 0.0
    weighted = 0.0
    for (d0, c0), (d1, _c1) in zip(timeline[:-1], timeline[1:]):
        days = (d1 - d0).days
        if days <= 0:
            continue
        weighted += c0 * days
        total_days += days
    return weighted / total_days if total_days > 0 else 0.0


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--prefixes", default="channel,bollinger",
                   help="쉼표 구분. backtest_channel_events.py --out-prefix로 만든 "
                        "{prefix}_backtest_{side}.csv 파일들을 찾아 존재하는 것만 처리")
    p.add_argument("--summary-name", default="portfolio_backtest_summary.csv",
                   help="통합 요약 CSV 파일명. 별도 실험은 고유 이름을 지정해 기존 요약 덮어쓰기 방지")
    p.add_argument("--unique-ticker", action="store_true",
                   help="한 종목은 동시에 한 포지션만 허용(중복 신호/설정의 낙관 편향 방지)")
    args = p.parse_args()
    prefixes = [x.strip() for x in args.prefixes.split(",") if x.strip()]

    RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    summary_rows: list[dict] = []

    for prefix in prefixes:
        for side in ("below", "above"):
            trades_path = RESULTS_DIR / f"{prefix}_backtest_{side}.csv"
            if not trades_path.exists():
                print(f"[건너뜀] {trades_path} 없음 - 먼저 backtest_channel_events.py --out-prefix {prefix}를 실행하세요.")
                continue

            trades = load_trades(trades_path)
            print(f"\n{'=' * 70}")
            print(f"[{prefix}] {side} 포트폴리오 시뮬레이션 (트레이드 후보 {len(trades)}건)")
            print(f"{'=' * 70}")

            for policy in POLICIES:
                equity_df, summary = simulate_portfolio(
                    trades, policy, unique_ticker=args.unique_ticker
                )
                equity_path = RESULTS_DIR / f"portfolio_backtest_{prefix}_{side}_{policy.name}.csv"
                equity_df.to_csv(equity_path, index=False)

                row = {"strategy": prefix, "side": side, "policy": policy.name, **summary}
                summary_rows.append(row)
                print(
                    f"[{policy.name}] 배수 {summary['final_capital']/STARTING_CAPITAL:.2f}x "
                    f"| CAGR {summary['cagr_pct']:.1f}% | MDD {summary['max_dd_pct']:.1f}% "
                    f"| 채택 {summary['n_accepted']}/{summary['n_candidates']} "
                    f"| 최대동시보유 {summary['max_concurrent_positions']} "
                    f"| 평균동시보유 {summary['avg_concurrent_positions']:.1f}"
                )

    summary_df = pd.DataFrame(summary_rows)
    summary_path = RESULTS_DIR / args.summary_name
    summary_df.to_csv(summary_path, index=False)
    print(f"\n요약 저장: {summary_path}")
    print("※ 거래비용/슬리피지 미반영(0%), 일별 mark-to-market 미반영(청산 시점만 반영) - 근사치입니다.")


if __name__ == "__main__":
    main()
