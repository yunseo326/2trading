from __future__ import annotations

import json
import math
import sys
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parent / ".runtime_pkgs"))

import numpy as np
import pandas as pd


ROOT = Path(__file__).resolve().parent
RESULTS = ROOT / "results"
SOURCE_STEM = "new_strategy_backtest_2026-09-13"
OUTPUT = ROOT / "incoming_experiments" / "new_residual_trend_momentum_v1_2026-09-13"
SOURCE_PROJECT = "2trading"
SOURCE_FAMILY = "new_residual_trend_momentum"
MARKET = "US"
TRADE_SOURCE = f"results/{SOURCE_STEM}_trades.csv"
CANDIDATE_SOURCE = f"results/{SOURCE_STEM}_candidates.csv"
EXCEPTION_SOURCE = f"results/{SOURCE_STEM}_exceptions.csv"

GROUP_CODES = {
    "sector_rmse": "SR_RMSE2",
    "sector_mean_reversion": "SR_MR",
    "sector_reversal": "SR_REV",
    "pca_rmse": "PCA_RMSE2",
    "pca_mean_reversion": "PCA_MR",
    "trend": "TREND_RET",
    "sector_neutral_momentum": "SN_MOM",
    "short_momentum": "XS_MOM",
    "residual_momentum": "RES_MOM",
    "pead": "PEAD_REV",
}

ACTUAL_COLUMNS = [
    "source_project", "source_family", "strategy_code", "strategy_name", "version",
    "trade_instance_id", "market", "ticker", "signal_date", "entry_date", "entry_price",
    "exit_date", "exit_price", "exit_reason", "holding_days", "trade_return",
    "holding_day_return", "portfolio_policy", "selection_note", "source_file",
]

RESULT_COLUMNS = [
    "source_project", "source_family", "strategy_code", "strategy_name",
    "canonical_version", "market", "trade_count", "start_date", "end_date",
    "trades_per_year", "mean_trade_return", "median_trade_return",
    "mean_holding_day_return", "median_holding_day_return", "top_5pct_contribution",
    "mean_holding_days", "median_holding_days", "holding_days_p25", "holding_days_p75",
    "holding_days_p90", "max_holding_days", "source_file", "source_note",
]


def read_source(suffix: str) -> pd.DataFrame:
    return pd.read_csv(RESULTS / f"{SOURCE_STEM}_{suffix}.csv", low_memory=False)


def strategy_lookup(config: pd.DataFrame) -> pd.DataFrame:
    out = config[["group", "strategy", "version"]].drop_duplicates().copy()
    out["strategy_code"] = out["group"].map(GROUP_CODES)
    if out["strategy_code"].isna().any():
        missing = sorted(out.loc[out.strategy_code.isna(), "group"].unique())
        raise RuntimeError(f"Missing strategy code mapping: {missing}")
    if out.duplicated(["strategy", "version"]).any():
        raise RuntimeError("strategy/version is not unique in config")
    return out


def load_sessions() -> np.ndarray:
    path = ROOT / "cache" / "prices" / "SPY_1d_20y.parquet"
    frame = pd.read_parquet(path)
    if isinstance(frame.index, pd.DatetimeIndex):
        values = frame.index
    else:
        date_col = next((c for c in ["date", "Date", "datetime"] if c in frame.columns), None)
        if date_col is None:
            raise RuntimeError(f"No date index/column in {path}")
        values = pd.to_datetime(frame[date_col])
    sessions = pd.DatetimeIndex(values).tz_localize(None).normalize().unique().sort_values()
    return sessions.to_numpy(dtype="datetime64[ns]")


def session_distance(entries: pd.Series, exits: pd.Series, sessions: np.ndarray) -> np.ndarray:
    entry_values = pd.to_datetime(entries).to_numpy(dtype="datetime64[ns]")
    exit_values = pd.to_datetime(exits).to_numpy(dtype="datetime64[ns]")
    return np.searchsorted(sessions, exit_values, side="right") - np.searchsorted(
        sessions, entry_values, side="right"
    )


def selection_note(strategy_code: str) -> str:
    base = (
        "Maximum 10 concurrent lots; portfolio selection_score descending and ticker ascending tie-break; "
        "duplicate tickers allowed; no replacement while all slots are occupied."
    )
    if strategy_code in {"SN_MOM", "XS_MOM", "RES_MOM"}:
        return "Month-end ranking; close existing lots and buy next-session open top 10. " + base
    if strategy_code == "SR_REV":
        return "Daily ranking; fill only available slots with lowest reversal score first. " + base
    return "Event signal admitted only when a slot was available. " + base


def build_actual(config: pd.DataFrame, sessions: np.ndarray) -> pd.DataFrame:
    trades = read_source("trades")
    lookup = strategy_lookup(config)[["strategy", "version", "strategy_code"]]
    trades = trades.merge(lookup, on=["strategy", "version"], how="left", validate="many_to_one")
    if trades["strategy_code"].isna().any():
        raise RuntimeError("Unmapped completed trades")
    if trades["lot_id"].isna().any() or trades["lot_id"].duplicated().any():
        raise RuntimeError("lot_id must be present and unique")

    for col in ["signal_date", "entry_date", "exit_date"]:
        trades[col] = pd.to_datetime(trades[col], errors="coerce").dt.tz_localize(None).dt.normalize()
    for col in ["entry_price", "exit_price"]:
        trades[col] = pd.to_numeric(trades[col], errors="coerce")
    invalid = (
        trades[["signal_date", "entry_date", "exit_date", "entry_price", "exit_price"]].isna().any(axis=1)
        | (trades.entry_price <= 0)
        | (trades.exit_price < 0)
        | (trades.entry_date <= trades.signal_date)
        | (trades.exit_date <= trades.entry_date)
    )
    if invalid.any():
        raise RuntimeError(f"Invalid completed trade rows: {int(invalid.sum())}")

    trades["holding_days"] = session_distance(trades.entry_date, trades.exit_date, sessions).astype(int)
    if trades.holding_days.le(0).any():
        raise RuntimeError("Completed trades must have positive session holding distance")
    trades["trade_return"] = trades.exit_price / trades.entry_price - 1.0
    trades["holding_day_return"] = np.power(
        1.0 + trades.trade_return, 1.0 / trades.holding_days
    ) - 1.0

    source_pct = pd.to_numeric(trades["return_pct"], errors="coerce") / 100.0
    if not np.allclose(trades.trade_return, source_pct, rtol=0, atol=1e-10, equal_nan=False):
        raise RuntimeError("Recomputed trade returns do not match source return_pct")
    if {"selected_entry_price", "selected_exit_price"}.issubset(trades.columns):
        if not np.allclose(trades.entry_price, trades.selected_entry_price, rtol=0, atol=1e-10):
            raise RuntimeError("entry_price differs from portfolio-selected fill price")
        if not np.allclose(trades.exit_price, trades.selected_exit_price, rtol=0, atol=1e-10):
            raise RuntimeError("exit_price differs from portfolio-selected fill price")

    out = pd.DataFrame({
        "source_project": SOURCE_PROJECT,
        "source_family": SOURCE_FAMILY,
        "strategy_code": trades.strategy_code,
        "strategy_name": trades.strategy,
        "version": trades.version,
        "trade_instance_id": trades.lot_id,
        "market": MARKET,
        "ticker": trades.ticker,
        "signal_date": trades.signal_date,
        "entry_date": trades.entry_date,
        "entry_price": trades.entry_price,
        "exit_date": trades.exit_date,
        "exit_price": trades.exit_price,
        "exit_reason": trades.exit_reason,
        "holding_days": trades.holding_days,
        "trade_return": trades.trade_return,
        "holding_day_return": trades.holding_day_return,
        "portfolio_policy": trades.portfolio_policy.fillna("equal10_score"),
        "selection_note": trades.strategy_code.map(selection_note),
        "source_file": TRADE_SOURCE,
    })
    return out[ACTUAL_COLUMNS].sort_values(
        ["strategy_code", "version", "entry_date", "trade_instance_id"]
    ).reset_index(drop=True)


def result_row(group: pd.DataFrame) -> dict:
    n = len(group)
    start = group.signal_date.min()
    end = group.exit_date.max()
    years = (end - start).days / 365.25
    top_n = max(1, math.ceil(n * 0.05))
    total = group.trade_return.sum()
    return {
        "trade_count": n,
        "start_date": start.date().isoformat(),
        "end_date": end.date().isoformat(),
        "trades_per_year": n / years if years > 0 else np.nan,
        "mean_trade_return": group.trade_return.mean(),
        "median_trade_return": group.trade_return.median(),
        "mean_holding_day_return": group.holding_day_return.mean(),
        "median_holding_day_return": group.holding_day_return.median(),
        "top_5pct_contribution": (
            group.nlargest(top_n, "trade_return").trade_return.sum() / total
            if abs(total) > 1e-15 else np.nan
        ),
        "mean_holding_days": group.holding_days.mean(),
        "median_holding_days": group.holding_days.median(),
        "holding_days_p25": group.holding_days.quantile(0.25),
        "holding_days_p75": group.holding_days.quantile(0.75),
        "holding_days_p90": group.holding_days.quantile(0.90),
        "max_holding_days": group.holding_days.max(),
    }


def build_results(actual: pd.DataFrame, config: pd.DataFrame, status: pd.DataFrame) -> pd.DataFrame:
    lookup = strategy_lookup(config)
    status = status.rename(columns={"status": "run_status", "reason": "status_reason"})
    meta = lookup.merge(status, on=["strategy", "version"], how="left", validate="one_to_one")
    rows: list[dict] = []
    for item in meta.itertuples(index=False):
        group = actual[(actual.strategy_name == item.strategy) & (actual.version == item.version)]
        base = {
            "source_project": SOURCE_PROJECT,
            "source_family": SOURCE_FAMILY,
            "strategy_code": item.strategy_code,
            "strategy_name": item.strategy,
            "canonical_version": item.version,
            "market": MARKET,
        }
        if len(group):
            base.update(result_row(group))
            base["source_file"] = TRADE_SOURCE
            base["source_note"] = (
                "COMPLETED; actual selected closed round trips only; gross returns; "
                "holding_days is SPY trading-session distance from entry_date to exit_date."
            )
        else:
            cfg = config[(config.strategy == item.strategy) & (config.version == item.version)].iloc[0]
            base.update({c: np.nan for c in RESULT_COLUMNS if c not in base})
            base["trade_count"] = 0
            base["start_date"] = cfg.start
            base["end_date"] = cfg.end
            base["trades_per_year"] = 0.0
            base["source_file"] = f"results/{SOURCE_STEM}_status.csv"
            reason = item.status_reason if pd.notna(item.status_reason) else "NO_COMPLETED_TRADES"
            base["source_note"] = f"{item.run_status}: {reason}"
        rows.append(base)
    return pd.DataFrame(rows)[RESULT_COLUMNS].sort_values(
        ["strategy_code", "canonical_version"]
    ).reset_index(drop=True)


def add_common(frame: pd.DataFrame, lookup: pd.DataFrame) -> pd.DataFrame:
    out = frame.merge(
        lookup[["strategy", "version", "strategy_code"]],
        on=["strategy", "version"], how="left", validate="many_to_one",
    )
    out.insert(0, "source_project", SOURCE_PROJECT)
    out.insert(1, "source_family", SOURCE_FAMILY)
    out.insert(4, "strategy_name", out.pop("strategy"))
    out.insert(6, "market", MARKET)
    return out


def build_rejected(actual: pd.DataFrame, config: pd.DataFrame) -> pd.DataFrame:
    candidates = read_source("candidates")
    accepted = set(actual.trade_instance_id.astype(str))
    candidates["lot_id"] = candidates.lot_id.astype(str)
    if candidates.lot_id.duplicated().any():
        raise RuntimeError("Candidate lot_id is not unique")
    if not accepted.issubset(set(candidates.lot_id)):
        raise RuntimeError("An accepted lot is absent from candidates")
    rejected = candidates[~candidates.lot_id.isin(accepted)].copy()
    rejected = add_common(rejected, strategy_lookup(config))
    rejected = rejected.rename(columns={
        "lot_id": "candidate_instance_id",
        "event_date": "event_date_source",
        "return_pct": "hypothetical_return_pct",
    })
    rejected["rejection_reason"] = "NOT_SELECTED_BY_PORTFOLIO_POLICY"
    rejected["selection_note"] = rejected.strategy_code.map(selection_note)
    rejected["source_file"] = CANDIDATE_SOURCE
    front = [
        "source_project", "source_family", "strategy_code", "strategy_name", "version",
        "candidate_instance_id", "market", "ticker", "signal_date", "entry_date", "entry_price",
        "exit_date", "exit_price", "exit_reason", "score", "selection_score",
        "hypothetical_return_pct", "rejection_reason", "selection_note", "source_file",
    ]
    return rejected[front].sort_values(
        ["strategy_code", "version", "signal_date", "candidate_instance_id"]
    ).reset_index(drop=True)


def build_exception_files(config: pd.DataFrame, status: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    raw = read_source("exceptions")
    lookup = strategy_lookup(config)
    raw = add_common(raw, lookup)
    raw["source_file"] = EXCEPTION_SOURCE

    unclosed = raw[raw.category.eq("OPEN_AT_DATA_END")].copy()
    unclosed = unclosed.rename(columns={"date": "signal_or_reference_date"})
    unclosed["record_scope"] = "UNRESOLVED_CANDIDATE_NOT_PROVEN_PORTFOLIO_SELECTED"
    unclosed["entry_date"] = pd.NaT
    unclosed["entry_price"] = np.nan
    unclosed["last_observation_date"] = config.end.max()
    unclosed["status"] = "OPEN_AT_DATA_END"
    unclosed_cols = [
        "source_project", "source_family", "strategy_code", "strategy_name", "version",
        "market", "ticker", "signal_or_reference_date", "entry_date", "entry_price",
        "last_observation_date", "status", "detail", "record_scope", "source_file",
    ]
    unclosed = unclosed[unclosed_cols].reset_index(drop=True)

    exceptions = raw[~raw.category.eq("OPEN_AT_DATA_END")].copy()
    exceptions = exceptions.rename(columns={"date": "exception_date"})
    exception_cols = [
        "source_project", "source_family", "strategy_code", "strategy_name", "version",
        "market", "ticker", "exception_date", "category", "detail", "source_file",
    ]
    exceptions = exceptions[exception_cols]

    blocked = status[status.status.eq("DATA_BLOCKED")].merge(
        lookup, on=["strategy", "version"], how="left", validate="one_to_one"
    )
    blocked_rows = pd.DataFrame({
        "source_project": SOURCE_PROJECT,
        "source_family": SOURCE_FAMILY,
        "strategy_code": blocked.strategy_code,
        "strategy_name": blocked.strategy,
        "version": blocked.version,
        "market": MARKET,
        "ticker": "",
        "exception_date": "",
        "category": "DATA_BLOCKED",
        "detail": blocked.reason,
        "source_file": f"results/{SOURCE_STEM}_status.csv",
    })
    exceptions = pd.concat([exceptions, blocked_rows], ignore_index=True)
    return unclosed, exceptions[exception_cols]


def fmt_parameters(value: str) -> str:
    return json.dumps(json.loads(value), ensure_ascii=False, sort_keys=True)


def build_definition(config: pd.DataFrame, status: pd.DataFrame) -> str:
    joined = config.merge(status, on=["strategy", "version"], how="left")
    joined["strategy_code"] = joined.group.map(GROUP_CODES)
    versions = []
    for row in joined.sort_values(["strategy_code", "version"]).itertuples(index=False):
        versions.append(
            f"| {row.strategy_code} | {row.strategy} | {row.version} | {row.status} | "
            f"`{fmt_parameters(row.parameters)}` |"
        )
    version_table = "\n".join(versions)
    return f"""# 전략 정의 — 신규 잔차·추세선·모멘텀 v1

## 실험 식별

- source_project: `{SOURCE_PROJECT}`
- source_family: `{SOURCE_FAMILY}`
- 실험 버전: `v1`
- 유니버스: 실행일(2026-09-13) 현재 S&P 500 구성종목 고정 스냅샷
- 백테스트 요청 기간: 2016-01-01 ~ 2026-09-11(최신 완결 거래일)
- 시장: 미국 주식(US), 비교·시장요인 SPY, GICS 섹터 ETF 11종
- 가격: 조정 OHLC, gross 기준(거래비용 0, 슬리피지 0)
- 주의: 현재 구성종목 고정이므로 생존편향이 있다. 상장폐지·과거 구성종목·티커 연결은 복원하지 않았다.

## 공통 거래·포트폴리오 규칙

- `signal_date`: 종가 확정 후 신호가 발생한 거래일이다.
- `entry_date`: 신호 다음 거래일 시가에서 실제 체결된 날이다. 신호일과 진입일을 합치지 않는다.
- 청산 신호도 종가 확정 후 다음 거래일 시가에서 체결한다. 최대 보유기간 청산도 해당 전략의 거래일 규칙을 따른다.
- 전략 버전별 독립 자본, 최대 동시 보유 10 lot, lot당 진입 시점 NAV의 10%, 무레버리지다.
- 동일 티커 중복 보유를 허용하며, 각 lot은 슬롯 하나를 차지하고 독립적인 진입일·청산일·사유를 가진다.
- 후보가 빈 슬롯보다 많으면 포트폴리오용 `selection_score` 내림차순, 동점은 티커 오름차순으로 결정한다. 반전 순위는 원 점수가 낮을수록 높은 `selection_score`가 되도록 변환한다. 만석이면 교체하지 않고 청산으로 생긴 슬롯만 채운다.
- 모멘텀 3종은 월말 종가 순위 확정 → 다음 거래일 시가에 기존 lot 청산 → 상위 10종 재매수 순서다.
- 수익률 산식: `trade_return = exit_price / entry_price - 1`.
- 보유기간: `holding_days = trading session distance(entry_date, exit_date)`. 진입일 다음 세션부터 청산일까지 세며 다음 거래일 청산은 1이다.
- 일평균 복리수익률: `holding_day_return = (1 + trade_return)^(1 / holding_days) - 1`.

## 전략별 신호·진입·청산

| 코드 | 전략 | 신호 | 청산 |
|---|---|---|---|
| SR_RMSE2 | Sector Residual RMSE2 | SPY+섹터 ETF OLS 잔차의 누적 로그수익이 rolling RANSAC 채널의 RMSE 2배 하단을 이탈 | 채널 복귀 또는 최대 60거래일 |
| SR_MR | Sector-factor Residual Mean Reversion | 같은 누적 잔차 수준의 60일 z-score < -2 | z-score >= 0 또는 최대 60거래일 |
| SR_REV | Sector Residual Reversal Ranking | stock return-sector ETF return의 5일, 20일 또는 50:50 혼합 점수를 매일 낮은 순으로 선택 | lot별 5거래일 보유 |
| PCA_RMSE2 | PCA Residual RMSE2 | rolling correlation-PCA 잔차 누적 로그수익이 RANSAC RMSE 2배 하단 이탈 | 채널 복귀 또는 최대 60거래일 |
| PCA_MR | PCA Residual Mean Reversion | rolling correlation-PCA 누적 잔차의 60일 z-score < -2 | z-score >= 0 또는 최대 60거래일 |
| TREND_RET | Multiple-low Trend Retouch | 확정 저점 3~5개, 최근 3개 상승, 양의 OLS 기울기, R²>=0.6; 가격이 추세선 위 ATR(14) 0~0.5 구간에 처음 진입 | 종가가 추세선 아래 또는 최대 60거래일 |
| SN_MOM | 12-1 Sector-neutral Momentum | 월말에 섹터 내 표준화한 장기 모멘텀 전체 상위 10개 | 다음 월 리밸런싱 시가 |
| XS_MOM | Short Cross-sectional Momentum | 월말에 21/63/126일 횡단면 모멘텀 상위 10개 | 다음 월 리밸런싱 시가 |
| RES_MOM | Residual Momentum | 과거 60일 SPY+섹터 OLS 일별 잔차의 21/63/126일 누적값 상위 10개 | 다음 월 리밸런싱 시가 |
| PEAD_REV | PEAD + Estimate Revision | point-in-time 실적 컨센서스·리비전 데이터 부재로 미생성 | `DATA_BLOCKED`; proxy 미사용 |

Trend Robust 버전은 최초 회귀 후 잔차가 3×MAD 이상인 저점을 제거하며 MAD=0이면 제거하지 않는다. 저점은 오른쪽 확인기간(5/12/45 거래일)이 지난 뒤에만 노출한다.

## 버전·파라미터·상태

| 코드 | 전략명 | 버전 | 상태 | 파라미터 |
|---|---|---|---|---|
{version_table}

## 룩어헤드·누수 방지

- 회귀와 PCA의 학습창은 항상 `t-1`에서 끝나며, 그 계수로 `t` 수익률의 잔차를 계산한다.
- PCA는 전체 기간에 fit하지 않고 과거 rolling window만 사용하며 21거래일마다 재적합한다. 완전한 학습 데이터가 100종목 미만이면 예외다.
- swing low는 오른쪽 확인기간 경과 전에는 신호 계산에 사용할 수 없다.
- 종가 기반 신호는 다음 거래일 시가에만 주문한다.
- 발표시각 기준 데이터가 없는 PEAD/리비전은 proxy로 대체하지 않고 `DATA_BLOCKED`로 남긴다.

## 산출물 해석

- `actual_trade_records.csv`: 포트폴리오가 실제 선택했고 청산까지 완료된 왕복 거래만 포함한다.
- `strategy_results.csv`: 전략·버전별 완료 거래 통계다. `top_5pct_contribution`은 상위 `ceil(거래수×5%)` 거래 수익률 합을 전체 거래 수익률 합으로 나눈 값이다.
- `unclosed_trades.csv`: 원본 엔진이 `OPEN_AT_DATA_END`로 기록한 미해결 후보다. 포트폴리오 실제 채택 여부를 원본으로 입증할 수 없어 `record_scope`에 명시했으며 완료 거래 통계에서 제외했다.
- `rejected_signals.csv`: 후보 원장에는 있으나 실제 선택 거래 원장에는 없는 신호다. 가상 경로 수익률은 실제 거래 성과에 포함하지 않는다.
- `data_exceptions.csv`: 미청산 이외의 데이터 예외와 `DATA_BLOCKED` 상태다.
"""


def write_csv(frame: pd.DataFrame, name: str) -> None:
    frame.to_csv(OUTPUT / name, index=False, encoding="utf-8-sig", date_format="%Y-%m-%d")


def main() -> None:
    OUTPUT.mkdir(parents=True, exist_ok=True)
    config = read_source("config")
    status = read_source("status")
    sessions = load_sessions()
    actual = build_actual(config, sessions)
    results = build_results(actual, config, status)
    rejected = build_rejected(actual, config)
    unclosed, exceptions = build_exception_files(config, status)

    write_csv(actual, "actual_trade_records.csv")
    write_csv(results, "strategy_results.csv")
    write_csv(unclosed, "unclosed_trades.csv")
    write_csv(rejected, "rejected_signals.csv")
    write_csv(exceptions, "data_exceptions.csv")
    (OUTPUT / "strategy_definition.md").write_text(
        build_definition(config, status), encoding="utf-8"
    )

    print(f"output={OUTPUT}")
    print(f"actual_trade_records={len(actual):,}")
    print(f"strategy_results={len(results):,}")
    print(f"unclosed_trades={len(unclosed):,}")
    print(f"rejected_signals={len(rejected):,}")
    print(f"data_exceptions={len(exceptions):,}")


if __name__ == "__main__":
    main()
