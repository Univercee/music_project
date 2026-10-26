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
    echo "COMPOSE_PROJECT_NAME=easymusic-deploy-test"
    echo "GATEWAY_PORT=8092"
    echo "APP_PUBLIC_URL=http://localhost:8092"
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
# Settings under the old prefix: the server says how to rename them, and the command does.
cp "$server/.env" "$work/new.env"
sed -e 's/^APP_NAME=/FML_APP_NAME=/' -e 's/^APP_/FML_/' "$work/new.env" > "$server/.env"
echo "# FML_LOG_LEVEL=DEBUG" >> "$server/.env"
check "an installation with the old names is not deployed, and is told what to run" \
    "$(on_server prepare "$sha" 2>&1 | grep -c 'rename-env.sh')" "1"
sh infra/deploy/rename-env.sh "$server/.env" > /dev/null
check "the command renames every setting, and comments too" \
    "$(grep -c 'FML_' "$server/.env")" "0"
check "and leaves the values as they were" \
    "$(grep -v '^# APP_LOG_LEVEL' "$server/.env" | cmp - "$work/new.env" && echo same)" "same"
check "the old file is kept" "$(grep -q '^FML_' "$server/.env.bak" && echo kept)" "kept"
printf 'APP_LOG_LEVEL=INFO\nFML_LOG_LEVEL=DEBUG\n' > "$work/both.env"
fails "a setting under both names is not renamed: which value is right is unknown" \
    "sh infra/deploy/rename-env.sh '$work/both.env'"
rm -f "$server/.env.bak"
on_server prepare "$sha" > /dev/null
check "renamed, it is deployed" "$(git -C "$server" rev-parse HEAD)" "$sha"
check "only what is no secret leaves the server" \
    "$(on_server settings | cut -d= -f1 | tr '\n' ' ')" \
    "COMPOSE_FILE COMPOSE_PROJECT_NAME APP_NAME APP_PUBLIC_URL "

# A file the server's settings name that the commit has not: said as that, before
# anything is built.
cp "$server/.env" "$work/kept.env"
sed -i 's/^COMPOSE_FILE=.*/&:docker-compose.not-in-this-commit.yml/' "$server/.env"
said="$(DEPLOY_SSH="sh $PWD/infra/deploy/test-ssh.sh" DEPLOY_TARGET=server DEPLOY_PATH="$server" \
    sh infra/deploy/ship.sh 2>&1 || true)"
check "a file of COMPOSE_FILE that the commit has not stops the deployment, said as that" \
    "$(echo "$said" | grep -c "COMPOSE_FILE names docker-compose.not-in-this-commit.yml, which")" "1"
cp "$work/kept.env" "$server/.env"

# --- a deployment
# Kept, to be read below; shown either way. A failed deployment fails the test.
if ! DEPLOY_SSH="sh $PWD/infra/deploy/test-ssh.sh" DEPLOY_TARGET=server DEPLOY_PATH="$server" \
    sh infra/deploy/ship.sh > "$work/shipped.log" 2>&1; then
    cat "$work/shipped.log"
    echo "FAIL  the deployment"
    exit 1
fi
cat "$work/shipped.log"
check "the server's working copy is at the commit" "$(git -C "$server" rev-parse HEAD)" "$sha"
check "the release runs from there" \
    "$(docker inspect --format '{{index .Config.Labels "com.docker.compose.project.working_dir"}}' easymusic-deploy-test-gateway-1 | sed 's|.*[/\]||')" \
    "server"
check "every service of it is up" \
    "$(cd "$server" && docker compose ps --format '{{.Service}} {{.State}}' | grep -vc ' running$')" "0"
check "and the interface is the build of the commit" \
    "$(MSYS_NO_PATHCONV=1 docker exec easymusic-deploy-test-frontend-1 grep -rl "$sha" /usr/share/nginx/html | grep -c .)" "1"

check "the first-run steps ran, and skipped what this installation has not" \
    "$(grep -c '^skip  first run:' "$work/shipped.log")" "2"

# --- what the page is told at start: a new address of error reports needs no new build
echo "APP_FRONTEND_ERROR_REPORTING_DSN=http://key@localhost:8092/2" >> "$server/.env"
(cd "$server" && COMPOSE_PATH_SEPARATOR=: docker compose up -d --no-build --no-deps --wait frontend > /dev/null 2>&1)
check "the page is told the browser's address of error reports, without a new build" \
    "$(curl -fsS http://localhost:8092/runtime-config.js | grep -c '"errorReportingDsn": "http://key@localhost:8092/2"')" "1"

# --- what the release depends on: checked after the deployment, a failure is red
checked="$(on_server check 2>&1)"
check "the deployment checked the backend's database and mail" \
    "$(echo "$checked" | grep -cE '^ok +(database|mail):')" "2"
check "what is not configured is skipped" "$(echo "$checked" | grep -c '^skip  telegram:')" "1"
echo "APP_SMTP_HOST=nowhere.invalid" >> "$server/.env"
# As release.sh runs Compose: the files of COMPOSE_FILE are separated by ":" everywhere.
if ! said="$(cd "$server" && COMPOSE_PATH_SEPARATOR=: docker compose up -d --no-build --wait backend 2>&1)"; then
    echo "FAIL  the backend did not start again with the new settings:"
    echo "$said"
    (cd "$server" && COMPOSE_PATH_SEPARATOR=: docker compose logs --no-color --tail 40 migrate backend)
    exit 1
fi
if checked="$(on_server check 2>&1)"; then
    echo "FAIL  a mail server that is not there passed the check"
    exit 1
fi
echo "ok    a mail server that is not there fails the deployment"
check "it says which check failed" \
    "$(echo "$checked" | grep -q '^FAIL  mail: .*nowhere.invalid' && echo said)" "said"
check "and says it again at the end, under the logs, where it is read" \
    "$(echo "$checked" | sed -n '/^--- what failed:/,$p' | grep -c '^FAIL  mail: .*nowhere.invalid')" "1"
check "and shows the logs of that service under it" \
    "$(echo "$checked" | grep -c '^--- the latest of backend:')" "1"

echo "all deployment checks passed"
