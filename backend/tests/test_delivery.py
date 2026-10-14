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


def test_pushes_to_the_branch_of_the_repository_are_tested() -> None:
    assert re.search(r"push:\n\s+branches: \[master\]", WORKFLOW)
    assert "pull_request:" in WORKFLOW


def test_only_what_passed_every_check_is_deployed() -> None:
    deploy = jobs()["deploy"]
    needs = set(re.search(r"needs: \[([^\]]+)\]", deploy)[1].replace(" ", "").split(","))  # type: ignore[index]
    checks = set(jobs()) - {"deploy", "changes"}
    assert needs == checks, checks ^ needs
    condition = re.search(r"if: \$\{\{(.+)\}\}", deploy)[1]  # type: ignore[index]
    assert "!failure()" in condition and "!cancelled()" in condition
    assert "github.event_name == 'push'" in condition
    assert "github.ref == 'refs/heads/master'" in condition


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
        "FML_APP_NAME",
        "FML_FRONTEND_ERROR_REPORTING_DSN",
        "FML_PUBLIC_URL",
    ]
    assert not [key for key in keys if re.search(r"PASSWORD|SECRET|KEY|TOKEN", key)]


def test_the_server_never_builds() -> None:
    release = (DEPLOY / "release.sh").read_text("utf-8")
    assert "--no-build" in release
    assert "docker compose build" not in release


def test_the_example_settings_name_the_files_of_an_installation() -> None:
    example = (ROOT / ".env.example").read_text("utf-8")
    files = re.search(r"^#?COMPOSE_FILE=(\S+)$", example, re.MULTILINE)
    assert files, "COMPOSE_FILE is missing from .env.example"
    for name in files[1].split(":"):
        assert (ROOT / name).is_file(), name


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
