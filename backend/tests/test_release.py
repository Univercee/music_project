"""One version everywhere: what CHANGELOG.md says was released last is what the
backend reports, what its API schema carries and what every package declares."""

from __future__ import annotations

import json
import re
import tomllib
from pathlib import Path

from app.main import RELEASE

ROOT = Path(__file__).resolve().parents[2]


def test_the_release_is_a_semantic_version() -> None:
    assert re.fullmatch(r"\d+\.\d+\.\d+", RELEASE)


def test_the_changelog_starts_with_the_release() -> None:
    changelog = (ROOT / "CHANGELOG.md").read_text("utf-8")
    newest = re.search(r"^## \[(\d+\.\d+\.\d+)\]", changelog, re.MULTILINE)
    assert newest and newest.group(1) == RELEASE


def test_every_package_declares_the_release() -> None:
    project = tomllib.loads((ROOT / "backend" / "pyproject.toml").read_text("utf-8"))
    assert project["project"]["version"] == RELEASE
    lock = tomllib.loads((ROOT / "backend" / "uv.lock").read_text("utf-8"))
    own = next(p for p in lock["package"] if p["name"] == project["project"]["name"])
    assert own["version"] == RELEASE
    for package in ("package.json", "frontend/package.json", "frontend/ui/package.json"):
        assert json.loads((ROOT / package).read_text("utf-8"))["version"] == RELEASE, package
    schema = json.loads((ROOT / "backend" / "openapi.json").read_text("utf-8"))
    assert schema["info"]["version"] == RELEASE
