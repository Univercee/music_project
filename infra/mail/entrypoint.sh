#!/bin/sh
# What the mail container does:
#
#   run             send the application's mail, signed; with MAIL_MAILBOXES, receive
#                   for them too (the default)
#   dns             print the records the domain needs for its mail to be trusted
#   status          say what is in the queue, which key signs, what the mailboxes hold
#   healthy         whether it is ready to take mail (the image's health check)
#   check           the same, and whether mail waits, in a line or two (after a deployment)
#   password NAME   set the password of the mailbox NAME@domain, read from the input
#
# Sending: mail is taken from the networks of the stack, and only from an address of the
# installation's own domain; it goes straight to the recipients' servers (or to
# MAIL_RELAYHOST, if one is given), signed with DKIM.
#
# Receiving (MAIL_MAILBOXES, docker-compose.mail-inbox.yml): the domain's mail exchanger
# is this container. Port 25 takes mail from the internet for the mailboxes and their
# aliases (MAIL_ALIASES) only, after postscreen and Rspamd; Dovecot keeps it and serves
# it over IMAP with TLS (993); port 587 sends from a mail client, signed in, from the
# client's own address only. Without MAIL_MAILBOXES none of this runs.
set -eu

LIB=/usr/local/lib/mail
DKIM=/var/lib/dkim
STATE=/var/lib/mail
USERS=/var/lib/mail-users/passwd
LIVE=/etc/tls/live
TLS=/etc/mail-tls
DOMAIN="${MAIL_DOMAIN:-${BASE_DOMAIN:-}}"
HOSTNAME_="${MAIL_HOSTNAME:-mail.${DOMAIN}}"
SELECTOR="${MAIL_DKIM_SELECTOR:-mail}"
KEY="$DKIM/$SELECTOR.private"
RECORD="$DKIM/$SELECTOR.txt"
MAILBOXES="$(echo "${MAIL_MAILBOXES:-}" | tr ',' ' ')"
ALIASES="$(echo "${MAIL_ALIASES:-}" | tr ',' ' ')"

log() { echo "$(date -u +%Y-%m-%dT%H:%M:%SZ) $*"; }
die() {
    log "ERROR $*"
    exit 1
}

require_domain() {
    [ -n "$DOMAIN" ] || die "no domain to send from: set APP_BASE_DOMAIN (or MAIL_DOMAIN)"
}

receiving() { [ -n "$(echo "$MAILBOXES" | tr -d ' ')" ]; }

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

# The address Docker's own gateway has on the stack's networks. A connection to a
# published port may arrive from it (docker-proxy), so it is the internet, not the stack.
docker_gateways() {
    ip -o -f inet addr show | awk '$2 != "lo" { print $4 }' | while read -r address; do
        python3 -c "import ipaddress, sys; print(next(ipaddress.ip_interface(sys.argv[1]).network.hosts()))" "$address"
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
    cat > /etc/opendkim/opendkim.conf << EOF
Syslog                  no
LogWhy                  yes
UserID                  opendkim:opendkim
Socket                  inet:8891@127.0.0.1
Mode                    s
Domain                  $DOMAIN
Selector                $SELECTOR
KeyFile                 $KEY
# Relaxed for the body too: a line's trailing spaces or a re-wrapped end changed by a
# server on the way would otherwise break the signature.
Canonicalization        relaxed/relaxed
OversignHeaders         From
InternalHosts           /etc/opendkim/internal
# What a mail client sends through port 587, signed in (master.cf, submission).
MTA                     ORIGINATING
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
        "maillog_file = /dev/stdout" \
        "disable_mime_output_conversion = yes"
    receiving && configure_receiving
    # The aliases Postfix insists on, though it delivers nothing locally.
    newaliases
    # The queue is a volume older than the image: its group postdrop may have had
    # another number in the image before (the packages of receiving added users).
    chgrp -R postdrop /var/spool/postfix/public /var/spool/postfix/maildrop 2> /dev/null || true
    postfix set-permissions > /dev/null 2>&1 || true
    postfix check
}

# --- receiving

# name@domain for each mailbox, and alias@domain -> name@domain.
check_names() {
    for name in $MAILBOXES; do
        printf '%s' "$name" | grep -Eq '^[a-z0-9._-]+$' ||
            die "MAIL_MAILBOXES: '$name' is not the name of a mailbox (letters, digits, . _ -)"
    done
    for alias in $ALIASES; do
        printf '%s' "$alias" | grep -Eq '^[a-z0-9._-]+:[a-z0-9._-]+$' ||
            die "MAIL_ALIASES: '$alias' is not alias:mailbox"
        case " $MAILBOXES " in
            *" ${alias#*:} "*) ;;
            *) die "MAIL_ALIASES: '$alias' leads to no mailbox of MAIL_MAILBOXES" ;;
        esac
    done
}

configure_receiving() {
    check_names
    gateways="$(docker_gateways)"
    : > /etc/postfix/mailboxes
    : > /etc/postfix/logins
    for name in $MAILBOXES; do
        echo "$name@$DOMAIN OK" >> /etc/postfix/mailboxes
        # Who may send as an address, signed in: its own mailbox.
        echo "$name@$DOMAIN $name@$DOMAIN" >> /etc/postfix/logins
    done
    : > /etc/postfix/virtual
    for alias in $ALIASES; do
        echo "${alias%%:*}@$DOMAIN ${alias#*:}@$DOMAIN" >> /etc/postfix/virtual
        echo "${alias%%:*}@$DOMAIN ${alias#*:}@$DOMAIN" >> /etc/postfix/logins
    done
    # Which client is the stack: those of its networks, less Docker's gateway. The
    # stack's mail is signed and not scanned; everybody else's is scanned, not signed.
    {
        for gateway in $gateways; do echo "$gateway/32 DUNNO"; done
        echo "127.0.0.0/8 from_stack"
        for network in $(networks); do echo "$network from_stack"; done
    } > /etc/postfix/stack
    {
        for gateway in $gateways; do echo "$gateway/32 inet:127.0.0.1:11332, inet:127.0.0.1:8891"; done
        echo "127.0.0.0/8 inet:127.0.0.1:8891"
        for network in $(networks); do echo "$network inet:127.0.0.1:8891"; done
    } > /etc/postfix/milters
    # Mail "from" the domain comes from the stack, or from a client signed in, never from
    # the internet as such.
    printf '/@%s$/ REJECT mail from %s is sent by its own server\n' \
        "$(echo "$DOMAIN" | sed 's/\./\\./g')" "$DOMAIN" > /etc/postfix/not-from-outside
    excluded=""
    for gateway in $gateways; do excluded="$excluded !$gateway"; done

    postconf -e \
        "mynetworks =$excluded 127.0.0.0/8 $(networks)" \
        "virtual_mailbox_domains = $DOMAIN" \
        "virtual_mailbox_maps = texthash:/etc/postfix/mailboxes" \
        "virtual_alias_maps = texthash:/etc/postfix/virtual" \
        "virtual_transport = lmtp:unix:private/dovecot-lmtp" \
        "message_size_limit = 26214400" \
        "smtpd_helo_required = yes" \
        "smtpd_restriction_classes = from_stack" \
        "from_stack = check_sender_access regexp:/etc/postfix/senders" \
        "smtpd_sender_restrictions = check_client_access cidr:/etc/postfix/stack, check_sender_access regexp:/etc/postfix/not-from-outside" \
        "smtpd_relay_restrictions = permit_mynetworks, permit_sasl_authenticated, reject_unauth_destination" \
        "smtpd_recipient_restrictions = permit_mynetworks, reject_non_fqdn_recipient, reject_unlisted_recipient" \
        "smtpd_milters = inet:127.0.0.1:11332, inet:127.0.0.1:8891" \
        "smtpd_milter_maps = cidr:/etc/postfix/milters" \
        "smtpd_sasl_type = dovecot" \
        "smtpd_sasl_path = private/auth" \
        "smtpd_sender_login_maps = texthash:/etc/postfix/logins" \
        "smtpd_tls_cert_file = $TLS/fullchain.pem" \
        "smtpd_tls_key_file = $TLS/privkey.pem" \
        "smtpd_tls_security_level = may" \
        "smtpd_tls_auth_only = yes" \
        "smtpd_tls_mandatory_protocols = >=TLSv1.2" \
        "smtpd_tls_loglevel = 1" \
        "postscreen_access_list = permit_mynetworks" \
        "postscreen_dnsbl_sites = zen.spamhaus.org=127.0.0.[2..11]*3 bl.spamcop.net=127.0.0.2*2" \
        "postscreen_dnsbl_threshold = 3" \
        "postscreen_dnsbl_action = enforce" \
        "postscreen_greet_action = enforce"
    # Port 25: postscreen first, then smtpd. Port 587: mail clients, signed in, over TLS.
    postconf -M \
        "smtp/inet=smtp inet n - n - 1 postscreen" \
        "smtpd/pass=smtpd pass - - n - - smtpd" \
        "dnsblog/unix=dnsblog unix - - n - 0 dnsblog" \
        "tlsproxy/unix=tlsproxy unix - - n - 0 tlsproxy" \
        "submission/inet=submission inet n - n - - smtpd"
    postconf -P \
        "submission/inet/syslog_name=postfix/submission" \
        "submission/inet/smtpd_tls_security_level=encrypt" \
        "submission/inet/smtpd_sasl_auth_enable=yes" \
        "submission/inet/smtpd_client_restrictions=permit_sasl_authenticated,reject" \
        "submission/inet/smtpd_sender_restrictions=reject_sender_login_mismatch,permit_sasl_authenticated,reject" \
        "submission/inet/smtpd_relay_restrictions=permit_sasl_authenticated,reject" \
        "submission/inet/smtpd_recipient_restrictions=permit_sasl_authenticated,reject" \
        "submission/inet/smtpd_milters=inet:127.0.0.1:8891" \
        "submission/inet/milter_macro_daemon_name=ORIGINATING"
}

# The certificate of the host name: the installation's own (docker-compose.tls.yml, with
# the name in TLS_EXTRA_NAMES) once there is a real one, else one of the container's own,
# made once.
certificate() {
    mkdir -p "$TLS"
    if live_certificate; then
        cat "$LIVE/privkey.pem" > "$TLS/privkey.pem.new"
        cat "$LIVE/fullchain.pem" > "$TLS/fullchain.pem.new"
        chmod 0600 "$TLS/privkey.pem.new"
        mv "$TLS/privkey.pem.new" "$TLS/privkey.pem"
        mv "$TLS/fullchain.pem.new" "$TLS/fullchain.pem"
        echo live > "$TLS/source"
    elif [ ! -s "$TLS/fullchain.pem" ]; then
        openssl req -x509 -newkey rsa:2048 -nodes -days 3650 -subj "/CN=$HOSTNAME_" \
            -addext "subjectAltName=DNS:$HOSTNAME_" \
            -keyout "$TLS/privkey.pem" -out "$TLS/fullchain.pem" 2> /dev/null
        chmod 0600 "$TLS/privkey.pem"
        echo own > "$TLS/source"
    fi
}
live_certificate() {
    [ -s "$LIVE/fullchain.pem" ] && [ -s "$LIVE/privkey.pem" ] && [ ! -e "$LIVE/.placeholder" ]
}
# A renewed certificate is taken up without a restart, as the gateway does.
follow_certificate() {
    while sleep "${MAIL_TLS_CHECK_SECONDS:-60}"; do
        live_certificate || continue
        cmp -s "$LIVE/fullchain.pem" "$TLS/fullchain.pem" && continue
        certificate
        postfix reload > /dev/null 2>&1 || true
        doveadm reload > /dev/null 2>&1 || true
        log "a new certificate is in use: $(openssl x509 -noout -enddate -in "$TLS/fullchain.pem")"
    done
}

configure_dovecot() {
    # A restarted container keeps /run: the pid of the Dovecot before may now belong to
    # another process, and Dovecot would refuse to start, "already running".
    rm -f /run/dovecot/master.pid
    cp "$LIB/inbox/dovecot.conf" /etc/dovecot/dovecot.conf
    cp "$LIB/inbox/junk.sieve" /etc/dovecot/junk.sieve
    sievec /etc/dovecot/junk.sieve
    mkdir -p "$(dirname "$USERS")"
    [ -f "$USERS" ] || : > "$USERS"
    chown root:dovecot "$USERS"
    chmod 0640 "$USERS"
    # The mailboxes, made before Dovecot does: it gives what it creates in them the same
    # permissions, readable by their group (the backup's, infra/backup/), changed by none.
    for name in $MAILBOXES; do
        mkdir -p "/var/mail/$DOMAIN/$name/Maildir"
    done
    chown -R mailbox:mailbox /var/mail
    find /var/mail -type d -exec chmod 2750 {} +
    find /var/mail -type f -exec chmod 0640 {} +
}

configure_rspamd() {
    cp "$LIB"/inbox/rspamd/* /etc/rspamd/local.d/
    mkdir -p /run/rspamd /var/lib/rspamd
    chown rspamd:rspamd /run/rspamd /var/lib/rspamd
}

# Set the password of a mailbox: a hash goes to the file Dovecot reads, never the password.
password() {
    require_domain
    name="${1:-}"
    case " $MAILBOXES " in
        *" $name "*) ;;
        *) die "which mailbox? one of MAIL_MAILBOXES: $MAILBOXES" ;;
    esac
    if [ -t 0 ]; then
        stty -echo
        printf 'password of %s@%s: ' "$name" "$DOMAIN" >&2
        read -r first
        printf '\nonce more: ' >&2
        read -r second
        stty echo
        echo >&2
        [ "$first" = "$second" ] || die "the two are not the same"
    else
        read -r first || true
    fi
    [ "${#first}" -ge 12 ] || die "a password of 12 or more characters, please"
    hash="$(doveadm pw -s ARGON2ID -p "$first")"
    unset first second
    {
        grep -v "^$name@$DOMAIN:" "$USERS" 2> /dev/null || true
        echo "$name@$DOMAIN:$hash"
    } > "$USERS.new"
    chown root:dovecot "$USERS.new"
    chmod 0640 "$USERS.new"
    mv "$USERS.new" "$USERS"
    echo "the password of $name@$DOMAIN is set"
}

# --- what is said about it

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
    cat << EOF
Records for $DOMAIN (docs/operations.md, "Почта"):

  $HOSTNAME_.              A     $ip
  $DOMAIN.                TXT   "v=spf1 ip4:$ip -all"
  $SELECTOR._domainkey.$DOMAIN.  TXT   "$public"
  _dmarc.$DOMAIN.         TXT   "v=DMARC1; p=none; adkim=s; aspf=s"
EOF
    if receiving; then
        cat << EOF
  $DOMAIN.                MX    10 $HOSTNAME_.

The domain's mail comes here: remove every other MX record of $DOMAIN (those the
registrar made, say), or part of the mail goes there.
EOF
    fi
    cat << EOF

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
    receiving || return 0
    for name in $MAILBOXES; do
        home="/var/mail/$DOMAIN/$name/Maildir"
        inbox="$(find "$home/new" "$home/cur" -type f 2> /dev/null | wc -l | tr -d ' ')"
        junk="$(find "$home/.Junk/new" "$home/.Junk/cur" -type f 2> /dev/null | wc -l | tr -d ' ')"
        echo "mailbox $name@$DOMAIN: $inbox in the inbox, $junk in Junk$(has_password "$name" || echo ', no password yet')"
    done
    echo "certificate: $(cat "$TLS/source" 2> /dev/null || echo none), $(openssl x509 -noout -enddate -in "$TLS/fullchain.pem" 2> /dev/null)"
}

# Which key signs, without showing it: a hash of its public record.
key_fingerprint() { sha256sum "$RECORD" | cut -c 1-16; }

# Dovecot runs: its master process, by its pid (it runs as /usr/sbin/dovecot, which
# pgrep -x misses; and asking its port would write a failed login to the log each time).
dovecot_runs() { kill -0 "$(cat /run/dovecot/master.pid 2> /dev/null)" 2> /dev/null; }

# Rspamd answers Postfix. It takes a minute or more to load its rules, on a share of a
# core more still; until then mail from the internet is deferred by Postfix (it comes
# again), and the stack's own mail does not pass through Rspamd at all.
rspamd_answers() { nc -z 127.0.0.1 11332 2> /dev/null; }

has_password() { grep -q "^$1@$DOMAIN:" "$USERS" 2> /dev/null; }

# Postfix's master is running (`postfix status` would say so in the log, each time).
postfix_runs() { kill -0 "$(tr -d ' ' < /var/spool/postfix/pid/master.pid 2> /dev/null)" 2> /dev/null; }

# Ready for the stack's mail, which the backend waits for: Rspamd is not needed for it.
healthy() {
    postfix_runs && pgrep -x opendkim > /dev/null && [ -s "$KEY" ] || return 1
    receiving || return 0
    dovecot_runs
}

# Whether the record in DNS is the key this server signs with: matches, differs, or
# unknown (no record yet, or DNS does not answer here). Asked once per check.
dkim_in_dns() {
    if [ -z "${DKIM_DNS:-}" ]; then
        said="$(timeout 15 opendkim-testkey -d "$DOMAIN" -s "$SELECTOR" -k "$KEY" -vvv 2>&1 || true)"
        case "$said" in
            *"keys do not match"*) DKIM_DNS=differs ;;
            *"key OK"* | *"key not secure"*) DKIM_DNS=matches ;;
            *) DKIM_DNS=unknown ;;
        esac
    fi
    echo "$DKIM_DNS"
}
dkim_in_dns_said() {
    [ "$(dkim_in_dns)" = matches ] && echo ", the same as in DNS"
    true
}

# A line or two after a deployment, as infra/deploy/release.sh check prints them; FAIL
# is exit status 1. Mail that waits is a warning: a receiver that greylists a new sender
# defers the first message on purpose, and it goes minutes later.
check() {
    if ! healthy; then
        echo "FAIL  mail: Postfix, OpenDKIM, Dovecot or the DKIM key is missing (logs mail)"
        return 1
    fi
    waiting="$(find /var/spool/postfix/deferred -type f 2> /dev/null | wc -l | tr -d ' ')"
    if [ "$waiting" -gt 0 ]; then
        why="$(postqueue -p 2> /dev/null | sed -n 's/^ *(\(.*\))$/\1/p' | sort | uniq -c | sort -rn | head -n 1 | sed 's/^ *//')"
        echo "warn  mail: $waiting messages wait to be tried again: ${why:-see postqueue -p}"
    else
        echo "ok    mail: signs with the key $(key_fingerprint)$(dkim_in_dns_said), nothing waits"
    fi
    if [ "$(dkim_in_dns)" = differs ]; then
        echo "warn  mail: the DKIM record in DNS ($SELECTOR._domainkey.$DOMAIN) is not this server's key: receivers find the signature invalid. Publish the one 'entrypoint.sh dns' prints"
    fi
    receiving || return 0
    # A container started just now may still be loading Rspamd: it is given a while.
    waited=0
    until rspamd_answers; do
        if [ "$waited" -ge "${MAIL_RSPAMD_WAIT_SECONDS:-180}" ]; then
            echo "FAIL  mail inbox: Rspamd does not answer after ${waited}s: mail from the internet is deferred (logs mail)"
            return 1
        fi
        sleep 5
        waited=$((waited + 5))
    done
    unset_passwords=""
    for name in $MAILBOXES; do
        has_password "$name" || unset_passwords="$unset_passwords $name@$DOMAIN"
    done
    if [ -n "$unset_passwords" ]; then
        echo "warn  mail inbox: no password yet for$unset_passwords: they receive, nobody can read them (entrypoint.sh password NAME)"
    elif [ "$(cat "$TLS/source" 2> /dev/null)" != live ]; then
        echo "warn  mail inbox: a certificate of its own, which mail clients do not trust: add $HOSTNAME_ to TLS_EXTRA_NAMES"
    elif ! openssl x509 -noout -checkhost "$HOSTNAME_" -in "$TLS/fullchain.pem" | grep -q 'does match'; then
        echo "warn  mail inbox: the certificate does not name $HOSTNAME_: add it to TLS_EXTRA_NAMES"
    else
        echo "ok    mail inbox: receives for $(echo "$MAILBOXES" | sed "s/\([^ ]*\)/\1@$DOMAIN/g"), certificate of $HOSTNAME_ $(openssl x509 -noout -enddate -in "$TLS/fullchain.pem" | sed 's/notAfter=/until /')"
    fi
}

command="${1:-run}"
case "$command" in
    dns) dns; exit 0 ;;
    status) status; exit 0 ;;
    healthy) healthy; exit $? ;;
    check) check; exit $? ;;
    password) password "${2:-}"; exit 0 ;;
    run) ;;
    *) die "unknown command '$command': run, dns, status, healthy, check or password NAME" ;;
esac

require_domain
dkim_key
configure_dkim
if receiving; then
    certificate
    configure_dovecot
    configure_rspamd
fi
configure_postfix
log "sending the mail of $DOMAIN as $HOSTNAME_, from the networks: $(networks)"
[ -n "${MAIL_RELAYHOST:-}" ] && log "through $MAIL_RELAYHOST"

opendkim -f -x /etc/opendkim/opendkim.conf &
helpers="$!"
if receiving; then
    rspamd -f -u rspamd -g rspamd &
    helpers="$helpers $!"
    dovecot -F &
    helpers="$helpers $!"
    follow_certificate &
    log "receiving for $(echo "$MAILBOXES" | sed "s/\([^ ]*\)/\1@$DOMAIN/g")${ALIASES:+, and $ALIASES} (certificate: $(cat "$TLS/source"))"
fi
write_metrics
python3 "$LIB/metrics.py" "$STATE" "${MAIL_METRICS_PORT:-9000}" &
(while sleep "${MAIL_METRICS_SECONDS:-30}"; do write_metrics; done) &
# A helper that is gone takes the container with it, which is started again.
(while sleep 10; do
    for helper in $helpers; do
        kill -0 "$helper" 2> /dev/null && continue
        log "ERROR OpenDKIM, Dovecot or Rspamd stopped: stopping, to be started again"
        postfix stop
        exit 0
    done
done) &
exec postfix start-fg
