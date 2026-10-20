#!/bin/sh
# Bring a copy back from the bucket.
#
#   restore.sh list [database]             the copies there are, oldest first
#   restore.sh restore latest [target]     the newest copy of PGDATABASE
#   restore.sh restore <key> [target]      a particular copy
#
# An encrypted copy (.dump.age) needs the private key of age on standard input:
#
#   docker compose run --rm -T backup restore latest < easymusic-backup.key
#
# It is read into this container's temporary directory and gone when it stops.
#
# The copy is restored into the database <target>, by default "<PGDATABASE>_restore":
# a database beside the one the application uses, made anew each time, so that a
# copy can be looked at (and this procedure rehearsed) without touching live data.
# Restoring over the application's own database replaces everything in it, and is
# done only when asked for twice: name it as the target and set
# BACKUP_RESTORE_OVERWRITE=yes. Stop the backend first.
set -eu
. /usr/local/lib/backup/common.sh
require_settings

action="${1:-}"
case "$action" in
    list)
        database="${2:-$PGDATABASE}"
        safe_name "$database"
        keys_of "$database"
        exit 0
        ;;
    restore) ;;
    *) die "usage: list [database] | restore <latest|key> [target database]" ;;
esac

wanted="${2:-}"
[ -n "$wanted" ] || die "say which copy: 'latest' or a key from 'list'"
target="${3:-${PGDATABASE}_restore}"
safe_name "$target"

if [ "$wanted" = latest ]; then
    key="$(keys_of "$PGDATABASE" | tail -n 1)"
    [ -n "$key" ] || die "the bucket has no copy of $PGDATABASE"
else
    key="$wanted"
fi

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT
file="$WORK/copy.dump"
case "$key" in
    *.age)
        [ ! -t 0 ] || die "$key is encrypted: give the private key of age on standard input (< key file)"
        umask 077
        cat > "$WORK/identity"
        [ -s "$WORK/identity" ] || die "$key is encrypted, and no private key came on standard input"
        s3 s3 cp --only-show-errors "s3://$S3_BUCKET/$key" "$WORK/copy.dump.age"
        age -d -i "$WORK/identity" -o "$file" "$WORK/copy.dump.age" ||
            die "$key does not open with this key"
        rm -f "$WORK/identity" "$WORK/copy.dump.age"
        ;;
    *) s3 s3 cp --only-show-errors "s3://$S3_BUCKET/$key" "$file" ;;
esac
pg_restore --list "$file" > /dev/null

if [ "$target" = "$PGDATABASE" ]; then
    [ "${BACKUP_RESTORE_OVERWRITE:-}" = yes ] || die \
        "$target is the application's database: restoring replaces everything in it." \
        "Stop the backend and set BACKUP_RESTORE_OVERWRITE=yes to go on"
    log "restoring $key over $target"
    # One transaction: either the whole copy is in place, or the database is as it was.
    pg_restore --dbname "$target" --clean --if-exists --no-owner --no-privileges \
        --single-transaction --exit-on-error "$file"
else
    log "restoring $key into $target (made anew)"
    dropdb --if-exists --force --maintenance-db postgres "$target"
    createdb --maintenance-db postgres "$target"
    pg_restore --dbname "$target" --no-owner --no-privileges --exit-on-error "$file"
fi
log "restored $key into $target"
