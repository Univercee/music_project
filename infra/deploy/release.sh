#!/bin/sh
# The server's half of a deployment (docs/deployment.md). Run in the installation's
# directory, a clone of the repository with its .env:
#
#   prepare SHA   put the working copy on that commit
#   settings      print what the build needs to know of the installation
#   up            start the release with the images already loaded, and wait for it
#
# infra/deploy/ship.sh sends this file over SSH each time (`sh -s -- COMMAND < release.sh`),
# so the server always runs the version of the commit being deployed, even the first time.
set -eu

# The installation's settings: .env, or the files named as Compose names them.
ENV_FILE="${COMPOSE_ENV_FILES:-.env}"
# The files in COMPOSE_FILE are separated by ":", as on Linux, wherever this runs.
export COMPOSE_PATH_SEPARATOR=:

log() { echo "release: $*"; }
die() {
    echo "release: ERROR $*" >&2
    exit 1
}

# The value a key has in the settings, as Compose reads it: the last assignment wins,
# and quotes around the value are not part of it.
setting() {
    [ -f "$ENV_FILE" ] || return 0
    grep -E "^[[:space:]]*$1=" "$ENV_FILE" | tail -n 1 | sed -E "s/^[^=]*=//; s/^\"(.*)\"$/\1/; s/^'(.*)'$/\1/"
}

prepare() {
    sha="$1"
    [ -n "$sha" ] || die "which commit? prepare SHA"
    # A change made by hand on the server would be lost without a word.
    if ! git diff --quiet HEAD --; then
        git status --short --untracked-files=no >&2
        die "the working copy has changes of its own: commit them, or 'git checkout -- .', and deploy again"
    fi
    git fetch --quiet origin
    git -c advice.detachedHead=false checkout --quiet --detach "$sha"
    log "the working copy is at $(git rev-parse --short HEAD)"
}

settings() {
    # Only what is no secret: it goes back to the machine that builds the images.
    for key in COMPOSE_FILE COMPOSE_PROJECT_NAME FML_APP_NAME FML_FRONTEND_ERROR_REPORTING_DSN FML_PUBLIC_URL; do
        echo "$key=$(setting "$key")"
    done
}

up() {
    [ -n "${COMPOSE_FILE:-$(setting COMPOSE_FILE)}" ] ||
        die "COMPOSE_FILE is not set in $ENV_FILE: which files make this installation? (docs/deployment.md)"
    # Nothing is built here: the images came with the deployment. One that did not is
    # an error, not a reason to build on the server.
    docker compose up --detach --no-build --remove-orphans --wait --wait-timeout "${DEPLOY_WAIT_SECONDS:-300}"
    # The images of the release before, now used by nothing. Only this installation's.
    project="$(setting COMPOSE_PROJECT_NAME)"
    docker image prune --force --filter "label=com.docker.compose.project=${project:-fml-prod}" > /dev/null
    log "running: $(docker compose ps --format '{{.Service}}' | sort -u | tr '\n' ' ')"
}

command="${1:-}"
[ $# -gt 0 ] && shift
case "$command" in
    prepare) prepare "${1:-}" ;;
    settings) settings ;;
    up) up ;;
    *) die "unknown command '$command': prepare SHA, settings or up" ;;
esac
