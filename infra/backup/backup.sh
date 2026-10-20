#!/bin/sh
# Copy the database (and any listed in BACKUP_EXTRA_DATABASES) to the bucket, then
# remove the copies that are older than BACKUP_RETENTION_DAYS.
#
# Exits with a non-zero code if any database could not be copied. A copy counts only
# once it is in the bucket with the size it has here.
set -eu
. /usr/local/lib/backup/common.sh
require_settings
require_encryption

WORK="$(mktemp -d)"
trap 'rm -rf "$WORK"' EXIT

# copy_one <database> [libpq address]. Without an address, the PG* variables say where.
copy_one() {
    database="$1"
    address="${2:-}"
    safe_name "$database"
    started="$(date +%s)"
    stamp="$(date -u +%Y%m%dT%H%M%SZ)"
    file="$WORK/$database-$stamp.dump"
    key="$BACKUP_PREFIX/$database/$(date -u +%Y/%m)/$database-$stamp.dump"
    if [ -n "$BACKUP_AGE_RECIPIENT" ]; then key="$key.age"; fi

    # The "custom" format: compressed, and pg_restore can take single tables out of it.
    if [ -n "$address" ]; then
        pg_dump --format=custom --file "$file" --dbname "$address"
    else
        pg_dump --format=custom --file "$file"
    fi
    # An archive that cannot be listed cannot be restored: better to learn it now.
    pg_restore --list "$file" > /dev/null
    [ "$(stat -c %s "$file")" -gt 0 ] || die "the copy of $database is empty"
    if [ -n "$BACKUP_AGE_RECIPIENT" ]; then
        encrypt "$file" "$file.age"
        rm -f "$file"
        file="$file.age"
    fi
    size="$(stat -c %s "$file")"

    s3 s3 cp --only-show-errors "$file" "s3://$S3_BUCKET/$key"
    stored="$(s3 s3api head-object --bucket "$S3_BUCKET" --key "$key" \
        --query ContentLength --output text)"
    [ "$stored" = "$size" ] || die "$key has $stored bytes in the bucket, $size here"
    rm -f "$file"

    echo "$(date +%s) $size $(($(date +%s) - started))" > "$STATE/$database.success"
    log "copied $database to s3://$S3_BUCKET/$key ($size bytes)"
    prune "$database"
}

# encrypt <plain> <encrypted>: for every recipient of BACKUP_AGE_RECIPIENT.
encrypt() {
    plain="$1"
    sealed="$2"
    set --
    for recipient in $BACKUP_AGE_RECIPIENT; do
        set -- "$@" -r "$recipient"
    done
    age "$@" -o "$sealed" "$plain"
}

# Remove the copies of a database that are older than the retention period. The
# newest copy is never removed, however old it is.
prune() {
    [ "$BACKUP_RETENTION_DAYS" -gt 0 ] || return 0
    limit="$(($(date +%s) - BACKUP_RETENTION_DAYS * 86400))"
    keys="$(keys_of "$1")"
    newest="$(echo "$keys" | tail -n 1)"
    for key in $keys; do
        [ "$key" != "$newest" ] || continue
        made="$(epoch_of "$key")"
        [ -n "$made" ] || continue
        if [ "$made" -lt "$limit" ]; then
            s3 s3 rm --only-show-errors "s3://$S3_BUCKET/$key"
            log "removed $key: older than $BACKUP_RETENTION_DAYS days"
        fi
    done
}

# In a subshell each: one database that cannot be copied does not stop the others.
# Not as the condition of an `if`: there the shell would ignore `set -e` inside.
attempt() {
    set +e
    (
        set -e
        copy_one "$@"
    )
    code=$?
    set -e
    if [ "$code" -eq 0 ]; then
        write_metrics "$1" ok
    else
        write_metrics "$1" failed
        log "ERROR: $1 was not copied" >&2
        failed=1
    fi
}

failed=0
attempt "$PGDATABASE"
for address in $BACKUP_EXTRA_DATABASES; do
    attempt "$(database_of "$address")" "$address"
done
exit "$failed"
