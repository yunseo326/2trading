"""Continuous S8 target/horizon walk-forward without year-end liquidation.

Each year's exit rule is selected only from completed prior years.  Capital and
open positions carry across December/January; an open position keeps the rule
that was fixed on its entry date.  Candidate ranking, one-day validity, sizing,
stops, and no-rotation behavior remain unchanged.
"""
from __future__ import annotations

from pathlib import Path

import pandas as pd

from s8_reverse_design import (
    RESULTS, ExitRule, RunConfig, _wf_configs, annual_metrics,
    ensure_local_runtime, experiment_configs, load_prices, load_s8, simulate, summarize,
)

START = pd.Timestamp("2016-01-01")
ANNUAL_SOURCE = RESULTS / "s8_reverse_annual_metrics.csv"


def build_exit_schedule(annual: pd.DataFrame, years: list[int]) -> tuple[dict[int, ExitRule], pd.DataFrame]:
    known = {c.name: c for c in experiment_configs()}
    schedule: dict[int, ExitRule] = {}
    rows: list[dict] = []
    for year in years:
        _, choice = _wf_configs(annual, year)
        name = choice["exit_rule"]
        rule = known[name].exit_rule
        schedule[year] = rule
        rows.append({
            "test_year": year,
            "training_through": year - 1,
            "exit_rule": name,
            "target_r": rule.target_r,
            "horizon": rule.horizon,
        })
    return schedule, pd.DataFrame(rows)


def run() -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    ensure_local_runtime()
    if not ANNUAL_SOURCE.exists():
        raise FileNotFoundError(
            f"{ANNUAL_SOURCE} is required; run s8_reverse_design.py first."
        )
    candidates = load_s8()
    candidates = candidates[candidates.entry_date >= START].copy()
    prices = load_prices(candidates.ticker.unique())
    candidates = candidates[candidates.ticker.isin(prices)].copy()
    end = pd.Timestamp(candidates.exit_date.max())
    years = list(range(int(START.year), int(end.year) + 1))
    annual_source = pd.read_csv(ANNUAL_SOURCE)
    schedule, selections = build_exit_schedule(annual_source, years)

    configs = {
        "baseline_4r_60d": RunConfig("baseline_4r_60d"),
        "prior_year_selected_exit": RunConfig("prior_year_selected_exit"),
    }
    navs: dict[str, pd.DataFrame] = {}
    logs: dict[str, pd.DataFrame] = {}
    navs["baseline_4r_60d"], logs["baseline_4r_60d"], _ = simulate(
        candidates, prices, configs["baseline_4r_60d"], start=START, end=end,
    )
    navs["prior_year_selected_exit"], logs["prior_year_selected_exit"], _ = simulate(
        candidates, prices, configs["prior_year_selected_exit"], start=START, end=end,
        exit_rule_by_year=schedule,
    )

    summary_rows = []
    annual_rows = []
    for name, nav in navs.items():
        row = summarize(nav, logs[name], configs[name])
        summary_rows.append({
            "method": name,
            "start": nav.date.iloc[0], "end": nav.date.iloc[-1],
            "final_capital": row["final_capital"], "cagr_pct": row["cagr_pct"],
            "max_dd_pct": row["max_dd_pct"], "calmar": row["calmar"],
            "trades": row["trades"], "total_cost": row["total_cost"],
            "year_end_liquidation": False,
            "open_positions_keep_entry_rule": True,
        })
        a = annual_metrics(nav)
        a.insert(0, "method", name)
        annual_rows.append(a)

    summary = pd.DataFrame(summary_rows)
    annual = pd.concat(annual_rows, ignore_index=True)
    entry_rules = (logs["prior_year_selected_exit"]
                   .loc[lambda x: x.action.eq("entry"), ["date", "target_r", "horizon"]]
                   .assign(entry_year=lambda x: pd.to_datetime(x.date).dt.year)
                   .groupby(["entry_year", "target_r", "horizon"], as_index=False)
                   .size().rename(columns={"size": "entries"}))
    selections = selections.merge(entry_rules, left_on=["test_year", "target_r", "horizon"],
                                  right_on=["entry_year", "target_r", "horizon"], how="left")
    selections = selections.drop(columns="entry_year").fillna({"entries": 0})

    summary.to_csv(RESULTS / "s8_exit_continuous_summary.csv", index=False, encoding="utf-8-sig")
    annual.to_csv(RESULTS / "s8_exit_continuous_annual.csv", index=False, encoding="utf-8-sig")
    selections.to_csv(RESULTS / "s8_exit_continuous_selections.csv", index=False, encoding="utf-8-sig")
    pd.concat(
        [log.assign(method=name) for name, log in logs.items()], ignore_index=True
    ).to_csv(RESULTS / "s8_exit_continuous_trade_ledger.csv", index=False, encoding="utf-8-sig")
    return summary, annual, selections


if __name__ == "__main__":
    s, _, choices = run()
    print(s.to_string(index=False))
    print(choices.to_string(index=False))
