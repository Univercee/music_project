#!/bin/sh
# The mail container, end to end, in a stack of its own (docker-compose.mail-test.yml):
# a message of the domain goes out signed, and the signature checks against the record
# the container prints for DNS; a message from another domain, or from outside the
# stack's network, does not go out; a next hop that is away keeps the message waiting,
# and it goes when the hop is back; a restart keeps the key.
#
#   sh infra/mail/test.sh        from the root of the repository
#
# Needs Docker, and the internet once (the DKIM checker is installed into the client).
# Leaves nothing behind.
set -eu
cd "$(dirname "$0")/../.."
# Git Bash on Windows would rewrite the paths in the commands below.
export MSYS_NO_PATHCONV=1

compose() {
    docker compose -f docker-compose.mail-test.yml "$@"
}
client() {
    compose exec -T client python3 /test/client.py "$@"
}
mail() {
    compose exec -T mail /bin/sh /usr/local/lib/mail/entrypoint.sh "$@"
}
check() {
    if [ "$2" = "$3" ]; then
        echo "ok    $1"
    else
        echo "FAIL  $1: expected '$3', got '$2'"
        exit 1
    fi
}
# Wait until a command prints what is expected: Postfix sends in its own time, soon.
until_is() {
    tries=0
    while :; do
        got="$(eval "$2")"
        [ "$got" = "$3" ] && break
        tries="$((tries + 1))"
        if [ "$tries" -ge 45 ]; then
            echo "FAIL  $1: expected '$3', still '$got' after a minute and a half"
            compose logs --no-color --tail 40 mail
            exit 1
        fi
        sleep 2
    done
    echo "ok    $1"
}
deferred() { client metrics | sed -n 's/^easymusic_mail_queue_messages{queue="deferred"} //p'; }

trap 'compose down --volumes --remove-orphans > /dev/null 2>&1' EXIT
compose down --volumes --remove-orphans > /dev/null 2>&1 || true
compose build --quiet mail
compose up -d --wait --quiet-pull > /dev/null 2>&1
compose exec -T client pip install --quiet --disable-pip-version-check dkimpy > /dev/null 2>&1

# --- a message of the domain goes out, signed
check "a message from the domain is taken" "$(client send noreply@easymusic.test anna@example.com)" "sent"
until_is "and handed to the next hop" "client count" "1"
record="$(mail dns | sed -n 's/.*_domainkey\.easymusic\.test\. *TXT *"\(.*\)"$/\1/p')"
check "the container prints the DKIM record for DNS" "$(echo "$record" | cut -c 1-17)" "v=DKIM1; k=rsa; p"
check "it is signed, and the signature checks against that record" "$(client verify "$record")" "valid"
check "the record has the key in one piece" "$(echo "$record" | grep -c ' p=[A-Za-z0-9+/=]*$')" "1"
check "SPF names the server's address" "$(mail dns | grep -c '"v=spf1 ip4:203.0.113.10 -all"')" "1"

# --- nobody uses it to send as somebody else, or from outside the stack
check "a message from another domain is refused" \
    "$(client send somebody@example.org anna@example.com | cut -d ' ' -f 1)" "refused"
check "a message from outside the stack's network is refused" \
    "$(compose exec -T outsider python3 /test/client.py send noreply@easymusic.test anna@example.com | cut -d ' ' -f 1)" \
    "refused"
check "and neither went anywhere" "$(client count)" "1"

# --- what monitoring reads
check "there is a key to sign with" \
    "$(client metrics | grep -c '^easymusic_mail_dkim_key_present 1$')" "1"
check "nothing waits" "$(deferred)" "0"
check "the check after a deployment is ok" "$(mail check | cut -c 1-2)" "ok"

# --- a next hop that is away: the message waits, and goes when it is back
compose stop mailpit > /dev/null 2>&1
check "a message is taken while the next hop is away" \
    "$(client send noreply@easymusic.test boris@example.com)" "sent"
until_is "it waits in the queue, and monitoring sees it" "deferred" "1"
check "the check warns that mail waits, and fails nothing" "$(mail check | cut -c 1-4)" "warn"
compose start mailpit > /dev/null 2>&1
compose exec -T mail postqueue -f
until_is "it goes as soon as the hop is back" "client count" "1"
until_is "and the queue is empty" "deferred" "0"

# --- a restart keeps the key: the record in DNS stays right
key="$(mail status | grep '^DKIM key')"
compose restart mail > /dev/null 2>&1
compose up -d --wait mail > /dev/null 2>&1
check "a restart keeps the DKIM key" "$(mail status | grep '^DKIM key')" "$key"

echo "all mail checks passed"
