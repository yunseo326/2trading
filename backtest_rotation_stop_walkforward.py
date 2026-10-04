"""Best5 교체·손절 정책의 2단계 확장형 워크포워드 연구.

기존 후보의 자연청산은 유지하고, 신규 후보 교체와 손절 오버레이가 더 먼저
발생할 때만 포지션을 종료한다. 모든 동적 판단은 직전 거래일 종가까지만 쓴다.
"""
from __future__ import annotations

import argparse
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

from backtest_atr_rotation import (
    EXCLUDED_TICKERS, PRICE_DIR, RESULTS, REPORTS, STARTING_CAPITAL,
    load_prices, normalise_prices,
)
from report_design import CSS, FONTS


ROOT = Path(__file__).parent
CANDIDATES_PATH = RESULTS / "best5_candidates_enriched.parquet"
STRATEGY_SPEC = {
    "S8": (10, 0.10, "breakout"),
    "S3": (10, 0.10, "breakout"),
    "S13": (10, 0.10, "breakout"),
    "RMSE2": (5, 0.20, "channel"),
    "TKFIB": (5, 0.20, "channel"),
}
START = pd.Timestamp("2010-01-01")
END = pd.Timestamp("2026-08-31")
TEST_YEARS = tuple(range(2016, 2027))


@dataclass(frozen=True)
class RotationPolicy:
    name: str
    score_mode: str = "current"
    hurdle: float = 0.0
    max_replacements: int = 0  # 0=무제한, baseline은 교체 없음
    gate: str = "any"  # any | loser | stale20


@dataclass(frozen=True)
class StopPolicy:
    name: str
    kind: str = "natural"
    value: float = 0.0


BASE_ROTATION = RotationPolicy("no_rotation", "current", 0.0, 0, "any")
BASE_STOP = StopPolicy("natural_only", "natural", 0.0)


def rotation_policies() -> list[RotationPolicy]:
    out = [BASE_ROTATION]
    for score in ("current", "atr", "composite", "dynamic"):
        for hurdle in (0.10, 0.25, 0.50):
            for limit in (1, 0):
                tag = "unlimited" if limit == 0 else "max1"
                out.append(RotationPolicy(
                    f"{score}_h{int(hurdle*100)}_{tag}", score, hurdle, limit, "any"
                ))
    out.extend([
        RotationPolicy("composite_h25_max1_loser", "composite", .25, 1, "loser"),
        RotationPolicy("dynamic_h25_max1_loser", "dynamic", .25, 1, "loser"),
        RotationPolicy("composite_h25_max1_stale20", "composite", .25, 1, "stale20"),
        RotationPolicy("dynamic_h25_max1_stale20", "dynamic", .25, 1, "stale20"),
    ])
    return out


def stop_policies() -> list[StopPolicy]:
    return [
        BASE_STOP,
        *(StopPolicy(f"hard_{int(x)}pct", "hard_pct", x) for x in (5.0, 8.0, 12.0)),
        *(StopPolicy(f"entry_atr_{str(x).replace('.', 'p')}", "atr_fixed", x) for x in (1.5, 2.0, 3.0)),
        *(StopPolicy(f"chandelier_{int(x)}atr", "chandelier", x) for x in (2.0, 3.0, 4.0)),
        StopPolicy("breakeven_1r", "breakeven", 1.0),
        StopPolicy("breakeven_2r", "breakeven", 2.0),
        StopPolicy("time_10_nonpositive", "time", 10.0),
        StopPolicy("time_20_nonpositive", "time", 20.0),
        StopPolicy("ema20_close_exit", "ema20", 20.0),
    ]


def _rolling_regression_gap(close: pd.Series, window: int = 60) -> pd.Series:
    """현재 종가가 60일 선형회귀 종점보다 얼마나 아래인지 계산한다."""
    y = close.astype(float)
    t = pd.Series(np.arange(len(y), dtype=float), index=y.index)
    sy = y.rolling(window).sum()
    st = t.rolling(window).sum()
    sty = (t * y).rolling(window).sum()
    st2 = (t * t).rolling(window).sum()
    denom = window * st2 - st * st
    slope = (window * sty - st * sy) / denom.replace(0, np.nan)
    intercept = (sy - slope * st) / window
    endpoint = intercept + slope * t
    return (endpoint - y) / y


def add_daily_features(prices: dict[str, pd.DataFrame]) -> dict[str, pd.DataFrame]:
    pieces = []
    for ticker, raw in prices.items():
        f = raw.copy()
        f["Ret20"] = f.Close.pct_change(20)
        f["Ema20"] = f.Close.ewm(span=20, adjust=False, min_periods=20).mean()
        f["Ma50Gap"] = f.Close / f.Close.rolling(50).mean() - 1.0
        f["RegressionGap"] = _rolling_regression_gap(f.Close, 60)
        f["Resistance60"] = f.Close.rolling(60).max() / f.Close - 1.0
        prices[ticker] = f
        x = f[["Ret20", "Ma50Gap", "AtrPct", "RegressionGap", "Resistance60"]].copy()
        x["ticker"] = ticker
        x["date"] = x.index
        pieces.append(x.reset_index(drop=True))

    panel = pd.concat(pieces, ignore_index=True)
    for col in ("Ret20", "Ma50Gap", "AtrPct", "RegressionGap", "Resistance60"):
        panel[f"r_{col}"] = panel.groupby("date", sort=False)[col].rank(pct=True)
    panel["DynamicBreakout"] = panel[["r_Ret20", "r_Ma50Gap", "r_AtrPct"]].mean(axis=1)
    panel["DynamicChannel"] = panel[["r_RegressionGap", "r_Resistance60", "r_AtrPct"]].mean(axis=1)
    for ticker, rows in panel.groupby("ticker", sort=False):
        f = prices[str(ticker)]
        z = rows.set_index("date")[["DynamicBreakout", "DynamicChannel"]]
        f[["DynamicBreakout", "DynamicChannel"]] = z.reindex(f.index)
    return prices


def build_access(prices: dict[str, pd.DataFrame]) -> dict[str, dict[str, object]]:
    cols = ("Open", "High", "Low", "Close", "AtrPct", "Ema20", "DynamicBreakout", "DynamicChannel")
    out: dict[str, dict[str, object]] = {}
    for ticker, frame in prices.items():
        ns_days = frame.index.to_numpy(dtype="datetime64[ns]").astype(np.int64)
        item: dict[str, object] = {"days": ns_days}
        for col in cols:
            values = frame[col].to_numpy(float)
            item[col] = values
            valid = np.isfinite(values)
            item[f"{col}_days"] = ns_days[valid]
            item[f"{col}_valid"] = values[valid]
        out[ticker] = item
    return out


def lookup(access: dict[str, dict[str, object]], ticker: str, day: pd.Timestamp,
           column: str, *, prior: bool = False) -> float:
    item = access[ticker]
    days = item[f"{column}_days"]
    side = "left" if prior else "right"
    i = int(np.searchsorted(days, day.value, side=side)) - 1
    return float(item[f"{column}_valid"][i]) if i >= 0 else float("nan")


def prepare_candidates(source: pd.DataFrame, prices: dict[str, pd.DataFrame]) -> tuple[pd.DataFrame, pd.DataFrame]:
    d = source[source.code.isin(STRATEGY_SPEC)].copy()
    for col in ("event_date", "entry_date", "exit_date"):
        d[col] = pd.to_datetime(d[col]).dt.tz_localize(None).dt.normalize()
    d = d[(d.entry_date >= START) & (d.entry_date <= END)]
    missing = sorted(set(d.ticker) - set(prices))
    quality = pd.DataFrame([
        {"ticker": t, "issue": "missing_long_price_cache", "excluded": True} for t in missing
    ] + [
        {"ticker": t, "issue": "confirmed_split_adjustment_contamination", "excluded": True}
        for t in sorted(EXCLUDED_TICKERS)
    ])
    d = d[~d.ticker.isin(set(missing) | EXCLUDED_TICKERS)]
    d = d.dropna(subset=["ticker", "entry_date", "exit_date", "entry_price", "atr_pct"])
    d = d[d.exit_date >= d.entry_date]

    d["strength_score"] = d.groupby(["code", "entry_date"])["selection_score"].rank(pct=True)
    d["atr_score"] = d.groupby(["code", "entry_date"])["atr_pct"].rank(pct=True)
    resistance = d.groupby(["code", "entry_date"])["dist_to_resistance_pct"].rank(pct=True)
    breakout = (d.strength_score + d.atr_score) / 2.0
    channel = (d.strength_score + resistance.fillna(.5)) / 2.0
    d["composite_score"] = np.where(d.code.isin(["S8", "S3", "S13"]), breakout, channel)
    vol_pct = d.groupby(["code", "entry_date"])["vol_ratio"].rank(pct=True)
    rmse_current = d.strength_score.where(vol_pct.fillna(0) < .90, -1.0)
    d["current_score"] = np.select(
        [d.code.isin(["S8", "S3"]), d.code.eq("S13"), d.code.eq("RMSE2"), d.code.eq("TKFIB")],
        [d.atr_score, d.strength_score, rmse_current, d.composite_score],
        default=d.strength_score,
    )
    return d, quality


def attach_dynamic_candidate_scores(d: pd.DataFrame, access: dict[str, dict[str, object]]) -> pd.DataFrame:
    out = d.copy()
    out["dynamic_score"] = np.nan
    for ticker, rows in out.groupby("ticker", sort=False):
        family = rows.code.map(lambda x: STRATEGY_SPEC[str(x)][2]).to_numpy()
        b = np.array([lookup(access, str(ticker), x, "DynamicBreakout", prior=True) for x in rows.entry_date])
        c = np.array([lookup(access, str(ticker), x, "DynamicChannel", prior=True) for x in rows.entry_date])
        out.loc[rows.index, "dynamic_score"] = np.where(family == "breakout", b, c)
    return out


def candidate_books(d: pd.DataFrame, cap: int) -> dict[str, dict[pd.Timestamp, list[dict]]]:
    books = {}
    for mode, col in (("current", "current_score"), ("atr", "atr_score"),
                      ("composite", "composite_score"), ("dynamic", "dynamic_score")):
        ordered = d.sort_values(["entry_date", col, "ticker"], ascending=[True, False, True],
                                na_position="last", kind="mergesort")
        ordered = ordered.groupby("entry_date", sort=False).head(cap * 2)
        books[mode] = {
            day: list(group.to_dict("records")) for day, group in ordered.groupby("entry_date", sort=True)
        }
    return books


def _exit_timing(reason: str) -> str:
    value = str(reason).lower()
    if value.startswith("reversion"):
        return "open"
    if "horizon" in value:
        return "close"
    return "intraday"


def simulate(
    strategy: str,
    candidates: pd.DataFrame,
    prices: dict[str, pd.DataFrame],
    access: dict[str, dict[str, object]],
    books: dict[str, dict[pd.Timestamp, list[dict]]],
    rotation: RotationPolicy,
    stop: StopPolicy,
    *,
    one_way_cost: float = .001,
) -> tuple[pd.DataFrame, pd.DataFrame, dict]:
    cap, position_pct, family = STRATEGY_SPEC[strategy]
    start = candidates.entry_date.min(); end = candidates.exit_date.max()
    calendar: set[pd.Timestamp] = set(candidates.entry_date) | set(candidates.exit_date)
    for ticker in candidates.ticker.unique():
        idx = prices[str(ticker)].index
        calendar.update(idx[(idx >= start) & (idx <= end)])
    days = sorted(calendar)
    entries = books[rotation.score_mode]

    cash = float(STARTING_CAPITAL); cumulative_cost = 0.0; seq = 0
    positions: dict[int, dict] = {}; ledger = []; nav_rows = []
    rotations = stop_exits = natural_exits = 0; traded = 0.0
    ruined = False

    def px(ticker: str, day: pd.Timestamp, col: str, scale: float = 1.0) -> float:
        return lookup(access, ticker, day, col) * scale

    def position_score(p: dict, day: pd.Timestamp) -> float:
        if rotation.score_mode != "dynamic":
            return float(p["entry_score"])
        col = "DynamicBreakout" if family == "breakout" else "DynamicChannel"
        return lookup(access, p["ticker"], day, col, prior=True)

    def close(pid: int, day: pd.Timestamp, fill: float, reason: str,
              action: str = "exit", paired: str = "") -> None:
        nonlocal cash, cumulative_cost, traded, rotations, stop_exits, natural_exits
        p = positions.pop(pid); notional = p["quantity"] * fill
        fee = notional * one_way_cost; cash += notional; cumulative_cost += fee; traded += notional
        if reason == "rotation": rotations += 1
        elif reason.startswith("stop_"): stop_exits += 1
        else: natural_exits += 1
        ledger.append({
            "strategy": strategy, "rotation": rotation.name, "stop": stop.name,
            "date": day, "action": action, "ticker": p["ticker"], "price": fill,
            "reason": reason, "paired_ticker": paired, "notional": notional, "cost": fee,
            "return_pct": (fill / p["entry_price"] - 1) * 100,
            "holding_days": p["trading_days"],
        })

    def enter(row: dict, day: pd.Timestamp, budget: float, action: str, paired: str = "") -> bool:
        nonlocal cash, cumulative_cost, traded, seq
        if budget <= 0 or cash + 1e-8 < budget:
            return False
        ticker = str(row["ticker"]); entry_price = float(row["entry_price"])
        cache_open = lookup(access, ticker, day, "Open")
        if not np.isfinite(cache_open) or cache_open <= 0 or entry_price <= 0:
            return False
        quantity = budget / entry_price; fee = budget * one_way_cost
        cash -= budget; cumulative_cost += fee; traded += budget; seq += 1
        atr_pct = float(row["atr_pct"]); initial_risk = entry_price - float(row.get("stop_price", np.nan))
        if not np.isfinite(initial_risk) or initial_risk <= 0:
            initial_risk = entry_price * max(atr_pct, .01) / 100 * 2.0
        active_stop = None
        if stop.kind == "hard_pct": active_stop = entry_price * (1 - stop.value / 100)
        elif stop.kind in {"atr_fixed", "chandelier"}:
            active_stop = entry_price * (1 - stop.value * atr_pct / 100)
        positions[seq] = {
            "ticker": ticker, "entry_date": day, "entry_price": entry_price,
            "quantity": quantity, "scale": entry_price / cache_open,
            "entry_score": float(row[f"{rotation.score_mode}_score"]),
            "exit_date": pd.Timestamp(row["exit_date"]),
            "exit_price": float(row["exit_price"]) if pd.notna(row.get("exit_price")) else entry_price * (1 + float(row["return_pct"]) / 100),
            "exit_reason": str(row["exit_reason"]), "exit_timing": _exit_timing(row["exit_reason"]),
            "active_stop": active_stop, "initial_risk": initial_risk,
            "highest_close": entry_price, "trading_days": 0, "pending_open": False,
        }
        ledger.append({
            "strategy": strategy, "rotation": rotation.name, "stop": stop.name,
            "date": day, "action": action, "ticker": ticker, "price": entry_price,
            "reason": "signal", "paired_ticker": paired, "notional": budget, "cost": fee,
            "return_pct": np.nan, "holding_days": 0,
        })
        return True

    for day in days:
        # 전일 종가 확정 청산과 갭 손절은 시가 주문보다 먼저 처리한다.
        for pid, p in list(positions.items()):
            open_price = px(p["ticker"], day, "Open", p["scale"])
            if p["pending_open"]:
                close(pid, day, open_price, f"stop_{stop.kind}", "stop_exit"); continue
            if p["active_stop"] is not None and open_price <= p["active_stop"]:
                close(pid, day, open_price, f"stop_{stop.kind}_gap", "stop_exit"); continue
            if p["exit_date"] == day and p["exit_timing"] == "open" and p["entry_date"] < day:
                close(pid, day, p["exit_price"], p["exit_reason"])

        market_open = sum(p["quantity"] * px(p["ticker"], day, "Open", p["scale"])
                          for p in positions.values())
        gross_open_nav = cash + market_open
        budget = gross_open_nav * position_pct
        replacements = 0
        for row in entries.get(day, []):
            ticker = str(row["ticker"])
            if any(p["ticker"] == ticker for p in positions.values()):
                continue
            if len(positions) < cap:
                enter(row, day, budget, "entry"); continue
            if rotation.name == "no_rotation" or (rotation.max_replacements and replacements >= rotation.max_replacements):
                continue
            scored = [(position_score(p, day), pid, p) for pid, p in positions.items()]
            scored = [x for x in scored if np.isfinite(x[0])]
            if not scored: continue
            weak_score, weak_pid, weak = min(scored, key=lambda x: (x[0], x[2]["ticker"]))
            weak_open = px(weak["ticker"], day, "Open", weak["scale"])
            weak_return = weak_open / weak["entry_price"] - 1
            if rotation.gate == "loser" and weak_return > 0: continue
            if rotation.gate == "stale20" and (weak["trading_days"] < 20 or weak_return > 0): continue
            candidate_score = float(row[f"{rotation.score_mode}_score"])
            if not np.isfinite(candidate_score) or candidate_score < weak_score * (1 + rotation.hurdle):
                continue
            projected = cash + weak["quantity"] * weak_open
            if projected + 1e-8 < budget: continue
            old = weak["ticker"]
            close(weak_pid, day, weak_open, "rotation", "rotation_exit", ticker)
            if enter(row, day, budget, "rotation_entry", old): replacements += 1

        # 보수적으로 같은 날 손절과 기존 목표가가 모두 닿으면 손절을 먼저 적용한다.
        for pid, p in list(positions.items()):
            if p["active_stop"] is not None:
                low = px(p["ticker"], day, "Low", p["scale"])
                if low <= p["active_stop"]:
                    open_price = px(p["ticker"], day, "Open", p["scale"])
                    fill = open_price if open_price <= p["active_stop"] else p["active_stop"]
                    close(pid, day, fill, f"stop_{stop.kind}", "stop_exit")

        for pid, p in list(positions.items()):
            if p["exit_date"] == day:
                close(pid, day, p["exit_price"], p["exit_reason"])

        market_close = sum(p["quantity"] * px(p["ticker"], day, "Close", p["scale"])
                           for p in positions.values())
        raw_nav = cash + market_close - cumulative_cost
        if raw_nav <= 0 or ruined:
            ruined = True
            nav = 0.0
        else:
            nav = raw_nav
        prior_nav = nav_rows[-1]["nav"] if nav_rows else STARTING_CAPITAL
        nav_rows.append({
            "strategy": strategy, "rotation": rotation.name, "stop": stop.name,
            "date": day, "cash": cash, "market_value": market_close, "nav": nav,
            "daily_return_pct": (nav / prior_nav - 1) * 100 if prior_nav else 0.0,
            "open_count": len(positions), "cumulative_cost": cumulative_cost,
        })

        # 종가 정보로 계산한 새 손절선은 다음 거래일부터 유효하다.
        for p in positions.values():
            p["trading_days"] += 1
            close_price = px(p["ticker"], day, "Close", p["scale"])
            high_price = px(p["ticker"], day, "High", p["scale"])
            p["highest_close"] = max(p["highest_close"], close_price)
            if stop.kind == "chandelier":
                atr_pct = lookup(access, p["ticker"], day, "AtrPct")
                candidate = p["highest_close"] - stop.value * close_price * atr_pct / 100
                p["active_stop"] = max(p["active_stop"] or -np.inf, candidate)
            elif stop.kind == "breakeven" and high_price >= p["entry_price"] + stop.value * p["initial_risk"]:
                p["active_stop"] = max(p["active_stop"] or -np.inf, p["entry_price"])
            elif stop.kind == "time" and p["trading_days"] >= int(stop.value) and close_price <= p["entry_price"]:
                p["pending_open"] = True
            elif stop.kind == "ema20":
                ema = lookup(access, p["ticker"], day, "Ema20") * p["scale"]
                if np.isfinite(ema) and close_price < ema:
                    p["pending_open"] = True

    equity = pd.DataFrame(nav_rows); log = pd.DataFrame(ledger)
    running = np.maximum.accumulate(np.r_[STARTING_CAPITAL, equity.nav.to_numpy(float)])[1:]
    equity["drawdown_pct"] = (equity.nav.to_numpy(float) / running - 1) * 100
    years = max((equity.date.iloc[-1] - equity.date.iloc[0]).days / 365.25, 1e-9)
    final_nav = float(equity.nav.iloc[-1])
    summary = {
        "strategy": strategy, "rotation": rotation.name, "stop": stop.name,
        "final_nav": final_nav,
        "cagr_pct": ((final_nav / STARTING_CAPITAL) ** (1 / years) - 1) * 100 if final_nav > 0 else -100.0,
        "max_dd_pct": float(equity.drawdown_pct.min()),
        "calmar": np.nan, "rotations": rotations, "stop_exits": stop_exits,
        "natural_exits": natural_exits, "total_cost": cumulative_cost,
        "annual_turnover_pct": traded / 2 / max(equity.nav.mean(), 1e-9) / years * 100,
        "max_positions": int(equity.open_count.max()), "min_cash": float(equity.cash.min()),
        "ruined": ruined,
    }
    summary["calmar"] = summary["cagr_pct"] / abs(summary["max_dd_pct"]) if summary["max_dd_pct"] else np.nan
    return equity, log, summary


def annual_metrics(equity: pd.DataFrame, ledger: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for year, g in equity.groupby(equity.date.dt.year):
        g = g.sort_values("date"); start_nav = float(g.nav.iloc[0] / (1 + g.daily_return_pct.iloc[0] / 100))
        ret = (float(g.nav.iloc[-1]) / start_nav - 1) * 100 if start_nav > 0 else -100.0
        if start_nav <= 0:
            mdd = -100.0
        else:
            running = np.maximum.accumulate(np.r_[start_nav, g.nav.to_numpy(float)])[1:]
            mdd = float(((g.nav.to_numpy(float) / np.maximum(running, 1e-12) - 1) * 100).min())
        traded = 0.0 if ledger.empty else float(ledger[pd.to_datetime(ledger.date).dt.year == year].notional.sum())
        rows.append({"year": int(year), "cagr_pct": ret, "max_dd_pct": mdd,
                     "calmar": ret / abs(mdd) if mdd else np.nan,
                     "turnover_pct": traded / 2 / max(float(g.nav.mean()), 1e-9) * 100})
    return pd.DataFrame(rows)


def robust_rank(metrics: pd.DataFrame, names: list[str], train_years: list[int]) -> pd.DataFrame:
    x = metrics[metrics.year.isin(train_years) & metrics.config.isin(names)].copy()
    scored = []
    for year, g in x.groupby("year"):
        g = g.copy()
        g["score"] = (
            .7 * g.calmar.rank(pct=True) + .2 * g.cagr_pct.rank(pct=True)
            + .1 * (-g.turnover_pct).rank(pct=True)
        )
        scored.append(g[["config", "score"]])
    z = pd.concat(scored).groupby("config").score.agg(["median", lambda s: s.quantile(.75)-s.quantile(.25)])
    z.columns = ["median_score", "iqr_score"]
    z["robust_score"] = z.median_score - .25 * z.iqr_score
    return z.sort_values(["robust_score", "median_score"], ascending=False)


def _curve_metrics(frame: pd.DataFrame, value: str = "nav") -> dict:
    g = frame.sort_values("date")
    values = g[value].to_numpy(float)
    years = max((pd.Timestamp(g.date.iloc[-1]) - pd.Timestamp(g.date.iloc[0])).days / 365.25, 1e-9)
    running = np.maximum.accumulate(np.r_[STARTING_CAPITAL, values])[1:]
    dd = values / np.maximum(running, 1e-12) - 1
    max_underwater = current = 0
    for x in dd:
        current = current + 1 if x < -1e-12 else 0
        max_underwater = max(max_underwater, current)
    final = float(values[-1])
    return {
        "final_nav": final,
        "cagr_pct": ((final / STARTING_CAPITAL) ** (1 / years) - 1) * 100 if final > 0 else -100.0,
        "max_dd_pct": float(dd.min() * 100),
        "max_underwater_trading_days": int(max_underwater),
    }


def build_oos_and_cost_tables(equity: pd.DataFrame, selections: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    equity = equity.copy()
    equity["year"] = pd.to_datetime(equity.date).dt.year
    oos_rows = []; oos_summary = []; cost_rows = []
    for strategy, picks in selections[selections.test_year <= 2026].groupby("strategy"):
        capital = STARTING_CAPITAL
        for pick in picks.sort_values("test_year").itertuples(index=False):
            config = f"{pick.rotation}__{pick.stop}"
            g = equity[(equity.strategy == strategy) & (equity.config == config)
                       & (equity.year == int(pick.test_year))].sort_values("date")
            for row in g.itertuples(index=False):
                capital *= 1 + float(row.daily_return_pct) / 100
                oos_rows.append({"strategy": strategy, "date": row.date, "nav": capital,
                                 "test_year": int(pick.test_year), "config": config})
        stitched = pd.DataFrame([x for x in oos_rows if x["strategy"] == strategy])
        chosen_metrics = _curve_metrics(stitched)
        baseline = equity[(equity.strategy == strategy)
                          & (equity.config == "no_rotation__natural_only")
                          & equity.year.between(2016, 2026)].sort_values("date")
        baseline_capital = STARTING_CAPITAL
        baseline_rows = []
        for row in baseline.itertuples(index=False):
            baseline_capital *= 1 + float(row.daily_return_pct) / 100
            baseline_rows.append({"date": row.date, "nav": baseline_capital})
        base_metrics = _curve_metrics(pd.DataFrame(baseline_rows))
        chosen_calmar = chosen_metrics["cagr_pct"] / abs(chosen_metrics["max_dd_pct"])
        baseline_calmar = base_metrics["cagr_pct"] / abs(base_metrics["max_dd_pct"])
        decision = "research_candidate" if (
            chosen_calmar > baseline_calmar and chosen_metrics["cagr_pct"] > base_metrics["cagr_pct"]
        ) else "keep_baseline"
        if strategy == "TKFIB": decision = "legacy_research_only"
        oos_summary.append({
            "strategy": strategy, **chosen_metrics,
            "calmar": chosen_calmar,
            "baseline_cagr_pct": base_metrics["cagr_pct"],
            "baseline_max_dd_pct": base_metrics["max_dd_pct"],
            "baseline_calmar": baseline_calmar,
            "cagr_delta_pct_point": chosen_metrics["cagr_pct"] - base_metrics["cagr_pct"],
            "mdd_delta_pct_point": chosen_metrics["max_dd_pct"] - base_metrics["max_dd_pct"],
            "calmar_delta": chosen_calmar - baseline_calmar,
            "decision": decision,
        })

    for pick in selections[selections.test_year == 2027].itertuples(index=False):
        config = f"{pick.rotation}__{pick.stop}"
        g = equity[(equity.strategy == pick.strategy) & (equity.config == config)].copy()
        g["gross_nav"] = g.nav + g.cumulative_cost
        g["stress_nav"] = np.maximum(g.nav - g.cumulative_cost, 0.0)
        for mode, col, cost in (("gross", "gross_nav", 0.0), ("base", "nav", .001),
                                ("stress", "stress_nav", .002)):
            cost_rows.append({"strategy": pick.strategy, "rotation": pick.rotation,
                              "stop": pick.stop, "cost_mode": mode,
                              "one_way_cost_pct": cost * 100, **_curve_metrics(g, col)})
    return pd.DataFrame(oos_rows), pd.DataFrame(oos_summary), pd.DataFrame(cost_rows)


def render_report(summary: pd.DataFrame, selections: pd.DataFrame,
                  oos_summary: pd.DataFrame | None = None,
                  cost_sensitivity: pd.DataFrame | None = None) -> str:
    final = selections[selections.test_year == 2027].copy()
    table = final[["strategy", "rotation", "stop", "robust_score"]].round(3).to_html(index=False, classes="data", border=0)
    oos = selections[selections.test_year <= 2026].to_html(index=False, classes="data", border=0)
    best = summary.sort_values("calmar", ascending=False).groupby("strategy").head(5)
    best_table = best[["strategy", "stage", "rotation", "stop", "cagr_pct", "max_dd_pct", "calmar",
                       "annual_turnover_pct"]].round(2).to_html(index=False, classes="data", border=0)
    oos_table = "" if oos_summary is None else oos_summary.round(2).to_html(index=False, classes="data", border=0)
    cost_table = "" if cost_sensitivity is None else cost_sensitivity.round(2).to_html(index=False, classes="data", border=0)
    extra = ".data{font-size:12px}.data th,.data td{white-space:nowrap}.scroll{margin-bottom:24px}"
    return f'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>Best5 교체·손절 워크포워드</title>{FONTS}<style>{CSS}{extra}</style></head><body><div class="page narrow"><main><span class="eyebrow">Best5 · Walk-forward Lab</span><h1>교체·손절 전략 확장 연구</h1><p class="dek">2010~2015 최초 학습 후 매년 이전 데이터만으로 정책을 다시 고른 워크포워드 연구입니다. 전략별 독립 자본, 편도 0.10% 비용, 장중·갭 손절을 적용했습니다.</p><div class="note"><b>주의:</b> TKFIB는 연구 대조군이며 현재 배포 대상이 아닙니다. MNST는 확인된 분할 조정 오류로 전 구간에서 제외했습니다.</div><h2>연결 표본외 성과</h2><div class="scroll">{oos_table}</div><h2>다음 기간 적용 후보</h2><div class="scroll">{table}</div><h2>최종 후보 비용 민감도</h2><div class="scroll">{cost_table}</div><h2>고정 정책 상위 결과</h2><div class="scroll">{best_table}</div><h2>연도별 워크포워드 선택</h2><div class="scroll">{oos}</div><footer>연구용 결과이며 과거 성과는 미래 수익을 보장하지 않습니다.</footer></main></div></body></html>'''


def finalize_existing() -> None:
    summary = pd.read_csv(RESULTS / "rotation_stop_summary.csv")
    selections = pd.read_csv(RESULTS / "rotation_stop_walkforward_selections.csv")
    equity = pd.read_csv(
        RESULTS / "rotation_stop_daily_nav.csv",
        usecols=["strategy", "config", "date", "nav", "daily_return_pct", "cumulative_cost"],
        parse_dates=["date"],
    )
    oos, oos_summary, costs = build_oos_and_cost_tables(equity, selections)
    oos.to_csv(RESULTS / "rotation_stop_walkforward_nav.csv", index=False)
    oos_summary.to_csv(RESULTS / "rotation_stop_walkforward_summary.csv", index=False, encoding="utf-8-sig")
    costs.to_csv(RESULTS / "rotation_stop_cost_sensitivity.csv", index=False, encoding="utf-8-sig")
    (REPORTS / "rotation-stop-walkforward.html").write_text(
        render_report(summary, selections, oos_summary, costs), encoding="utf-8"
    )
    print("wrote walk-forward NAV, cost sensitivity, and refreshed HTML", flush=True)


def run() -> None:
    RESULTS.mkdir(exist_ok=True); REPORTS.mkdir(exist_ok=True)
    source = pd.read_parquet(CANDIDATES_PATH)
    wanted = sorted(set(source[source.code.isin(STRATEGY_SPEC)].ticker) - EXCLUDED_TICKERS)
    available = [t for t in wanted if (PRICE_DIR / f"{str(t).replace('/', '_')}_1d_max.parquet").exists()]
    prices = add_daily_features(load_prices(available))
    access = build_access(prices)
    candidates, quality = prepare_candidates(source, prices)
    candidates = attach_dynamic_candidate_scores(candidates, access)
    quality.to_csv(RESULTS / "rotation_stop_price_quality.csv", index=False, encoding="utf-8-sig")

    all_summary = []; all_annual = []; all_equity = {}; all_ledger = {}
    selections = []
    rotations = rotation_policies(); stops = stop_policies()
    for strategy, group in candidates.groupby("code", sort=False):
        strategy = str(strategy); cap = STRATEGY_SPEC[strategy][0]
        strategy_prices = {t: prices[t] for t in group.ticker.unique()}
        books = candidate_books(group, cap)

        def evaluate(rotation: RotationPolicy, stop: StopPolicy, stage: str) -> str:
            key = f"{rotation.name}__{stop.name}"
            if (strategy, key) in all_equity: return key
            eq, log, summary = simulate(strategy, group, strategy_prices, access, books, rotation, stop)
            summary["stage"] = stage; all_summary.append(summary)
            annual = annual_metrics(eq, log); annual["strategy"] = strategy; annual["config"] = key
            all_annual.append(annual); all_equity[(strategy, key)] = eq; all_ledger[(strategy, key)] = log
            print(f"{strategy} {stage} {key}: CAGR={summary['cagr_pct']:.2f} MDD={summary['max_dd_pct']:.2f}", flush=True)
            return key

        rotation_names = [evaluate(r, BASE_STOP, "rotation") for r in rotations]
        stop_names = [evaluate(BASE_ROTATION, s, "stop") for s in stops]
        annual_df = pd.concat([x for x in all_annual if x.strategy.iloc[0] == strategy], ignore_index=True)

        combos: dict[str, tuple[RotationPolicy, StopPolicy]] = {}
        for test_year in TEST_YEARS:
            years = list(range(2010, test_year))
            top_r = robust_rank(annual_df, rotation_names, years).head(3).index
            top_s = robust_rank(annual_df, stop_names, years).head(3).index
            for rk in top_r:
                rname = rk.split("__", 1)[0]; r = next(x for x in rotations if x.name == rname)
                for sk in top_s:
                    sname = sk.split("__", 1)[1]; s = next(x for x in stops if x.name == sname)
                    combos[f"{r.name}__{s.name}"] = (r, s)
        for r, s in combos.values(): evaluate(r, s, "combined")

        annual_df = pd.concat([x for x in all_annual if x.strategy.iloc[0] == strategy], ignore_index=True)
        combo_names = list(combos)
        for test_year in (*TEST_YEARS, 2027):
            years = list(range(2010, min(test_year, 2027)))
            ranked = robust_rank(annual_df, combo_names, years)
            chosen = ranked.index[0]; rname, sname = chosen.split("__", 1)
            row = {"strategy": strategy, "test_year": test_year, "rotation": rname, "stop": sname,
                   "robust_score": float(ranked.iloc[0].robust_score)}
            if test_year <= 2026:
                metric = annual_df[(annual_df.config == chosen) & (annual_df.year == test_year)]
                if len(metric): row.update({f"test_{c}": float(metric.iloc[0][c]) for c in ("cagr_pct", "max_dd_pct", "calmar", "turnover_pct")})
            selections.append(row)

        # 장시간 실행 중단 시에도 완료 전략의 핵심 결과를 보존한다.
        pd.DataFrame(all_summary).to_csv(
            RESULTS / "rotation_stop_summary.checkpoint.csv", index=False, encoding="utf-8-sig"
        )
        pd.concat(all_annual, ignore_index=True).to_csv(
            RESULTS / "rotation_stop_annual_metrics.checkpoint.csv", index=False, encoding="utf-8-sig"
        )
        pd.DataFrame(selections).to_csv(
            RESULTS / "rotation_stop_walkforward_selections.checkpoint.csv", index=False, encoding="utf-8-sig"
        )

    summary_df = pd.DataFrame(all_summary); annual_df = pd.concat(all_annual, ignore_index=True)
    selection_df = pd.DataFrame(selections)
    equity_df = pd.concat([v.assign(config=k[1]) for k, v in all_equity.items()], ignore_index=True)
    ledger_df = pd.concat([v.assign(config=k[1]) for k, v in all_ledger.items()], ignore_index=True)
    summary_df.to_csv(RESULTS / "rotation_stop_summary.csv", index=False, encoding="utf-8-sig")
    annual_df.to_csv(RESULTS / "rotation_stop_annual_metrics.csv", index=False, encoding="utf-8-sig")
    selection_df.to_csv(RESULTS / "rotation_stop_walkforward_selections.csv", index=False, encoding="utf-8-sig")
    equity_df.to_csv(RESULTS / "rotation_stop_daily_nav.csv", index=False)
    ledger_df.to_csv(RESULTS / "rotation_stop_trades.csv", index=False, encoding="utf-8-sig")
    (REPORTS / "rotation-stop-walkforward.html").write_text(render_report(summary_df, selection_df), encoding="utf-8")
    print("wrote rotation_stop_* and reports/rotation-stop-walkforward.html", flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--run", action="store_true")
    parser.add_argument("--finalize", action="store_true", help="기존 전체 결과로 OOS·비용표와 HTML 생성")
    args = parser.parse_args()
    if args.finalize: finalize_existing()
    elif args.run: run(); finalize_existing()
    else: parser.error("전체 연구 실행은 --run, 기존 결과 마감은 --finalize를 지정하세요.")


if __name__ == "__main__":
    main()
