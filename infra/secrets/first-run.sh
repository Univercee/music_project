#!/bin/sh
# What an installation needs once, after its first start, done by the deployment itself
# (infra/deploy/release.sh, after `up`), so that nobody has to remember it:
#
#   error-reports   GlitchTip: an account, the projects, and the two addresses errors go
#                   to (APP_ERROR_REPORTING_DSN, APP_FRONTEND_ERROR_REPORTING_DSN), written
#                   into .env; the backend and the frontend start again with them
#   db-reader       the read-only account of the database Adminer is opened with
#                   (rotate.sh db-reader), its password written into .env
#
#   sh infra/secrets/first-run.sh            all of it
#   sh infra/secrets/first-run.sh db-reader  one of it
#
# Each is done only when it has not been: a value already in .env is left alone, so a
# deployment runs this every time and it does nothing after the first. Each says what
# it did in one line; a step that cannot be done is a warning, not a failed deployment.
set -eu
NAME="first run"
here="$(dirname "$0")"
# shellcheck source=infra/secrets/common.sh
. "$here/common.sh"

say() { echo "$1  first run: $2"; }

error_reports() {
    if ! present glitchtip; then
        say skip "error reports: GlitchTip is not part of this installation"
        return 0
    fi
    if [ -n "$(setting APP_ERROR_REPORTING_DSN)" ] && [ -n "$(setting APP_FRONTEND_ERROR_REPORTING_DSN)" ]; then
        say ok "error reports: the addresses are in $ENV_FILE"
        return 0
    fi
    email="$(setting GLITCHTIP_ADMIN_EMAIL)"
    email="${email:-$(setting TLS_EMAIL)}"
    if [ -z "$email" ]; then
        say warn "error reports: set GLITCHTIP_ADMIN_EMAIL (the account to sign in to GlitchTip with) and deploy again"
        return 0
    fi
    # The account's password is made here and kept in .env, as the others are.
    if [ -z "$(setting GLITCHTIP_ADMIN_PASSWORD)" ]; then
        write_setting GLITCHTIP_ADMIN_PASSWORD "$(new_secret 40)"
    fi
    # Named for `exec -e NAME`: the values go through the environment, not the command line.
    GLITCHTIP_ADMIN_EMAIL="$email"
    GLITCHTIP_ADMIN_PASSWORD="$(setting GLITCHTIP_ADMIN_PASSWORD)"
    export GLITCHTIP_ADMIN_EMAIL GLITCHTIP_ADMIN_PASSWORD
    if ! said="$(docker compose exec -T -e GLITCHTIP_ADMIN_EMAIL -e GLITCHTIP_ADMIN_PASSWORD \
        glitchtip ./manage.py shell < infra/monitoring/glitchtip/bootstrap.py 2>&1)"; then
        echo "$said" | tail -n 5 >&2
        say warn "error reports: GlitchTip was not set up (docs/monitoring.md, \"GlitchTip\")"
        return 0
    fi
    backend="$(echo "$said" | sed -n 's/^APP_ERROR_REPORTING_DSN=//p' | tail -n 1)"
    browser="$(echo "$said" | sed -n 's/^APP_FRONTEND_ERROR_REPORTING_DSN=//p' | tail -n 1)"
    if [ -z "$backend" ] || [ -z "$browser" ]; then
        say warn "error reports: GlitchTip did not give the two addresses"
        return 0
    fi
    write_setting APP_ERROR_REPORTING_DSN "$backend"
    write_setting APP_FRONTEND_ERROR_REPORTING_DSN "$browser"
    restart backend frontend
    say ok "error reports: GlitchTip is set up (sign in as $email), the addresses are in $ENV_FILE"
}

db_reader() {
    if ! present adminer; then
        say skip "database reader: Adminer is not part of this installation"
        return 0
    fi
    if [ -n "$(setting DB_READER_PASSWORD)" ]; then
        say ok "database reader: easymusic_reader is there"
        return 0
    fi
    if ! said="$(sh "$here/rotate.sh" db-reader 2>&1)"; then
        echo "$said" | tail -n 5 >&2
        say warn "database reader: not made (sh infra/secrets/rotate.sh db-reader)"
        return 0
    fi
    say ok "database reader: easymusic_reader made, its password is DB_READER_PASSWORD in $ENV_FILE"
}

case "${1:-all}" in
    error-reports) error_reports ;;
    db-reader) db_reader ;;
    all)
        error_reports
        db_reader
        ;;
    *) die "what to do? error-reports, db-reader or all" ;;
esac
