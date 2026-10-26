#!/bin/sh
# What the certificate container does:
#
#   run          keep the gateway's certificate issued and renewed (the default)
#   renew-now    get a new certificate at once, whatever the age of the one in use
#   status       say which certificate the gateway has, and until when
#   check        whether it is a real one with time left, in one line (after a deployment)
#
# The certificate is one, for every name of the installation, got from an ACME
# authority (Let's Encrypt unless told otherwise) by the HTTP challenge: the
# authority asks each name for a file, and the gateway serves it from a folder this
# container writes to. No access to DNS is needed, and no wildcard is asked for.
#
# The gateway cannot start without a certificate, and no certificate can be had
# without the gateway. So a container that finds none makes one of its own first
# (good for a day, trusted by nobody): the gateway starts on it, answers the
# challenge, and takes the real one when it comes, without a restart.
set -eu

LIB=/usr/local/lib/tls
LIVE=/etc/tls/live
STATE=/var/lib/tls
WEBROOT=/var/www/acme
NAME=gateway
ISSUED="/etc/letsencrypt/live/$NAME"
# The authority asked, said in every request. Left unsaid, certbot goes on asking
# the one the certificate in hand came from: an installation that rehearsed with a
# staging authority would stay with it after the setting was taken away.
AUTHORITY="${ACME_SERVER:-https://acme-v02.api.letsencrypt.org/directory}"

log() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*"; }
die() {
    log "ERROR $*"
    exit 1
}

# The names: given, or those of an installation on hosts of its own; and those of
# TLS_EXTRA_NAMES besides, the mail server's say (docker-compose.mail-inbox.yml).
names() {
    given="$(echo "${TLS_DOMAINS:-}" | tr ',' ' ')"
    if [ -z "$(echo "$given" | tr -d ' ')" ] && [ -n "${BASE_DOMAIN:-}" ]; then
        given="$BASE_DOMAIN app.$BASE_DOMAIN admin.$BASE_DOMAIN dev.$BASE_DOMAIN"
    fi
    given="$given $(echo "${TLS_EXTRA_NAMES:-}" | tr ',' ' ')"
    echo "$given" | tr -s ' ' '\n' | sed '/^$/d'
}

require_settings() {
    [ -n "$(names)" ] || die "no names to get a certificate for: set TLS_DOMAINS, or APP_BASE_DOMAIN"
    [ -n "${TLS_EMAIL:-}" ] || die "TLS_EMAIL is not set: the authority writes there before a certificate expires"
}

placeholder() {
    log "no certificate yet: the gateway starts on one of our own until the real one comes"
    openssl req -x509 -newkey rsa:2048 -nodes -days 1 -subj "/CN=placeholder" \
        -keyout "$LIVE/privkey.pem" -out "$LIVE/fullchain.pem" 2> /dev/null
    touch "$LIVE/.placeholder"
}

# Hand the gateway what the authority issued, if it is not what the gateway has. The
# chain goes last: it is the file the gateway watches, and the key is there by then.
deploy() {
    [ -s "$ISSUED/fullchain.pem" ] || return 0
    if cmp -s "$ISSUED/fullchain.pem" "$LIVE/fullchain.pem"; then
        return 0
    fi
    cp -L "$ISSUED/privkey.pem" "$LIVE/privkey.pem.new"
    cp -L "$ISSUED/fullchain.pem" "$LIVE/fullchain.pem.new"
    chmod 0600 "$LIVE/privkey.pem.new"
    mv "$LIVE/privkey.pem.new" "$LIVE/privkey.pem"
    mv "$LIVE/fullchain.pem.new" "$LIVE/fullchain.pem"
    rm -f "$LIVE/.placeholder"
    log "the gateway has a new certificate, good until $(date -u -d "@$(expiry)" +%Y-%m-%d)"
}

expiry() { python3 "$LIB/expiry.py" "$LIVE/fullchain.pem"; }

write_metrics() {
    waiting=0
    [ -f "$LIVE/.placeholder" ] && waiting=1
    {
        echo "# HELP easymusic_tls_certificate_expiry_timestamp_seconds When the gateway's certificate stops being valid."
        echo "# TYPE easymusic_tls_certificate_expiry_timestamp_seconds gauge"
        echo "easymusic_tls_certificate_expiry_timestamp_seconds $(expiry)"
        echo "# HELP easymusic_tls_certificate_placeholder 1 while the gateway runs on a certificate of our own, waiting for a real one."
        echo "# TYPE easymusic_tls_certificate_placeholder gauge"
        echo "easymusic_tls_certificate_placeholder $waiting"
        echo "# HELP easymusic_tls_last_attempt_status 1 if the last time the authority was asked went well, 0 if not."
        echo "# TYPE easymusic_tls_last_attempt_status gauge"
        echo "easymusic_tls_last_attempt_status $1"
    } > "$STATE/tls.prom.new"
    mv "$STATE/tls.prom.new" "$STATE/tls.prom"
}

# Ask the authority. Without --force-renewal it answers only when there is something
# to do: no certificate yet, other names than the certificate has, or under a month left.
ask() {
    set -- certonly --webroot -w "$WEBROOT" --cert-name "$NAME" \
        --non-interactive --agree-tos -m "$TLS_EMAIL" \
        --keep-until-expiring --renew-with-new-domains "$@"
    for name in $(names); do
        set -- "$@" -d "$name"
    done
    set -- "$@" --server "$AUTHORITY"
    # For an authority that runs in a test and signs itself (infra/tls/test.sh). Never
    # with a real one: it would be asked without knowing that it is the one answering.
    [ "${ACME_INSECURE:-}" = "true" ] && set -- "$@" --no-verify-ssl
    certbot "$@"
}

# Whether the gateway serves the challenge folder yet: a file put there now comes back
# through it. Until it does, asking the authority only spends one of the few failed
# validations it allows an hour (the gateway starts after this container, on the
# placeholder, so at first it is not there).
gateway_answers() {
    probe="ready-$$-$(date +%s)"
    mkdir -p "$WEBROOT/.well-known/acme-challenge"
    echo "$probe" > "$WEBROOT/.well-known/acme-challenge/$probe"
    answer="$(python3 -c '
import sys, urllib.request
try:
    with urllib.request.urlopen(sys.argv[1], timeout=3) as response:
        print(response.read().decode().strip())
except Exception:
    pass
' "http://${TLS_GATEWAY:-gateway}/.well-known/acme-challenge/$probe")"
    rm -f "$WEBROOT/.well-known/acme-challenge/$probe"
    [ "$answer" = "$probe" ]
}

wait_for_gateway() {
    waited=0
    until gateway_answers; do
        if [ "$waited" -ge "${TLS_GATEWAY_WAIT_SECONDS:-600}" ]; then
            log "the gateway does not answer the challenge after ${waited}s: asking all the same"
            return 0
        fi
        [ "$waited" -eq 0 ] && log "waiting for the gateway to answer the challenge before asking"
        sleep 5
        waited=$((waited + 5))
    done
}

attempt() {
    wait_for_gateway
    if ask "$@" > "$STATE/last.log" 2>&1; then
        deploy
        write_metrics 1
        return 0
    fi
    log "the authority did not give a certificate:"
    tail -n 8 "$STATE/last.log" | sed 's/^/    /'
    write_metrics 0
    return 1
}

command="${1:-run}"
case "$command" in
    status)
        [ -f "$LIVE/.placeholder" ] && echo "waiting for a certificate: the gateway is on one of our own"
        echo "names: $(names | tr '\n' ' ')"
        echo "authority: $AUTHORITY"
        echo "issued by: $(openssl x509 -noout -issuer -in "$LIVE/fullchain.pem" | sed 's/^issuer= *//')"
        echo "valid until: $(date -u -d "@$(expiry)" +%Y-%m-%dT%H:%M:%SZ)"
        exit 0
        ;;
    check)
        # One line after a deployment, as infra/deploy/release.sh check prints them; FAIL
        # is exit status 1. A certificate is asked for at start: the first takes a minute.
        if [ -f "$LIVE/.placeholder" ]; then
            echo "warn  certs: no certificate from $AUTHORITY yet, the gateway is on one of our own (logs certs)"
            exit 0
        fi
        left="$(( ($(expiry) - $(date +%s)) / 86400 ))"
        if [ "$left" -lt "${TLS_CHECK_MIN_DAYS:-14}" ]; then
            echo "FAIL  certs: the certificate runs out in $left days and is not renewed (logs certs)"
            exit 1
        fi
        echo "ok    certs: $(names | tr '\n' ' ')valid for $left more days"
        exit 0
        ;;
    renew-now)
        require_settings
        attempt --force-renewal
        exit $?
        ;;
    run) ;;
    *)
        die "unknown command '$command': run, renew-now, status or check"
        ;;
esac

require_settings
[ -s "$LIVE/fullchain.pem" ] || placeholder
write_metrics 1
python3 "$LIB/metrics.py" "$STATE" "${TLS_METRICS_PORT:-9000}" &

log "keeping a certificate for: $(names | tr '\n' ' ')"
log "the authority asked: $AUTHORITY"
while :; do
    if attempt; then
        sleep "$((${TLS_CHECK_HOURS:-12} * 3600))"
    else
        # The gateway may not be up yet, or a name may not point here yet.
        sleep "${TLS_RETRY_SECONDS:-300}"
    fi
done
