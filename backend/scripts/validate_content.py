"""Validate the content directory. Exit code 1 on any problem.

python -m scripts.validate_content                    # check
python -m scripts.validate_content --update-manifest  # accept new ids into the lock
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from app.content.repository import ContentError, FsContentRepository
from app.content.validation import build_manifest, check_manifest, validate_bundle
from app.core.config import get_settings

MANIFEST = "manifest.lock.json"


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--content-dir", type=Path, default=get_settings().content_dir)
    parser.add_argument("--update-manifest", action="store_true")
    args = parser.parse_args()
    root: Path = args.content_dir

    try:
        bundle = FsContentRepository(root).load()
    except ContentError as exc:
        print(f"ERROR {exc}", file=sys.stderr)
        return 1

    problems = validate_bundle(bundle)
    manifest = build_manifest(bundle)
    lock_path = root / MANIFEST
    locked = json.loads(lock_path.read_text(encoding="utf-8")) if lock_path.exists() else {}
    manifest_problems = check_manifest(manifest, locked)

    if args.update_manifest:
        removed = [p for p in manifest_problems if "manifest.lock.json" not in p]
        if removed:
            problems.extend(removed)
        elif manifest != locked:
            lock_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
            print(f"updated {MANIFEST}")
    else:
        problems.extend(manifest_problems)

    for problem in problems:
        print(f"ERROR {problem}", file=sys.stderr)
    if problems:
        print(f"\n{len(problems)} problem(s) found", file=sys.stderr)
        return 1
    lessons = len(bundle.lessons)
    print(
        f"content OK: version {bundle.version}, {len(bundle.topics)} topic(s), "
        f"{lessons} lesson(s), locales {', '.join(bundle.course.locales)}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
