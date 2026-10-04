"""Validation helpers shared by future parameter/feature searches."""
import pandas as pd


def random_year_revalidation(start_year=2015, end_year=2025, count=3, seed=20260915):
    """Frozen calendar-year blocks inside the explored range; explicitly NOT OOS."""
    import random
    if start_year > end_year or not 1 <= count <= end_year-start_year+1:
        raise ValueError("Invalid year range or block count")
    years = sorted(random.Random(seed).sample(list(range(start_year, end_year+1)), count))
    return dict(policy_id="random_year_revalidation_v1", seed=seed, block_unit="calendar_year",
                block_count=count, classification="IN_SAMPLE_RANDOM_REVALIDATION", independent_oos=False,
                research_start=f"{start_year}-01-01", research_end=f"{end_year}-12-31",
                selected_blocks=[dict(block_id=f"year_{y}", start=f"{y}-01-01", end=f"{y}-12-31") for y in years],
                sampling_rule="Uniform years without replacement, sampled once before outcome inspection",
                execution_rule="Independent run per block; warmup before start, flat initial book, open lots retained at end",
                comparison_rule="Reuse the same blocks across all compared variants; do not redraw after poor results",
                training_rule="Exploratory data overlap permitted by user; no independent OOS claim",
                future_validation="Separate pre-2015 or post-2025 data after verifying prior exposure; not yet reserved")


def random_month_revalidation(start_year=2015, end_year=2025, months=6, seed=20260915):
    """One within-year month block per three-year stratum, excluding adjacent years."""
    import calendar
    from itertools import product
    import random
    if start_year > end_year or isinstance(months, bool) or not isinstance(months, int) or not 1 <= months <= 12:
        raise ValueError("Invalid year range or month count")
    strata = [list(range(y, min(y+3, end_year+1))) for y in range(start_year, end_year+1, 3)]
    feasible = [ys for ys in product(*strata) if all(b-a > 1 for a,b in zip(ys,ys[1:]))]
    if not feasible:
        raise ValueError("No nonconsecutive year selection exists")
    rng = random.Random(seed)
    years = rng.choice(feasible)
    blocks = []
    for group, year in zip(strata, years):
        month = rng.randint(1, 13-months)
        last = month+months-1
        blocks.append(dict(block_id=f"{year}_{month:02d}_{last:02d}",
                           stratum_start=group[0], stratum_end=group[-1],
                           start=f"{year}-{month:02d}-01",
                           end=f"{year}-{last:02d}-{calendar.monthrange(year,last)[1]:02d}"))
    return dict(policy_id="random_month_revalidation_v2", supersedes="random_year_revalidation_v1",
                seed=seed, research_start=f"{start_year}-01-01", research_end=f"{end_year}-12-31",
                block_unit="consecutive_calendar_months_within_one_year", months_per_block=months,
                duration_basis="Six months is initial implementation default based on user example",
                block_count=len(blocks), selected_blocks=blocks,
                classification="IN_SAMPLE_RANDOM_REVALIDATION", independent_oos=False,
                sampling_rule="Uniform feasible nonadjacent year tuples across three-year strata, then uniform start month",
                trailing_stratum_rule="Include the final incomplete stratum",
                execution_rule="Independent run per block; calendar bounds mapped to real sessions; warmup only before start; flat initial book; preserve open lots at end",
                comparison_rule="Freeze blocks across variants; no outcome-driven resampling",
                future_validation="Pre-2015 or post-2025 validation remains separate and requires prior-exposure review")


def purged_split(rows, split_date, decision_col="signal_date", label_end_col="label_end_date"):
    """A training label must be fully observable BEFORE the validation boundary."""
    boundary = pd.Timestamp(split_date)
    decisions = pd.to_datetime(rows[decision_col])
    ends = pd.to_datetime(rows[label_end_col])
    train = rows[(decisions < boundary) & (ends < boundary)].copy()
    test = rows[decisions >= boundary].copy()
    excluded = rows[(decisions < boundary) & ~(ends < boundary)].copy()
    return train, test, excluded
