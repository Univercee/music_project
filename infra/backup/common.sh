# Shared by backup.sh, restore.sh and entrypoint.sh: settings, the bucket, the state.
# Sourced, not run.

LIB=/usr/local/lib/backup
STATE="${BACKUP_STATE_DIR:-/var/lib/backup}"

S3_BUCKET="${S3_BUCKET:-}"
S3_URL="${S3_URL:-}"
BACKUP_PREFIX="${BACKUP_PREFIX:-easymusic}"
BACKUP_RETENTION_DAYS="${BACKUP_RETENTION_DAYS:-30}"
BACKUP_INTERVAL_HOURS="${BACKUP_INTERVAL_HOURS:-24}"
BACKUP_RETRY_MINUTES="${BACKUP_RETRY_MINUTES:-15}"
# More databases to copy, as libpq addresses separated by spaces, for example
# postgresql://glitchtip:secret@glitchtip-db:5432/glitchtip
BACKUP_EXTRA_DATABASES="${BACKUP_EXTRA_DATABASES:-}"
# Directories to copy as well, separated by spaces: each one as a tar archive named
# after it, under <prefix>/files/<name>/. An empty one is not copied (yet).
BACKUP_FILES="${BACKUP_FILES:-}"
# Who can read the copies: public keys of age (age1...), separated by spaces. Each copy
# is encrypted for them before it is uploaded, and the private key is not on the server:
# whoever gets the keys of the bucket gets nothing they can read. Without one, copies
# are made only when BACKUP_UNENCRYPTED=yes says so.
BACKUP_AGE_RECIPIENT="${BACKUP_AGE_RECIPIENT:-}"
BACKUP_UNENCRYPTED="${BACKUP_UNENCRYPTED:-}"

export AWS_ACCESS_KEY_ID="${S3_ACCESS_KEY:-}"
export AWS_SECRET_ACCESS_KEY="${S3_SECRET_KEY:-}"
export AWS_DEFAULT_REGION="${S3_REGION:-us-east-1}"
# Storage other than Amazon's often refuses the checksums newer clients add unasked.
export AWS_REQUEST_CHECKSUM_CALCULATION=when_required
export AWS_RESPONSE_CHECKSUM_VALIDATION=when_required
export AWS_PAGER=""
# With an address of its own the bucket is a path, not a host name: that works
# everywhere, including where "<bucket>.<host>" does not resolve.
export AWS_CONFIG_FILE="$STATE/aws-config"

log() {
    echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) backup: $*"
}

die() {
    log "ERROR: $*" >&2
    exit 1
}

require_settings() {
    [ -n "$S3_BUCKET" ] || die "S3_BUCKET is not set"
    [ -n "$AWS_ACCESS_KEY_ID" ] || die "S3_ACCESS_KEY is not set"
    [ -n "$AWS_SECRET_ACCESS_KEY" ] || die "S3_SECRET_KEY is not set"
    [ -n "${PGDATABASE:-}" ] || die "PGDATABASE is not set"
    mkdir -p "$STATE"
    style="${S3_ADDRESSING_STYLE:-}"
    if [ -z "$style" ]; then
        if [ -n "$S3_URL" ]; then style=path; else style=auto; fi
    fi
    printf '[default]\ns3 =\n    addressing_style = %s\n' "$style" > "$AWS_CONFIG_FILE"
}

# aws, pointed at the storage of this installation.
s3() {
    if [ -n "$S3_URL" ]; then
        aws --endpoint-url "$S3_URL" "$@"
    else
        aws "$@"
    fi
}

# A name that is safe in a key, a file name and an SQL statement.
safe_name() {
    case "$1" in
        "" | *[!A-Za-z0-9_]*) die "not a database name this tool accepts: '$1'" ;;
    esac
}

# The database a libpq address names: what follows the last slash, without parameters.
database_of() {
    name="${1##*/}"
    echo "${name%%\?*}"
}

# Keys of the copies of one database (or of files/<name>), oldest first. The time is in
# the name, so the order of the names is the order in time. An encrypted copy ends in .age.
keys_of() {
    s3 s3api list-objects-v2 --bucket "$S3_BUCKET" --prefix "$BACKUP_PREFIX/$1/" \
        --query 'Contents[].Key' --output text \
        | tr '\t' '\n' | grep -E '\.(dump|tar\.gz)(\.age)?$' | sort || true
}

# Refuse to make a copy anybody with the keys of the bucket could read, unless asked to.
require_encryption() {
    [ -n "$BACKUP_AGE_RECIPIENT" ] || [ "$BACKUP_UNENCRYPTED" = yes ] || die \
        "BACKUP_AGE_RECIPIENT is not set: the copies would be readable by whoever has the" \
        "keys of the bucket. Set it to a public key of age (docs/operations.md," \
        "\"Резервные копии\"), or BACKUP_UNENCRYPTED=yes to make them so all the same"
}

# 20261012T031500Z in a key -> seconds since 1970. Prints nothing for other names.
epoch_of() {
    stamp="$(echo "$1" | sed -En 's/.*-([0-9]{8}T[0-9]{6}Z)\.(dump|tar\.gz)(\.age)?$/\1/p')"
    [ -n "$stamp" ] || return 0
    date -u -D '%Y%m%dT%H%M%SZ' -d "$stamp" +%s
}

# What Prometheus reads about one database (metrics.py serves every *.prom here).
#   write_metrics <database> <ok|failed>
# The last success is kept in <database>.success as "time size seconds".
write_metrics() {
    success="0 0 0"
    [ -f "$STATE/$1.success" ] && success="$(cat "$STATE/$1.success")"
    set -- "$1" "$2" $success
    status=0
    [ "$2" = ok ] && status=1
    {
        echo "# HELP easymusic_backup_last_success_timestamp_seconds When the newest copy in the bucket was made."
        echo "# TYPE easymusic_backup_last_success_timestamp_seconds gauge"
        echo "easymusic_backup_last_success_timestamp_seconds{database=\"$1\"} $3"
        echo "# HELP easymusic_backup_last_size_bytes Size of the newest copy."
        echo "# TYPE easymusic_backup_last_size_bytes gauge"
        echo "easymusic_backup_last_size_bytes{database=\"$1\"} $4"
        echo "# HELP easymusic_backup_last_duration_seconds How long the newest copy took to make and upload."
        echo "# TYPE easymusic_backup_last_duration_seconds gauge"
        echo "easymusic_backup_last_duration_seconds{database=\"$1\"} $5"
        echo "# HELP easymusic_backup_last_status Whether the latest attempt succeeded (1) or failed (0)."
        echo "# TYPE easymusic_backup_last_status gauge"
        echo "easymusic_backup_last_status{database=\"$1\"} $status"
        echo "# HELP easymusic_backup_interval_seconds How often a copy is made."
        echo "# TYPE easymusic_backup_interval_seconds gauge"
        echo "easymusic_backup_interval_seconds{database=\"$1\"} $((BACKUP_INTERVAL_HOURS * 3600))"
    } > "$STATE/$1.prom.tmp"
    mv "$STATE/$1.prom.tmp" "$STATE/$1.prom"
}
