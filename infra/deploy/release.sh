#!/bin/sh
# The server's half of a deployment (docs/deployment.md). Run in the installation's
# directory, a clone of the repository with its .env:
#
#   prepare SHA   put the working copy on that commit
#   settings      print what the build needs to know of the installation
#   up            start the release with the images already loaded, and wait for it
#   check         ask what the release depends on whether it answers (mail, S3, ...)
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
    # Settings under the old prefix are read by nothing any more: the release would start
    # without them, with defaults in their place.
    if [ -f "$ENV_FILE" ] && grep -Eq '^[[:space:]]*FML_' "$ENV_FILE"; then
        die "$ENV_FILE still names settings FML_...: rename them with 'sh infra/deploy/rename-env.sh $ENV_FILE' and deploy again"
    fi
}

settings() {
    # Only what is no secret: it goes back to the machine that builds the images.
    for key in COMPOSE_FILE COMPOSE_PROJECT_NAME APP_NAME APP_PUBLIC_URL; do
        echo "$key=$(setting "$key")"
    done
}

up() {
    [ -n "${COMPOSE_FILE:-$(setting COMPOSE_FILE)}" ] ||
        die "COMPOSE_FILE is not set in $ENV_FILE: which files make this installation? (docs/deployment.md)"
    # Nothing is built here: the images came with the deployment. One that did not is
    # an error, not a reason to build on the server.
    if ! docker compose up --detach --no-build --remove-orphans --wait --wait-timeout "${DEPLOY_WAIT_SECONDS:-300}"; then
        # What did not come up, and why, in the deployment's own log.
        docker compose ps --all --format '{{.Service}} {{.State}} {{.Health}}' | while read -r service state health; do
            case "$state $health" in
                "running healthy" | "running " | "exited ") continue ;;
            esac
            echo
            echo "--- $service is $state${health:+, $health}; the latest of it:"
            docker compose logs --no-color --tail "${DEPLOY_CHECK_LOG_LINES:-80}" "$service"
        done
        die "the release did not come up"
    fi
    # The images of the release before: the loaded ones took their names, and no
    # container uses them any more. Dangling images are used by nothing, whoever's.
    docker image prune --force > /dev/null
    wait_for_certificate
    # What an installation needs once after its first start (GlitchTip's addresses, the
    # read-only account of the database): done here, and nothing on the next deployments.
    sh infra/secrets/first-run.sh || log "the first-run steps did not all finish: see above"
    log "running: $(docker compose ps --format '{{.Service}}' | sort -u | tr '\n' ' ')"
}

# An installation that gets its certificate itself (docker-compose.tls.yml) starts on
# one of its own when it has none: its first start, or new volumes. The authority is
# asked as soon as the gateway answers; this waits for its answer, so that the release
# is asked from outside (ship.sh) over the real one.
wait_for_certificate() {
    case " $(docker compose config --services | tr '\n' ' ') " in *" certs "*) ;; *) return 0 ;; esac
    waited=0
    while docker compose exec -T certs test -f /etc/tls/live/.placeholder 2> /dev/null; do
        if [ "$waited" -ge "${DEPLOY_CERT_WAIT_SECONDS:-240}" ]; then
            log "still no certificate from the authority after ${waited}s (docker compose logs certs)"
            return 0
        fi
        [ "$waited" -eq 0 ] && log "waiting for the first certificate from the authority"
        sleep 5
        waited=$((waited + 5))
    done
    [ "$waited" -eq 0 ] || log "the certificate came after ${waited}s"
}

# What a copy of the server's disk would give away: warnings, not failures. The
# passwords of .env are for the owner to read; old settings left beside them are a
# second copy; a server that takes passwords over SSH is guessed at all day.
hygiene() {
    mode="$(stat -c %a "$ENV_FILE" 2> /dev/null || echo unknown)"
    case "$mode" in
        600 | 400) echo "ok    server: $ENV_FILE is the owner's to read" ;;
        unknown) ;;
        *) echo "warn  server: $ENV_FILE can be read by others ($mode): chmod 600 $ENV_FILE" ;;
    esac
    if [ -f "$ENV_FILE.bak" ]; then
        echo "warn  server: $ENV_FILE.bak keeps settings replaced before: remove it once they are not needed"
    fi
    if [ -r /etc/ssh/sshd_config ]; then
        if grep -rhiEq '^[[:space:]]*PasswordAuthentication[[:space:]]+no' /etc/ssh/sshd_config /etc/ssh/sshd_config.d 2> /dev/null; then
            echo "ok    server: SSH takes keys, not passwords"
        else
            echo "warn  server: SSH takes passwords: PasswordAuthentication no (docs/deployment.md)"
        fi
    fi
}

# Whether what the release depends on answers, now that it runs: each service that can
# say so is asked (only connections, nobody is sent anything), one line each. A failure
# fails the deployment, and the logs of the services that failed are shown under it.
check() {
    services=" $(docker compose config --services | tr '\n' ' ') "
    failed=""
    printed="$(mktemp)"
    # ask SERVICE [in CONTAINER] COMMAND...: the check of a service that is in the release,
    # run in its own container or in another one that can reach it.
    ask() {
        service="$1"
        container="$1"
        shift
        if [ "$1" = in ]; then
            container="$2"
            shift 2
        fi
        case "$services" in *" $service "*) ;; *) return 0 ;; esac
        case "$services" in *" $container "*) ;; *) return 0 ;; esac
        # The service's own lines are the result; "exec" failing is one too.
        if docker compose exec -T "$container" "$@" > "$printed" 2>&1; then
            cat "$printed"
        else
            if grep -q '^FAIL ' "$printed"; then
                cat "$printed"
            else
                echo "FAIL  $service: the check did not run: $(tail -n 1 "$printed")"
            fi
            failed="$failed $service"
        fi
    }
    hygiene
    ask backend python -m scripts.check
    ask mail /bin/sh /usr/local/lib/mail/entrypoint.sh check
    ask certs /bin/sh /usr/local/lib/tls/entrypoint.sh check
    ask backup /bin/sh /usr/local/lib/backup/entrypoint.sh check
    ask prometheus /bin/sh -c 'wget -qO- http://127.0.0.1:9090/-/ready > /dev/null && echo "ok    prometheus: ready"'
    ask alertmanager /bin/sh -c 'wget -qO- http://127.0.0.1:9093/-/ready > /dev/null && echo "ok    alertmanager: ready"'
    ask grafana /bin/sh -c 'wget -qO- http://127.0.0.1:3000/api/health > /dev/null && echo "ok    grafana: ready"'
    # Loki's image has no shell: Grafana, which reads it, asks.
    ask loki in grafana /bin/sh -c 'wget -qO- http://loki:3100/ready > /dev/null && echo "ok    loki: ready"'
    rm -f "$printed"
    [ -z "$failed" ] && return 0
    for service in $failed; do
        echo
        echo "--- the latest of $service:"
        docker compose logs --no-color --tail "${DEPLOY_CHECK_LOG_LINES:-80}" "$service"
    done
    die "the checks of$failed failed: the release runs, but not everything it needs answers"
}

command="${1:-}"
[ $# -gt 0 ] && shift
case "$command" in
    prepare) prepare "${1:-}" ;;
    settings) settings ;;
    up) up ;;
    check) check ;;
    *) die "unknown command '$command': prepare SHA, settings, up or check" ;;
esac
