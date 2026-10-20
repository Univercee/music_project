#!/bin/sh
# infra/secrets/rotate.sh, end to end, in a stack of its own (docker-compose.secrets-test.yml):
# a password changed is changed in the database and in .env, the old one stops working
# and what reads it starts again with the new one; the key of the sessions changes and
# the sessions end; the read-only account reads and writes nothing; no value is printed.
#
#   sh infra/secrets/test.sh        from the root of the repository
#
# Needs Docker. Leaves nothing behind.
set -eu
cd "$(dirname "$0")/../.."
root="$PWD"
# Git Bash on Windows would rewrite the paths in the commands below.
export MSYS_NO_PATHCONV=1

check() {
    if [ "$2" = "$3" ]; then
        echo "ok    $1"
    else
        echo "FAIL  $1: expected '$3', got '$2'"
        exit 1
    fi
}

# The installation: a directory with its files and its .env, as on a server.
work="$(mktemp -d)"
cp docker-compose.secrets-test.yml "$work/"
cat > "$work/.env" << 'EOF'
COMPOSE_FILE=docker-compose.secrets-test.yml
POSTGRES_PASSWORD=the-old-password
APP_SECRET_KEY=the-old-key
EOF
cd "$work"
compose() { docker compose "$@"; }
rotate() { sh "$root/infra/secrets/rotate.sh" "$@"; }
trap 'cd "$work" && compose down --volumes --remove-orphans > /dev/null 2>&1; cd /; rm -rf "$work"' EXIT
compose up -d --wait --quiet-pull > /dev/null 2>&1
compose exec -T db psql -q -U easymusic -d easymusic -c \
    "CREATE TABLE refresh_tokens (id int PRIMARY KEY, revoked_at timestamptz); INSERT INTO refresh_tokens VALUES (1, NULL);" > /dev/null
# As the backend connects: over the network, with a password.
connects() { compose exec -T backend psql -tAc 'SELECT 1' 2> /dev/null || echo refused; }
check "the backend connects with the password it was started with" "$(connects)" "1"

# --- the database's password
said="$(rotate postgres)"
new="$(sed -n 's/^POSTGRES_PASSWORD=//p' .env)"
check "a new password is written to .env" "$([ -n "$new" ] && [ "$new" != the-old-password ] && echo new)" "new"
check "and nothing printed shows it" "$(echo "$said" | grep -c "$new" || true)" "0"
check "the old settings are kept beside them" "$(sed -n 's/^POSTGRES_PASSWORD=//p' .env.bak)" "the-old-password"
check "the backend started again, and connects with the new one" "$(connects)" "1"
check "the old one does not open the database any more" \
    "$(compose exec -T -e PGPASSWORD=the-old-password backend psql -tAc 'SELECT 1' 2> /dev/null || echo refused)" \
    "refused"
if [ "$(uname -s | cut -c 1-5)" != "MINGW" ]; then
    check "the settings are the owner's to read" "$(stat -c %a .env)" "600"
fi

# --- the key of the sessions
rotate secret-key > /dev/null
check "the key of the sessions is new" "$(grep -c '^APP_SECRET_KEY=the-old-key$' .env || true)" "0"
# shellcheck disable=SC2016 # expanded in the container, not here
check "the backend has it" \
    "$(compose exec -T backend sh -c 'test "$APP_SECRET_KEY" != the-old-key && echo new')" "new"
check "and every session ended" \
    "$(compose exec -T db psql -tA -U easymusic -d easymusic -c 'SELECT count(*) FROM refresh_tokens WHERE revoked_at IS NULL')" "0"

# --- the account that only reads
rotate db-reader > /dev/null
reader="$(sed -n 's/^DB_READER_PASSWORD=//p' .env)"
as_reader() { compose exec -T -e PGUSER=easymusic_reader -e PGPASSWORD="$reader" backend psql -tAc "$1" 2>&1; }
check "the reader reads" "$(as_reader 'SELECT count(*) FROM refresh_tokens')" "1"
check "and writes nothing" \
    "$(as_reader 'DELETE FROM refresh_tokens' | grep -c 'read-only transaction' || true)" "1"
rotate db-reader > /dev/null
check "asked again, it gets a new password, and the old one is no more" \
    "$(as_reader 'SELECT 1' | grep -c 'password authentication failed' || true)" "1"

# --- what is not part of the installation
if rotate grafana > /dev/null 2>&1; then
    echo "FAIL  Grafana's password was changed in an installation without Grafana"
    exit 1
fi
echo "ok    what the installation does not have is refused, not pretended"

echo "all secrets checks passed"
