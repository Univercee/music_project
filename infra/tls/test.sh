#!/bin/sh
# The certificates, end to end, against an authority of their own
# (docker-compose.tls-test.yml): the gateway starts with no certificate to be had,
# gets one for every name of the installation, takes it up without a restart, takes
# a renewed one the same way, and is not asked for a new one when nothing is due.
#
#   sh infra/tls/test.sh        from the root of the repository
#
# Needs Docker only. Leaves nothing behind.
set -eu
cd "$(dirname "$0")/../.."
# Git Bash on Windows would rewrite the paths in the commands below.
export MSYS_NO_PATHCONV=1

compose() {
    docker compose -f docker-compose.tls-test.yml "$@"
}
# A shell in the certificates container: it has openssl, and reaches the gateway by name.
tool() {
    compose exec -T certs /bin/sh -c "$1"
}
# What the gateway serves to somebody asking for a name: one field of its certificate.
served() {
    tool "echo | openssl s_client -connect gateway:443 -servername $1 2> /dev/null | openssl x509 -noout -$2 2> /dev/null" || true
}
check() {
    if [ "$2" = "$3" ]; then
        echo "ok    $1"
    else
        echo "FAIL  $1: expected '$3', got '$2'"
        exit 1
    fi
}
# Wait until a command prints what is expected: things here happen by themselves, soon.
until_is() {
    tries=0
    while :; do
        got="$(eval "$2")"
        [ "$got" = "$3" ] && break
        tries="$((tries + 1))"
        if [ "$tries" -ge 60 ]; then
            echo "FAIL  $1: expected '$3', still '$got' after two minutes"
            compose logs --no-color --tail 30 certs gateway
            exit 1
        fi
        sleep 2
    done
    echo "ok    $1"
}
issuer() { served easymusic.test issuer | sed 's/.*CN *= *//; s/ [0-9a-f]*$//'; }
# Ask for a certificate at once (renew-now), with the settings given (-e NAME=VALUE).
# Tried a second time, as the container itself would be, before it counts as a failure;
# then what certbot said is shown.
renew() {
    for try in 1 2; do
        if said="$(compose exec -T "$@" certs /bin/sh /usr/local/lib/tls/entrypoint.sh renew-now 2>&1)"; then
            return 0
        fi
        [ "$try" -eq 1 ] && sleep 2
    done
    echo "FAIL  the authority did not give a certificate:"
    echo "$said"
    tool 'cat /var/lib/tls/last.log' | tail -n 30
    exit 1
}
serial() { served easymusic.test serial; }

trap 'compose down --volumes --remove-orphans > /dev/null 2>&1' EXIT
compose down --volumes --remove-orphans > /dev/null 2>&1 || true
compose build --quiet certs
compose up -d --wait --quiet-pull pebble pebble-other certs gateway > /dev/null 2>&1

# --- the gateway is up before any authority has answered, and the real certificate follows
until_is "the authority's certificate is served, without a restart of the gateway" \
    issuer "Pebble Intermediate CA"
check "the gateway was started once" \
    "$(compose ps --format '{{.Service}} {{.Status}}' gateway | grep -c 'Up')" "1"
check "nothing waits for a certificate any more" \
    "$(tool 'test -f /etc/tls/live/.placeholder && echo waiting || echo issued')" "issued"
# The gateway starts after the certificate container: the authority is asked once it
# answers the challenge, so no validation is spent on a gateway that is not there yet.
check "the authority was asked only once the gateway answered, and gave it the first time" \
    "$(compose logs --no-color certs | grep -c 'the authority did not give a certificate' || true)" "0"

# --- one certificate, for every name of the installation
names="$(served easymusic.test text | grep -o 'DNS:[a-z.]*' | sed 's/DNS://' | sort | tr '\n' ' ')"
check "it names the domain, its hosts, and the names asked for besides (the mail server)" "$names" \
    "admin.easymusic.test app.easymusic.test dev.easymusic.test easymusic.test mail.easymusic.test "
check "each host is served the same one" "$(served app.easymusic.test serial)" "$(serial)"

# --- what TLS stands in front of is told the truth about the request
answer="$(tool 'wget -q -O - --no-check-certificate https://app.easymusic.test/')"
check "the application behind it hears the name and that it was HTTPS" \
    "$(echo "$answer" | cut -d ' ' -f 1-2)" "host=app.easymusic.test proto=https"
client="$(echo "$answer" | sed 's/.*client=//')"
check "and who asked, not the gateway itself" "$([ "$client" != "127.0.0.1" ] && echo other || echo itself)" "other"
check "browsers are told to keep to HTTPS" \
    "$(tool 'wget -q -S -O /dev/null --no-check-certificate https://easymusic.test/ 2>&1' | grep -ci 'strict-transport-security: max-age=31536000')" "1"

# --- plain HTTP has the challenge and the way to HTTPS, and nothing else
redirect="import http.client as h; c = h.HTTPConnection('app.easymusic.test'); c.request('GET', '/some/page?x=1'); r = c.getresponse(); print(r.status, r.getheader('Location'))"
check "plain HTTP leads to HTTPS" "$(tool "python3 -c \"$redirect\"")" \
    "301 https://app.easymusic.test/some/page?x=1"
tool 'mkdir -p /var/www/acme/.well-known/acme-challenge && echo proof > /var/www/acme/.well-known/acme-challenge/token'
check "the challenge is answered over plain HTTP" \
    "$(tool 'wget -q -O - http://dev.easymusic.test/.well-known/acme-challenge/token')" "proof"

# --- nothing is asked of the authority while nothing is due
first="$(serial)"
compose restart certs > /dev/null 2>&1
sleep 8
check "a restart does not ask for a new certificate" "$(serial)" "$first"
check "the certificate container says what it keeps" \
    "$(tool '/bin/sh /usr/local/lib/tls/entrypoint.sh status' | grep -c '^valid until: 20')" "1"
check "the check after a deployment finds it real, with time left" \
    "$(tool '/bin/sh /usr/local/lib/tls/entrypoint.sh check' | cut -c 1-2)" "ok"
check "and fails when the time left is too short, as when renewal stopped working" \
    "$(tool 'out="$(TLS_CHECK_MIN_DAYS=1000 /bin/sh /usr/local/lib/tls/entrypoint.sh check)"; code=$?; echo "$(echo "$out" | cut -c 1-4) exit $code"')" \
    "FAIL exit 1"

# --- a renewed certificate is taken up the same way
renew
until_is "a renewed certificate replaces the one in use, again without a restart" \
    '[ "$(serial)" != "$first" ] && echo renewed || echo same' "renewed"

# --- another authority is asked as soon as the setting names it
# (as when a rehearsal with a staging authority is over, and the real one takes its place)
whole_issuer() { served easymusic.test issuer; }
rehearsal="$(whole_issuer)"
renew -e ACME_SERVER=https://pebble-other:14000/dir
until_is "a certificate of the authority now named replaces that of the one before" \
    '[ "$(whole_issuer)" != "$rehearsal" ] && echo other || echo same' "other"
check "the container says which authority it asks" \
    "$(compose exec -T -e ACME_SERVER=https://pebble-other:14000/dir certs /bin/sh /usr/local/lib/tls/entrypoint.sh status | grep '^authority: ')" \
    "authority: https://pebble-other:14000/dir"
check "and unless told otherwise, that is Let's Encrypt itself" \
    "$(compose exec -T -e ACME_SERVER= certs /bin/sh /usr/local/lib/tls/entrypoint.sh status | grep '^authority: ')" \
    "authority: https://acme-v02.api.letsencrypt.org/directory"

# --- what monitoring reads
metrics="$(tool 'wget -q -O - http://127.0.0.1:9000/metrics')"
check "it reports that a real certificate is in use" \
    "$(echo "$metrics" | grep '^easymusic_tls_certificate_placeholder ')" "easymusic_tls_certificate_placeholder 0"
check "and that the authority answered" \
    "$(echo "$metrics" | grep '^easymusic_tls_last_attempt_status ')" "easymusic_tls_last_attempt_status 1"
expires="$(echo "$metrics" | grep '^easymusic_tls_certificate_expiry_timestamp_seconds ' | cut -d ' ' -f 2)"
check "and when it expires: later than now" "$([ "$expires" -gt "$(date +%s)" ] && echo later || echo not)" "later"

# --- a refusal is a failure that is said, and the certificate in use stays
compose stop pebble pebble-other > /dev/null 2>&1
before="$(serial)"
if tool '/bin/sh /usr/local/lib/tls/entrypoint.sh renew-now' > /dev/null 2>&1; then
    echo "FAIL  an authority that does not answer was taken for a success"
    exit 1
fi
echo "ok    an authority that does not answer is a failure, said as one"
check "the certificate in use is kept" "$(serial)" "$before"
check "and monitoring is told" \
    "$(tool 'wget -q -O - http://127.0.0.1:9000/metrics' | grep '^easymusic_tls_last_attempt_status ')" "easymusic_tls_last_attempt_status 0"

echo "all certificate checks passed"
