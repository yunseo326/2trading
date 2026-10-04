import pytest
from strategy_evaluation.validation import random_year_revalidation, random_month_revalidation


def test_blocks_reproducible_disjoint_and_explicitly_not_oos():
    plan=random_year_revalidation()
    assert plan==random_year_revalidation()
    assert plan["independent_oos"] is False
    blocks=plan["selected_blocks"]
    assert len({b["block_id"] for b in blocks})==3
    assert all("2015-01-01" <= b["start"] <= b["end"] <= "2025-12-31" for b in blocks)
    assert all(a["end"] < b["start"] for a,b in zip(blocks,blocks[1:]))


def test_invalid_block_count():
    with pytest.raises(ValueError):
        random_year_revalidation(count=12)


def test_month_blocks_stratified_reproducible_and_nonadjacent():
    from datetime import date
    import calendar
    for seed in range(100):
        plan=random_month_revalidation(seed=seed)
        assert plan==random_month_revalidation(seed=seed)
        assert plan["independent_oos"] is False
        blocks=plan["selected_blocks"]
        assert len(blocks)==4
        years=[]
        for block,(lo,hi) in zip(blocks,[(2015,2017),(2018,2020),(2021,2023),(2024,2025)]):
            start,end=date.fromisoformat(block["start"]),date.fromisoformat(block["end"])
            assert lo <= start.year == end.year <= hi
            assert end.month-start.month+1==6
            assert start.day==1 and end.day==calendar.monthrange(end.year,end.month)[1]
            years.append(start.year)
        assert all(b-a>1 for a,b in zip(years,years[1:]))


def test_invalid_month_count():
    with pytest.raises(ValueError):
        random_month_revalidation(months=13)
