"""S8·S3 보유 종목과 신규 후보의 ATR% 교체 정책을 비교한다."""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from report_design import CSS, FONTS
from strategy.trendlines_with_breaks import compute_atr


ROOT = Path(__file__).parent
RESULTS = ROOT / "results"
REPORTS = ROOT / "reports"
PRICE_DIR = ROOT / "cache" / "prices_long"
CANDIDATES_PATH = RESULTS / "best5_candidates_enriched.parquet"
STARTING_CAPITAL = 100_000.0
EXCLUDED_TICKERS = {"MNST"}


@dataclass(frozen=True)
class RotationPolicy:
    name: str
    score_mode: str  # baseline | fixed | dynamic
    threshold: float = 0.0


POLICIES = (
    RotationPolicy("baseline_no_rotation", "baseline"),
    RotationPolicy("fixed_atr_t0", "fixed", 0.00),
    RotationPolicy("fixed_atr_t10", "fixed", 0.10),
    RotationPolicy("fixed_atr_t25", "fixed", 0.25),
    RotationPolicy("dynamic_atr_t0", "dynamic", 0.00),
    RotationPolicy("dynamic_atr_t10", "dynamic", 0.10),
    RotationPolicy("dynamic_atr_t25", "dynamic", 0.25),
)
PERIODS = {
    "full_2010_2026": (pd.Timestamp("2010-01-01"), pd.Timestamp("2026-08-31")),
    "aligned_2017_2026": (pd.Timestamp("2017-08-30"), pd.Timestamp("2026-08-31")),
}


def normalise_prices(frame: pd.DataFrame) -> pd.DataFrame:
    frame = frame.rename(columns=lambda x: str(x).title()).copy()
    required = ["Open", "High", "Low", "Close"]
    missing = [c for c in required if c not in frame]
    if missing:
        raise ValueError(f"가격 열 누락: {missing}")
    frame.index = pd.to_datetime(frame.index).tz_localize(None).normalize()
    frame = frame[~frame.index.duplicated(keep="last")].sort_index()
    frame[required] = frame[required].apply(pd.to_numeric, errors="coerce")
    frame = frame.dropna(subset=required)
    frame["AtrPct"] = compute_atr(frame, 14) / frame["Close"] * 100.0
    return frame


def load_prices(tickers: list[str]) -> dict[str, pd.DataFrame]:
    frames: dict[str, pd.DataFrame] = {}
    for ticker in tickers:
        path = PRICE_DIR / f"{ticker.replace('/', '_')}_1d_max.parquet"
        if not path.exists():
            raise FileNotFoundError(f"장기 가격 캐시 없음: {ticker} ({path})")
        frames[ticker] = normalise_prices(pd.read_parquet(path))
    return frames


def mark(frame: pd.DataFrame, day: pd.Timestamp, column: str) -> float:
    if day in frame.index and pd.notna(frame.at[day, column]):
        return float(frame.at[day, column])
    prior = frame.loc[:day, "Close"].dropna()
    if prior.empty:
        raise ValueError(f"{day.date()} 이전 가격 없음")
    return float(prior.iloc[-1])


def prior_atr_pct(frame: pd.DataFrame, day: pd.Timestamp) -> float:
    prior = frame.loc[frame.index < day, "AtrPct"].dropna()
    return float(prior.iloc[-1]) if len(prior) else float("nan")


def exit_timing(reason: str) -> str:
    reason = str(reason).lower()
    if reason == "reversion":
        return "open"
    if "horizon" in reason or reason.endswith("data_end"):
        return "close"
    return "intraday"


def prepare_candidates(frame: pd.DataFrame, start: pd.Timestamp, end: pd.Timestamp) -> pd.DataFrame:
    d = frame[(frame.entry_date >= start) & (frame.entry_date <= end)].copy()
    d = d[~d.ticker.isin(EXCLUDED_TICKERS)]
    d = d.dropna(subset=["ticker", "entry_date", "exit_date", "entry_price", "atr_pct"])
    d["entry_date"] = pd.to_datetime(d.entry_date).dt.tz_localize(None).dt.normalize()
    d["exit_date"] = pd.to_datetime(d.exit_date).dt.tz_localize(None).dt.normalize()
    d["event_date"] = pd.to_datetime(d.event_date).dt.tz_localize(None).dt.normalize()
    d = d[d.exit_date >= d.entry_date]
    return d.sort_values(["entry_date", "atr_pct", "ticker"], ascending=[True, False, True])


def add_dynamic_candidate_atr(
    candidates: pd.DataFrame, prices: dict[str, pd.DataFrame]
) -> pd.DataFrame:
    """각 진입일 직전 거래일의 ATR%를 후보에 한 번만 부착한다."""
    out = candidates.copy()
    out["dynamic_atr_pct"] = np.nan
    for ticker, rows in out.groupby("ticker", sort=False):
        atr = prices[str(ticker)]["AtrPct"].dropna()
        left = rows.entry_date.to_numpy(dtype="datetime64[ns]").astype(np.int64)
        right = atr.index.to_numpy(dtype="datetime64[ns]").astype(np.int64)
        loc = np.searchsorted(right, left, side="left") - 1
        values = np.full(len(rows), np.nan)
        valid = loc >= 0
        values[valid] = atr.to_numpy(float)[loc[valid]]
        out.loc[rows.index, "dynamic_atr_pct"] = values
    return out


def build_price_access(prices: dict[str, pd.DataFrame]) -> dict[str, dict[str, object]]:
    """반복 시뮬레이션에서 공유할 O(log n) 가격 조회 배열을 만든다."""
    access: dict[str, dict[str, object]] = {}
    for ticker, f in prices.items():
        close = f["Close"].dropna()
        atr = f["AtrPct"].dropna()
        access[ticker] = {
            "close_days": close.index.to_numpy(dtype="datetime64[ns]").astype(np.int64),
            "close_values": close.to_numpy(float),
            "open_exact": dict(zip(f.index.to_numpy(dtype="datetime64[ns]").astype(np.int64), f["Open"].to_numpy(float))),
            "close_exact": dict(zip(f.index.to_numpy(dtype="datetime64[ns]").astype(np.int64), f["Close"].to_numpy(float))),
            "atr_days": atr.index.to_numpy(dtype="datetime64[ns]").astype(np.int64),
            "atr_values": atr.to_numpy(float),
        }
    return access


def build_calendar(candidates: pd.DataFrame, prices: dict[str, pd.DataFrame]) -> list[pd.Timestamp]:
    start, end = candidates.entry_date.min(), candidates.exit_date.max()
    calendar: set[pd.Timestamp] = set(candidates.entry_date) | set(candidates.exit_date)
    for frame in prices.values():
        calendar.update(frame.index[(frame.index >= start) & (frame.index <= end)])
    return sorted(calendar)


def simulate_rotation(
    candidates: pd.DataFrame,
    prices: dict[str, pd.DataFrame],
    policy: RotationPolicy,
    *,
    strategy: str = "TEST",
    period: str = "test",
    max_positions: int = 10,
    position_pct: float = 0.10,
    one_way_cost: float = 0.0,
    starting_capital: float = STARTING_CAPITAL,
    price_access: dict[str, dict[str, object]] | None = None,
    calendar_days: list[pd.Timestamp] | None = None,
    candidate_total: int | None = None,
    candidate_score_col: str | None = None,
    position_key_col: str | None = None,
    allow_same_day_dual: bool = False,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    """시가 주문, 장중/종가 자연청산, 일별 종가 평가를 인과 순서로 재생한다."""
    if candidates.empty:
        return pd.DataFrame(), pd.DataFrame(), {
            "strategy": strategy, "period": period, "policy": policy.name,
            "score_mode": policy.score_mode, "threshold_pct": policy.threshold * 100,
            "one_way_cost_pct": one_way_cost * 100, "n_candidates": 0,
        }

    d = candidates.copy()
    for col in ("entry_date", "exit_date", "event_date"):
        d[col] = pd.to_datetime(d[col]).dt.tz_localize(None).dt.normalize()
    score_column = candidate_score_col or (
        "dynamic_atr_pct"
        if policy.score_mode == "dynamic" and "dynamic_atr_pct" in d
        else "atr_pct"
    )
    if score_column not in d:
        raise KeyError(f"후보 점수 열 누락: {score_column}")
    n_candidates_total = int(candidate_total) if candidate_total is not None else len(d)
    d = d.sort_values(
        ["entry_date", score_column, "ticker"], ascending=[True, False, True],
        na_position="last", kind="mergesort",
    )
    # 하루에 기존 보유와 중복될 수 있는 티커는 최대 max_positions개이고,
    # 최종적으로 살아남을 신규 포지션도 최대 max_positions개다. 따라서 점수순
    # 상위 2N 이후 후보는 체결 결과에 영향을 줄 수 없다.
    d = d.groupby("entry_date", sort=False, group_keys=False).head(max_positions * 2).copy()
    prefiltered_capacity = n_candidates_total - len(d)
    missing_prices = sorted(set(d.ticker) - set(prices))
    if missing_prices:
        raise KeyError(f"가격 데이터 누락: {missing_prices[:10]}")
    by_entry = {day: g for day, g in d.groupby("entry_date", sort=True)}
    days = calendar_days if calendar_days is not None else build_calendar(d, prices)

    # Pandas의 날짜 슬라이스를 거래/평가 때마다 반복하면 전체 조합 실행이 매우
    # 느려진다. 동일한 의미(당일 값, 없으면 직전 종가 / ATR은 전일까지만)를
    # 유지하면서 정렬 배열과 이진 탐색으로 가격 조회를 캐시한다.
    access = price_access if price_access is not None else build_price_access(prices)

    def fast_mark(ticker: str, day: pd.Timestamp, column: str) -> float:
        a = access[ticker]
        key = day.value
        exact = a["open_exact"] if column == "Open" else a["close_exact"]
        value = exact.get(key)
        if value is not None and np.isfinite(value):
            return float(value)
        close_days = a["close_days"]
        i = int(np.searchsorted(close_days, key, side="right")) - 1
        if i < 0:
            raise ValueError(f"{ticker}: {day.date()} 이전 가격 없음")
        return float(a["close_values"][i])

    def fast_prior_atr(ticker: str, day: pd.Timestamp) -> float:
        a = access[ticker]
        i = int(np.searchsorted(a["atr_days"], day.value, side="left")) - 1
        return float(a["atr_values"][i]) if i >= 0 else float("nan")

    cash = float(starting_capital)
    positions: dict[int, dict] = {}
    seq = 0
    ledger: list[dict] = []
    nav_rows: list[dict] = []
    rejected_capacity = prefiltered_capacity
    rejected_duplicate = rejected_cash = 0
    entries = natural_exits = forced_exits = 0
    total_cost = traded_notional = 0.0
    holding_days: list[int] = []
    realised_returns: list[float] = []

    def position_value(day: pd.Timestamp, column: str) -> float:
        return sum(
            p["quantity"] * fast_mark(p["ticker"], day, column) * p["mark_scale"]
            for p in positions.values()
        )

    def current_score(p: dict, day: pd.Timestamp) -> float:
        if policy.score_mode == "dynamic":
            return fast_prior_atr(p["ticker"], day)
        return float(p["entry_score"])

    def close_position(pid: int, day: pd.Timestamp, price: float, action: str,
                       reason: str, paired_ticker: str = "") -> None:
        nonlocal cash, total_cost, traded_notional, natural_exits, forced_exits
        p = positions.pop(pid)
        notional = p["quantity"] * float(price)
        cost = notional * one_way_cost
        # 정책 경로를 gross/net 간 동일하게 고정하고 비용은 NAV 오버레이로
        # 누적한다. 비용 때문에 후속 주문 자체가 달라지는 비교 왜곡을 막는다.
        cash += notional
        total_cost += cost; traded_notional += notional
        ret = (float(price) / p["entry_price"] - 1.0) * 100.0
        realised_returns.append(ret)
        holding_days.append((day - p["entry_date"]).days)
        if action == "rotation_exit":
            forced_exits += 1
        else:
            natural_exits += 1
        ledger.append({
            "strategy": strategy, "period": period, "policy": policy.name,
            "cost_mode": "net" if one_way_cost else "gross", "date": day,
            "action": action, "ticker": p["ticker"], "price": float(price),
            "atr_pct": current_score(p, day), "paired_ticker": paired_ticker,
            "reason": reason, "notional": notional, "cost": cost,
            "realised_return_pct": ret,
        })

    def enter(tr: pd.Series, day: pd.Timestamp, budget: float,
              action: str, paired_ticker: str = "") -> bool:
        nonlocal cash, total_cost, traded_notional, entries, seq, rejected_cash
        if budget <= 0 or cash + 1e-9 < budget:
            rejected_cash += 1; return False
        notional = float(budget)
        if notional <= 1e-9:
            rejected_cash += 1; return False
        px = float(tr.entry_price)
        cache_entry_open = fast_mark(str(tr.ticker), day, "Open")
        if not np.isfinite(cache_entry_open) or cache_entry_open <= 0:
            rejected_cash += 1; return False
        cost = notional * one_way_cost
        cash -= notional
        total_cost += cost; traded_notional += notional
        seq += 1; entries += 1
        score = float(tr.atr_pct)
        position_key = str(getattr(tr, position_key_col)) if position_key_col else str(tr.ticker)
        positions[seq] = {
            "ticker": str(tr.ticker), "entry_date": day, "entry_price": px,
            "position_key": position_key,
            "source_strategy": str(getattr(tr, "code", "")),
            "dual_signal": bool(getattr(tr, "dual_signal", False)),
            # 후보 체결가와 장기 캐시(조정주가)의 절대 레벨 차이를 진입일에
            # 맞추고, 이후 평가는 캐시의 상대 가격 변화만 사용한다.
            "mark_scale": px / cache_entry_open,
            "entry_score": score, "quantity": notional / px,
            "exit_date": pd.Timestamp(tr.exit_date),
            "exit_price": float(tr.exit_price) if pd.notna(tr.exit_price) else px * (1 + float(tr.return_pct) / 100),
            "exit_reason": str(tr.exit_reason),
            "exit_timing": exit_timing(str(tr.exit_reason)),
        }
        ledger.append({
            "strategy": strategy, "period": period, "policy": policy.name,
            "cost_mode": "net" if one_way_cost else "gross", "date": day,
            "action": action, "ticker": str(tr.ticker), "price": px,
            "atr_pct": score, "paired_ticker": paired_ticker,
            "reason": "signal", "notional": notional, "cost": cost,
            "realised_return_pct": np.nan,
            "source_strategy": str(getattr(tr, "code", "")),
            "dual_signal": bool(getattr(tr, "dual_signal", False)),
            "position_key": position_key,
        })
        return True

    for day in days:
        # 시가 자연청산만 당일 진입 자금으로 사용한다.
        for pid, p in list(positions.items()):
            if p["exit_date"] == day and p["exit_timing"] == "open" and p["entry_date"] < day:
                close_position(pid, day, p["exit_price"], "natural_exit", p["exit_reason"])

        open_nav = cash + position_value(day, "Open")
        day_budget = open_nav * position_pct
        day_candidates = by_entry.get(day)
        if day_candidates is not None:
            candidate_count = len(day_candidates)
            for candidate_index, tr in enumerate(day_candidates.itertuples(index=False)):
                ticker = str(tr.ticker)
                candidate_key = str(getattr(tr, position_key_col)) if position_key_col else ticker
                duplicates = [p for p in positions.values()
                              if p.get("position_key", p["ticker"]) == candidate_key]
                same_day_dual_exception = (
                    allow_same_day_dual and bool(getattr(tr, "dual_signal", False))
                    and any(p["entry_date"] == day and p.get("dual_signal", False)
                            and p.get("source_strategy", "") != str(getattr(tr, "code", ""))
                            for p in duplicates)
                )
                if duplicates and not same_day_dual_exception:
                    rejected_duplicate += 1; continue
                if len(positions) < max_positions:
                    if not enter(tr, day, day_budget, "entry"):
                        rejected_cash += 0
                    continue
                if policy.score_mode == "baseline":
                    rejected_capacity += candidate_count - candidate_index
                    break

                scored = [(current_score(p, day), pid, p) for pid, p in positions.items()]
                finite = [x for x in scored if np.isfinite(x[0])]
                if not finite:
                    rejected_capacity += 1; continue
                weakest_score, weakest_pid, weakest = min(finite, key=lambda x: (x[0], x[2]["ticker"]))
                candidate_score = float(tr.atr_pct)
                if policy.score_mode == "dynamic":
                    candidate_score = float(getattr(tr, "dynamic_atr_pct", np.nan))
                    if not np.isfinite(candidate_score):
                        candidate_score = fast_prior_atr(ticker, day)
                if not np.isfinite(candidate_score) or candidate_score < weakest_score * (1.0 + policy.threshold):
                    # 후보는 해당 정책 점수 내림차순이다. 현재 후보가 최약 보유
                    # 종목을 넘지 못하면 그날의 뒤 후보도 교체할 수 없다.
                    rejected_capacity += candidate_count - candidate_index
                    break

                sale_price = (
                    fast_mark(weakest["ticker"], day, "Open") * weakest["mark_scale"]
                )
                projected_cash = cash + weakest["quantity"] * sale_price
                if projected_cash + 1e-9 < day_budget:
                    rejected_cash += 1; continue
                old_ticker = weakest["ticker"]
                close_position(weakest_pid, day, sale_price, "rotation_exit", "atr_replaced", ticker)
                enter(tr, day, min(day_budget, cash), "rotation_entry", old_ticker)

        # 장중·종가 자연청산은 신규 주문 뒤에 정산한다.
        for pid, p in list(positions.items()):
            if p["exit_date"] == day:
                close_position(pid, day, p["exit_price"], "natural_exit", p["exit_reason"])

        market_value = position_value(day, "Close")
        nav = cash + market_value - total_cost
        prior_nav = nav_rows[-1]["nav"] if nav_rows else starting_capital
        nav_rows.append({
            "strategy": strategy, "period": period, "policy": policy.name,
            "cost_mode": "net" if one_way_cost else "gross", "date": day,
            "cash": cash, "market_value": market_value, "nav": nav,
            "open_count": len(positions),
            "daily_return_pct": (nav / prior_nav - 1.0) * 100.0 if prior_nav else np.nan,
        })

    if positions:
        raise RuntimeError(f"시뮬레이션 종료 뒤 미청산 포지션 {len(positions)}건")
    equity = pd.DataFrame(nav_rows)
    running_max = np.maximum.accumulate(np.r_[starting_capital, equity.nav.to_numpy(float)])[1:]
    equity["drawdown_pct"] = (equity.nav.to_numpy(float) / running_max - 1.0) * 100.0
    years = (equity.date.iloc[-1] - equity.date.iloc[0]).days / 365.25
    final_nav = float(equity.nav.iloc[-1])
    avg_nav = float(equity.nav.mean())
    summary = {
        "strategy": strategy, "period": period, "policy": policy.name,
        "score_mode": policy.score_mode, "threshold_pct": policy.threshold * 100,
        "cost_mode": "net" if one_way_cost else "gross",
        "one_way_cost_pct": one_way_cost * 100,
        "n_candidates": int(n_candidates_total), "n_entries": entries,
        "n_natural_exits": natural_exits, "n_forced_rotations": forced_exits,
        "n_rejected_capacity": rejected_capacity,
        "n_rejected_duplicate": rejected_duplicate, "n_rejected_cash": rejected_cash,
        "final_nav": final_nav,
        "total_return_pct": (final_nav / starting_capital - 1.0) * 100.0,
        "cagr_pct": ((final_nav / starting_capital) ** (1 / years) - 1.0) * 100.0 if years > 0 and final_nav > 0 else np.nan,
        "max_dd_pct": float(equity.drawdown_pct.min()),
        "total_cost": total_cost, "traded_notional": traded_notional,
        "annualized_turnover_pct": traded_notional / 2.0 / avg_nav / years * 100.0 if years > 0 and avg_nav else np.nan,
        "avg_holding_calendar_days": float(np.mean(holding_days)) if holding_days else np.nan,
        "realised_win_rate_pct": float(np.mean(np.array(realised_returns) > 0) * 100.0) if realised_returns else np.nan,
        "max_positions": int(equity.open_count.max()),
        "min_cash": float(equity.cash.min()),
        "excluded_tickers": ",".join(sorted(EXCLUDED_TICKERS)),
    }
    return equity, pd.DataFrame(ledger), summary


def price_quality_report(prices: dict[str, pd.DataFrame]) -> pd.DataFrame:
    rows = []
    for ticker, frame in prices.items():
        moves = frame.Close.pct_change()
        for day, value in moves[moves.abs() >= 0.40].items():
            rows.append({
                "ticker": ticker, "date": day, "close_return_pct": float(value * 100),
                "excluded": ticker in EXCLUDED_TICKERS,
                "action": "excluded_confirmed_split_contamination" if ticker in EXCLUDED_TICKERS else "review_only",
            })
    return pd.DataFrame(rows).sort_values("close_return_pct", key=lambda s: s.abs(), ascending=False)


def equity_svg(frame: pd.DataFrame, width: int = 900, height: int = 260) -> str:
    colors = ["#2563eb", "#059669", "#f59e0b", "#dc2626", "#7c3aed", "#0891b2", "#64748b"]
    groups = list(frame.groupby("policy", sort=False))
    if not groups:
        return ""
    all_values = np.concatenate([g.nav.to_numpy(float) / g.nav.iloc[0] for _, g in groups])
    logs = np.log(np.maximum(all_values, 1e-12)); lo, hi = float(logs.min()), float(logs.max())
    span = max(hi - lo, 1e-9); pad = 28
    paths = []; legend = []
    for i, (name, g) in enumerate(groups):
        values = np.log(np.maximum(g.nav.to_numpy(float) / g.nav.iloc[0], 1e-12))
        take = np.unique(np.linspace(0, len(values) - 1, min(len(values), 600)).astype(int))
        pts = []
        for j in take:
            x = pad + (width - 2 * pad) * j / max(len(values) - 1, 1)
            y = height - pad - (height - 2 * pad) * (values[j] - lo) / span
            pts.append(f"{x:.1f},{y:.1f}")
        color = colors[i % len(colors)]
        paths.append(f'<polyline points="{" ".join(pts)}" fill="none" stroke="{color}" stroke-width="1.6"/>')
        legend.append(f'<span style="color:{color}">●</span> {name}')
    return f'<div class="chart"><svg viewBox="0 0 {width} {height}" role="img" aria-label="정규화 자본곡선">{"".join(paths)}</svg><p>{" · ".join(legend)}</p></div>'


def render_report(summary: pd.DataFrame, equity: pd.DataFrame, quality: pd.DataFrame) -> str:
    net = summary[summary.cost_mode == "net"].copy()
    baseline = net[net.policy == "baseline_no_rotation"][
        ["strategy", "period", "cagr_pct", "max_dd_pct"]
    ].rename(columns={"cagr_pct": "baseline_cagr", "max_dd_pct": "baseline_mdd"})
    best_rotation = (
        net[net.policy != "baseline_no_rotation"]
        .sort_values("cagr_pct", ascending=False)
        .groupby(["strategy", "period"], as_index=False).head(1)[
            ["strategy", "period", "policy", "cagr_pct", "max_dd_pct"]
        ]
        .rename(columns={"policy": "best_rotation", "cagr_pct": "rotation_cagr", "max_dd_pct": "rotation_mdd"})
    )
    comparison = baseline.merge(best_rotation, on=["strategy", "period"])
    comparison["cagr_delta"] = comparison.rotation_cagr - comparison.baseline_cagr
    comparison["mdd_delta"] = comparison.rotation_mdd - comparison.baseline_mdd
    comparison_table = comparison.round(2).to_html(index=False, classes="data", border=0)
    wins = int((comparison.cagr_delta > 0).sum())
    cols = ["strategy", "period", "policy", "threshold_pct", "cagr_pct", "max_dd_pct",
            "n_forced_rotations", "annualized_turnover_pct", "total_cost", "avg_holding_calendar_days"]
    table = net[cols].round(2).to_html(index=False, classes="data", border=0)
    charts = []
    for (strategy, period), g in equity[equity.cost_mode == "net"].groupby(["strategy", "period"], sort=False):
        charts.append(f"<h3>{strategy} · {period}</h3>{equity_svg(g)}")
    flagged = quality.to_html(index=False, classes="data", border=0) if len(quality) else "<p>±40% 이상 변동 없음</p>"
    extra = """
.chart{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:10px;margin:12px 0 24px}.chart svg{width:100%;height:auto}.chart p{font-size:11px;color:var(--mut)}
.data{font-size:12px}.data th,.data td{white-space:nowrap}.note strong{color:var(--ink)}
"""
    return f'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>ATR 보유 교체 백테스트</title>{FONTS}<style>{CSS}{extra}</style></head><body><div class="page narrow"><main><span class="eyebrow">Best5 · Rotation Study</span><h1>S8·S3 ATR 보유 교체 백테스트</h1><p class="dek">현행 무교체와 진입 당시 ATR 고정·최신 ATR 재평가 교체형을 비교했습니다. 교체 문턱은 0%·10%·25%, 아래 표와 차트는 매수 0.10%+매도 0.10% 비용 반영 결과입니다.</p><div class="note"><strong>핵심 결과:</strong> 네 전략·기간 조합 중 CAGR 기준 교체형 우위는 {wins}개였습니다. 나머지는 현행 무교체가 더 높았습니다.</div><div class="note"><strong>체결·비용:</strong> 전략별 최대 10종목, 종목당 당일 시가 NAV의 10%를 사용합니다. gross/net은 동일한 체결 경로와 수량을 쓰며 net NAV에 편도 0.10% 비용을 누적 차감했습니다.</div><div class="note"><strong>가격 정합성:</strong> 후보 체결가와 장기 조정주가 캐시는 진입일 가격을 기준으로 정규화해 상대수익률만 평가했습니다. 시계열 내부 분할 조정 오류가 확인된 MNST는 모든 비교군에서 공통 제외했습니다. ±40% 이상 일변동은 아래 품질 점검표에 기록했으며 확인되지 않은 움직임은 자동 수정하지 않았습니다.</div><h2>현행과 최선 교체형</h2><div class="scroll">{comparison_table}</div><h2>비용 반영 전체 결과</h2><div class="scroll">{table}</div><h2>정규화 자본곡선</h2>{''.join(charts)}<h2>가격 품질 점검</h2><div class="scroll">{flagged}</div><footer>연구용 결과입니다. 과거 성과가 미래 수익을 보장하지 않습니다.</footer></main></div></body></html>'''


def run() -> pd.DataFrame:
    source = pd.read_parquet(CANDIDATES_PATH)
    source = source[source.code.isin(["S8", "S3"])].copy()
    for col in ("entry_date", "exit_date", "event_date"):
        source[col] = pd.to_datetime(source[col]).dt.tz_localize(None).dt.normalize()
    all_prices = load_prices(sorted(set(source.ticker)))
    quality = price_quality_report(all_prices)
    quality.to_csv(RESULTS / "atr_rotation_price_quality.csv", index=False, encoding="utf-8-sig")
    prices = {ticker: frame for ticker, frame in all_prices.items() if ticker not in EXCLUDED_TICKERS}

    summaries = []; equities = []; ledgers = []
    for strategy in ("S8", "S3"):
        strategy_rows = source[source.code == strategy]
        for period, (start, end) in PERIODS.items():
            sample = prepare_candidates(strategy_rows, start, end)
            sample_prices = {t: prices[t] for t in sample.ticker.unique()}
            sample = add_dynamic_candidate_atr(sample, sample_prices)
            sample_access = build_price_access(sample_prices)
            sample_calendar = build_calendar(sample, sample_prices)
            sample_total = len(sample)
            fixed_sample = (
                sample.sort_values(
                    ["entry_date", "atr_pct", "ticker"],
                    ascending=[True, False, True], kind="mergesort",
                )
                .groupby("entry_date", sort=False, group_keys=False).head(20).copy()
            )
            dynamic_sample = (
                sample.sort_values(
                    ["entry_date", "dynamic_atr_pct", "ticker"],
                    ascending=[True, False, True], na_position="last", kind="mergesort",
                )
                .groupby("entry_date", sort=False, group_keys=False).head(20).copy()
            )
            for policy in POLICIES:
                for cost in (0.0, 0.001):
                    policy_sample = dynamic_sample if policy.score_mode == "dynamic" else fixed_sample
                    eq, log, summary = simulate_rotation(
                        policy_sample, sample_prices, policy, strategy=strategy, period=period,
                        one_way_cost=cost, price_access=sample_access,
                        calendar_days=sample_calendar, candidate_total=sample_total,
                    )
                    equities.append(eq); ledgers.append(log); summaries.append(summary)
                    print(
                        f"{strategy} {period} {policy.name} {summary['cost_mode']}: "
                        f"CAGR={summary['cagr_pct']:.2f}% MDD={summary['max_dd_pct']:.2f}% "
                        f"rotate={summary['n_forced_rotations']}", flush=True,
                    )
    summary_df = pd.DataFrame(summaries)
    equity_df = pd.concat(equities, ignore_index=True)
    ledger_df = pd.concat(ledgers, ignore_index=True)
    summary_df.to_csv(RESULTS / "atr_rotation_summary.csv", index=False, encoding="utf-8-sig")
    equity_df.to_csv(RESULTS / "atr_rotation_daily_nav.csv", index=False)
    ledger_df.to_csv(RESULTS / "atr_rotation_trades.csv", index=False, encoding="utf-8-sig")
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "atr-rotation-backtest.html").write_text(
        render_report(summary_df, equity_df, quality), encoding="utf-8"
    )
    print("wrote results/atr_rotation_*.csv and reports/atr-rotation-backtest.html")
    return summary_df


def rebuild_report() -> None:
    summary = pd.read_csv(RESULTS / "atr_rotation_summary.csv")
    equity = pd.read_csv(RESULTS / "atr_rotation_daily_nav.csv", parse_dates=["date"])
    quality = pd.read_csv(RESULTS / "atr_rotation_price_quality.csv", parse_dates=["date"])
    REPORTS.mkdir(exist_ok=True)
    (REPORTS / "atr-rotation-backtest.html").write_text(
        render_report(summary, equity, quality), encoding="utf-8"
    )
    print("wrote reports/atr-rotation-backtest.html")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true", help="전체 백테스트 실행")
    parser.add_argument("--report-only", action="store_true", help="기존 CSV로 HTML만 재생성")
    args = parser.parse_args()
    if args.report_only:
        rebuild_report()
    elif args.run:
        run()
    else:
        parser.error("전체 실행은 --run, 보고서만 갱신하려면 --report-only를 지정하세요.")


if __name__ == "__main__":
    main()
