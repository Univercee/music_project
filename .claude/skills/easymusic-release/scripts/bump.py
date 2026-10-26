"""Prepare an EasyMusic release: the next version, the dated CHANGELOG heading, and the
version everywhere it is written. Nothing is committed: that, the generated files and
the tag are the skill's steps after this one (SKILL.md).

    python bump.py [--root REPO] [--version X.Y.Z] [--date YYYY-MM-DD] [--dry-run]

The number follows the rule at the top of CHANGELOG.md. While the version is 0.x,
anything new, changed, removed or incompatible raises the second digit and fixes alone
raise the third; from 1.0, incompatible raises the first. --version overrides it.

Prints one JSON object: old, new, kind (major|minor|patch), commit_type (feat!|feat|fix),
the date, and the files changed. Exits 1 with a reason when something is off (no
unreleased section, files that disagree about the current version), changing nothing.
"""

from __future__ import annotations

import argparse
import datetime
import json
import re
import sys
from pathlib import Path

UNRELEASED = "## [Не выпущено]"
RELEASED = re.compile(r"^## \[(\d+)\.(\d+)\.(\d+)\] — \d{4}-\d{2}-\d{2}$", re.M)
SECTION = re.compile(r"^### (\S+)", re.M)

# Where the version is written, and how to find it there: the first match in each file.
FILES: dict[str, re.Pattern[str]] = {
    "backend/pyproject.toml": re.compile(r'^(version = ")([^"]+)(")', re.M),
    "backend/uv.lock": re.compile(r'(name = "easymusic-backend"\nversion = ")([^"]+)(")'),
    "backend/app/main.py": re.compile(r'^(RELEASE = ")([^"]+)(")', re.M),
    "frontend/package.json": re.compile(r'^(  "version": ")([^"]+)(")', re.M),
    "frontend/ui/package.json": re.compile(r'^(  "version": ")([^"]+)(")', re.M),
    "package.json": re.compile(r'^(  "version": ")([^"]+)(")', re.M),
}


class Refusal(Exception):
    """Why the release cannot be prepared as it stands."""


def unreleased(changelog: str) -> str:
    """The text of the unreleased section, from its heading to the next release."""
    if UNRELEASED not in changelog:
        raise Refusal(f"CHANGELOG.md has no '{UNRELEASED}' section: nothing to release")
    body = changelog.split(UNRELEASED, 1)[1]
    following = RELEASED.search(body)
    body = body[: following.start()] if following else body
    if not body.strip():
        raise Refusal(f"the '{UNRELEASED}' section of CHANGELOG.md is empty")
    return body


def kind_of(body: str, major: int) -> str:
    """major, minor or patch, from the subsections of the unreleased text."""
    sections = {name.lower() for name in SECTION.findall(body)}
    if not sections:
        raise Refusal("the unreleased section has no '### ...' subsections to judge it by")
    incompatible = "несовместимо" in sections
    if incompatible and major >= 1:
        return "major"
    if sections <= {"исправлено"}:
        return "patch"
    return "minor"


def next_version(current: tuple[int, int, int], kind: str) -> str:
    major, minor, patch = current
    if kind == "major":
        return f"{major + 1}.0.0"
    if kind == "minor":
        return f"{major}.{minor + 1}.0"
    return f"{major}.{minor}.{patch + 1}"


def prepare(root: Path, version: str | None, date: str, dry_run: bool) -> dict[str, object]:
    changelog_path = root / "CHANGELOG.md"
    changelog = changelog_path.read_bytes().decode("utf-8")
    body = unreleased(changelog)
    latest = RELEASED.search(changelog)
    if not latest:
        raise Refusal("CHANGELOG.md names no released version to count from")
    current = tuple(int(part) for part in latest.groups())
    old = ".".join(map(str, current))

    texts: dict[str, str] = {}
    for name, pattern in FILES.items():
        text = (root / name).read_bytes().decode("utf-8")
        found = pattern.search(text)
        if not found:
            raise Refusal(f"{name}: the version is not where it should be")
        if found.group(2) != old:
            raise Refusal(
                f"{name} says {found.group(2)}, CHANGELOG.md says {old}: make them agree first"
            )
        texts[name] = text

    incompatible = "несовместимо" in {n.lower() for n in SECTION.findall(body)}
    kind = kind_of(body, current[0])
    new = version or next_version(current, kind)  # type: ignore[arg-type]
    if not re.fullmatch(r"\d+\.\d+\.\d+", new):
        raise Refusal(f"'{new}' is not a version X.Y.Z")
    if tuple(int(p) for p in new.split(".")) <= current:
        raise Refusal(f"{new} is not after {old}")
    commit_type = "feat!" if incompatible else ("fix" if kind == "patch" else "feat")

    changed = ["CHANGELOG.md", *FILES]
    if not dry_run:
        heading = f"## [{new}] — {date}"
        changelog_path.write_bytes(changelog.replace(UNRELEASED, heading, 1).encode("utf-8"))
        for name, pattern in FILES.items():
            updated = pattern.sub(lambda m: m.group(1) + new + m.group(3), texts[name], count=1)
            (root / name).write_bytes(updated.encode("utf-8"))
    return {
        "old": old,
        "new": new,
        "kind": kind,
        "commit_type": commit_type,
        "date": date,
        "files": changed,
        "dry_run": dry_run,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument(
        "--root", type=Path, default=Path.cwd(), help="the repository (default: here)"
    )
    parser.add_argument("--version", help="the version to release, instead of the computed one")
    parser.add_argument(
        "--date", default=datetime.date.today().isoformat(), help="YYYY-MM-DD (default: today)"
    )
    parser.add_argument(
        "--dry-run", action="store_true", help="say what would change, change nothing"
    )
    arguments = parser.parse_args()
    # The console of Windows is not UTF-8 by default; the reasons are in Russian at times.
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    try:
        result = prepare(arguments.root, arguments.version, arguments.date, arguments.dry_run)
    except (Refusal, OSError) as reason:
        print(json.dumps({"error": str(reason)}, ensure_ascii=False))
        return 1
    print(json.dumps(result, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
