"""The release script (bump.py), on a repository made up for each test: the six files that
hold the version, and a CHANGELOG with what is to be released.

    backend/.venv/Scripts/python.exe -m pytest .claude/skills/easymusic-release/scripts -q
"""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
import bump

HEAD = """# История изменений

Пока версия начинается с нуля, несовместимые изменения повышают вторую цифру (`0.x.0`),
исправления — третью.

"""
RELEASED = """## [0.23.0] — 2026-10-23

### Добавлено

- The tunnel.
"""


def repository(tmp_path: Path, unreleased: str | None, version: str = "0.23.0") -> Path:
    files = {
        "backend/pyproject.toml": f'[project]\nname = "easymusic-backend"\nversion = "{version}"\n',
        # Another package first: only easymusic-backend's version is the release's.
        "backend/uv.lock": (
            '[[package]]\nname = "alembic"\nversion = "1.14.0"\n\n'
            f'[[package]]\nname = "easymusic-backend"\nversion = "{version}"\n'
        ),
        "backend/app/main.py": f'"""The app."""\n\nRELEASE = "{version}"\n',
        # A dependency's own "version", deeper in: not the package's.
        "frontend/package.json": (
            f'{{\n  "name": "easymusic-frontend",\n  "version": "{version}",\n'
            '  "dependencies": {\n    "x": {\n      "version": "9.9.9"\n    }\n  }\n}\n'
        ),
        "frontend/ui/package.json": (
            f'{{\n  "name": "@easymusic/ui",\n  "version": "{version}"\n}}\n'
        ),
        "package.json": f'{{\n  "name": "easymusic",\n  "version": "{version}"\n}}\n',
        "CHANGELOG.md": HEAD + (unreleased or "") + RELEASED,
    }
    for name, text in files.items():
        path = tmp_path / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(text.encode("utf-8"))
    return tmp_path


def run(root: Path, *arguments: str) -> tuple[int, dict[str, object]]:
    done = subprocess.run(
        [
            sys.executable,
            str(Path(bump.__file__)),
            "--root",
            str(root),
            "--date",
            "2026-10-26",
            *arguments,
        ],
        capture_output=True,
        check=False,
    )
    return done.returncode, json.loads(done.stdout.decode("utf-8"))


def versions(root: Path) -> set[str]:
    found = set()
    for name, pattern in bump.FILES.items():
        match = pattern.search((root / name).read_bytes().decode("utf-8"))
        assert match, name
        found.add(match.group(2))
    return found


def test_something_new_raises_the_second_digit_everywhere(tmp_path: Path) -> None:
    root = repository(
        tmp_path, "## [Не выпущено]\n\n### Добавлено\n\n- Mail.\n\n### Исправлено\n\n- A bug.\n\n"
    )
    code, said = run(root)
    assert code == 0
    assert (said["old"], said["new"], said["kind"], said["commit_type"]) == (
        "0.23.0",
        "0.24.0",
        "minor",
        "feat",
    )
    assert versions(root) == {"0.24.0"}
    changelog = (root / "CHANGELOG.md").read_bytes().decode("utf-8")
    assert "## [0.24.0] — 2026-10-26\n\n### Добавлено\n\n- Mail." in changelog
    assert "Не выпущено" not in changelog and "## [0.23.0] — 2026-10-23" in changelog
    # Only the package's own version, not that of a dependency or of another package.
    assert '"version": "9.9.9"' in (root / "frontend/package.json").read_text("utf-8")
    assert 'name = "alembic"\nversion = "1.14.0"' in (root / "backend/uv.lock").read_text("utf-8")


def test_fixes_alone_raise_the_third(tmp_path: Path) -> None:
    root = repository(tmp_path, "## [Не выпущено]\n\n### Исправлено\n\n- A bug.\n\n")
    code, said = run(root)
    assert code == 0 and (said["new"], said["commit_type"]) == ("0.23.1", "fix")
    assert versions(root) == {"0.23.1"}


def test_a_change_alone_is_no_fix(tmp_path: Path) -> None:
    root = repository(tmp_path, "## [Не выпущено]\n\n### Изменено\n\n- Links in alerts.\n\n")
    assert run(root)[1]["new"] == "0.24.0"


def test_incompatible_raises_the_second_digit_before_one_and_is_feat_bang(tmp_path: Path) -> None:
    root = repository(tmp_path, "## [Не выпущено]\n\n### Несовместимо\n\n- Renamed.\n\n")
    code, said = run(root)
    assert code == 0 and (said["new"], said["kind"], said["commit_type"]) == (
        "0.24.0",
        "minor",
        "feat!",
    )


def test_incompatible_raises_the_first_from_one(tmp_path: Path) -> None:
    root = repository(tmp_path, "## [Не выпущено]\n\n### Несовместимо\n\n- Renamed.\n\n", "1.2.3")
    (root / "CHANGELOG.md").write_bytes(
        (root / "CHANGELOG.md").read_bytes().replace(b"[0.23.0]", b"[1.2.3]")
    )
    assert run(root)[1]["new"] == "2.0.0"


def test_a_dry_run_changes_nothing(tmp_path: Path) -> None:
    root = repository(tmp_path, "## [Не выпущено]\n\n### Добавлено\n\n- Mail.\n\n")
    before = (root / "CHANGELOG.md").read_bytes()
    code, said = run(root, "--dry-run")
    assert code == 0 and said["new"] == "0.24.0" and said["dry_run"] is True
    assert versions(root) == {"0.23.0"} and (root / "CHANGELOG.md").read_bytes() == before


def test_a_version_asked_for_is_the_one_given(tmp_path: Path) -> None:
    root = repository(tmp_path, "## [Не выпущено]\n\n### Исправлено\n\n- A bug.\n\n")
    code, said = run(root, "--version", "0.30.0")
    assert code == 0 and said["new"] == "0.30.0" and versions(root) == {"0.30.0"}


@pytest.mark.parametrize("asked", ["0.22.9", "0.23.0", "latest"])
def test_a_version_that_is_not_after_the_last_is_refused(tmp_path: Path, asked: str) -> None:
    root = repository(tmp_path, "## [Не выпущено]\n\n### Исправлено\n\n- A bug.\n\n")
    code, said = run(root, "--version", asked)
    assert code == 1 and "error" in said and versions(root) == {"0.23.0"}


def test_nothing_unreleased_is_nothing_to_release(tmp_path: Path) -> None:
    root = repository(tmp_path, None)
    code, said = run(root)
    assert code == 1 and "Не выпущено" in str(said["error"])
    assert versions(root) == {"0.23.0"}


def test_files_that_disagree_are_said_and_left_alone(tmp_path: Path) -> None:
    root = repository(tmp_path, "## [Не выпущено]\n\n### Добавлено\n\n- Mail.\n\n")
    main = root / "backend/app/main.py"
    main.write_bytes(main.read_bytes().replace(b"0.23.0", b"0.22.0"))
    before = (root / "CHANGELOG.md").read_bytes()
    code, said = run(root)
    assert code == 1 and "backend/app/main.py says 0.22.0" in str(said["error"])
    assert (root / "CHANGELOG.md").read_bytes() == before
    assert (root / "package.json").read_text("utf-8").count("0.23.0") == 1


def test_line_endings_stay_lf(tmp_path: Path) -> None:
    root = repository(tmp_path, "## [Не выпущено]\n\n### Добавлено\n\n- Mail.\n\n")
    run(root)
    for name in [*bump.FILES, "CHANGELOG.md"]:
        assert b"\r\n" not in (root / name).read_bytes(), name
