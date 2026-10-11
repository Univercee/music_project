#!/bin/sh
# The backup, end to end, against a database and S3-compatible storage of its own
# (docker-compose.backup-test.yml): a copy is made, is in the bucket, comes back
# equal to what was copied; old copies are removed; failures are reported as such.
#
#   sh infra/backup/test.sh        from the root of the repository
#
# Needs Docker only. Leaves nothing behind.
set -eu
cd "$(dirname "$0")/../.."
# Git Bash on Windows would rewrite the paths in the commands below.
export MSYS_NO_PATHCONV=1

compose() {
    docker compose -f docker-compose.backup-test.yml "$@"
}
# One command of the backup container: once, list, restore.
backup() {
    compose run --rm -T "$@"
}
# A shell in the backup image, with the bucket's settings loaded.
tool() {
    compose run --rm -T --entrypoint /bin/sh backup -c \
        ". /usr/local/lib/backup/common.sh; require_settings; $1"
}
sql() {
    compose exec -T db psql -U fml -d "$1" -tAc "$2"
}
check() {
    if [ "$2" = "$3" ]; then
        echo "ok    $1"
    else
        echo "FAIL  $1: expected '$3', got '$2'"
        exit 1
    fi
}
copies() {
    backup backup list | grep -c '\.dump$' || true
}

trap 'compose down --volumes --remove-orphans > /dev/null 2>&1' EXIT
compose down --volumes --remove-orphans > /dev/null 2>&1 || true
compose build --quiet backup
compose up -d --wait db storage

# The storage takes a moment to start answering.
tries=0
until tool 's3 s3 mb "s3://$S3_BUCKET"' > /dev/null 2>&1; do
    tries=$((tries + 1))
    [ "$tries" -lt 30 ] || { echo "FAIL  the storage did not start"; exit 1; }
    sleep 1
done

sql fml "CREATE TABLE notes (id int PRIMARY KEY, body text NOT NULL)" > /dev/null
sql fml "INSERT INTO notes SELECT n, 'note ' || n FROM generate_series(1, 1000) AS n" > /dev/null
before="$(sql fml "SELECT md5(string_agg(id || body, ',' ORDER BY id)) FROM notes")"

# ------------------------------------------------------------------ a copy is made
backup backup once
check "one copy is in the bucket" "$(copies)" 1
key="$(backup backup list | tail -n 1 | tr -d '\r')"
case "$key" in
    test/fml/20[0-9][0-9]/[01][0-9]/fml-20*Z.dump) echo "ok    its key says which database and when" ;;
    *) echo "FAIL  unexpected key: $key"; exit 1 ;;
esac

# ------------------------------------------- and comes back as what was copied
sql fml "INSERT INTO notes VALUES (1001, 'written after the copy')" > /dev/null
backup backup restore latest
check "the copy restores into a database of its own" \
    "$(sql fml_restore "SELECT md5(string_agg(id || body, ',' ORDER BY id)) FROM notes")" "$before"
check "the application's database is not touched by that" \
    "$(sql fml "SELECT count(*) FROM notes")" 1001
backup backup restore "$key" fml_second > /dev/null
check "a copy can be named, and so can where it goes" \
    "$(sql fml_second "SELECT count(*) FROM notes")" 1000

# --------------------- restoring over the live database has to be asked for twice
if backup backup restore latest fml > /dev/null 2>&1; then
    echo "FAIL  the live database was overwritten without being asked twice"
    exit 1
fi
check "the live database is not overwritten by default" \
    "$(sql fml "SELECT count(*) FROM notes")" 1001
backup -e BACKUP_RESTORE_OVERWRITE=yes backup restore latest fml > /dev/null
check "and is, when asked for explicitly" "$(sql fml "SELECT count(*) FROM notes")" 1000

# ------------------------------------------------------- old copies are removed
old="test/fml/2020/01/fml-20200101T000000Z.dump"
tool "s3 s3 cp --only-show-errors s3://\$S3_BUCKET/$key s3://\$S3_BUCKET/$old"
check "a copy from 2020 is there" "$(copies)" 2
backup -e BACKUP_RETENTION_DAYS=0 backup once > /dev/null
check "and is kept when nothing is to be removed" "$(copies)" 3
sleep 1
backup backup once > /dev/null
check "and is removed once it is older than the retention period" \
    "$(backup backup list | grep -c 2020 || true)" 0
check "the recent copies are kept" "$(copies)" 3

# ----------------------------------------------------- a failure is a failure
if backup -e S3_SECRET_KEY=wrong backup once > /dev/null 2>&1; then
    echo "FAIL  a copy that could not be uploaded was reported as made"
    exit 1
fi
echo "ok    a copy that cannot be uploaded ends with an error"
if backup -e PGPASSWORD=wrong backup once > /dev/null 2>&1; then
    echo "FAIL  a database that could not be read was reported as copied"
    exit 1
fi
echo "ok    a database that cannot be read ends with an error"
check "neither left anything in the bucket" "$(copies)" 3

# --------------------------------------------------- the schedule and its metrics
compose up -d backup
metrics=""
tries=0
until metrics="$(compose exec -T backup wget -qO- http://127.0.0.1:9000/metrics 2> /dev/null)"; do
    tries=$((tries + 1))
    [ "$tries" -lt 30 ] || {
        echo "FAIL  the metrics are not served"
        compose logs --tail 20 backup
        exit 1
    }
    sleep 1
done
check "the schedule reports the latest attempt as a success" \
    "$(echo "$metrics" | grep -c '^fml_backup_last_status{database="fml"} 1$')" 1
check "and how often it copies" \
    "$(echo "$metrics" | grep -c '^fml_backup_interval_seconds{database="fml"} 86400$')" 1
made="$(echo "$metrics" | sed -n 's/^fml_backup_last_success_timestamp_seconds{database="fml"} //p')"
age=$(($(date +%s) - made))
if [ "$age" -ge 0 ] && [ "$age" -lt 600 ]; then
    echo "ok    it knows when the newest copy in the bucket was made"
else
    echo "FAIL  the newest copy is said to be $age s old"
    exit 1
fi
sleep 3
check "it does not copy again while the newest copy is recent" "$(copies)" 3

echo "all backup checks passed"
