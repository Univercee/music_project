#!/bin/sh
# A deployment, from the machine that builds (the deploy job of CI, or a developer's
# computer): the server builds nothing, it is too small for that (docs/deployment.md).
#
#   DEPLOY_TARGET=deploy@example.com DEPLOY_PATH=music_project sh infra/deploy/ship.sh [SHA]
#
# 1. the server's working copy goes to the commit (SHA, by default the one checked out here);
# 2. the images of the installation are built here, with its settings read from the server;
# 3. they are sent over SSH and loaded there;
# 4. the server starts the release and waits for it to be healthy;
# 5. the installation is asked from outside whether it is ready;
# 6. and from inside whether what it depends on answers (release.sh check).
#
# DEPLOY_TARGET is anything `ssh` takes: user@host, or a Host of ~/.ssh/config.
# DEPLOY_SSH replaces the `ssh` command itself (infra/deploy/test.sh runs the server's
# half on the same machine).
set -eu
cd "$(dirname "$0")/../.."

: "${DEPLOY_TARGET:?set DEPLOY_TARGET to the server, as ssh takes it}"
DEPLOY_PATH="${DEPLOY_PATH:-music_project}"
DEPLOY_SSH="${DEPLOY_SSH:-ssh}"
# The settings of the build are the server's, not those of a .env lying here. The
# files in COMPOSE_FILE are separated as on the server, whatever this machine is.
build() {
    COMPOSE_ENV_FILES=infra/deploy/build.env COMPOSE_PATH_SEPARATOR=: docker compose "$@"
}
SHA="$(git rev-parse "${1:-HEAD}")"
# What is built is what is checked out here, so the two must be the same commit.
[ "$SHA" = "$(git rev-parse HEAD)" ] || {
    echo "ship: ERROR $SHA is not what is checked out here: 'git checkout $SHA' first" >&2
    exit 1
}

log() { echo "ship: $*"; }

# A command of release.sh, on the server, in the installation's directory. The script
# goes with the command: the server runs the one of this commit.
release() {
    # shellcheck disable=SC2029,SC2086 # the path and the arguments are this side's, on purpose
    $DEPLOY_SSH "$DEPLOY_TARGET" "cd $DEPLOY_PATH && sh -s -- $*" < infra/deploy/release.sh
}

log "deploying $(git rev-parse --short "$SHA") to $DEPLOY_TARGET:$DEPLOY_PATH"
release prepare "$SHA"

# What the build needs of the installation: its files, and the name the interface has
# built into it. Nothing secret comes back.
settings="$(release settings)"
value() { echo "$settings" | sed -n "s/^$1=//p"; }
COMPOSE_FILE="$(value COMPOSE_FILE)"
[ -n "$COMPOSE_FILE" ] || {
    echo "ship: ERROR the server's .env has no COMPOSE_FILE (docs/deployment.md)" >&2
    exit 1
}
# A file the server's settings name ahead of the release that brings it (or after the
# one that took it away): said as that, not as a failure of the build.
for file in $(echo "$COMPOSE_FILE" | tr ':' ' '); do
    [ -f "$file" ] && continue
    echo "ship: ERROR the server's COMPOSE_FILE names $file, which $(git rev-parse --short "$SHA") does not have:" \
        "deploy a commit that has it, or take it out of COMPOSE_FILE in the server's .env" >&2
    exit 1
done
# The name the files give the installation, unless its settings give another.
COMPOSE_PROJECT_NAME="$(value COMPOSE_PROJECT_NAME)"
COMPOSE_PROJECT_NAME="${COMPOSE_PROJECT_NAME:-easymusic-prod}"
APP_NAME="$(value APP_NAME)"
BUILD_ID="$SHA"
export COMPOSE_FILE COMPOSE_PROJECT_NAME APP_NAME BUILD_ID
# Unset, the files' own default applies, as it does on the server.
[ -n "$APP_NAME" ] || unset APP_NAME
PUBLIC_URL="$(value APP_PUBLIC_URL)"

# The files require settings the build does not use (passwords, addresses): any value
# will do for them here, and none of these leaves this machine.
# shellcheck disable=SC2016 # a literal "${", as the files spell it
required="$(for file in $(echo "$COMPOSE_FILE" | tr ':' ' '); do
    grep -o '\${[A-Z_]*:?' "$file" | sed 's/^\${//; s/:?$//'
done | sort -u)"
for name in $required; do
    eval "[ -n \"\${$name:-}\" ]" || export "$name=unused-by-the-build"
done

log "building with $COMPOSE_FILE"
build build --quiet

# The images built here: of the services that have a `build`, under their `image` or the
# name Compose gives them (project-service). Those of others (postgres, grafana, …) the
# server pulls itself. Read from the configuration as Compose writes it out: services
# two spaces in, their keys four, and the next section of the file at the margin.
images="$(build config | awk -v project="$COMPOSE_PROJECT_NAME" '
    /^services:$/ { inside = 1; next }
    /^[^ ]/ { inside = 0 }
    !inside { next }
    /^  [^ ][^:]*:$/ { service = substr($1, 1, length($1) - 1); order[++count] = service }
    /^    build:/ { built[service] = 1 }
    /^    image: / { image[service] = $2 }
    END {
        for (i = 1; i <= count; i++) {
            s = order[i]
            if (built[s]) printf " %s", (s in image ? image[s] : project "-" s)
        }
    }')"
[ -n "$images" ] || {
    echo "ship: ERROR no image was built" >&2
    exit 1
}
log "sending$images"
# shellcheck disable=SC2086 # one word per image, and DEPLOY_SSH may be several
docker save $images | gzip -1 | $DEPLOY_SSH "$DEPLOY_TARGET" 'gunzip | docker load' > /dev/null

release up

if [ -n "$PUBLIC_URL" ]; then
    tries=0
    # One line of why, at the end, not one per try.
    until said="$(curl -fsS -o /dev/null "$PUBLIC_URL/api/v1/readyz" 2>&1)"; do
        tries=$((tries + 1))
        if [ "$tries" -ge 20 ]; then
            echo "ship: ERROR $PUBLIC_URL/api/v1/readyz does not answer after a minute: $(echo "$said" | head -n 1)" >&2
            case "$said" in
                *"self-signed"* | *"SSL certificate"*)
                    echo "ship: the gateway is on a certificate of its own: the authority has not given one yet (docker compose logs certs)" >&2
                    ;;
            esac
            exit 1
        fi
        sleep 3
    done
    log "$PUBLIC_URL is ready"
fi
# Mail, S3, Telegram and the rest of what the release depends on: a failure is told
# here, with the logs of the service, not by the first person it fails for.
log "checking what the release depends on"
release check
log "done: $(git rev-parse --short "$SHA")"
