#!/bin/sh
# Replace a password or a key of the installation everywhere it is used, from the
# server, in the installation's directory (where its .env is):
#
#   sh infra/secrets/rotate.sh postgres          the application's database
#   sh infra/secrets/rotate.sh glitchtip-db      GlitchTip's database
#   sh infra/secrets/rotate.sh grafana           Grafana's admin
#   sh infra/secrets/rotate.sh secret-key        APP_SECRET_KEY: every session ends
#   sh infra/secrets/rotate.sh glitchtip-secret  GLITCHTIP_SECRET_KEY
#   sh infra/secrets/rotate.sh db-reader         the read-only account of the database (Adminer)
#   sh infra/secrets/rotate.sh all               all of the above but db-reader
#
# Each makes a new value, changes it in the service first (ALTER ROLE, Grafana's own
# command), then in .env (the old file is kept as .env.bak, both readable by the owner
# only), and starts again what reads it. No value is printed or passed in a command
# line: they go through standard input, and are read back from .env when needed.
# What cannot be changed from here (S3, Telegram, the mail, DKIM, TLS): docs/operations.md,
# "Смена секретов".
set -eu

# What both share: the settings, Compose, the databases (common.sh).
NAME=rotate
# shellcheck source=infra/secrets/common.sh
. "$(dirname "$0")/common.sh"

postgres() {
    user="$(setting POSTGRES_USER)"
    user="${user:-easymusic}"
    database="$(setting POSTGRES_DB)"
    database="${database:-easymusic}"
    password="$(new_secret)"
    printf 'ALTER ROLE "%s" PASSWORD '"'"'%s'"'"';\n' "$user" "$password" | sql db "$user" "$database"
    write_setting POSTGRES_PASSWORD "$password"
    log "POSTGRES_PASSWORD changed in the database and in $ENV_FILE"
    restart backend postgres-exporter backup
}

glitchtip_db() {
    present glitchtip-db || die "GlitchTip is not part of this installation"
    password="$(new_secret)"
    printf 'ALTER ROLE glitchtip PASSWORD '"'"'%s'"'"';\n' "$password" | sql glitchtip-db glitchtip glitchtip
    write_setting GLITCHTIP_DB_PASSWORD "$password"
    log "GLITCHTIP_DB_PASSWORD changed in its database and in $ENV_FILE"
    restart glitchtip glitchtip-worker glitchtip-migrate
}

grafana() {
    present grafana || die "Grafana is not part of this installation"
    password="$(new_secret)"
    printf '%s\n' "$password" | docker compose exec -T grafana grafana cli --homepath /usr/share/grafana \
        admin reset-admin-password --password-from-stdin > /dev/null
    write_setting GRAFANA_ADMIN_PASSWORD "$password"
    log "GRAFANA_ADMIN_PASSWORD changed in Grafana and in $ENV_FILE"
}

secret_key() {
    write_setting APP_SECRET_KEY "$(new_secret 64)"
    log "APP_SECRET_KEY changed in $ENV_FILE: every session ends, everybody signs in again"
    restart backend
    user="$(setting POSTGRES_USER)"
    database="$(setting POSTGRES_DB)"
    # The refresh tokens are kept as hashes and are not signed with the key: they end too.
    echo "UPDATE refresh_tokens SET revoked_at = now() WHERE revoked_at IS NULL;" |
        sql db "${user:-easymusic}" "${database:-easymusic}"
}

glitchtip_secret() {
    present glitchtip || die "GlitchTip is not part of this installation"
    write_setting GLITCHTIP_SECRET_KEY "$(new_secret 64)"
    log "GLITCHTIP_SECRET_KEY changed in $ENV_FILE: GlitchTip's sessions end"
    restart glitchtip glitchtip-worker
}

# The account Adminer is opened with: it reads every table and changes none. Made the
# first time, given a new password the next.
db_reader() {
    user="$(setting POSTGRES_USER)"
    user="${user:-easymusic}"
    database="$(setting POSTGRES_DB)"
    database="${database:-easymusic}"
    password="$(new_secret)"
    sql db "$user" "$database" <<SQL
DO \$\$ BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'easymusic_reader') THEN
        CREATE ROLE easymusic_reader LOGIN;
    END IF;
END \$\$;
ALTER ROLE easymusic_reader PASSWORD '$password';
ALTER ROLE easymusic_reader SET default_transaction_read_only = on;
GRANT CONNECT ON DATABASE "$database" TO easymusic_reader;
GRANT USAGE ON SCHEMA public TO easymusic_reader;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO easymusic_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE "$user" IN SCHEMA public GRANT SELECT ON TABLES TO easymusic_reader;
SQL
    write_setting DB_READER_PASSWORD "$password"
    log "easymusic_reader may read the database; its password is DB_READER_PASSWORD in $ENV_FILE"
}

command="${1:-}"
case "$command" in
    postgres) postgres ;;
    glitchtip-db) glitchtip_db ;;
    grafana) grafana ;;
    secret-key) secret_key ;;
    glitchtip-secret) glitchtip_secret ;;
    db-reader) db_reader ;;
    all)
        postgres
        if present glitchtip-db; then glitchtip_db; fi
        if present grafana; then grafana; fi
        secret_key
        if present glitchtip; then glitchtip_secret; fi
        ;;
    *) die "what to change? postgres, glitchtip-db, grafana, secret-key, glitchtip-secret, db-reader or all" ;;
esac
log "done; the previous settings are in $ENV_FILE.bak until the next change"
