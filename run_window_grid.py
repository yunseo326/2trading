"""
run_window_grid.py
====================
채널 창 길이(3/5/7년) × 재적합 주기(1/3/6개월) 강건성 실험 드라이버.

`build_events.py`를 9개 조합에 대해 **절대 병렬로 돌리지 않고 1개씩 순차** 실행한다.
이미 결과 파일이 있는 조합은 건너뛴다 — 세션이 중간에 끊겨도(사용량 리셋 등)
다시 이 스크립트를 실행하면 안 끝난 조합부터 이어서 진행된다.

가격 데이터는 9개 조합 전부 `--price-period 20y`로 동일하게 맞춰서, 첫 조합만
새로 네트워크 수집하고 나머지는 캐시를 재사용한다. 추세선 이벤트는 window/
refit_every와 무관하게 항상 같은 결과라 `--skip-trendline`으로 중복 계산을
피한다(기존 events_1d.parquet에 이미 있음).

`--rest-every`/`--rest-seconds`는 재적합 주기별로 다르게 잡는다 — 재적합이
잦을수록(1개월) 워커가 더 오래 쉬지 않고 도니까, 20분 작업/7분 휴식이 되도록
배치 크기를 실측 기반으로 줄인다(6개월≈275종목, 3개월≈140종목, 1개월≈50종목당
7분 휴식).

실행:
    python run_window_grid.py            # 안 끝난 조합부터 순차 실행
    python run_window_grid.py --status    # 진행 상황만 확인, 실행 안 함
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import time
from pathlib import Path

# Windows 콘솔 기본 코드페이지(cp949)는 em-dash(—) 같은 문자를 인코딩 못 해서
# 출력이 파일로 리다이렉트될 때 UnicodeEncodeError로 크래시한다. UTF-8을 강제.
sys.stdout.reconfigure(encoding="utf-8", errors="replace")
sys.stderr.reconfigure(encoding="utf-8", errors="replace")

RESULTS_DIR = Path(__file__).parent / "results"
LOG_DIR = Path(__file__).parent / "results" / "grid_logs"
PYTHON = sys.executable

PRICE_PERIOD = "20y"

# (window_years, refit_months) -> (rest_every, rest_seconds)
# 6개월 재적합이 가장 빠르고(재적합 횟수 적음) 1개월이 가장 느리다(실측 기반).
REST_BY_REFIT_MONTHS = {
    6: (275, 420.0),
    3: (140, 420.0),
    1: (50, 420.0),
}

# 빠른 조합부터: (창 길이(년), 재적합 주기(개월))
COMBOS = [
    (w, r)
    for r in (6, 3, 1)          # 재적합 주기: 느슨한 것부터
    for w in (3, 5, 7)          # 창 길이
]


def out_path(window_years: int, refit_months: int) -> Path:
    window_bars = window_years * 250
    refit_bars = refit_months * 21
    return RESULTS_DIR / f"events_1d_w{window_bars}_r{refit_bars}.parquet"


def run_combo(window_years: int, refit_months: int) -> None:
    window_bars = window_years * 250
    refit_bars = refit_months * 21
    out = out_path(window_years, refit_months)
    rest_every, rest_seconds = REST_BY_REFIT_MONTHS[refit_months]
    suffix = f"w{window_bars}_r{refit_bars}"

    LOG_DIR.mkdir(parents=True, exist_ok=True)
    log_path = LOG_DIR / f"{suffix}.log"

    cmd = [
        PYTHON, "build_events.py",
        "--timeframe", "1d",
        "--workers", "3",
        "--window-years", str(window_years),
        "--refit-months", str(refit_months),
        "--price-period", PRICE_PERIOD,
        "--fit-modes", "rolling",
        "--skip-trendline",
        "--out-suffix", suffix,
        "--rest-every", str(rest_every),
        "--rest-seconds", str(rest_seconds),
    ]

    print(f"\n{'='*70}\n[grid] 시작: 창 {window_years}년({window_bars}봉) × "
          f"재적합 {refit_months}개월({refit_bars}봉) → {out.name}\n{'='*70}",
          flush=True)
    t0 = time.time()

    with open(log_path, "w", encoding="utf-8") as f:
        proc = subprocess.run(cmd, cwd=Path(__file__).parent, stdout=f, stderr=subprocess.STDOUT)

    elapsed_min = (time.time() - t0) / 60
    if proc.returncode != 0:
        print(f"[grid] 실패 (exit={proc.returncode}, {elapsed_min:.1f}분) — "
              f"로그 확인: {log_path}", flush=True)
        raise SystemExit(f"조합 {suffix} 실패 — 이 조합만 재시도하려면 이 스크립트를 다시 실행")

    print(f"[grid] 완료 ({elapsed_min:.1f}분) → {out}", flush=True)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--status", action="store_true", help="진행 상황만 보고 종료")
    args = p.parse_args()

    done = [c for c in COMBOS if out_path(*c).exists()]
    todo = [c for c in COMBOS if not out_path(*c).exists()]

    print(f"전체 {len(COMBOS)}개 조합 — 완료 {len(done)}개, 남음 {len(todo)}개")
    for w, r in COMBOS:
        mark = "✔" if out_path(w, r).exists() else " "
        print(f"  [{mark}] 창 {w}년 × 재적합 {r}개월")

    if args.status:
        return

    if not todo:
        print("\n모든 조합이 이미 완료돼 있습니다.")
        return

    for w, r in todo:
        run_combo(w, r)

    print("\n그리드 실험 전체 완료.")


if __name__ == "__main__":
    main()
