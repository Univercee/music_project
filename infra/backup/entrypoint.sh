#!/bin/sh
# What the backup container does:
#
#   schedule            copy the database every BACKUP_INTERVAL_HOURS (the default)
#   once                copy it now and exit
#   list [database]     the copies in the bucket
#   check               whether the bucket answers and the newest copy is recent (after a deployment)
#   restore ...         see restore.sh
#   list-files NAME, restore-files NAME ...   the same for a directory of BACKUP_FILES
set -eu
. /usr/local/lib/backup/common.sh

command="${1:-schedule}"
case "$command" in
    once)
        exec /bin/sh "$LIB/backup.sh"
        ;;
    list | restore | list-files | restore-files)
        exec /bin/sh "$LIB/restore.sh" "$@"
        ;;
    check)
        # One line, as infra/deploy/release.sh check prints them; FAIL is exit status 1.
        require_settings
        if ! s3 s3api head-bucket --bucket "$S3_BUCKET" > /dev/null 2>&1; then
            echo "FAIL  backup: the bucket $S3_BUCKET does not answer (S3_URL, S3_BUCKET, S3_ACCESS_KEY, S3_SECRET_KEY)"
            exit 1
        fi
        newest="$(keys_of "$PGDATABASE" | tail -n 1)"
        last="$(epoch_of "$newest")"
        if [ -z "$last" ]; then
            echo "skip  backup: the bucket answers, no copy of $PGDATABASE yet (the first is made within the hour)"
            exit 0
        fi
        age="$(( $(date +%s) - last ))"
        if [ "$age" -gt "$((2 * BACKUP_INTERVAL_HOURS * 3600))" ]; then
            echo "FAIL  backup: the newest copy of $PGDATABASE is $((age / 3600)) h old, one is made every $BACKUP_INTERVAL_HOURS h"
            exit 1
        fi
        echo "ok    backup: the bucket answers, the newest copy of $PGDATABASE is $((age / 3600)) h old"
        exit 0
        ;;
    schedule) ;;
    *)
        die "unknown command '$command': schedule, once, list, restore, list-files, restore-files or check"
        ;;
esac

require_settings
safe_name "$PGDATABASE"
require_encryption

# What is already in the bucket is where the schedule starts from: a container that
# is restarted does not make a copy each time, and one that was away for long makes
# one at once.
newest="$(keys_of "$PGDATABASE" | tail -n 1)"
last="$(epoch_of "$newest")"
if [ -n "$last" ] && [ ! -f "$STATE/$PGDATABASE.success" ]; then
    echo "$last 0 0" > "$STATE/$PGDATABASE.success"
fi
write_metrics "$PGDATABASE" ok

python3 "$LIB/metrics.py" "$STATE" "${BACKUP_METRICS_PORT:-9000}" &

interval="$((BACKUP_INTERVAL_HOURS * 3600))"
log "copying $PGDATABASE to s3://$S3_BUCKET/$BACKUP_PREFIX every $BACKUP_INTERVAL_HOURS h," \
    "keeping $BACKUP_RETENTION_DAYS days"
while :; do
    last=0
    [ -f "$STATE/$PGDATABASE.success" ] && last="$(cut -d ' ' -f 1 "$STATE/$PGDATABASE.success")"
    wait="$((last + interval - $(date +%s)))"
    if [ "$wait" -gt 0 ]; then
        sleep "$wait"
        continue
    fi
    if ! /bin/sh "$LIB/backup.sh"; then
        log "will try again in $BACKUP_RETRY_MINUTES min"
        sleep "$((BACKUP_RETRY_MINUTES * 60))"
    fi
done
