"""The way a commit reaches the server agrees with what the project promises.

A push to master is tested and, if everything passed, deployed (docs/deployment.md).
The scripts themselves are tried end to end by infra/deploy/test.sh in CI; what is
checked here is the workflow around them: that nothing untested is deployed, that a
deployment is never cut short, and that the server's settings stay on the server.
"""

from __future__ import annotations

import re
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
WORKFLOW = (ROOT / ".github" / "workflows" / "ci.yml").read_text("utf-8")
DEPLOY = ROOT / "infra" / "deploy"


def jobs() -> dict[str, str]:
    """Each job of the workflow and the text of it."""
    body = WORKFLOW.split("\njobs:\n", 1)[1]
    starts = list(re.finditer(r"^  ([a-z][a-z0-9-]*):$", body, re.MULTILINE))
    ends = [match.start() for match in starts[1:]] + [len(body)]
    return {match[1]: body[match.start() : end] for match, end in zip(starts, ends, strict=True)}


def condition_of(job: str) -> str:
    """The `if` of a job, on one line, without the `${{ }}` around it."""
    found = re.search(r"\n    if: (?:>-\n)?(.+?)\n    [a-z-]+:", job, re.DOTALL)
    assert found, "the job has no condition"
    text = " ".join(found[1].split())
    return text.removeprefix("${{").removesuffix("}}").strip()


def inputs() -> dict[str, str]:
    """The choices of a run by hand, and the type of each."""
    block = WORKFLOW.split("workflow_dispatch:\n    inputs:\n", 1)[1].split("\n\n", 1)[0]
    return dict(
        re.findall(r"^      ([a-z0-9-]+):\n(?:        .*\n)*?        type: (\w+)", block, re.M)
    )


def test_pushes_to_the_branch_of_the_repository_are_tested() -> None:
    assert re.search(r"push:\n\s+branches: \[master\]", WORKFLOW)
    assert "pull_request:" in WORKFLOW


def test_only_what_passed_every_check_is_deployed() -> None:
    deploy = jobs()["deploy"]
    needs = set(re.search(r"needs: \[([^\]]+)\]", deploy)[1].replace(" ", "").split(","))  # type: ignore[index]
    checks = set(jobs()) - {"deploy", "changes"}
    assert needs == checks, checks ^ needs
    condition = condition_of(deploy)
    assert "!failure()" in condition and "!cancelled()" in condition
    assert "github.ref == 'refs/heads/master'" in condition
    # A push, or a run by hand that asks for it; never a pull request.
    assert "github.event_name == 'push'" in condition
    assert "(github.event_name == 'workflow_dispatch' && inputs.deploy)" in condition
    assert "pull_request" not in condition


def test_a_deployment_is_never_cut_short_by_the_next_push() -> None:
    top = WORKFLOW.split("\njobs:\n", 1)[0]
    assert "cancel-in-progress: ${{ github.event_name == 'pull_request' }}" in top
    deploy = jobs()["deploy"]
    assert re.search(
        r"concurrency:\n\s+group: deploy-production\n\s+cancel-in-progress: false", deploy
    )


def test_the_deployment_uses_its_environment_and_a_pinned_server_key() -> None:
    deploy = jobs()["deploy"]
    assert "environment: production" in deploy
    assert "secrets.DEPLOY_SSH_KEY" in deploy and "secrets.DEPLOY_KNOWN_HOSTS" in deploy
    assert "StrictHostKeyChecking yes" in deploy
    assert "StrictHostKeyChecking no" not in WORKFLOW
    # No other job is given anything of the server.
    for name, job in jobs().items():
        if name != "deploy":
            assert "DEPLOY_" not in job, name


def test_checks_left_out_are_only_those_of_parts_that_did_not_change() -> None:
    for name in ("tls", "backup"):
        job = jobs()[name]
        assert "needs: changes" in job and f"needs.changes.outputs.{name} == 'true'" in job
    # A change of the workflow itself, or of an unknown history, runs everything.
    assert r"\(everything\)|\.github/" in jobs()["changes"]


def test_the_scripts_of_the_deployment_are_checked_and_tried() -> None:
    scripts = sorted(path.name for path in DEPLOY.glob("*.sh"))
    linted = jobs()["monitoring"]
    assert all(f"/mnt/{name}" in linted for name in scripts), scripts
    assert "sh infra/deploy/test.sh" in jobs()["e2e"]


def test_nothing_secret_leaves_the_server() -> None:
    release = (DEPLOY / "release.sh").read_text("utf-8")
    keys = re.search(r"for key in ([A-Z_ ]+); do", release)[1].split()  # type: ignore[index]
    assert keys == [
        "COMPOSE_FILE",
        "COMPOSE_PROJECT_NAME",
        "APP_NAME",
        "APP_PUBLIC_URL",
    ]
    assert not [key for key in keys if re.search(r"PASSWORD|SECRET|KEY|TOKEN", key)]


def test_the_server_never_builds() -> None:
    release = (DEPLOY / "release.sh").read_text("utf-8")
    assert "--no-build" in release
    assert "docker compose build" not in release


def _settings(path: Path) -> dict[str, str]:
    """The settings an example file sets (not those commented out), with their values."""
    found = re.findall(r"^([A-Z][A-Z0-9_]*)=(\S*)", path.read_text("utf-8"), re.MULTILINE)
    return dict(found)


def test_the_example_settings_name_the_files_of_an_installation() -> None:
    example = (ROOT / ".env.production.example").read_text("utf-8")
    files = re.search(r"^#?COMPOSE_FILE=(\S+)$", example, re.MULTILINE)
    assert files, "COMPOSE_FILE is missing from .env.production.example"
    for name in files[1].split(":"):
        assert (ROOT / name).is_file(), name


def test_the_development_example_sets_only_what_the_development_stack_reads() -> None:
    # A setting the stack does not read is one somebody changes and nothing happens.
    stack = (ROOT / "docker-compose.yml").read_text("utf-8")
    read = set(re.findall(r"\$\{([A-Z][A-Z0-9_]*)", stack))
    settings = _settings(ROOT / ".env.example")
    assert settings
    assert sorted(set(settings) - read) == []
    # Compose on Windows splits COMPOSE_FILE at ";": a server's list would break it.
    assert "COMPOSE_FILE" not in settings


def test_a_server_copied_from_the_example_does_not_start_with_its_placeholder_keys() -> None:
    from app.core.config import Settings

    settings = _settings(ROOT / ".env.production.example")
    assert settings["APP_ENVIRONMENT"] == "production"
    real = {"secret_key": "a-real-secret", "second_factor_key": "a-real-key"}
    for key in ("APP_SECRET_KEY", "APP_SECOND_FACTOR_KEY"):
        field = key.removeprefix("APP_").lower()
        try:
            Settings(
                _env_file=None,
                environment="production",
                smtp_host="mail",
                **{**real, field: settings[key]},
            )
        except ValueError as refused:
            assert key in str(refused)
        else:
            raise AssertionError(f"production accepts the {key} of .env.production.example")


def test_what_the_images_run_at_start_is_executable_in_the_repository() -> None:
    # nginx runs a file of /docker-entrypoint.d only if it may be executed, and says so
    # in one line of its log: on a Linux server the mode is the one git keeps.
    mounted = {
        source
        for compose in ROOT.glob("docker-compose*.yml")
        for source in re.findall(r"- \./(\S+?):/docker-entrypoint\.d/", compose.read_text("utf-8"))
    }
    assert mounted
    listed = subprocess.run(
        ["git", "ls-files", "-s", *sorted(mounted)],
        cwd=ROOT,
        capture_output=True,
        text=True,
        check=True,
    ).stdout.splitlines()
    modes = {line.split("\t")[1]: line.split()[0] for line in listed}
    assert modes == dict.fromkeys(sorted(mounted), "100755"), modes


def test_a_run_by_hand_can_leave_out_any_check_and_deploys_only_when_asked() -> None:
    checks = sorted(set(jobs()) - {"deploy", "changes"})
    assert inputs() == dict.fromkeys([*checks, "deploy"], "boolean"), inputs()
    for name in checks:
        assert f"(github.event_name != 'workflow_dispatch' || inputs.{name})" in condition_of(
            jobs()[name]
        ), name
    # Unticked, nothing reaches the server by mistake.
    deploy = re.search(r"\n      deploy:\n((?:        .*\n)+)", WORKFLOW)
    assert deploy and "default: false" in deploy[1]


def test_a_check_left_out_does_not_stop_those_after_it() -> None:
    # A job waiting for one that was not run is skipped too, unless it says otherwise.
    for name in ("e2e", "e2e-hosts"):
        condition = condition_of(jobs()[name])
        assert condition.startswith("!failure() && !cancelled()"), name


# The old abbreviation of the product, which the names no longer use (docs/operations.md,
# "Переход с имён fml"). Only what tells how to leave it behind names it.
_OLD_NAME = re.compile(r"(?<![A-Za-z0-9+/])fml(?![a-z])", re.IGNORECASE)
_TELLS_OF_THE_OLD_NAME = {
    "CHANGELOG.md",
    "docs/operations.md",
    "infra/deploy/release.sh",
    "infra/deploy/rename-env.sh",
    "infra/deploy/test.sh",
    "backend/tests/test_delivery.py",
}


def test_nothing_is_named_after_the_old_abbreviation_any_more() -> None:
    files = subprocess.run(
        ["git", "ls-files"], cwd=ROOT, capture_output=True, text=True, check=True
    ).stdout.split()
    named = []
    for name in files:
        if name in _TELLS_OF_THE_OLD_NAME:
            continue
        try:
            text = (ROOT / name).read_text("utf-8")
        except (UnicodeDecodeError, FileNotFoundError):
            continue
        named += [f"{name}: {line.strip()}" for line in text.splitlines() if _OLD_NAME.search(line)]
    assert named == []


def test_a_deployment_ends_with_the_checks_of_what_the_release_depends_on() -> None:
    ship = (DEPLOY / "ship.sh").read_text("utf-8")
    assert ship.rstrip().splitlines()[-2:] == [
        "release check",
        'log "done: $(git rev-parse --short "$SHA")"',
    ]
    release = (DEPLOY / "release.sh").read_text("utf-8")
    assert "    check) check ;;" in release
    # Each service that can say so is asked, with the command its image has for that.
    for asked in (
        "ask backend python -m scripts.check",
        "ask mail /bin/sh /usr/local/lib/mail/entrypoint.sh check",
        "ask certs /bin/sh /usr/local/lib/tls/entrypoint.sh check",
        "ask backup /bin/sh /usr/local/lib/backup/entrypoint.sh check",
    ):
        assert asked in release
