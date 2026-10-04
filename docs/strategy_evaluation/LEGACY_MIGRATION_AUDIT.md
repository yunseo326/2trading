# Legacy migration gate audit — 2026-09-19

## 결론

6단계의 코드 이동 조건은 아직 충족되지 않았다. 기존 일일 운영이 Core 경로로 전환되지
않았으므로 루트 운영 파일과 `events/`, `features/`, `strategy/`를 `history/legacy`로 이동하지
않는다. 보존 archive는 감사 사본이며 현재 운영 파일을 대체하지 않는다.

## 활성 운영 의존성

- `scheduled_daily_update.ps1`, `scheduled_maintenance.ps1`, `매일_업데이트.cmd`는
  `daily_one_click.py`를 호출한다.
- `daily_one_click.py`는 `data_fetch.py`, `universe.py`, `fetch_daily_prices.py`,
  `build_events.py`, `build_features.py`, `backtest_channel_events.py`,
  `build_daily_best5_dashboard.py`와 `features/`, `events/` 패키지를 사용한다.
- 여러 분석·복원·테스트 스크립트가 `portfolio_backtest.py`를 직접 import한다.
- Core 연구는 `run_research.ps1` → `strategy_evaluation/`과 `src/trading_signals/`를 사용하며
  기존 일일 운영을 대체하지 않는다.

## 이동 가능 판정

| 범위 | 상태 | 이유 |
|---|---|---|
| `strategy_evaluation/`, `src/trading_signals/` | ACTIVE_CORE | 새 Core 연구 경로 |
| `daily_one_click.py`와 호출 파일 | DO_NOT_MOVE | 예약·수동 일일 운영에서 직접 사용 |
| `portfolio_backtest.py` | DO_NOT_MOVE | 분석·복원·테스트의 직접 import 존재 |
| `events/`, `features/`, `strategy/` | DO_NOT_MOVE | 일일 운영과 비교 테스트의 직접 import 존재 |
| `history/legacy_sources_*.zip` | PRESERVE | 감사·복원용 불변 사본 |

## 6단계 재개 조건

1. Core 기반 일일 후보 생성·원장·대시보드의 대체 경로를 별도로 구현한다.
2. 기존 일일 결과와 병행 실행하여 신호·예외·보유 상태 차이를 검토한다.
3. 사용자가 운영 전환과 예약 작업 변경을 명시적으로 승인한다.
4. 루트 파일을 참조하는 import·PowerShell·CMD·테스트가 0건인지 다시 검사한다.
5. 그 뒤에도 삭제하지 않고 먼저 `history/legacy`로 이동하며 복원 경로를 기록한다.

