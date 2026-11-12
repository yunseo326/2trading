"""
portfolio_backtest.py
=============
`backtest_channel_events.py`가 만든 트레이드 테이블(`results/channel_backtest_below.csv`
/ `_above.csv`)을 입력받아, 500종목에서 동시다발적으로 뜨는 신호를 실제 계좌처럼
자본 배분해서 시뮬레이션한다.

각 트레이드는 이미 entry_date/exit_date/entry_price/exit_price가 확정돼 있다.
포트폴리오 계층은 캐시의 실제 일봉 Open/Close로 보유 포지션을 매일 평가하고,
현금+보유평가액으로 NAV·MDD·진입 크기를 계산한다. 청산 시각은 open/reversion만
당일 신규 진입 전에, intraday/close 청산은 신규 진입 뒤에 반영한다.

세 가지 정책을 비교한다:
    A. 균등비중(5%) · 최대 20종목 동시보유 · 선착순(같은 날짜면 티커 순)
    B. 균등비중(5%) · 최대 20종목 동시보유 · 신호강도 우선(dev_pct 큰 순)
    C. 슬롯 무제한 · 종목당 2% · 자본이 허용하는 한 계속 진입
"""

from __future__ import annotations

import argparse
import heapq
import re
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import numpy as np
import pandas as pd

sys.stdout.reconfigure(encoding="utf-8")
sys.stderr.reconfigure(encoding="utf-8")

RESULTS_DIR = Path(__file__).parent / "results"
PRICE_CACHE_DIR = Path(__file__).parent / "cache" / "prices"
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


def _simulate_portfolio_exit_only(
    trades: pd.DataFrame,
    policy: PortfolioPolicy,
    starting_capital: float = STARTING_CAPITAL,
    unique_ticker: bool = False,
    accepted_sink: list[dict] | None = None,
) -> tuple[pd.DataFrame, dict]:
    """과거 결과 재현 전용. 일별 MDD가 아닌 청산시점 자본곡선만 계산한다.

    같은 날짜에 여러 후보가 슬롯/자본을 다투면 policy.priority로 정렬한 뒤 순서대로
    채운다. 같은 날짜의 청산은 그 날짜의 신규 진입 처리보다 먼저 반영해서(현금 회수가
    먼저), 청산으로 생긴 여유 자본을 같은 날 새 진입에 쓸 수 있게 한다.
    """
    if trades.empty:
        return pd.DataFrame(columns=["date", "capital", "open_count"]), _empty_summary(
            starting_capital, "realized_exit_only_legacy", False
        )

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
            if accepted_sink is not None:
                accepted_row = tr.to_dict()
                accepted_row.update({
                    "selected_position_size": float(position_size),
                    "selected_quantity": float(position_size) / float(tr["entry_price"]),
                    "selected_entry_price": float(tr["entry_price"]),
                    "selected_exit_price": float(tr["exit_price"]),
                    "portfolio_policy": policy.name,
                })
                accepted_sink.append(accepted_row)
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
        "valuation_mode": "realized_exit_only_legacy",
        "risk_metrics_valid": False,
    }
    equity_df["open_count"] = np.nan  # 레거시 재현용: 일별 값이 아님
    return equity_df, summary


def _normalise_prices(frame: pd.DataFrame) -> pd.DataFrame:
    """가격 캐시를 일별 Open/Close 표준형으로 정리한다."""
    if isinstance(frame.columns, pd.MultiIndex):
        frame = frame.copy()
        frame.columns = frame.columns.get_level_values(0)
    frame = frame.rename(columns=lambda x: str(x).title()).copy()
    missing = [c for c in ("Open", "Close") if c not in frame]
    if missing:
        raise ValueError(f"가격 데이터 필수 열 누락: {missing}")
    frame.index = pd.to_datetime(frame.index).tz_localize(None).normalize()
    frame = frame[~frame.index.duplicated(keep="last")].sort_index()
    frame = frame[["Open", "Close"]].apply(pd.to_numeric, errors="coerce").dropna(how="all")
    if frame.empty:
        raise ValueError("가격 데이터가 비어 있습니다.")
    return frame


@lru_cache(maxsize=2048)
def _read_cached_price_file(path: str) -> pd.DataFrame:
    return _normalise_prices(pd.read_parquet(path))


def _load_cached_price_frame(ticker: str, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    """요청 거래기간 전체를 덮는 로컬 일봉 캐시를 선택한다."""
    if not re.fullmatch(r"[A-Za-z0-9^-]+", ticker):
        raise ValueError(f"안전하지 않은 티커 형식: {ticker!r}")
    candidates = list(PRICE_CACHE_DIR.glob(f"{ticker}_1d_*.parquet"))
    if not candidates:
        raise FileNotFoundError(f"일별 MTM 가격 캐시 없음: {ticker}")
    frames = [(path, _read_cached_price_file(str(path))) for path in candidates]
    covering = [(path, frame) for path, frame in frames
                if frame.index.min() <= start and frame.index.max() >= end]
    if not covering:
        best_path, best = max(frames, key=lambda item: item[1].index.max())
        raise ValueError(
            f"{ticker} 가격 범위 부족: need {start.date()}~{end.date()}, "
            f"best {best_path.name}={best.index.min().date()}~{best.index.max().date()}"
        )
    # 기간을 덮는 후보 중 가장 긴 파일을 골라 보유기간 전후 마크 여유도 확보한다.
    return min(covering, key=lambda item: item[1].index.min())[1]


def _prepare_price_data(
    trades: pd.DataFrame,
    price_data: dict[str, pd.DataFrame] | None,
) -> dict[str, pd.DataFrame]:
    frames: dict[str, pd.DataFrame] = {}
    for ticker, grp in trades.groupby("ticker", sort=False):
        ticker = str(ticker)
        start = pd.Timestamp(grp.entry_date.min()).normalize()
        end = pd.Timestamp(grp.exit_date.max()).normalize()
        frame = (price_data.get(ticker) if price_data is not None
                 else _load_cached_price_frame(ticker, start, end))
        if frame is None:
            raise FileNotFoundError(f"일별 MTM 가격 데이터 없음: {ticker}")
        frame = _normalise_prices(frame)
        if frame.index.min() > start or frame.index.max() < end:
            raise ValueError(
                f"{ticker} 가격 범위 부족: need {start.date()}~{end.date()}, "
                f"have {frame.index.min().date()}~{frame.index.max().date()}"
            )
        frames[ticker] = frame
    return frames


def _mark(frame: pd.DataFrame, day: pd.Timestamp, column: str) -> float:
    """해당 거래일 값, 없으면 그 시점까지의 마지막 종가를 사용한다."""
    if day in frame.index and pd.notna(frame.at[day, column]):
        return float(frame.at[day, column])
    prior = frame.loc[:day, "Close"].dropna()
    if prior.empty:
        raise ValueError(f"{day.date()} 이전 가격이 없습니다.")
    return float(prior.iloc[-1])


def _exit_timing(trade: pd.Series) -> str:
    explicit = str(trade.get("exit_timing", "")).lower()
    if explicit in {"open", "intraday", "close"}:
        return explicit
    reason = str(trade.get("exit_reason", "")).lower()
    if reason == "reversion":
        return "open"
    if "horizon" in reason or reason.endswith("data_end"):
        return "close"
    return "intraday"


def _empty_summary(starting_capital: float, mode: str, risk_valid: bool) -> dict:
    return {
        "n_candidates": 0, "n_accepted": 0, "n_rejected": 0,
        "n_rejected_duplicate": 0, "final_capital": starting_capital,
        "total_return_pct": 0.0, "cagr_pct": float("nan"), "max_dd_pct": 0.0,
        "max_concurrent_positions": 0, "avg_concurrent_positions": 0.0,
        "valuation_mode": mode, "risk_metrics_valid": risk_valid,
    }


def _simulate_portfolio_daily(
    trades: pd.DataFrame,
    policy: PortfolioPolicy,
    starting_capital: float,
    unique_ticker: bool,
    price_data: dict[str, pd.DataFrame] | None,
    accepted_sink: list[dict] | None = None,
    as_of: pd.Timestamp | None = None,
    start_at: pd.Timestamp | None = None,
) -> tuple[pd.DataFrame, dict]:
    """Open 시점 주문·청산 순서와 일별 Close NAV를 반영하는 포트폴리오 재생."""
    if trades.empty:
        cols = ["date", "cash", "market_value", "nav", "capital", "open_count",
                "gross_exposure_pct", "daily_return_pct", "drawdown_pct"]
        return pd.DataFrame(columns=cols), _empty_summary(
            starting_capital, "daily_mark_to_market", True
        )

    required = ["ticker", "entry_date", "exit_date", "return_pct"]
    missing = [c for c in required if c not in trades]
    if missing:
        raise KeyError(f"필수 열이 없습니다: {missing}")
    work = trades.dropna(subset=required).copy()
    work["entry_date"] = pd.to_datetime(work.entry_date).dt.tz_localize(None).dt.normalize()
    work["exit_date"] = pd.to_datetime(work.exit_date).dt.tz_localize(None).dt.normalize()
    if as_of is not None:
        as_of = pd.Timestamp(as_of).normalize()
        work = work[work.entry_date <= as_of].copy()
        if work.empty:
            return _simulate_portfolio_daily(work, policy, starting_capital, unique_ticker, price_data)
        truncated = work.get('data_truncated', pd.Series(False, index=work.index)).fillna(False).astype(bool)
        work['_unclosed_at_asof'] = truncated | (work.exit_date > as_of)
        work['exit_date'] = work.exit_date.clip(upper=as_of)
    if (work.exit_date < work.entry_date).any():
        raise ValueError("exit_date가 entry_date보다 이른 거래가 있습니다.")
    work = work.sort_values(["entry_date", "ticker"], kind="mergesort")
    frames = _prepare_price_data(work, price_data)

    entries = {d: g for d, g in work.groupby("entry_date", sort=True)}
    start = pd.Timestamp(start_at).normalize() if start_at is not None else work.entry_date.min()
    end = as_of if as_of is not None else work.exit_date.max()
    calendar: set[pd.Timestamp] = set(work.entry_date) | set(work.exit_date)
    for frame in frames.values():
        calendar.update(frame.loc[(frame.index >= start) & (frame.index <= end)].index)
    calendar.update((start, end))
    days = sorted(d for d in calendar if start <= d <= end)

    cash = float(starting_capital)
    positions: dict[int, dict] = {}
    exits: dict[pd.Timestamp, list[int]] = {}
    ticker_counts: dict[str, int] = {}
    active_sectors: dict[str, int] = {}
    seq = accepted = rejected = rejected_duplicate = 0
    max_concurrent = 0
    rows: list[dict] = []
    accepted_by_id: dict[int, dict] = {}

    def settle(pid: int) -> None:
        nonlocal cash
        pos = positions.pop(pid)
        cash += pos["quantity"] * pos["exit_price"]
        ticker = pos["ticker"];sector = pos["sector"]
        if pid in accepted_by_id:
            accepted_by_id[pid]['open_at_end'] = False
        ticker_counts[ticker] = max(0, ticker_counts.get(ticker, 1) - 1)
        active_sectors[sector] = max(0, active_sectors.get(sector, 1) - 1)

    def value(column: str) -> float:
        return sum(
            pos["quantity"] * _mark(frames[pos["ticker"]], day, column)
            for pos in positions.values()
        )

    for day in days:
        todays_exits = exits.get(day, [])
        # 이전에 보유하던 포지션 중 시가 청산만 신규 시가 주문의 현금으로 사용할 수 있다.
        for pid in list(todays_exits):
            if pid in positions and positions[pid]["exit_timing"] == "open" and positions[pid]["entry_date"] < day:
                settle(pid)

        open_nav = cash + value("Open")
        candidates = entries.get(day)
        if candidates is not None:
            candidates = candidates.copy()
            if policy.priority == "signal_strength":
                candidates["_prio"] = candidates["dev_pct"].abs()
                candidates = candidates.sort_values(["_prio", "ticker"], ascending=[False, True], kind="mergesort")
            elif policy.priority in {"score_asc", "score_desc"}:
                candidates = candidates.sort_values(
                    ["selection_score", "ticker"],
                    ascending=[policy.priority == "score_asc", True],
                    na_position="last", kind="mergesort",
                )
            elif policy.priority == "sector_round_robin":
                candidates["_active_sector"] = candidates.sector.fillna("Unknown").map(
                    lambda x: active_sectors.get(str(x), 0)
                )
                candidates["_sector_rank"] = candidates.groupby("sector", dropna=False).cumcount()
                candidates = candidates.sort_values(
                    ["_active_sector", "_sector_rank", "sector", "ticker"], kind="mergesort"
                )
            else:
                candidates = candidates.sort_values("ticker", kind="mergesort")

            position_size = open_nav * policy.position_pct
            for tr in candidates.to_dict('records'):
                ticker = str(tr['ticker']);sector = str(tr.get("sector", "Unknown"))
                if unique_ticker and ticker_counts.get(ticker, 0) > 0:
                    rejected += 1;rejected_duplicate += 1;continue
                if policy.max_positions is not None and len(positions) >= policy.max_positions:
                    rejected += 1;continue
                if cash + 1e-9 < position_size:
                    rejected += 1;continue
                entry_price = pd.to_numeric(tr.get("entry_price"), errors="coerce")
                if not np.isfinite(entry_price) or entry_price <= 0:
                    entry_price = _mark(frames[ticker], day, "Open")
                exit_price = pd.to_numeric(tr.get("exit_price"), errors="coerce")
                if not np.isfinite(exit_price) or exit_price <= 0:
                    exit_price = float(entry_price) * (1.0 + float(tr['return_pct']) / 100.0)
                seq += 1
                positions[seq] = {
                    "ticker": ticker, "sector": sector, "entry_date": day,
                    "exit_date": tr['exit_date'], "exit_timing": _exit_timing(tr),
                    "quantity": position_size / float(entry_price), "exit_price": float(exit_price),
                }
                if accepted_sink is not None:
                    accepted_row = dict(tr)
                    accepted_row.update({
                        "selected_position_size": float(position_size),
                        "selected_quantity": float(position_size) / float(entry_price),
                        "selected_entry_price": float(entry_price),
                        "selected_exit_price": float(exit_price),
                        "portfolio_policy": policy.name,
                        "open_at_end": True,
                    })
                    accepted_sink.append(accepted_row)
                    accepted_by_id[seq] = accepted_row
                if not tr.get('_unclosed_at_asof', False):
                    exits.setdefault(tr['exit_date'], []).append(seq)
                cash -= position_size
                ticker_counts[ticker] = ticker_counts.get(ticker, 0) + 1
                active_sectors[sector] = active_sectors.get(sector, 0) + 1
                accepted += 1
                max_concurrent = max(max_concurrent, len(positions))

        # 당일 진입 뒤 intraday/close 청산과, 당일 진입·시가청산인 0일 거래를 정산한다.
        for pid in list(todays_exits) + [p for p in exits.get(day, []) if p not in todays_exits]:
            if pid in positions:
                settle(pid)

        market_value = value("Close")
        nav = cash + market_value
        prior_nav = rows[-1]["nav"] if rows else starting_capital
        daily_return = (nav / prior_nav - 1.0) * 100.0 if prior_nav else np.nan
        rows.append({
            "date": day, "cash": cash, "market_value": market_value, "nav": nav,
            "capital": nav, "open_count": len(positions),
            "gross_exposure_pct": market_value / nav * 100.0 if nav else np.nan,
            "daily_return_pct": daily_return,
        })

    if positions and as_of is None:
        raise RuntimeError(f"마지막 평가일 뒤 미청산 포지션 {len(positions)}건")
    if as_of is not None:
        for pid, accepted_row in accepted_by_id.items():
            is_open = pid in positions
            mark = _mark(frames[str(accepted_row['ticker'])], end, 'Close') if is_open else accepted_row['selected_exit_price']
            accepted_row['valuation_price'] = float(mark)
            accepted_row['return_pct'] = (float(mark) / accepted_row['selected_entry_price'] - 1) * 100
            accepted_row['pnl'] = accepted_row['selected_quantity'] * (float(mark) - accepted_row['selected_entry_price'])
            accepted_row['as_of_date'] = end.date().isoformat()
            if is_open:
                accepted_row['exit_date'] = pd.NaT
                accepted_row['exit_price'] = np.nan
                accepted_row['selected_exit_price'] = np.nan
                accepted_row['exit_reason'] = 'open'
    equity = pd.DataFrame(rows)
    running_max = np.maximum.accumulate(
        np.concatenate(([float(starting_capital)], equity.nav.to_numpy(float)))
    )[1:]
    equity["drawdown_pct"] = (equity.nav.to_numpy(float) / running_max - 1.0) * 100.0
    final_capital = float(equity.nav.iloc[-1])
    years = (equity.date.iloc[-1] - equity.date.iloc[0]).days / 365.25
    cagr = ((final_capital / starting_capital) ** (1 / years) - 1.0) * 100.0 \
        if years > 0 and final_capital > 0 else float("nan")
    summary = {
        "n_candidates": int(len(work)), "n_accepted": accepted,
        "n_rejected": rejected, "n_rejected_duplicate": rejected_duplicate,
        "final_capital": final_capital,
        "total_return_pct": (final_capital / starting_capital - 1.0) * 100.0,
        "cagr_pct": cagr, "max_dd_pct": float(equity.drawdown_pct.min()),
        "max_concurrent_positions": max_concurrent,
        "avg_concurrent_positions": float(equity.open_count.mean()),
        "valuation_mode": "daily_mark_to_market", "risk_metrics_valid": True,
        "open_at_asof": len(positions),
    }
    return equity, summary


def simulate_portfolio(
    trades: pd.DataFrame,
    policy: PortfolioPolicy,
    starting_capital: float = STARTING_CAPITAL,
    unique_ticker: bool = False,
    *,
    price_data: dict[str, pd.DataFrame] | None = None,
    mark_to_market: bool = True,
    accepted_sink: list[dict] | None = None,
    as_of: pd.Timestamp | None = None,
    start_at: pd.Timestamp | None = None,
) -> tuple[pd.DataFrame, dict]:
    """기본은 일별 MTM. `mark_to_market=False`는 과거 결과 재현·패리티 테스트 전용."""
    if mark_to_market:
        return _simulate_portfolio_daily(
            trades, policy, starting_capital, unique_ticker, price_data, accepted_sink, as_of, start_at
        )
    if as_of is not None:
        raise ValueError('지속 운용 as_of 모드는 일별 MTM 엔진을 사용해야 합니다.')
    return _simulate_portfolio_exit_only(
        trades, policy, starting_capital, unique_ticker, accepted_sink
    )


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
    print("※ 거래비용/슬리피지 미반영(0%). MDD는 캐시 일봉 종가 기준 daily mark-to-market입니다.")


if __name__ == "__main__":
    main()
