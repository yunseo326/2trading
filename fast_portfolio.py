"""고속 포트폴리오 재생기.

`portfolio_backtest.simulate_portfolio`와 **같은 규칙**을 훨씬 빠르게 돌린다
(10만행 기준 약 14초 → 0.1초). 카탈로그 사후평가처럼 같은 후보 집합을
랭킹규칙·기간을 바꿔가며 수천 번 재생해야 할 때 쓴다.

규칙(원본과 동일)
    - 진입일 오름차순으로 후보를 처리한다.
    - 같은 날짜의 청산을 그 날 신규 진입보다 **먼저**, 그리고 **하루에 한 번만**
      반영한다(현금 회수 우선). 따라서 같은 날 진입·청산되는 거래는 그 날
      나머지 시간 동안 슬롯을 계속 차지한다.
    - 한 티커는 동시에 한 포지션만 — 보유 중 같은 티커 재신호는 거절
      (원본의 `unique_ticker=True`에 해당하며, 여기서는 항상 켜져 있다).
    - 배분금은 진입 시점 **현재 자본** × `position_pct`.
    - 슬롯이 차 있거나 현금이 모자라면 거절한다.
    - 일별 평가손익(mark-to-market)은 반영하지 않는다. 이 고속기는 후보 랭킹의
      CAGR/체결수 대량 비교 전용이며, 반환하는 MDD는 청산시점 프록시다.
      실제 위험 보고에는 `portfolio_backtest.simulate_portfolio`의 daily MTM을 쓴다.

원본과의 일치 — 검증됨
    `fair_strategy_ranking.py`가 만든 **312개 셀(78전략 × cap5/10 × fifo/강도순)을
    전부 재현**한다. 최대 CAGR 차이 3.6e-15(부동소수점 오차), 체결수 차이 0건.
    대조는 `build_catalog_candidates.py --parity`로 재실행할 수 있고 결과는
    `results/catalog78_parity_check.csv`에 남는다.

    남는 유일한 차이는 **같은 날 같은 티커가 여러 행으로 들어올 때**의 동점
    처리다(이쪽은 안정 정렬, 원본 `sort_values`는 기본이 퀵소트). 실제 카탈로그
    78개에는 그런 중복이 0건이라 영향이 없지만, 합성 데이터로 그 성질을
    `tests/test_fast_portfolio.py`에 고정해 뒀다.

사용
    from fast_portfolio import fast_sim
    r = fast_sim(trades, cap=10, position_pct=0.10, priority="score_desc")
    r["cagr_pct"], r["max_dd_pct"], r["accepted"]
"""

from __future__ import annotations

import heapq

import numpy as np
import pandas as pd

STARTING_CAPITAL = 100_000.0

REQUIRED_COLUMNS = ("ticker", "entry_date", "exit_date", "return_pct")


def fast_sim(
    trades: pd.DataFrame,
    cap: int,
    position_pct: float,
    priority: str = "score_desc",
    starting_capital: float = STARTING_CAPITAL,
    ascending: bool = False,
) -> dict:
    """후보 트레이드를 슬롯 제한 포트폴리오로 재생한다.

    Args:
        trades: `ticker`, `entry_date`, `exit_date`, `return_pct` 필수.
            `priority="score_desc"`면 `selection_score`도 필요하다.
        cap: 동시 보유 종목 수 상한.
        position_pct: 종목당 배분 비율(진입 시점 자본 대비).
        priority: `"score_desc"`(selection_score 내림차순, 동점은 티커 오름차순)
            또는 `"fifo"`(티커 알파벳순).
        ascending: `score_desc`에서 정렬 방향을 뒤집는다(낮은 점수 우선).

    Returns:
        accepted / cagr_pct / max_dd_pct / final / calmar 및 거절 사유별 건수.
    """
    missing = [c for c in REQUIRED_COLUMNS if c not in trades.columns]
    if missing:
        raise KeyError(f"필수 열이 없습니다: {missing}")
    if priority == "score_desc" and "selection_score" not in trades.columns:
        raise KeyError("priority='score_desc'에는 selection_score 열이 필요합니다")

    if trades.empty:
        return {"accepted": 0, "cagr_pct": float("nan"), "max_dd_pct": 0.0,
                "final": starting_capital, "calmar": float("nan"),
                "rej_dup": 0, "rej_cap": 0, "rej_cash": 0, "candidates": 0,
                "valuation_mode": "realized_exit_only_fast", "risk_metrics_valid": False}

    if priority == "fifo":
        d = trades.sort_values(["entry_date", "ticker"], kind="mergesort")
    else:
        d = trades.sort_values(
            ["entry_date", "selection_score", "ticker"],
            ascending=[True, ascending, True], kind="mergesort",
        )

    ent = d.entry_date.values.astype("datetime64[D]").astype(np.int64)
    ex = d.exit_date.values.astype("datetime64[D]").astype(np.int64)
    ret = d.return_pct.values.astype(float)
    tick = pd.factorize(d.ticker.values)[0]

    capital = cash = float(starting_capital)
    heap: list[tuple[int, float, float, int, int]] = []
    active: set[int] = set()
    n_open = seq = accepted = 0
    rej_dup = rej_cap = rej_cash = 0
    eq_t: list[int] = [int(ent[0])]
    eq_v: list[float] = [capital]

    current_day = None
    for i in range(len(ent)):
        day = ent[i]
        # 청산은 **날짜가 바뀔 때 한 번만** 반영한다. 원본 simulate_portfolio가
        # 진입일 루프 맨 앞에서 `_settle_exits_up_to(d)`를 부르는 것과 같다.
        # 행마다 청산을 반영하면, 같은 날 진입·청산되는 거래(holding_bars=0)가
        # 그 날 안에서 슬롯을 비워줘 뒤 후보가 대신 들어가 버린다. 실측하면
        # 그런 거래가 있는 31개 전략에서 CAGR이 최대 2.72%p까지 갈렸다.
        if day != current_day:
            current_day = day
            while heap and heap[0][0] <= day:
                exit_day, size, r, _, tk = heapq.heappop(heap)
                pnl = size * r / 100.0
                capital += pnl
                cash += size + pnl
                n_open -= 1
                active.discard(tk)
                eq_t.append(exit_day)
                eq_v.append(capital)

        tk = tick[i]
        if tk in active:
            rej_dup += 1
            continue
        if n_open >= cap:
            rej_cap += 1
            continue
        size = capital * position_pct
        if cash < size:
            rej_cash += 1
            continue

        cash -= size
        n_open += 1
        seq += 1
        accepted += 1
        active.add(tk)
        heapq.heappush(heap, (int(ex[i]), size, float(ret[i]), seq, int(tk)))

    while heap:
        exit_day, size, r, _, tk = heapq.heappop(heap)
        pnl = size * r / 100.0
        capital += pnl
        cash += size + pnl
        eq_t.append(exit_day)
        eq_v.append(capital)

    eq = pd.DataFrame({"d": eq_t, "v": eq_v}).drop_duplicates("d", keep="last")
    v = eq.v.to_numpy()
    if len(v) > 1:
        peak = np.maximum.accumulate(v)
        max_dd = float(((v - peak) / peak).min() * 100.0)
    else:
        max_dd = 0.0
    # 시작일은 반드시 '첫 진입일'로 고정한다. eq의 첫 행을 쓰면, 첫 진입일과 같은
    # 날짜의 청산이 있을 때 drop_duplicates(keep="last")가 초기 지점을 지워버려
    # 기간이 짧아지고 CAGR이 부풀려진다(원본 simulate_portfolio와 같은 처리).
    years = (eq.d.iloc[-1] - int(ent[0])) / 365.25
    cagr = ((capital / starting_capital) ** (1 / years) - 1) * 100 if years > 0 and capital > 0 else float("nan")

    return {
        "candidates": int(len(d)), "accepted": accepted,
        "cagr_pct": cagr, "max_dd_pct": max_dd, "final": capital,
        "calmar": cagr / abs(max_dd) if max_dd else float("nan"),
        "rej_dup": rej_dup, "rej_cap": rej_cap, "rej_cash": rej_cash,
        "valuation_mode": "realized_exit_only_fast", "risk_metrics_valid": False,
    }


def day_rank(d: pd.DataFrame, col: str, higher_is_better: bool = True) -> pd.Series:
    """같은 진입일 안에서의 백분위 순위(0~1, 클수록 우선).

    여러 지표를 합성해 `selection_score`를 만들 때 쓴다. 값이 클수록 좋은
    지표는 `higher_is_better=True`, 작을수록 좋으면 False.
    """
    return d.groupby("entry_date")[col].rank(pct=True, ascending=higher_is_better).fillna(0.5)


def composite_score(d: pd.DataFrame, features: list[tuple[str, int]]) -> pd.Series:
    """`[(열, 부호)]`의 같은 날 백분위 순위 평균. 부호 +1이면 클수록 우선."""
    return sum(day_rank(d, col, sign > 0) for col, sign in features) / len(features)
