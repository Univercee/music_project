#!/bin/sh
# The backup, end to end, against a database and S3-compatible storage of its own
# (docker-compose.backup-test.yml): a copy is made, is in the bucket, comes back
# equal to what was copied; old copies are removed; failures are reported as such.
# A directory (the mailboxes) is copied the same way, once there is something in it.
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
# One command of the backup container: once, list, restore, check.
backup() {
    compose run --rm -T "$@"
}
# A shell in the backup image, with the bucket's settings loaded.
tool() {
    compose run --rm -T --entrypoint /bin/sh backup -c \
        ". /usr/local/lib/backup/common.sh; require_settings; $1"
}
sql() {
    compose exec -T db psql -U easymusic -d "$1" -tAc "$2"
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
    backup backup list | grep -cE '\.dump(\.age)?$' || true
}

work="$(mktemp -d)"
trap 'compose down --volumes --remove-orphans > /dev/null 2>&1; rm -rf "$work"' EXIT
compose down --volumes --remove-orphans > /dev/null 2>&1 || true
compose build --quiet backup
# The key of the copies, made as an operator makes it, off the server: the private half
# stays here, the public half is all the backup container is given.
identity="$work/backup.key"
compose run --rm -T --no-deps --entrypoint age-keygen backup > "$identity" 2> /dev/null
BACKUP_AGE_RECIPIENT="$(sed -n 's/^# public key: //p' "$identity")"
export BACKUP_AGE_RECIPIENT
compose up -d --wait db storage

# The storage takes a moment to start answering.
tries=0
until tool 's3 s3 mb "s3://$S3_BUCKET"' > /dev/null 2>&1; do
    tries=$((tries + 1))
    [ "$tries" -lt 30 ] || { echo "FAIL  the storage did not start"; exit 1; }
    sleep 1
done

sql easymusic "CREATE TABLE notes (id int PRIMARY KEY, body text NOT NULL)" > /dev/null
sql easymusic "INSERT INTO notes SELECT n, 'note ' || n FROM generate_series(1, 1000) AS n" > /dev/null
before="$(sql easymusic "SELECT md5(string_agg(id || body, ',' ORDER BY id)) FROM notes")"

# ------------------------------------------- the check after a deployment, at first
check "with no copy yet, the check says so and fails nothing" \
    "$(backup backup check | cut -c 1-4)" "skip"
if backup -e S3_SECRET_KEY=wrong backup check > /dev/null 2>&1; then
    echo "FAIL  a bucket that refuses the key passed the check"
    exit 1
fi
echo "ok    a bucket that refuses the key fails the check"

# ----------------------------------------------- nothing anybody with the keys reads
if backup -e BACKUP_AGE_RECIPIENT= backup once > /dev/null 2>&1; then
    echo "FAIL  a copy was made without a key to encrypt it"
    exit 1
fi
echo "ok    without a key to encrypt them, no copies are made"

# ------------------------------------------------------------------ a copy is made
backup backup once
check "one copy is in the bucket" "$(copies)" 1
check "and the check finds it recent" "$(backup backup check | cut -c 1-2)" "ok"
sleep 1
check "but not after twice the interval" \
    "$(backup -e BACKUP_INTERVAL_HOURS=0 backup check | cut -c 1-4 || true)" "FAIL"
key="$(backup backup list | tail -n 1 | tr -d '\r')"
case "$key" in
    test/easymusic/20[0-9][0-9]/[01][0-9]/easymusic-20*Z.dump.age) echo "ok    its key says which database and when, and that it is encrypted" ;;
    *) echo "FAIL  unexpected key: $key"; exit 1 ;;
esac

check "what is in the bucket is no dump anybody could read" \
    "$(tool "s3 s3 cp --only-show-errors s3://\$S3_BUCKET/$key - | head -c 21")" "age-encryption.org/v1"

# ------------------------------------------- and comes back as what was copied
sql easymusic "INSERT INTO notes VALUES (1001, 'written after the copy')" > /dev/null
if backup backup restore latest < /dev/null > /dev/null 2>&1; then
    echo "FAIL  an encrypted copy was restored without its key"
    exit 1
fi
echo "ok    an encrypted copy is not restored without its key"
other="$work/other.key"
compose run --rm -T --no-deps --entrypoint age-keygen backup > "$other" 2> /dev/null
if backup backup restore latest < "$other" > /dev/null 2>&1; then
    echo "FAIL  an encrypted copy was restored with another key"
    exit 1
fi
echo "ok    nor with another key"
backup backup restore latest < "$identity"
check "the copy restores into a database of its own" \
    "$(sql easymusic_restore "SELECT md5(string_agg(id || body, ',' ORDER BY id)) FROM notes")" "$before"
check "the application's database is not touched by that" \
    "$(sql easymusic "SELECT count(*) FROM notes")" 1001
backup backup restore "$key" easymusic_second < "$identity" > /dev/null
check "a copy can be named, and so can where it goes" \
    "$(sql easymusic_second "SELECT count(*) FROM notes")" 1000

# --------------------- restoring over the live database has to be asked for twice
if backup backup restore latest easymusic < "$identity" > /dev/null 2>&1; then
    echo "FAIL  the live database was overwritten without being asked twice"
    exit 1
fi
check "the live database is not overwritten by default" \
    "$(sql easymusic "SELECT count(*) FROM notes")" 1001
backup -e BACKUP_RESTORE_OVERWRITE=yes backup restore latest easymusic < "$identity" > /dev/null
check "and is, when asked for explicitly" "$(sql easymusic "SELECT count(*) FROM notes")" 1000

# ------------------------------------------------------- old copies are removed
old="test/easymusic/2020/01/easymusic-20200101T000000Z.dump.age"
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

# ------------------------------------------------ a directory, as the mailboxes are
# Written as the mail container writes them: its user, readable by its group only.
mailbox() {
    compose run --rm -T --no-deps --user root --entrypoint /bin/sh -v mailboxes:/seed backup -c "$1"
}
file_copies() {
    backup backup list-files mailboxes | grep -cE '\.tar\.gz\.age$' || true
}
check "an empty directory is not copied" "$(file_copies)" 0
mailbox 'mkdir -p /seed/easymusic.test/official/Maildir/new &&
    echo "Hello from outside" > /seed/easymusic.test/official/Maildir/new/1.mail &&
    chown -R 5000:5000 /seed && find /seed -type d -exec chmod 2750 {} + &&
    find /seed -type f -exec chmod 0640 {} +'
backup backup once > /dev/null
check "a directory with mail in it is copied, encrypted" "$(file_copies)" 1
check "  with the database, whose copies are as before" "$(copies)" 4
if backup backup restore-files mailboxes latest < /dev/null > /dev/null 2>&1; then
    echo "FAIL  an encrypted archive was given out without its key"
    exit 1
fi
echo "ok    the archive is not given out without its key"
backup backup restore-files mailboxes latest < "$identity" > "$work/mailboxes.tar.gz"
check "with it, the archive comes back, and holds the mail" \
    "$(tar -xzOf "$work/mailboxes.tar.gz" ./easymusic.test/official/Maildir/new/1.mail)" "Hello from outside"
mailbox 'echo secret > /seed/unreadable && chown 5000:5000 /seed/unreadable && chmod 0600 /seed/unreadable'
if backup backup once > /dev/null 2>&1; then
    echo "FAIL  a directory that could not be read whole was reported as copied"
    exit 1
fi
echo "ok    a directory that cannot be read whole ends with an error"
check "and left no archive in the bucket" "$(file_copies)" 1
mailbox 'rm /seed/unreadable'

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
    "$(echo "$metrics" | grep -c '^easymusic_backup_last_status{database="easymusic"} 1$')" 1
check "and how often it copies" \
    "$(echo "$metrics" | grep -c '^easymusic_backup_interval_seconds{database="easymusic"} 86400$')" 1
made="$(echo "$metrics" | sed -n 's/^easymusic_backup_last_success_timestamp_seconds{database="easymusic"} //p')"
age=$(($(date +%s) - made))
if [ "$age" -ge 0 ] && [ "$age" -lt 600 ]; then
    echo "ok    it knows when the newest copy in the bucket was made"
else
    echo "FAIL  the newest copy is said to be $age s old"
    exit 1
fi
sleep 3
check "it does not copy again while the newest copy is recent" "$(copies)" 5

echo "all backup checks passed"
