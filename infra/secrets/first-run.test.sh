#!/bin/sh
# infra/secrets/first-run.sh, without containers: a stand-in for `docker` answers as
# the installation would, and keeps what it was asked. Checked: the addresses of
# GlitchTip go into .env and what reads them starts again; nothing is done twice; a
# password never goes on a command line; what an installation does not have is
# skipped; what cannot be done is a warning, not a failure.
#
#   sh infra/secrets/first-run.test.sh        from the root of the repository
set -eu
cd "$(dirname "$0")/../.."
root="$PWD"

check() {
    if [ "$2" = "$3" ]; then
        echo "ok    $1"
    else
        echo "FAIL  $1: expected '$3', got '$2'"
        exit 1
    fi
}

work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
mkdir -p "$work/bin" "$work/server/infra/monitoring/glitchtip"
cp infra/monitoring/glitchtip/bootstrap.py "$work/server/infra/monitoring/glitchtip/"
asked="$work/asked"

# The stand-in: `compose config --services` from FAKE_SERVICES; GlitchTip's shell prints
# the two lines bootstrap.py prints; every call is written down, with what it was given.
cat > "$work/bin/docker" << 'EOF'
#!/bin/sh
echo "$*" >> "$ASKED"
case "$*" in
    "compose config --services") printf '%s\n' $FAKE_SERVICES ;;
    *"glitchtip ./manage.py shell"*)
        cat > /dev/null
        [ -n "${GLITCHTIP_ADMIN_EMAIL:-}" ] && [ -n "${GLITCHTIP_ADMIN_PASSWORD:-}" ] || exit 1
        echo "GlitchTip is set up. Sign in with $GLITCHTIP_ADMIN_EMAIL"
        echo "APP_ERROR_REPORTING_DSN=http://key1@glitchtip:8000/1"
        echo "APP_FRONTEND_ERROR_REPORTING_DSN=https://key2@easymusic.test/2"
        ;;
    *"exec -T db psql"*) cat > /dev/null ;;
    *) ;;
esac
EOF
chmod +x "$work/bin/docker"
export PATH="$work/bin:$PATH" ASKED="$asked"
first_run() { (cd "$work/server" && sh "$root/infra/secrets/first-run.sh" "$@"); }
setting() { sed -n "s/^$1=//p" "$work/server/.env" | tail -n 1; }

# --- an installation with GlitchTip and Adminer, on its first deployment
printf 'POSTGRES_USER=easymusic\nTLS_EMAIL=owner@easymusic.test\nAPP_ERROR_REPORTING_DSN=\n' > "$work/server/.env"
export FAKE_SERVICES="db backend frontend glitchtip adminer"
said="$(first_run)"
check "GlitchTip's address for the backend goes into .env" \
    "$(setting APP_ERROR_REPORTING_DSN)" "http://key1@glitchtip:8000/1"
check "and the browser's" "$(setting APP_FRONTEND_ERROR_REPORTING_DSN)" "https://key2@easymusic.test/2"
check "the account is TLS_EMAIL's when nothing else is said" \
    "$(echo "$said" | grep -c 'sign in as owner@easymusic.test')" "1"
check "its password is made and kept in .env" \
    "$(setting GLITCHTIP_ADMIN_PASSWORD | wc -c | tr -d ' ')" "41"
check "and never goes on a command line" \
    "$(grep -c "$(setting GLITCHTIP_ADMIN_PASSWORD)" "$asked" || true)" "0"
check "the backend and the frontend start again with the addresses" \
    "$(grep -c 'up --detach --no-build --no-deps --wait  *backend frontend' "$asked")" "1"
check "the reader of the database is made" "$(setting DB_READER_PASSWORD | wc -c | tr -d ' ')" "41"

# --- the next deployment: nothing to do
: > "$asked"
said="$(first_run)"
check "the next time GlitchTip is not asked again" "$(grep -c glitchtip "$asked" || true)" "0"
check "nor is the reader made again" "$(grep -c 'psql' "$asked" || true)" "0"
check "and it says both are there" "$(echo "$said" | grep -c '^ok  ')" "2"

# --- an installation without them, and one without an address for the account
printf 'POSTGRES_USER=easymusic\n' > "$work/server/.env"
export FAKE_SERVICES="db backend frontend"
check "what the installation does not have is skipped" "$(first_run | grep -c '^skip  ')" "2"
export FAKE_SERVICES="db backend frontend glitchtip"
said="$(first_run error-reports)"
check "without an address for GlitchTip's account it says what to set, and fails nothing" \
    "$(echo "$said" | grep -c '^warn  .*GLITCHTIP_ADMIN_EMAIL')" "1"
check "and writes no address" "$(setting APP_ERROR_REPORTING_DSN)" ""

echo "all first-run checks passed"
