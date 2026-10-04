"""Build a public, path-sanitized research guide from the current local evidence."""
from __future__ import annotations

import argparse
from datetime import datetime
from html import escape
import json
from pathlib import Path
import re

import pandas as pd

ROOT = Path(__file__).resolve().parent.parent

MAPPING = [
    ("AGENTS.md", "AGENTS.md", "작업 원칙·승인 범위·기록 규칙", "유지"),
    ("CURRENT_STATE.md", "CURRENT_STATE.md; WORKSPACE.md; experiments/profiles/primary_v1.json", "현재 구현·검증 상태와 다음 차단 요인. WORKSPACE는 파일 지도", "이번에 안내 문서 추가"),
    ("EXPERIMENTS.md", "EXPERIMENTS.md; experiments/registry.csv; experiments/legacy_catalog.csv; experiments/legacy_ledger_index.csv", "이미 해본 전략과 실행·결과·원장 위치를 찾아 중복 실험 방지", "이번에 안내 문서 추가"),
    ("IDEAS.md", "IDEAS.md; question.md", "미시험 아이디어·데이터 차단·규칙 불명확 후보. question은 결정 대기 항목", "이번에 안내 문서 추가"),
    ("results/", "results/; incoming_experiments/; experiments/<experiment_id>/<run_id>/", "기존 결과, 이전 표준화 묶음, 새 Core 실행 묶음이 분산. 새 원본은 실행 폴더", "역할 대응; 이동하지 않음"),
    ("reports/", "reports/; experiments/<experiment_id>/<run_id>/report.html; outputs/; artifact/", "사람용 HTML/Markdown, 실행 보고서, Excel, 기존 대시보드", "역할 대응; 이동하지 않음"),
    ("data/raw/", "cache/prices/; cache/prices_long/; cache/universe/; cache/earnings/; cache/market_cap/; data/snapshots/", "가격·유니버스·실적·시총 입력과 고정 스냅샷. 기존 조정 캐시는 검증된 raw 가격과 다름", "raw 폴더는 아직 없음"),
    ("data/processed/", "results/events_*.parquet; results/features_*.parquet; results/*candidates*.csv; data/snapshots/<hash>/features.*", "재사용 가치가 큰 이벤트·피처·후보. 시점/버전/가격 기준이 같을 때 재사용", "processed 폴더는 아직 없음"),
    ("src/engine/", "strategy_evaluation/engine.py; strategy_evaluation/config.py; strategy_evaluation/interfaces.py", "Core 연구 공통 실행·설정·Strategy/DataProvider 계약", "src 폴더는 아직 없음"),
    ("src/data/", "strategy_evaluation/data_provider.py; strategy_evaluation/snapshot.py; data_fetch.py; universe.py; fetch_daily_prices.py", "입력 스냅샷 검증 및 기존 가격·유니버스 수집", "역할 대응"),
    ("src/features/", "features/; events/; strategy/research_strategies.py; strategy_evaluation/combinations.py", "피처·신호 계산과 JSON 조합/threshold/조건 제거", "역할 대응"),
    ("src/results/", "strategy_evaluation/storage.py; strategy_evaluation/metrics.py; strategy_evaluation/regime.py", "원장·Scorecard·일별 점유·국면/연도 집계. 지표 계산은 metrics.py", "역할 대응"),
    ("src/reporting/", "report_design.py; publish_report.py; strategy_evaluation/documentation.py; build_*report.py", "보고서 생성·공통 스타일·GitHub Pages 발행", "과거 개별 builder 포함"),
    ("src/validation/", "strategy_evaluation/validation.py; tests/", "학습 라벨 분할 경계 제거, 시점 일관성·체결·슬롯·원장 재현 검증", "tests는 독립 폴더 유지 권장"),
    ("추가 핵심: strategy/", "strategy/", "전략별 고유 신호·진입·청산 로직. 공통 엔진과 구분", "유지"),
    ("추가 핵심: experiments/", "experiments/examples/; experiments/profiles/; experiments/registry.csv", "실험 설정, 평가 조건, 실행 인덱스. 결과와 설정의 연결점", "유지"),
    ("추가 핵심: history/", "history/README.md; history/source_inventory.csv; history/legacy_sources_*.zip", "기존 소스 보관·해시·원래 경로. 과거 결과의 재현 근거", "삭제 대신 보존"),
    ("추가 핵심: docs/", "docs/strategy_evaluation/WORKFLOW.md; docs/strategy_evaluation/reference/", "현재 계약과 Core/Glossary/Output 원문. 원문과 구현 설명 구분", "유지"),
    ("추가 핵심: 실행·운영", "run_research.ps1; daily_one_click.py; portfolio_backtest.py; logs/", "새 Core CLI와 기존 일일 운영 경로. 현재 엔진 전환은 새 연구에 한정", "운영 엔진은 아직 legacy"),
    ("추가 핵심: 이력·탐색", "progress.md; WORKSPACE.md; .rgignore", "상세 시간순 기록·짧은 파일 지도·대용량 검색 제외", "전체 로그를 매번 읽지 않음"),
]

FILE_ROLES = {
    "AGENTS.md": "AI 작업의 목적·기록 원칙과 현재 안내 문서의 읽는 순서를 지정한다.",
    "CURRENT_STATE.md": "지금 구현된 기능, 검증 범위, 실데이터 평가의 차단 요인과 다음 작업을 짧게 요약한다.",
    "WORKSPACE.md": "주요 문서·실행 명령·폴더로 이동하기 위한 짧은 파일 지도다.",
    "experiments/profiles/primary_v1.json": "Primary 평가의 기간·자본·포지션 수·체결 모델을 담은 설정 후보다. 현재 DATA_BLOCKED이며 입력 스냅샷은 미지정이다.",
    "EXPERIMENTS.md": "시험한 전략의 이름·코드를 빠르게 찾는 목록이다. 상세 실행 조건은 연결된 CSV에서 확인한다.",
    "experiments/registry.csv": "새 Core 실행을 run_id별로 조회하는 인덱스다. 실험 식별자·설정·스냅샷·결과 경로를 연결한다.",
    "experiments/legacy_catalog.csv": "과거 전략·버전·결과와 미포함 목록을 원본 출처와 함께 모은 색인이다. 동일 조건으로 재계산한 결과표는 아니다.",
    "experiments/legacy_ledger_index.csv": "과거 매매 원장을 전략·버전별로 찾기 위한 위치·필터·행 수·해시 목록이다.",
    "IDEAS.md": "앞으로 검토할 아이디어를 미시험·데이터 차단·정의 불명확 상태로 구분한다.",
    "question.md": "결정하지 못한 규칙·데이터·지표 질문을 보관한다. 오래된 계획 표시는 후속 실험 기록과 대조한다.",
    "results/": "기존 연구와 일일 운영의 결과 CSV·Parquet, 후보·피처·매매 원장이 모여 있다. 실행별로 완전히 분리된 구조는 아니다.",
    "incoming_experiments/": "기존·외부 연구에서 받아 표준화한 실험 묶음과 전략 정의·결과를 보관한다.",
    "experiments/<experiment_id>/<run_id>/": "새 Core 실행 한 번의 독립 저장 폴더다. 설정·코드 스냅샷·일지·Scorecard·보고서를 함께 보관한다.",
    "reports/": "사람이 읽는 HTML·Markdown 보고서와 공개 보고서용 자산을 보관한다.",
    "experiments/<experiment_id>/<run_id>/report.html": "해당 Core 실행 한 건의 결과를 사람이 읽도록 요약한 보고서다.",
    "outputs/": "기존 분석에서 만든 Excel 등 별도 전달용 산출물을 보관한다.",
    "artifact/": "기존 스크리너 HTML 등 이전 방식의 화면 산출물을 보관한다.",
    "cache/prices/": "기존 가격 수집 함수가 재사용하는 종목별 가격 캐시다. 가격 조정 방식은 생성 설정을 확인해야 한다.",
    "cache/prices_long/": "장기간 연구에서 재사용하는 가격 캐시다. 일반 가격 캐시와 기간·내용이 같은지 확인 후 사용한다.",
    "cache/universe/": "수집한 S&P 500 종목 목록의 스냅샷을 보관한다. 현재 구성종목 목록은 과거 시점별 구성종목을 보장하지 않는다.",
    "cache/earnings/": "기존 실적 관련 수집 자료를 재사용하기 위한 캐시다. 당시 consensus·수정 이력을 모두 보유한다는 뜻은 아니다.",
    "cache/market_cap/": "시가총액 관련 수집 자료의 캐시다. 과거 시점에 알 수 있었던 값인지 별도 확인이 필요하다.",
    "data/snapshots/": "새 Core가 참조하는 고정 입력 묶음을 내용 해시별로 보관한다. 가격·세션·피처와 manifest를 함께 관리한다.",
    "results/events_*.parquet": "기존 이벤트 생성 단계가 계산한 돌파 등 이벤트를 저장하는 파일 패턴이다.",
    "results/features_*.parquet": "기존 피처 생성 단계가 계산한 분석·선별용 피처를 저장하는 파일 패턴이다.",
    "results/*candidates*.csv": "각 연구·운영에서 선별한 후보 목록의 파일 패턴이다. 후보는 실제 체결을 의미하지 않는다.",
    "data/snapshots/<hash>/features.*": "해당 고정 입력 묶음의 피처 관측값·가용시각·버전·원본 이벤트 ID를 담는다.",
    "strategy_evaluation/engine.py": "거래 세션을 순회하며 전략 호출, 청산·진입 처리, 슬롯 제한, 포지션 상태와 일지를 관리하는 공통 Core 엔진이다.",
    "strategy_evaluation/config.py": "평가 기간·기준 자본·포지션 크기·동시 보유 한도 등 엔진 공통 설정을 정의하고 검사한다.",
    "strategy_evaluation/interfaces.py": "가격·후보·청산 결정·포지션 자료형과 Strategy/DataProvider가 지켜야 할 인터페이스를 정의한다.",
    "strategy_evaluation/data_provider.py": "엔진에 가격·세션·종목 메타데이터를 제공한다. 메모리 자료와 기존 Parquet 캐시를 읽는 구현을 포함한다.",
    "strategy_evaluation/snapshot.py": "manifest와 입력 파일을 읽고 가격 기준·캘린더·피처 등 스냅샷 계약을 검사해 실행 입력을 구성한다.",
    "data_fetch.py": "기존 가격 다운로드·컬럼 정리·여러 시간 단위 조회·로컬 캐시 재사용과 증분 갱신을 담당한다.",
    "universe.py": "S&P 500 종목 목록을 수집·캐시하고 데이터 수집에 사용할 티커 형식과 일일 사용 목록을 만든다.",
    "fetch_daily_prices.py": "일일 가격 갱신을 실행하고 실패 종목 등 가격 품질 결과를 저장하는 명령행 진입점이다.",
    "features/": "기존 분석에서 사용하는 개별 피처 계산 모듈을 담는다. 체결·포지션을 관리하는 엔진과 구분된다.",
    "events/": "가격에서 돌파 등 이벤트를 감지하는 모듈을 담는다. 이벤트 발생 자체가 포트폴리오 체결을 뜻하지 않는다.",
    "strategy/research_strategies.py": "잔차·모멘텀·추세선 등 기존 신규 전략 연구의 신호 계산 로직을 모은다. 새 Core 공통 엔진 자체는 아니다.",
    "strategy_evaluation/combinations.py": "저장된 피처를 JSON의 AND/OR/NOT·임계값 조건으로 결합하고 진입 후보·청산 판단과 조건 평가 기록을 만든다.",
    "strategy_evaluation/storage.py": "실행 식별자·입력/코드 해시를 기록하고 일지·설정·스키마·보고서를 저장하며 실행 인덱스와 결과표를 갱신한다.",
    "strategy_evaluation/metrics.py": "완료 거래와 일별 포지션·거절·데이터 예외에서 거래 지표, Scorecard, 연도·국면별 통계를 계산한다.",
    "strategy_evaluation/regime.py": "전략 평가에 사용하는 시장 국면을 분류한다. 거래의 진입 국면을 기록하고 국면별 진단에 연결한다.",
    "report_design.py": "기존 HTML 보고서가 재사용하는 스타일과 표·표시용 도우미를 제공한다.",
    "publish_report.py": "지정 보고서를 공개 저장소에 복사하고 reports.json과 보고서 목록 index.html을 갱신·발행한다.",
    "strategy_evaluation/documentation.py": "현재 파일 대응표·연구 안내·과거 전략 검색 HTML과 공개용 CSV/JSON/Markdown을 생성한다. 지금 보는 안내의 생성기다.",
    "build_*report.py": "각 분석 주제의 결과를 읽어 해당 HTML 보고서를 만드는 기존 개별 스크립트들의 파일 패턴이다.",
    "strategy_evaluation/validation.py": "검증 경계를 넘어 확정되는 학습 라벨을 훈련 자료에서 제외하는 purged_split 함수를 제공한다. 모든 편향 검사를 자동 해결하지는 않는다.",
    "tests/": "엔진·데이터 처리·운영·보고서 등 기능별 동작을 검증하는 테스트를 보관한다.",
    "strategy/": "ml_regression_trend·trendlines_with_breaks 등 전략 고유 계산을 보관한다. strategy_evaluation/의 공통 실행·저장과 역할이 다르다.",
    "experiments/examples/": "JSON 조합·파라미터 변형과 합성 입력 등 새 연구 실행 방식을 확인할 예제를 담는다.",
    "experiments/profiles/": "반복 평가에 사용할 공통 조건 프로필을 보관한다. 각 프로필의 활성·차단 상태를 확인해야 한다.",
    "history/README.md": "과거 소스 보관본의 의미와 복원 시 필요한 입력·의존성을 설명한다.",
    "history/source_inventory.csv": "보관한 소스의 원래 경로·역할·보관본 위치를 연결하는 목록이다.",
    "history/legacy_sources_*.zip": "통합 전 소스를 보존한 압축본의 파일 패턴이다. 같은 이름의 JSON에서 파일 해시를 확인한다.",
    "docs/strategy_evaluation/WORKFLOW.md": "현재 Core 연구의 실행 순서, 입력·전략·출력 계약과 미해결 사항을 설명한다.",
    "docs/strategy_evaluation/reference/": "Core Spec·Glossary·Result Output 기준 문서 원문을 보관한다. 구현 설명과 구분해 참조한다.",
    "run_research.ps1": "새 Core 연구 명령을 Python 모듈에 전달하는 PowerShell 실행 진입점이다.",
    "daily_one_click.py": "기존 일일 가격·이벤트·피처·대시보드 갱신과 품질 검사를 순서대로 실행하는 운영 파이프라인이다.",
    "portfolio_backtest.py": "기존 거래 원장으로 포트폴리오 배분과 일별 평가·수익을 모의 계산한다. 새 Core의 고정 포지션 연구 엔진과 계산 계약이 다르다.",
    "logs/": "기존 실행·예약 작업 등의 로그를 보관해 실패 원인을 추적한다. 정식 실험 인덱스를 대신하지 않는다.",
    "progress.md": "수행한 작업과 검증 결과를 시간순으로 누적하는 상세 이력이다.",
    ".rgignore": "검색 시 대용량·재생성·임시 경로를 제외해 불필요한 검색 결과와 AI 입력량을 줄인다.",
}


def expanded_mapping():
    """One path per row so grouped roles cannot hide individual responsibilities."""
    return [(role, path, FILE_ROLES[path], state)
            for role, paths, _, state in MAPPING
            for path in paths.split("; ")]


JOURNALS = [
    ("features.csv / features.parquet (입력)", "피처 관측 1건", "ticker,date,feature,value,available_at,feature_version,source_event_id", "threshold 적용 전 값. 당시 알 수 있는 시각과 원본 event ID 보존"),
    ("feature_evaluations.parquet", "실험의 ticker-day 1건", "date,ticker,signal_id,condition_passed,eligibility,signal_context", "필터 탈락도 포함. 모의 수익률은 넣지 않음"),
    ("signal_journal.parquet / .csv", "당일 유효 진입 후보 1건", "date,signal_date,ticker,signal_id,rank_score,entry_rank,signal_context,decision,position_id", "FILLED/POSITION_LIMIT/INVALID/데이터상태 구분. 원본의 모든 피처와는 별도"),
    ("fills.csv", "진입 또는 청산 체결 1건", "date,ticker,position_id,signal_id,side,price_raw,price_split_adj,reason", "ENTRY/EXIT 별도 행. broker 실거래가 아닌 백테스트 모의 체결"),
    ("trades.parquet", "포지션 lot 1건", "position_id,trade_instance_id,signal_id,signal_date,entry_date,exit_date,raw/split 가격,entry_context,entry_regime,status", "COMPLETED와 OPEN_AT_END를 함께 보존하는 원본"),
    ("actual_trade_records.csv", "완료 왕복 거래 1건", "trades 필드 + exit_reason,holding_days,trade_return,holding_day_return", "trades.parquet의 COMPLETED만 export. 신호 수익률과 혼합하지 않음"),
    ("open_positions_at_end.csv", "실제로 진입한 미청산 lot 1건", "position_id,signal_id,진입정보,last_backtest_date,last_valid_price_date,raw/split 최종가격,holding_days_to_end,status,exit_pending_reason", "OPEN_AT_END. 완료 수익률 통계 제외, 자본 점유는 유지"),
    ("rejected_entry_candidates.csv", "슬롯 부족으로 거절된 후보-day 1건", "date,signal_date,ticker,signal_id,rank_score,available_slots,open_positions_count,rejection_reason", "같은 신호가 3일 거절되면 3건. 필터 탈락/invalid와 분리"),
    ("data_exceptions.csv", "ticker-date 데이터 상태 1건", "date,ticker,exception_type,attempt_count,listing_date,listing_date_source,action_taken,note", "NOT_YET_LISTED/INSUFFICIENT_HISTORY는 DATA_MISSING 오류 집계에서 제외"),
    ("engine_exceptions.csv", "계약·불변조건 위반 1건", "date,ticker,signal_id,position_id,exception_type,details,action_taken", "중복/잘못된 후보, 0일 보유 거래 등. 정상 통계와 분리"),
    ("daily_positions.csv", "시장 거래 세션 1건", "date,open_positions_count,used_capital,peak_same_ticker_positions,peak_ticker_concentration", "청산/진입 후 상태. 거래 없는 세션도 기록"),
]

COMMON = "source_project, source_family, strategy_code, strategy_name, version, strategy_id, experiment_id, run_id, comparison_key, parameters_hash, variant, parent_run_id, stage, synthetic"


def md_table(headers, rows):
    def cell(value):
        return str(value).replace("|", "\\|").replace("\n", " ")
    return "| " + " | ".join(headers) + " |\n| " + " | ".join(["---"] * len(headers)) + " |\n" + "\n".join("| " + " | ".join(cell(v) for v in row) + " |" for row in rows) + "\n"


def relative_text(value):
    text = str(value).replace("\\", "/")
    prefix = ROOT.as_posix() + "/"
    text = text.replace(prefix, "")
    # Public export contains project-relative evidence paths, never a local drive/user directory.
    return re.sub(r"[A-Za-z]:/[^\s;\"<>]+", "[외부 원본 경로 생략]", text)


def build(as_of):
    catalog = pd.read_csv(ROOT / "experiments/legacy_catalog.csv", keep_default_na=False)
    ledger = pd.read_csv(ROOT / "experiments/legacy_ledger_index.csv", keep_default_na=False)
    missing = pd.read_csv(ROOT / "results/not_included_strategy_inventory_2026-09-13.csv", keep_default_na=False)
    source_status = pd.read_csv(ROOT / "results/new_strategy_backtest_2026-09-13_status.csv", keep_default_na=False)
    status_lookup = {(r.strategy, r.version): r.status for r in source_status.itertuples()}
    updated_aliases = {
        "12-1 cross-sectional relative momentum / sector-neutral relative strength": ("SN_MOM", "이미 시험: 신규 모멘텀 기록 확인"),
        "SPY/sector-factor residual mean reversion": ("SR_MR", "이미 시험: 신규 잔차 평균회귀 기록 확인"),
        "Sector residual RMSE2": ("SR_RMSE2", "이미 시험: 신규 잔차 RMSE 기록 확인"),
        "PCA residual RMSE2": ("PCA_RMSE2", "이미 시험: 신규 PCA RMSE 기록 확인"),
        "PEAD from earnings surprise and analyst-estimate changes": ("PEAD_REV", "DATA_BLOCKED: 사전 발표 데이터 부족"),
    }
    public = catalog.copy()
    public["display_class"] = "기존 결과"
    public["current_note"] = ""
    for i, row in public.iterrows():
        if row.research_status != "LEGACY_IMPORTED_NOT_CORE_V6":
            source_row = missing.iloc[int(row.summary_row_1based) - 2]
            public.at[i, "display_class"] = "사용자 제외" if source_row.inclusion_status == "EXCLUDED_BY_USER_SCOPE" else {
                "TESTED": "시험됨·현재 결과표 미포함", "PARTIALLY_TESTED": "부분 시험", "PLANNED_ONLY": "기존 목록의 계획 후보"
            }.get(row.research_status, row.research_status)
            if row.strategy_name in updated_aliases:
                code, note = updated_aliases[row.strategy_name]
                public.at[i, "current_note"] = note + f" ({code})"
                public.at[i, "display_class"] = "후속 시험 확인" if code != "PEAD_REV" else "데이터 차단"
        elif row.source_family == "new_residual_trend_momentum":
            if status_lookup.get((row.strategy_name, row.version)) == "DATA_BLOCKED":
                public.at[i, "display_class"] = "데이터 차단"
                public.at[i, "current_note"] = "실행 성공·0수익으로 해석하지 않음"
                public.at[i, "trade_count"] = "0"
    for col in public.columns:
        public[col] = public[col].map(relative_text)
    public_ledger = ledger.copy()
    for col in public_ledger.columns:
        public_ledger[col] = public_ledger[col].map(relative_text)

    out = ROOT / "reports/research-structure-assets"
    out.mkdir(parents=True, exist_ok=True)
    public.to_csv(out / "strategy-catalog.csv", index=False, encoding="utf-8-sig")
    public_ledger.to_csv(out / "ledger-index.csv", index=False, encoding="utf-8-sig")
    mapping = pd.DataFrame(expanded_mapping(), columns=["requested_role", "current_paths", "purpose", "state"])
    mapping.to_csv(out / "file-map.csv", index=False, encoding="utf-8-sig")
    schema_path = sorted((ROOT / "experiments").glob("*/*/schema.json"))[-1]
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    (out / "output-schema.json").write_text(json.dumps(schema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    registry = pd.read_csv(ROOT / "experiments/registry.csv")
    real_runs = int((~registry.synthetic.fillna(True).astype(bool)).sum())
    state = f"""# CURRENT_STATE — {as_of}

## 현재 위치

- 새 연구 엔진: `strategy_evaluation/engine.py`; 실행: `./run_research.ps1 run ...`.
- JSON 조합/threshold/제거 실험, 원장 분리, 고유 run_id, 스냅샷/코드 해시 기록을 구현했다.
- 저장된 새 Core 실행 {len(registry)}건은 모두 합성 검증이다. 실제 데이터 실행은 {real_runs}건이다.
- 이전 작업 기록상 관련 테스트 35개 통과. 이 문서 생성은 백테스트 재실행이 아니다.
- 실제 Primary validation: DATA_BLOCKED. 검증된 raw/split-only 가격·NYSE 세션·피처 가용시각 입력 필요.
- 기존 일일 운영은 `daily_one_click.py` → 기존 포트폴리오 경로다. 전체 운영 엔진 전환은 미완료.
- Top 5% 공식은 미정(null). 기존 결과의 공식을 새 Core 공식으로 간주하지 않는다.

## 어디서 무엇을 읽는가

- 파일 지도·일지 명세: `docs/strategy_evaluation/FILE_STRUCTURE.md`.
- 이미 시험한 것: `EXPERIMENTS.md` → `experiments/legacy_catalog.csv` / `registry.csv`.
- 미시험/차단 후보: `IDEAS.md`. 세부 결정 대기: `question.md`.
- 구현 계약: `docs/strategy_evaluation/WORKFLOW.md`. 시간순 이력: `progress.md`.

## 다음 작업의 조건

실제 입력 스냅샷 검증 후 Primary를 고정하고 기존 전략 1개를 공통 엔진에 연결·대조한다.
`src/`, `data/raw/`, `data/processed/`는 아직 물리적으로 만들거나 이동하지 않았다.
재실행 전 EXPERIMENTS와 같은 설정/입력 해시를 확인한다. 과거 가설·실행시각을 소급 작성하지 않는다.
"""
    (ROOT / "CURRENT_STATE.md").write_text(state, encoding="utf-8")
    old_results = catalog[catalog.research_status.eq("LEGACY_IMPORTED_NOT_CORE_V6")]
    groups = old_results.groupby(["source_project", "strategy_code", "strategy_name"], dropna=False).size().reset_index(name="rows")
    experiment_doc = f"""# EXPERIMENTS — 중복 실험을 피하기 위한 입구 ({as_of})

새 실험을 시작하기 전에 전략명뿐 아니라 source_project/family, code, version, 파라미터,
기간·유니버스·가격·체결 모델과 원장 근거를 비교한다. 같은 이름이 같은 실험을 뜻하지 않는다.

- 기존 결과표 401행 + 신규 잔차/추세선/모멘텀 31행 = 결과 기록 432행.
- 432행 중 거래가 있는 기록 429행, PEAD DATA_BLOCKED 기록 3행. 432개 독립 전략이 아니다.
- 결과표 미포함 목록 62행 = 미포함 50 + 사용자 제외 12. 이 중 TESTED 48, PARTIALLY_TESTED 4,
  PLANNED_ONLY 10은 원본 목록의 상태다. 전부 미시험 전략이 아니다.
- 구 계획 목록의 모멘텀/잔차 평균회귀/잔차 RMSE/PCA RMSE는 후속 시험 기록이 있어 IDEAS로 다시 넣지 않는다.
- 전체 494행의 원본 연결은 `experiments/legacy_catalog.csv`; 현재 상태 보충은 `reports/research-structure-assets/strategy-catalog.csv`.
- 실제 완료 원장의 정확한 전략·버전별 필터/행 수/해시: `experiments/legacy_ledger_index.csv` ({len(ledger)}묶음).
- 새 Core 실행: `experiments/registry.csv`. 현재 {len(registry)}건은 합성 검증이며 전략 수익 검증이 아니다.

## 결과가 기록된 전략 식별자

아래는 원본 표기를 유지한 탐색 목록이다. 버전·기간·선택정책은 CSV에서 확인한다.
동일 code라도 프로젝트가 다르면 병합하지 않는다. 다른 이름/버전의 실제 동등성도 자동 추정하지 않는다.

""" + md_table(["프로젝트", "코드", "전략명", "결과 행"], groups.itertuples(index=False, name=None))
    (ROOT / "EXPERIMENTS.md").write_text(experiment_doc, encoding="utf-8")
    ideas = f"""# IDEAS — 미시험·차단 후보 ({as_of})

실행 전 EXPERIMENTS.md와 registry/legacy_catalog에서 중복을 확인한다.
계획·데이터 차단·규칙 불명확을 구분하며, 이 문서가 실행을 자동 승인하지는 않는다.

| 후보 | 현재 상태 | 먼저 필요한 것 |
| --- | --- | --- |
| 가치·수익성·재무건전성 + 가격 모멘텀 | 해당 조합의 정식 실행 근거 미확인 | 기존 QUALITY/PBR_FSCORE/VALUE_MOMENTUM 계열과 중복 확인 후 당시 공시/가용시각 자료와 전략 정의 확보 |
| 뉴스 피처 조합·제거 | 새 피처 예정, 구현된 것은 입력 계약 | 뉴스 원본·발표/가용시각·피처 정의 |
| 금리 피처 조합·제거 | 새 피처 예정, 구현된 것은 입력 계약 | 금리 관측·발표·수정본 시각과 변환 정의 |
| PEAD + analyst revision | DATA_BLOCKED, 3개 버전 기록 존재 | 당시 EPS consensus/추정치 변화 자료. 신규 전략으로 중복 등록하지 않음 |
| LETF 3/76/78/79 | 과거 목록에 계획만, 규칙·실행 근거 미확인 | 원본 정의 확보 후 중복 점검 |

## 이미 시험한 영역

RMSE/ATR/볼린저, Donchian·Darvas·Larry Williams·NR7, RSI/일목/피보나치 조합,
RMSE 패턴, 잔차 평균회귀·RMSE/PCA, 모멘텀/섹터중립, 확정 복수 저점 추세선은
실험 기록이 있다. 새 threshold/조합은 새 run으로 연결하고 새 전략 코드부터 만들지 않는다.
근거: `EXPERIMENTS.md`, 신규 실험의 strategy_definition, legacy_catalog.
구 question.md 및 미포함 목록의 PLANNED_ONLY 표시는 후속 시험보다 오래된 기록일 수 있다.
"""
    (ROOT / "IDEAS.md").write_text(ideas, encoding="utf-8")

    guide = f"""# 2trading 핵심 파일 구조와 연구 기록 ({as_of})

소스는 현재 2trading 디렉터리다. 아래는 요청한 구조와 **현재 실제 위치의 대응표**이며,
src/raw/processed로 이동을 끝냈다는 뜻이 아니다. 파일·코드·원장은 기존 위치에 유지했다.
CURRENT_STATE/EXPERIMENTS/IDEAS는 이번에 실제 안내 문서로 추가했다.

## 1. 요청 구조 → 현재 위치

각 행은 파일 또는 폴더 하나의 역할을 설명한다. `*`는 여러 파일에 적용되는 패턴,
`<experiment_id>`·`<run_id>`·`<hash>`는 실행별로 달라지는 경로 자리다.
같은 파일이 여러 요청 역할에 등장하면 역할 연결을 보여주기 위해 반복 표시한 것이다.

""" + md_table(["요청한 역할", "현재 파일/폴더", "개별 파일·폴더의 역할", "상태"], expanded_mapping()) + f"""
## 2. 핵심 흐름과 데이터 저장 위치

입력 스냅샷 → 시점별 피처/원본 신호 → JSON 조건 조합 → 공통 엔진 → 신호/체결/거절/미청산 원장
→ metrics.py → Scorecard → 통합 결과표와 사람용 보고서.

새 실행 묶음은 `experiments/<experiment_id>/<run_id>/`에 있다. 요청 구조의 results 역할을 한다.
`data/snapshots/<내용해시>/`는 실행이 참조하는 고정 입력으로, 원본 가격과 가공 피처가 manifest에 구분돼 있다.
`cache/prices/` 등은 기존 작업 캐시다. 오래된 조정 OHLC를 raw 가격으로 부르지 않는다.
향후 이동한다면 캐시는 data/raw, 피처/이벤트는 data/processed, 실행 결과는 results/runs에 대응할 수 있으나
현재 import·상대경로·운영 의존성을 먼저 점검해야 한다. 이름만 맞추기 위한 중복 복사는 하지 않았다.

## 3. 결과 파일 종류와 매매일지 구성

새 원장·결과의 공통 식별 필드: `{COMMON}`.
하나의 lot은 position_id/trade_instance_id, 신호는 signal_id로 연결한다.
같은 실험의 재실행도 run_id가 다르다. parameters_hash는 threshold/조합 변경을 추적한다.

""" + md_table(["파일", "한 행의 단위", "주요 정보", "분석 시 의미"], JOURNALS) + """
### 일지 해석과 결합

- signal_date=신호 발생일, entry_date=엔진이 실제 진입을 모의 체결한 날. 날짜를 합치지 않는다.
- date=그 후보가 평가된 날짜. 지속 신호는 원래 signal_date를 유지하며 여러 date에 등장할 수 있다.
- ATR/RMSE/기간/조건 값은 signal_context 또는 entry_context의 values에, 원본 시각/버전은 origins에 남는다.
- 현재 FeatureCombinationStrategy의 조합 신호는 당일 재평가형이라 signal_date=date이며,
  오래된 원본 피처의 observation_date/source_event_id는 context에서 확인한다.
- 완료되지 않은 신호의 entry/exit 가격·수익률을 만들어 넣지 않는다. 가상 신호 성과 분석을 추가하면 별도 hypothetical 원장으로 둔다.
- run_id+position_id로 fills/positions를 결합하고, 후보-day 중복을 구분하려면 run_id+date+signal_id를 사용한다.
- 미청산만 있는 실행은 완료 거래 수가 0이어도 자본 사용량이 0이 아닐 수 있다.
- 시장 휴장일은 ticker 데이터 오류가 아니다. 상장 전·history 부족·DATA_MISSING을 구분한다.

### 결과표: 실행별 한 행

scorecard.csv가 계산 원본이고 experiments/strategy_results.csv는 같은 행들을 모은 비교표다.
전략·버전이 같아도 다른 run_id/파라미터/기간/데이터는 덮어쓰지 않는다.

| 항목 | 열/정의 |
| --- | --- |
| 거래 빈도 | trade_count, start_date, end_date, trades_per_year, short_backtest_warning |
| 거래 품질 | mean/median_trade_return, mean/median_holding_day_return, win_rate, average_win, average_loss |
| 보유기간 | mean/median_holding_days, holding_days_p25/p75/p90, max_holding_days |
| 꼬리 의존도 | top_5pct_contribution; 현재 공식 미정이므로 null + TOP_5PCT_FORMULA_UNDEFINED |
| 자본/기회 | average/peak_concurrent_positions, average/peak_used_capital, rejected_entry_candidate_events |
| 집중/품질 | peak_same_ticker_positions, peak_ticker_concentration, data_missing_events/tickers, open_positions_at_end |
| 진단표 | regime_metrics.csv(진입 국면), annual_metrics.csv(청산 연도), daily_positions.csv |
| 실행 근거 | definition.json, strategy_definition.md, run_config.json, schema.json, code_snapshot.zip |

trade_return = exit_price_split_adj / entry_price_split_adj - 1.
entry_price/exit_price 별칭은 split-only; 당시 raw 가격은 별도 열이다.
holding_days = 미국 정규장 trading-session distance(entry_date, exit_date), 완료 거래는 >=1.
holding_day_return = (1 + trade_return)^(1/holding_days) - 1.
수익률 저장 단위는 fraction(0.1=10%). 기간 분모는 전체 평가 종료일-시작일의 calendar span /365.25.
0건 카운트는 0, 표본 평균/비율은 null(보고서는 N/A). 승률은 양수 거래/완료 거래이고 0%는 분모에만 포함한다.
average_loss는 음수 거래 평균; 백분위는 선형 보간. 비용·슬리피지는 현재 Core 연구 모드에서 0이다.
CAGR/MDD/Sharpe/복리는 이 Core Scorecard의 평가 항목이 아니다. 이전 포트폴리오 결과와 분리한다.

## 4. 과거 전략·결과를 분류하고 연결한 방식

1. expanded_strategy_results의 401행과 신규 incoming 결과 31행을 원본 순서·출처 해시와 함께 색인했다.
2. 별도 미포함 62행을 같은 카탈로그에 연결했다. 이 중 50행은 미포함, 12행은 사용자 제외이며 모두 미시험은 아니다.
3. 그래서 legacy_catalog는 494행이다. 결과를 다시 계산하거나 새로 494개 전략을 실행한 것이 아니다.
4. 실제 매매일지의 source_project/family/code/name/version으로 그룹화해 94개 원장 묶음을 별도 색인했다.
5. 분산된 증거 파일 448개는 legacy_evidence_index에 원래 경로로 연결했다. 소스 105개는 history zip/해시로 보존했다.
6. canonical_version과 실제 원장 version이 다를 수 있어 equivalent_versions와 원본 필터를 확인한다.
   과거의 중복 제거 결과를 유지했으며, 이번 색인 작업이 모든 거래를 다시 중복 제거한 것은 아니다.
7. 과거 실행 시각이나 사전 가설이 없으면 미상으로 둔다. 파일 수정시각·관측 거래기간을 실행일로 바꾸지 않았다.
8. 구 PLANNED_ONLY 중 모멘텀·잔차 평균회귀·잔차 RMSE/PCA는 후속 실행이 있어 현재 표시를 보충했다.
   원본 CSV는 덮어쓰지 않았다. PEAD는 후속 기록에서도 DATA_BLOCKED다.

429개 결과 행에는 거래가 있고, 3개 PEAD 결과 행은 데이터 차단이다. 307개 Rotation-stop 행은
파라미터/정책 버전 연구로, 307개 독립 전략이 아니다. 여러 기간·비용·유니버스를 섞은 최고 성과 순위는 만들지 않았다.

## 5. AI 기록과 사람용 보고서

AI는 CURRENT_STATE → EXPERIMENTS/IDEAS → 관련 registry/원장만 읽는다. progress 전체나 모든 거래를 매번 읽지 않는다.
사람은 이 보고서의 검색 목록과 요약, 실행별 report.html/CSV/Excel을 본다. 두 경로는 같은 원본에서 나온다.
검색 목록의 source 경로는 프로젝트 내 위치 설명이며, 공개 저장소에 원본 가격·개별 매매 원장을 업로드했다는 뜻은 아니다.
공개 CSV에는 요청한 전략·버전·성과 요약과 상대경로를 담았다. 개별 매매 원장은 로컬 원본에서 찾는다.

## 6. 아직 끝나지 않은 전환

새 Core 엔진의 검증은 합성 데이터 기준이다. 실제 Primary는 raw/split-only 가격과 NYSE 캘린더 입력 문제로 DATA_BLOCKED다.
현재 운영은 기존 Next-Open/복리 포트폴리오 경로다. src 이동·전체 운영 엔진 교체·뉴스/금리 공급자 연결은 완료 상태가 아니다.
모든 비교는 SCREENING ONLY이며 현재 유니버스의 생존편향을 포함한다.
"""
    doc_path = ROOT / "docs/strategy_evaluation/FILE_STRUCTURE.md"
    doc_path.write_text(guide, encoding="utf-8")
    (out / "FILE_STRUCTURE.md").write_text(guide, encoding="utf-8")
    for name in ("CURRENT_STATE.md", "EXPERIMENTS.md", "IDEAS.md"):
        (out / name).write_text((ROOT / name).read_text(encoding="utf-8"), encoding="utf-8")
    return guide, public, mapping, schema, as_of


def render(guide, public, mapping, schema, as_of):
    # Reuse the project's renderer; add tables for this generated guide.
    from build_progress_report import render_markdown, inline
    body_parts, paragraph_lines, table_lines = [], [], []
    def flush_text():
        if paragraph_lines:
            text = re.sub(r"(?m)^\d+\.\s", "- ", "\n".join(paragraph_lines))
            body_parts.append(render_markdown(text)[0])
            paragraph_lines.clear()
    def flush_table():
        if table_lines:
            rows = [re.split(r"(?<!\\)\|", line.strip().strip("|")) for line in table_lines]
            header = "".join(f"<th>{inline(c.strip())}</th>" for c in rows[0])
            content = "".join("<tr>" + "".join(f"<td>{inline(c.strip())}</td>" for c in row) + "</tr>" for row in rows[2:])
            body_parts.append(f'<div class="scroll"><table><thead><tr>{header}</tr></thead><tbody>{content}</tbody></table></div>')
            table_lines.clear()
    for line in guide.split("\n", 1)[1].splitlines():
        if line.startswith("|"):
            flush_text()
            table_lines.append(line)
        else:
            flush_table()
            paragraph_lines.append(line)
    flush_text()
    flush_table()
    body = "\n".join(body_parts)
    statuses = sorted(public.display_class.unique())
    options = '<option value="">모든 분류</option>' + ''.join(f'<option>{escape(s)}</option>' for s in statuses)
    cols = ["strategy_name", "strategy_code", "version", "display_class", "trade_count", "mean_trade_return", "median_trade_return", "current_note", "source_family", "observed_start", "observed_end", "summary_path", "selected_ledger_path", "source_note"]
    payload = json.dumps(public[cols].to_dict("records"), ensure_ascii=False).replace("<", "\\u003c")
    css = """body{font:16px/1.7 system-ui,sans-serif;color:#172b3a;background:#f7f8fa;margin:0}main{max-width:1260px;margin:auto;padding:32px 24px}h1{font-size:34px;line-height:1.3}h2{margin-top:50px;border-top:1px solid #ccd5dc;padding-top:22px}h3{margin-top:30px}a{color:#145d91}code{font-size:.88em;background:#e7edf1;padding:2px 4px;overflow-wrap:anywhere}table{width:100%;border-collapse:collapse;background:white;font-size:14px}td,th{border:1px solid #dbe1e6;text-align:left;vertical-align:top;padding:10px;overflow-wrap:anywhere}th{background:#edf2f6}nav{display:flex;flex-wrap:wrap;gap:16px;margin:24px 0}.scroll{overflow:auto}input,select{padding:12px;font:inherit;border:1px solid #9caebc;border-radius:5px;max-width:100%;box-sizing:border-box}#search{width:480px}.note{border-left:4px solid #467c9d;padding:12px 18px;background:#eaf1f6}.tag{font-size:13px;color:#455b6c}.catalog td:nth-child(3){min-width:220px}.catalog td:first-child{min-width:170px}details{margin:14px 0}summary{cursor:pointer;font-weight:600}@media(max-width:650px){main{padding:20px 12px}h1{font-size:26px}table{font-size:12px}td,th{padding:7px}input,select{width:100%;margin:4px 0}}"""
    schemas = ''.join(f'<details><summary>{escape(name)} — {len(item["columns"])}열</summary><p><code>{escape(", ".join(item["columns"]))}</code></p></details>' for name,item in schema["files"].items())
    script = """const rows=JSON.parse(document.getElementById('catalog-data').textContent);const search=document.getElementById('search'),filter=document.getElementById('classification'),target=document.getElementById('catalog-body');
function pct(v){if(v===''||!Number.isFinite(Number(v)))return 'N/A';return (Number(v)*100).toFixed(2)+'%'}
function paint(){const q=search.value.toLowerCase();const found=rows.filter(r=>(!filter.value||r.display_class===filter.value)&&Object.values(r).join(' ').toLowerCase().includes(q));target.replaceChildren();document.getElementById('result-count').textContent=found.length+' / '+rows.length+'개 기록';for(const r of found){const tr=document.createElement('tr');for(const value of [r.strategy_name,r.strategy_code,r.version,r.display_class,r.trade_count===''?'N/A':Number(r.trade_count).toLocaleString(),pct(r.mean_trade_return),pct(r.median_trade_return),r.current_note||r.source_note]){const td=document.createElement('td');td.textContent=value;tr.appendChild(td)}tr.title='결과: '+r.summary_path+' / 원장: '+(r.selected_ledger_path||'미확인');target.appendChild(tr)}}search.addEventListener('input',paint);filter.addEventListener('change',paint);paint();"""
    html = f'''<!doctype html><html lang="ko"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width, initial-scale=1"><title>2trading 파일 구조·연구 기록</title><style>{css}</style></head><body><main>
<p class="tag">2trading · 현재 디렉터리 기준 · {escape(as_of)}</p><h1>핵심 파일 구조와 백테스트 연구 기록</h1>
<p class="note">현재 위치와 요청 구조의 대응, 일지 형식, 과거 전략·결과의 출처를 함께 확인합니다. src/raw/processed 이동은 아직 수행하지 않았습니다.</p>
<nav><a href="../index.html">전체 보고서</a><a href="#catalog">전략 기록 검색</a><a href="#schema">실제 일지 열</a><a href="research-structure-assets/FILE_STRUCTURE.md">설명 문서</a><a href="research-structure-assets/file-map.csv">파일 대응표 CSV</a></nav>
{body}<h2 id="catalog">과거 전략·버전·결과 검색</h2><p>494행은 독립 전략 수가 아닙니다. 기간·유니버스·체결·비용이 달라 전체 성과 순위를 만들지 않았습니다. 수익률은 원본 요약을 표시하며 이번에 재계산하지 않았습니다.</p>
<label for="search">전략명·코드·조합 검색</label><br><input id="search" type="search" placeholder="예: RMSE, S8, PCA, rotation"><label for="classification"> 분류 </label><select id="classification">{options}</select><p id="result-count" aria-live="polite"></p>
<div class="scroll"><table class="catalog"><thead><tr><th>전략명</th><th>코드</th><th>버전·조합</th><th>분류</th><th>거래 수</th><th>평균 수익률</th><th>중앙 수익률</th><th>현재 해석·근거</th></tr></thead><tbody id="catalog-body"></tbody></table></div>
<p><a href="research-structure-assets/strategy-catalog.csv">전체 결과·출처 CSV</a> · <a href="research-structure-assets/ledger-index.csv">매매일지 위치·필터 CSV</a></p>
<h2 id="schema">실제 생성된 일지의 전체 열</h2><p>최근 Core 합성 검증 실행의 schema.json에서 읽었습니다. 과거 원장에는 이 필드가 모두 존재하지 않습니다.</p>{schemas}
<p><a href="research-structure-assets/output-schema.json">전체 스키마 JSON</a> · <a href="research-structure-assets/CURRENT_STATE.md">현재 상태</a> · <a href="research-structure-assets/EXPERIMENTS.md">시험 이력</a> · <a href="research-structure-assets/IDEAS.md">아이디어</a></p>
</main><script id="catalog-data" type="application/json">{payload}</script><script>{script}</script></body></html>'''
    path = ROOT / "reports/research-structure.html"
    path.write_text(html, encoding="utf-8")
    return path


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--as-of", required=True)
    args = parser.parse_args()
    print(render(*build(args.as_of)))


if __name__ == "__main__":
    main()
