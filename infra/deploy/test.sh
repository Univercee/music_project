#!/bin/sh
# A deployment end to end, on this machine (docs/deployment.md): a clone of the
# repository stands for the server's working copy, and the server's shell is a local
# one (infra/deploy/test-ssh.sh). Everything else is what a real deployment does: the
# commit checked out there, the images built here with the settings read from there,
# sent, loaded, started, and the installation asked whether it is ready.
#
#   sh infra/deploy/test.sh        from the root of the repository, at a commit
#
# The installation is the stack of the end-to-end tests (.env.e2e) under a name and on
# ports of its own (http://localhost:8092), so it disturbs no other stack on the
# machine; it is removed at the end. Needs Docker and git.
set -eu
cd "$(dirname "$0")/../.."

check() {
    if [ "$2" = "$3" ]; then
        echo "ok    $1"
    else
        echo "FAIL  $1: expected '$3', got '$2'"
        exit 1
    fi
}
fails() {
    if eval "$2" > /dev/null 2>&1; then
        echo "FAIL  $1"
        exit 1
    fi
    echo "ok    $1"
}

sha="$(git rev-parse HEAD)"
work="$(mktemp -d)"
server="$work/server"
trap '(cd "$server" 2> /dev/null && docker compose down --volumes --remove-orphans > /dev/null 2>&1); rm -rf "$work"' EXIT
git -c advice.detachedHead=false clone --quiet --no-local . "$server"
# The server's settings: those of the end-to-end stack, and the files that make it.
{
    cat .env.e2e
    echo "COMPOSE_FILE=docker-compose.prod.yml:docker-compose.e2e.yml"
    echo "COMPOSE_PROJECT_NAME=fml-deploy-test"
    echo "GATEWAY_PORT=8092"
    echo "FML_PUBLIC_URL=http://localhost:8092"
    echo "E2E_MAIL_PORT=8028"
} > "$server/.env"
on_server() { (cd "$server" && sh -s -- "$@" < "$OLDPWD/infra/deploy/release.sh"); }

# --- what the server refuses
echo "# a change of its own" >> "$server/README.md"
fails "a working copy changed by hand is not overwritten" "on_server prepare $sha"
git -C "$server" checkout --quiet -- README.md
grep -v '^COMPOSE_FILE=' "$server/.env" > "$work/no-files.env"
fails "an installation that does not say which files make it is not started" \
    "(cd '$server' && COMPOSE_ENV_FILES='$work/no-files.env' sh -s -- up < infra/deploy/release.sh)"
check "only what is no secret leaves the server" \
    "$(on_server settings | cut -d= -f1 | tr '\n' ' ')" \
    "COMPOSE_FILE COMPOSE_PROJECT_NAME FML_APP_NAME FML_FRONTEND_ERROR_REPORTING_DSN FML_PUBLIC_URL "

# --- a deployment
DEPLOY_SSH="sh $PWD/infra/deploy/test-ssh.sh" DEPLOY_TARGET=server DEPLOY_PATH="$server" \
    sh infra/deploy/ship.sh
check "the server's working copy is at the commit" "$(git -C "$server" rev-parse HEAD)" "$sha"
check "the release runs from there" \
    "$(docker inspect --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' fml-deploy-test-gateway-1 | sed 's|.*[/\]||')" \
    "server"
check "every service of it is up" \
    "$(cd "$server" && docker compose ps --format '{{.Service}} {{.State}}' | grep -vc ' running$')" "0"
check "and the interface is the build of the commit" \
    "$(MSYS_NO_PATHCONV=1 docker exec fml-deploy-test-frontend-1 grep -rl "$sha" /usr/share/nginx/html | grep -c .)" "1"

echo "all deployment checks passed"
