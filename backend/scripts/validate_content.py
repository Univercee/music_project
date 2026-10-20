"""Validate the content directory. Exit code 1 on any problem.

python -m scripts.validate_content                    # check every course of the release
python -m scripts.validate_content --update-manifest  # accept new ids into the locks
python -m scripts.validate_content --content-dir content/courses/ear-training  # one course
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.content.repository import ContentError, FsContentRepository, course_directories
from app.content.validation import build_manifest, check_manifest, validate_bundle
from app.core.config import get_settings

MANIFEST = "manifest.lock.json"


def check_course(root: Path, update_manifest: bool) -> tuple[list[str], str]:
    """The problems of one course directory, and a line describing it when it is fine."""
    try:
        bundle = FsContentRepository(root).load()
    except ContentError as exc:
        return [f"{root.name}: {exc}"], ""

    problems = validate_bundle(bundle)
    manifest = build_manifest(bundle)
    lock_path = root / MANIFEST
    locked = json.loads(lock_path.read_text(encoding="utf-8")) if lock_path.exists() else {}
    manifest_problems = check_manifest(manifest, locked)

    if update_manifest:
        removed = [p for p in manifest_problems if "manifest.lock.json" not in p]
        if removed:
            problems.extend(removed)
        elif manifest != locked:
            lock_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            print(f"updated {lock_path}")
    else:
        problems.extend(manifest_problems)

    summary = (
        f"{bundle.course.id}: version {bundle.version}, {len(bundle.topics)} topic(s), "
        f"{len(bundle.lessons)} lesson(s), locales {', '.join(bundle.course.locales)}"
    )
    return problems, summary


def main() -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--content-dir", type=Path, help="one course; default: all of them")
    parser.add_argument("--update-manifest", action="store_true")
    args = parser.parse_args()
    roots = (
        [args.content_dir] if args.content_dir else course_directories(get_settings().content_dir)
    )

    failed = 0
    summaries = []
    for root in roots:
        problems, summary = check_course(root, args.update_manifest)
        for problem in problems:
            print(f"ERROR {problem}", file=sys.stderr)
        failed += len(problems)
        if not problems:
            summaries.append(summary)
    if failed:
        print(f"\n{failed} problem(s) found", file=sys.stderr)
        return 1
    for summary in summaries:
        print(f"content OK: {summary}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
