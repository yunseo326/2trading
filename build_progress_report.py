"""Render progress.md as a self-contained GitHub Pages research log."""

from __future__ import annotations

import argparse
import html
import re
from pathlib import Path

from report_design import CSS, FONTS


ROOT = Path(__file__).parent
SOURCE = ROOT / "progress.md"
OUTPUT = ROOT / "reports" / "progress.html"


def inline(text: str) -> str:
    escaped = html.escape(text)
    escaped = re.sub(r"`([^`]+)`", r"<code>\1</code>", escaped)
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", escaped)
    return escaped


def anchor(text: str, used: set[str]) -> str:
    base = re.sub(r"[^0-9A-Za-z가-힣]+", "-", text).strip("-").lower() or "section"
    value = base
    number = 2
    while value in used:
        value = f"{base}-{number}"
        number += 1
    used.add(value)
    return value


def render_markdown(source: str) -> tuple[str, list[tuple[str, str]]]:
    output: list[str] = []
    toc: list[tuple[str, str]] = []
    paragraph: list[str] = []
    in_list = False
    used: set[str] = set()

    def flush_paragraph() -> None:
        if paragraph:
            output.append(f"<p>{inline(' '.join(part.strip() for part in paragraph))}</p>")
            paragraph.clear()

    def close_list() -> None:
        nonlocal in_list
        if in_list:
            output.append("</ul>")
            in_list = False

    for raw in source.splitlines():
        line = raw.rstrip()
        heading = re.match(r"^(#{1,3})\s+(.+)$", line)
        bullet = re.match(r"^\s*-\s+(.+)$", line)

        if heading:
            flush_paragraph()
            close_list()
            level = len(heading.group(1))
            title = heading.group(2).strip()
            ident = anchor(title, used)
            if level == 2:
                toc.append((ident, title))
            output.append(f'<h{level} id="{ident}">{inline(title)}</h{level}>')
        elif bullet:
            flush_paragraph()
            if not in_list:
                output.append("<ul class=\"log-list\">")
                in_list = True
            output.append(f"<li>{inline(bullet.group(1))}</li>")
        elif not line.strip():
            flush_paragraph()
            close_list()
        elif in_list and (raw.startswith("  ") or raw.startswith("\t")):
            output[-1] = output[-1][:-5] + " " + inline(line.strip()) + "</li>"
        else:
            close_list()
            paragraph.append(line)

    flush_paragraph()
    close_list()
    return "\n".join(output), toc


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", type=Path, default=SOURCE)
    parser.add_argument("--output", type=Path, default=OUTPUT)
    parser.add_argument("--title", default="전체 실험 진행 기록")
    parser.add_argument(
        "--description",
        default="2026년 8월 23일부터 현재까지 수행한 전략 구현, 검증, 오류 수정, 의사결정의 시간순 기록입니다.",
    )
    args = parser.parse_args()
    body, toc = render_markdown(args.source.read_text(encoding="utf-8"))
    toc_html = "".join(f'<a href="#{ident}">{inline(title)}</a>' for ident, title in toc)
    document = f"""<!doctype html>
<html lang="ko"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{inline(args.title)}</title>{FONTS}<style>{CSS}
.log-list{{padding-left:1.35rem}} .log-list li{{margin:.5rem 0;line-height:1.72}}
.toc-scroll{{max-height:320px;overflow:auto}} main>h2{{scroll-margin-top:20px}}
</style></head><body><div class="page"><nav class="toc toc-scroll">
<a href="#progress-log">처음으로</a>{toc_html}</nav><main>
<span class="eyebrow">Research · Full Progress Log</span>
<h1>{inline(args.title)}</h1>
<p class="dek">{inline(args.description)}</p>
{body}
<footer>연구용 자료입니다. 투자 조언이 아닙니다. 원문: progress.md</footer>
</main></div></body></html>"""
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(document, encoding="utf-8")
    print(f"wrote {args.output} ({args.output.stat().st_size:,} bytes, {len(toc)} sections)")


if __name__ == "__main__":
    main()
