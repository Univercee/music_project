#!/bin/sh
# Bring a copy back from the bucket.
#
#   restore.sh list [database]             the copies there are, oldest first
#   restore.sh restore latest [target]     the newest copy of PGDATABASE
#   restore.sh restore <key> [target]      a particular copy
#   restore.sh list-files <name>           the copies of a directory of BACKUP_FILES
#   restore.sh restore-files <name> <latest|key>
#                                          the archive of one, to standard output:
#
#     docker compose run --rm -T backup restore-files mailboxes latest < key > mailboxes.tar.gz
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

# fetch <key> <file>: the copy, opened with the private key of standard input if it is
# encrypted.
fetch() {
    case "$1" in
        *.age)
            [ ! -t 0 ] || die "$1 is encrypted: give the private key of age on standard input (< key file)"
            umask 077
            cat > "$WORK/identity"
            [ -s "$WORK/identity" ] || die "$1 is encrypted, and no private key came on standard input"
            s3 s3 cp --only-show-errors "s3://$S3_BUCKET/$1" "$WORK/copy.age"
            age -d -i "$WORK/identity" -o "$2" "$WORK/copy.age" ||
                die "$1 does not open with this key"
            rm -f "$WORK/identity" "$WORK/copy.age"
            ;;
        *) s3 s3 cp --only-show-errors "s3://$S3_BUCKET/$1" "$2" ;;
    esac
}

restore_files() {
    name="$1"
    safe_name "$name"
    [ -n "$2" ] || die "say which copy: 'latest' or a key from 'list-files $name'"
    key="$2"
    if [ "$key" = latest ]; then
        key="$(keys_of "files/$name" | tail -n 1)"
        [ -n "$key" ] || die "the bucket has no copy of $name"
    fi
    [ ! -t 1 ] || die "the archive goes to standard output: send it to a file (> $name.tar.gz)"
    fetch "$key" "$WORK/copy.tar.gz"
    tar -tzf "$WORK/copy.tar.gz" > /dev/null || die "$key is not a whole archive"
    log "restored $key" >&2
    cat "$WORK/copy.tar.gz"
}

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

action="${1:-}"
case "$action" in
    list)
        database="${2:-$PGDATABASE}"
        safe_name "$database"
        keys_of "$database"
        exit 0
        ;;
    list-files)
        safe_name "${2:-}"
        keys_of "files/$2"
        exit 0
        ;;
    restore-files)
        restore_files "${2:-}" "${3:-}"
        exit 0
        ;;
    restore) ;;
    *) die "usage: list [database] | restore <latest|key> [target database] | list-files <name> | restore-files <name> <latest|key>" ;;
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

file="$WORK/copy.dump"
fetch "$key" "$file"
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
