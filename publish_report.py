"""
publish_report.py
=================
빌드된 리포트 HTML을 public 발행 저장소(yunseo326/breakout-report)로 복사하고
커밋·푸시한다. Claude Artifact의 용량/개수 한도를 대체하는 발행 경로.

구조
    2trading (private)          : 코드 + 원천 데이터 + 리포트 빌드
    breakout-report (public)    : 빌드된 HTML만. GitHub Pages로 서빙
                                  https://yunseo326.github.io/breakout-report/

발행 저장소 레이아웃
    index.html          ← reports.json에서 매번 새로 생성 (직접 수정하지 말 것)
    reports.json        ← 발행 목록 매니페스트
    reports/<slug>.html ← 실제 리포트
    .nojekyll           ← Jekyll 처리 비활성화

사용법
    python publish_report.py --html artifact/sp500_screener.html \
        --slug sp500-screener \
        --title "SP500 추세 채널 스크리너" \
        --description "RANSAC 로그채널 스크리닝 + 차트 + 이탈 순위" \
        --smoke-test tests/artifact_smoke_test.js

    # 커밋/푸시 없이 로컬에서 결과만 확인
    python publish_report.py ... --dry-run

주의: public 저장소다. 여기 올라가는 HTML과 그 안에 박힌 데이터는 전부 공개된다.
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import subprocess
import sys
from datetime import date
from html import escape
from pathlib import Path

from report_design import CSS, FONTS

for stream in (sys.stdout, sys.stderr):
    if hasattr(stream, 'reconfigure'):
        stream.reconfigure(encoding='utf-8', errors='replace')

REPO_ROOT = Path(__file__).parent
PUBLIC_REPO = Path(__file__).resolve().parent.parent / "breakout-report"

SITE_TITLE = "추세 이탈 이벤트 분석"
SITE_SUBTITLE = "SP500 추세 채널 이탈 이벤트와 선행 지표에 대한 연구 리포트"
DAILY_SLUG = "best5-daily-dashboard"

REPORT_GROUPS = (
    (
        "연구 안내",
        "파일 구조, 기록 형식과 과거 전략 찾기",
        {"research-structure"},
    ),
    (
        "운영 대시보드",
        "매일 확인하는 종목 선별과 보유 관리",
        {
            "current-best5-dashboard",
            "best5-recommendation-manager",
            "best5-daily-trades",
            "current-signals",
            "best5-six-month-holdings-2026-08-31",
        },
    ),
    (
        "전략 검증",
        "Best5 선정 근거와 사후 검증",
        {
            "best5-catalog-analysis",
            "best5-journal-analysis",
            "best5-trade-journal",
            "fair-strategy-ranking",
            "s8-probability-model",
            "s8-return-model",
        },
    ),
    (
        "추세 채널 연구",
        "스크리닝, 백테스트와 강건성 분석",
        {
            "backtest-returns",
            "combination-backtest",
            "comprehensive-report",
            "feature-combinations",
            "p1-p2-leading-indicators",
            "sp500-screener",
            "window-grid-robustness",
        },
    ),
    ("아카이브", "이전 연구 결과와 전체 진행 기록", {"research-archive", "progress"}),
)

# GitHub의 개별 파일 하드 리밋은 100MB지만, 브라우저에서 실제로 열리는지가
# 더 현실적인 제약이라 훨씬 낮게 잡는다.
MAX_HTML_MB = 25.0


# ─────────────────────────────────────────────────────────────
# 검증
# ─────────────────────────────────────────────────────────────
def run_smoke_test(smoke_test: Path, html_path: Path) -> None:
    """jsdom 회귀 테스트를 발행 게이트로 돌린다. 실패하면 발행하지 않는다."""
    print(f"[gate] 스모크 테스트 실행: {smoke_test.name} ← {html_path.name}")
    proc = subprocess.run(
        ["node", smoke_test.name, str(html_path.resolve())],
        cwd=smoke_test.parent,
        capture_output=True,
        text=True, encoding="utf-8", errors="replace",
        env={**os.environ, "GIT_TERMINAL_PROMPT": "0", "GCM_INTERACTIVE": "Never"},
    )
    sys.stdout.write(proc.stdout)
    if proc.returncode != 0:
        sys.stderr.write(proc.stderr)
        raise SystemExit(
            f"스모크 테스트 실패(exit={proc.returncode}). 발행을 중단합니다."
        )
    print("[gate] 통과")


def validate_html(html_path: Path) -> None:
    if not html_path.is_file():
        raise SystemExit(f"HTML을 찾을 수 없습니다: {html_path}")
    size_mb = html_path.stat().st_size / 1024 / 1024
    if size_mb > MAX_HTML_MB:
        raise SystemExit(
            f"HTML이 {size_mb:.1f}MB로 상한({MAX_HTML_MB}MB)을 넘습니다. "
            f"데이터를 별도 JSON으로 분리하거나 종목 수를 줄이세요."
        )
    print(f"[check] {html_path.name} {size_mb:.2f}MB")


# ─────────────────────────────────────────────────────────────
# 매니페스트 + 랜딩 페이지
# ─────────────────────────────────────────────────────────────
def load_manifest(public_repo: Path) -> list[dict]:
    path = public_repo / "reports.json"
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8"))


def upsert_manifest(
    entries: list[dict], slug: str, title: str, description: str
) -> list[dict]:
    """같은 slug면 갱신, 없으면 추가. 최신 갱신순으로 정렬해서 돌려준다."""
    today = date.today().isoformat()
    entries = [e for e in entries if e["slug"] != slug]
    entries.append(
        {
            "slug": slug,
            "title": title,
            "description": description,
            "updated": today,
        }
    )
    return sorted(entries, key=lambda e: (e["updated"], e["slug"]), reverse=True)


def render_index(entries: list[dict]) -> str:
    daily = next((entry for entry in entries if entry["slug"] == DAILY_SLUG), None)
    remaining = [entry for entry in entries if entry["slug"] != DAILY_SLUG]

    def render_cards(group_entries: list[dict]) -> str:
        return "\n".join(
            f"""      <a class="card" href="reports/{escape(e['slug'])}.html">
        <h3>{escape(e['title'])}</h3>
        <p>{escape(e['description'])}</p>
        <span class="meta">갱신 {escape(e['updated'])}</span>
      </a>"""
            for e in group_entries
        )

    sections = []
    grouped_slugs: set[str] = set()
    for title, description, slugs in REPORT_GROUPS:
        group_entries = [entry for entry in remaining if entry["slug"] in slugs]
        if not group_entries:
            continue
        grouped_slugs.update(entry["slug"] for entry in group_entries)
        sections.append(
            f"""    <h2>{escape(title)} <small>{len(group_entries)}개</small></h2>
    <p class="mut">{escape(description)}</p>
    <div class="card-grid">
{render_cards(group_entries)}
    </div>"""
        )

    ungrouped = [entry for entry in remaining if entry["slug"] not in grouped_slugs]
    if ungrouped:
        sections.append(
            f"""    <h2>새 연구 <small>{len(ungrouped)}개</small></h2>
    <p class="mut">최근 추가된 분석 보고서</p>
    <div class="card-grid">
{render_cards(ungrouped)}
    </div>"""
        )

    if daily:
        daily_panel = f"""    <div class="hero-card">
      <span class="eyebrow"><i class="pulse" aria-hidden="true"></i>매일 자동 갱신</span>
      <h2 style="margin:8px 0 6px;border:0;padding:0">{escape(daily['title'])}</h2>
      <p class="mut" style="margin-bottom:14px">{escape(daily['description'])}<br>
      최근 데이터 갱신 <b style="color:var(--ink)">{escape(daily['updated'])}</b></p>
      <a class="btn" href="reports/{escape(daily['slug'])}.html">오늘의 대시보드 열기 →</a>
    </div>"""
    else:
        daily_panel = """    <div class="hero-card">
      <span class="eyebrow">준비 중</span>
      <h2 style="margin:8px 0 6px;border:0;padding:0">일일 대시보드</h2>
      <p class="mut">첫 일일 보고서가 발행되면 이곳에 자동으로 표시됩니다.</p>
    </div>"""

    sections_html = "\n".join(sections)
    if not sections_html:
        sections_html = '<p class="mut">아직 발행된 연구 보고서가 없습니다.</p>'

    return f"""<!doctype html>
<html lang="ko">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{escape(SITE_TITLE)}</title>
{FONTS}
<style>
{CSS}
.page.narrow h2:first-of-type{{margin-top:36px}}
</style>
</head>
<body>
  <div class="page narrow">
    <main>
      <span class="eyebrow">Breakout Report · Research Index</span>
      <h1>{escape(SITE_TITLE)}</h1>
      <p class="dek">{escape(SITE_SUBTITLE)}</p>
{daily_panel}
{sections_html}
      <footer>연구용 자료입니다. 투자 조언이 아닙니다. 과거 성과가 미래 수익을 보장하지 않습니다.</footer>
    </main>
  </div>
</body>
</html>
"""


# ─────────────────────────────────────────────────────────────
# 발행
# ─────────────────────────────────────────────────────────────
def git(public_repo: Path, *args: str) -> str:
    proc = subprocess.run(
        ["git", *args], cwd=public_repo, capture_output=True,
        text=True, encoding="utf-8", errors="replace",
    )
    if proc.returncode != 0:
        raise SystemExit(f"git {' '.join(args)} 실패:\n{proc.stderr}")
    return proc.stdout


def publish(
    html_path: Path,
    slug: str,
    title: str,
    description: str,
    public_repo: Path,
    dry_run: bool,
) -> None:
    if not dry_run:
        if git(public_repo, 'status', '--porcelain').strip():
            raise SystemExit('발행 중단: 게시 저장소의 미완료 변경을 먼저 확인하세요.')
        if git(public_repo, 'branch', '--show-current').strip() != 'main':
            raise SystemExit('발행 중단: 게시 저장소가 main 브랜치가 아닙니다.')
        git(public_repo, 'pull', '--ff-only', 'origin', 'main')
    reports_dir = public_repo / "reports"
    reports_dir.mkdir(exist_ok=True)

    dest = reports_dir / f"{slug}.html"
    shutil.copy2(html_path, dest)
    print(f"[copy] {html_path} → {dest}")

    entries = upsert_manifest(load_manifest(public_repo), slug, title, description)
    (public_repo / "reports.json").write_text(
        json.dumps(entries, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (public_repo / "index.html").write_text(render_index(entries), encoding="utf-8")
    print(f"[index] 리포트 {len(entries)}개로 랜딩 페이지 재생성")

    if dry_run:
        print("[dry-run] 커밋/푸시 생략. 로컬 파일만 갱신했습니다.")
        return

    git(public_repo, "add", f"reports/{slug}.html", "reports.json", "index.html")
    if not git(public_repo, "status", "--porcelain").strip():
        print("[git] 변경 없음 — 커밋 생략")
        return

    git(public_repo, "commit", "-m", f"발행: {title} ({slug})")
    git(public_repo, "push", "origin", "main")
    print(f"[git] 푸시 완료 → https://yunseo326.github.io/breakout-report/reports/{slug}.html")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--html", required=True, help="발행할 HTML 경로 (2trading 기준 상대경로 가능)")
    p.add_argument("--slug", required=True, help="URL에 쓰일 짧은 식별자 (예: sp500-screener)")
    p.add_argument("--title", required=True, help="랜딩 페이지에 표시될 제목")
    p.add_argument("--description", default="", help="한 줄 설명")
    p.add_argument("--smoke-test", default=None, help="발행 전에 돌릴 jsdom 테스트 경로")
    p.add_argument("--public-repo", default=str(PUBLIC_REPO), help="public 저장소 워킹카피 경로")
    p.add_argument("--dry-run", action="store_true", help="커밋/푸시 없이 파일만 갱신")
    args = p.parse_args()

    html_path = (REPO_ROOT / args.html).resolve()
    public_repo = Path(args.public_repo).expanduser().resolve()
    if not (public_repo / ".git").is_dir():
        raise SystemExit(f"public 저장소 워킹카피가 아닙니다: {public_repo}")

    validate_html(html_path)
    if args.smoke_test:
        run_smoke_test((REPO_ROOT / args.smoke_test).resolve(), html_path)

    publish(html_path, args.slug, args.title, args.description, public_repo, args.dry_run)


if __name__ == "__main__":
    main()
