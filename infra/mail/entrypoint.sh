#!/bin/sh
# What the mail container does:
#
#   run       send the application's mail, signed (the default)
#   dns       print the records the domain needs for its mail to be trusted
#   status    say what is in the queue, and which key signs
#   healthy   whether it is ready to take mail (the image's health check)
#   check     the same, and whether mail waits, in one line (after a deployment)
#
# Outgoing only. Mail is taken from the networks of the stack and nowhere else, and only
# from an address of the installation's own domain; it goes straight to the recipients'
# servers (or to MAIL_RELAYHOST, if one is given), signed with DKIM. Nothing is
# received from the internet: no port is published, and the domain's mail exchanger
# is not this container.
set -eu

LIB=/usr/local/lib/mail
DKIM=/var/lib/dkim
STATE=/var/lib/mail
DOMAIN="${MAIL_DOMAIN:-${BASE_DOMAIN:-}}"
HOSTNAME_="${MAIL_HOSTNAME:-mail.${DOMAIN}}"
SELECTOR="${MAIL_DKIM_SELECTOR:-mail}"
KEY="$DKIM/$SELECTOR.private"
RECORD="$DKIM/$SELECTOR.txt"

log() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*"; }
die() {
    log "ERROR $*"
    exit 1
}

require_domain() {
    [ -n "$DOMAIN" ] || die "no domain to send from: set APP_BASE_DOMAIN (or MAIL_DOMAIN)"
}

# The networks the container is on: those of the stack, whose services may send.
networks() {
    if [ -n "${MAIL_NETWORKS:-}" ]; then
        echo "$MAIL_NETWORKS" | tr ',' ' '
        return
    fi
    ip -o -f inet addr show | awk '$2 != "lo" { print $4 }' | while read -r address; do
        # 172.18.0.5/16 is in 172.18.0.0/16: the network, not the address.
        python3 -c "import ipaddress, sys; print(ipaddress.ip_interface(sys.argv[1]).network)" "$address"
    done | sort -u | tr '\n' ' '
}

dkim_key() {
    if [ ! -s "$KEY" ]; then
        log "no DKIM key yet: making one ($SELECTOR, 2048 bits); put its record in DNS (command: dns)"
        opendkim-genkey -b 2048 -d "$DOMAIN" -s "$SELECTOR" -D "$DKIM"
    fi
    chown -R opendkim:opendkim "$DKIM"
    chmod 0600 "$KEY"
}

configure_dkim() {
    {
        echo "127.0.0.1"
        for network in $(networks); do echo "$network"; done
    } > /etc/opendkim/internal
    cat > /etc/opendkim/opendkim.conf <<EOF
Syslog                  no
LogWhy                  yes
UserID                  opendkim:opendkim
Socket                  inet:8891@127.0.0.1
Mode                    s
Domain                  $DOMAIN
Selector                $SELECTOR
KeyFile                 $KEY
Canonicalization        relaxed/simple
OversignHeaders         From
InternalHosts           /etc/opendkim/internal
EOF
}

configure_postfix() {
    # Mail from an address of the domain only: nobody uses this to send as somebody else.
    printf '/@%s$/ OK\n/./ REJECT the sender must be an address of %s\n' \
        "$(echo "$DOMAIN" | sed 's/\./\\./g')" "$DOMAIN" > /etc/postfix/senders
    postconf -e \
        "myhostname = $HOSTNAME_" \
        "mydomain = $DOMAIN" \
        "myorigin = $DOMAIN" \
        "inet_interfaces = all" \
        "inet_protocols = ipv4" \
        "mydestination =" \
        "local_recipient_maps =" \
        "local_transport = error:this server delivers no mail locally" \
        "relay_domains =" \
        "mynetworks = 127.0.0.0/8 $(networks)" \
        "smtpd_relay_restrictions = permit_mynetworks, reject" \
        "smtpd_recipient_restrictions = permit_mynetworks, reject" \
        "smtpd_sender_restrictions = check_sender_access regexp:/etc/postfix/senders" \
        "smtpd_banner = \$myhostname ESMTP" \
        "disable_vrfy_command = yes" \
        "message_size_limit = 1048576" \
        "relayhost = ${MAIL_RELAYHOST:-}" \
        "smtp_tls_security_level = may" \
        "smtp_tls_CAfile = /etc/ssl/certs/ca-certificates.crt" \
        "smtp_tls_loglevel = 1" \
        "smtpd_milters = inet:127.0.0.1:8891" \
        "non_smtpd_milters = inet:127.0.0.1:8891" \
        "milter_default_action = tempfail" \
        "maillog_file = /dev/stdout"
    # The aliases Postfix insists on, though it delivers nothing here.
    newaliases
    postfix set-permissions > /dev/null 2>&1 || true
    postfix check
}

# What Prometheus reads: the queue, and whether there is a key to sign with.
write_metrics() {
    count() { find "/var/spool/postfix/$1" -type f 2> /dev/null | wc -l | tr -d ' '; }
    key=0
    [ -s "$KEY" ] && key=1
    {
        echo "# HELP easymusic_mail_queue_messages Messages waiting to be sent: being sent now (active), or to be tried again (deferred)."
        echo "# TYPE easymusic_mail_queue_messages gauge"
        echo "easymusic_mail_queue_messages{queue=\"active\"} $(count active)"
        echo "easymusic_mail_queue_messages{queue=\"deferred\"} $(count deferred)"
        echo "# HELP easymusic_mail_dkim_key_present 1 if there is a key to sign the mail with."
        echo "# TYPE easymusic_mail_dkim_key_present gauge"
        echo "easymusic_mail_dkim_key_present $key"
    } > "$STATE/mail.prom.new"
    mv "$STATE/mail.prom.new" "$STATE/mail.prom"
}

dns() {
    require_domain
    [ -s "$RECORD" ] || die "no DKIM key yet: start the container first"
    # The key as one string: the record opendkim-genkey writes is split for zone files.
    public="$(tr -d '\n' < "$RECORD" | sed 's/.*([[:space:]]*//; s/[[:space:]]*).*//; s/"[[:space:]]*"//g; s/"//g; s/[[:space:]]\{1,\}/ /g')"
    ip="${MAIL_PUBLIC_IP:-<the address of this server>}"
    cat <<EOF
Records for $DOMAIN (docs/operations.md, "Почта"):

  $HOSTNAME_.              A     $ip
  $DOMAIN.                TXT   "v=spf1 ip4:$ip -all"
  $SELECTOR._domainkey.$DOMAIN.  TXT   "$public"
  _dmarc.$DOMAIN.         TXT   "v=DMARC1; p=none; adkim=s; aspf=s"

And at the hosting provider, the reverse record (PTR) of $ip: $HOSTNAME_

Some DNS panels take a TXT value of at most 255 characters: give them the DKIM value
in parts, as they ask, without the quotes.
EOF
}

status() {
    require_domain
    echo "domain: $DOMAIN, host name: $HOSTNAME_, DKIM selector: $SELECTOR"
    if [ -s "$KEY" ]; then
        echo "DKIM key: $(key_fingerprint)"
    else
        echo "DKIM key: none yet"
    fi
    echo "queue: $(postqueue -p 2> /dev/null | tail -n 1)"
}

# Which key signs, without showing it: a hash of its public record.
key_fingerprint() { sha256sum "$RECORD" | cut -c 1-16; }

healthy() {
    postfix status > /dev/null 2>&1 && pgrep -x opendkim > /dev/null && [ -s "$KEY" ]
}

# One line after a deployment, as infra/deploy/release.sh check prints them; FAIL is
# exit status 1. Mail that waits is a warning: a receiver that greylists a new sender
# defers the first message on purpose, and it goes minutes later.
check() {
    if ! healthy; then
        echo "FAIL  mail: Postfix, OpenDKIM or the DKIM key is missing (logs mail)"
        return 1
    fi
    waiting="$(find /var/spool/postfix/deferred -type f 2> /dev/null | wc -l | tr -d ' ')"
    if [ "$waiting" -gt 0 ]; then
        why="$(postqueue -p 2> /dev/null | sed -n 's/^ *(\(.*\))$/\1/p' | sort | uniq -c | sort -rn | head -n 1 | sed 's/^ *//')"
        echo "warn  mail: $waiting messages wait to be tried again: ${why:-see postqueue -p}"
        return 0
    fi
    echo "ok    mail: signs with the key $(key_fingerprint), nothing waits"
}

command="${1:-run}"
case "$command" in
    dns) dns; exit 0 ;;
    status) status; exit 0 ;;
    healthy) healthy; exit $? ;;
    check) check; exit $? ;;
    run) ;;
    *) die "unknown command '$command': run, dns, status, healthy or check" ;;
esac

require_domain
dkim_key
configure_dkim
configure_postfix
log "sending the mail of $DOMAIN as $HOSTNAME_, from the networks: $(networks)"
[ -n "${MAIL_RELAYHOST:-}" ] && log "through $MAIL_RELAYHOST"

opendkim -f -x /etc/opendkim/opendkim.conf &
write_metrics
python3 "$LIB/metrics.py" "$STATE" "${MAIL_METRICS_PORT:-9000}" &
(while sleep "${MAIL_METRICS_SECONDS:-30}"; do write_metrics; done) &
exec postfix start-fg
