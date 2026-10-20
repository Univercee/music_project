# Shared by rotate.sh and first-run.sh: the settings of the installation (its .env),
# Compose, and the databases. Sourced, not run, in the installation's directory, with
# NAME set to the name the lines are signed with.

ENV_FILE="${COMPOSE_ENV_FILES:-.env}"
export COMPOSE_PATH_SEPARATOR=:

log() { echo "$NAME: $*"; }
die() {
    echo "$NAME: ERROR $*" >&2
    exit 1
}

[ -f "$ENV_FILE" ] || die "no $ENV_FILE here: run this in the installation's directory"

# A value of the settings, as Compose reads it: the last assignment wins.
setting() {
    grep -E "^[[:space:]]*$1=" "$ENV_FILE" | tail -n 1 | sed -E "s/^[^=]*=//; s/^\"(.*)\"$/\1/; s/^'(.*)'$/\1/"
}

# A new secret: letters and digits only, so that it needs no quoting anywhere.
new_secret() {
    head -c 48 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | cut -c 1-"${1:-40}"
}

# Write KEY=VALUE into the settings, in place of what the key had, or at the end.
# Atomic: the new file is complete before it takes the old one's name.
write_setting() {
    key="$1"
    value="$2"
    next="$ENV_FILE.$NAME.$$"
    umask 077
    if grep -Eq "^[[:space:]]*$key=" "$ENV_FILE"; then
        awk -v key="$key" -v value="$value" '
            $0 ~ "^[[:space:]]*" key "=" { if (!done) { print key "=" value; done = 1 }; next }
            { print }
        ' "$ENV_FILE" > "$next"
    else
        cat "$ENV_FILE" > "$next"
        printf '%s=%s\n' "$key" "$value" >> "$next"
    fi
    cp -p "$ENV_FILE" "$ENV_FILE.bak"
    chmod 600 "$ENV_FILE.bak" "$next"
    mv "$next" "$ENV_FILE"
}

services=" $(docker compose config --services 2> /dev/null | tr '\n' ' ') "
present() { case "$services" in *" $1 "*) return 0 ;; *) return 1 ;; esac; }

# Start again those of these services that are in the installation, with what .env
# says now. The databases themselves are not among them: they keep running.
restart() {
    chosen=""
    for service in "$@"; do
        present "$service" && chosen="$chosen $service"
    done
    [ -n "$chosen" ] || return 0
    # Quiet when it goes well; all of what Compose said when it does not.
    # shellcheck disable=SC2086 # a list of names
    if ! said="$(docker compose up --detach --no-build --no-deps --wait $chosen 2>&1)"; then
        echo "$said" >&2
        die "could not start again:$chosen (the new value is in $ENV_FILE, the old one in $ENV_FILE.bak)"
    fi
    log "started again:$chosen"
}

# SQL to a database of the installation, through standard input.
sql() {
    service="$1"
    user="$2"
    database="$3"
    docker compose exec -T "$service" psql -v ON_ERROR_STOP=1 -q -U "$user" -d "$database" > /dev/null
}
