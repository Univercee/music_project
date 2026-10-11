#!/bin/sh
# What the backup container does:
#
#   schedule            copy the database every BACKUP_INTERVAL_HOURS (the default)
#   once                copy it now and exit
#   list [database]     the copies in the bucket
#   restore ...         see restore.sh
set -eu
. /usr/local/lib/backup/common.sh

command="${1:-schedule}"
case "$command" in
    once)
        exec /bin/sh "$LIB/backup.sh"
        ;;
    list | restore)
        exec /bin/sh "$LIB/restore.sh" "$@"
        ;;
    schedule) ;;
    *)
        die "unknown command '$command': schedule, once, list or restore"
        ;;
esac

require_settings
safe_name "$PGDATABASE"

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
