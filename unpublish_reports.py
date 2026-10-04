"""Remove explicitly named reports from the public GitHub Pages repository."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from publish_report import load_manifest, render_index, git


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--public-repo", type=Path, required=True)
    parser.add_argument("slugs", nargs="+")
    args = parser.parse_args()
    repo = args.public_repo.resolve()
    requested = set(args.slugs)

    entries = load_manifest(repo)
    existing = {entry["slug"] for entry in entries}
    targets = requested & existing
    for slug in sorted(targets):
        path = repo / "reports" / f"{slug}.html"
        if path.is_file():
            path.unlink()
            print(f"[remove] {path}")

    remaining = [entry for entry in entries if entry["slug"] not in requested]
    (repo / "reports.json").write_text(
        json.dumps(remaining, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    (repo / "index.html").write_text(render_index(remaining), encoding="utf-8")

    git(repo, "add", "-A")
    if not git(repo, "status", "--porcelain").strip():
        print("[git] 변경 없음")
        return
    git(repo, "commit", "-m", "정리: Trading 백테스트 공개 보고서 제거")
    git(repo, "push", "origin", "main")
    print(f"[git] removed {len(targets)} reports")


if __name__ == "__main__":
    main()
