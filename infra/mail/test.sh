#!/bin/sh
# The mail container, end to end, in a stack of its own (docker-compose.mail-test.yml):
# a message of the domain goes out signed, and the signature checks against the record
# the container prints for DNS; a message from another domain, or from outside the
# stack's network, does not go out; a next hop that is away keeps the message waiting,
# and it goes when the hop is back; a restart keeps the key. Then the same container
# receiving (MAIL_MAILBOXES): the internet's mail for its mailboxes is kept and read
# over IMAP, spam is refused or filed in Junk, a mail client sends signed in, and
# nothing else gets through.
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
inbox() {
    compose exec -T inbox /bin/sh /usr/local/lib/mail/entrypoint.sh "$@"
}
# The internet: a server of another domain, or a mail client away from the stack.
outsider() {
    compose exec -T outsider python3 /test/client.py "$@"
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
compose build --quiet mail inbox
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

# --- receiving: what the internet sends to the mailboxes
OFFICIAL=official@easymusic.test
SECRET=a-password-for-the-test
# On the share of a core the server gives it, Rspamd loads for a minute or more: the
# container is ready for the stack's mail before that, and the check waits for Rspamd.
check "the container is healthy while Rspamd may still be loading"     "$(docker inspect -f '{{.State.Health.Status}}' "$(compose ps -q inbox)")" "healthy"
check "and the check after a deployment waits for Rspamd" "$(inbox check | grep -c '^FAIL')" "0"
check "being asked whether it is healthy writes nothing to the log"     "$(compose logs --no-color inbox | grep -c 'Login aborted' || true)" "0"
check "mail from the internet to the mailbox is taken, before it has a password" \
    "$(outsider send friend@outside.test "$OFFICIAL" inbox 'Hello from outside')" "sent"
check "the check says the mailbox has no password yet" \
    "$(inbox check | grep -c '^warn  mail inbox: no password yet for official@easymusic.test')" "1"
check "a short password is refused" \
    "$(echo short | inbox password official 2>&1 | grep -c '12 or more')" "1"
check "nor is there a mailbox of another name" \
    "$(echo "$SECRET" | inbox password anybody 2>&1 | grep -c 'which mailbox')" "1"
check "the password of the mailbox is set, from the input" \
    "$(echo "$SECRET" | inbox password official)" "the password of $OFFICIAL is set"
check "and only a hash of it is kept" \
    "$(compose exec -T inbox cat /var/lib/mail-users/passwd | grep -c "$SECRET" || true)" "0"

check "and so is mail to postmaster@ and abuse@, which go to it" \
    "$(outsider send friend@outside.test postmaster@easymusic.test inbox 'For the postmaster')$(outsider send friend@outside.test abuse@easymusic.test inbox 'For abuse')" "sentsent"
check "mail to an address that is not a mailbox is refused at once" \
    "$(outsider send friend@outside.test nobody@easymusic.test inbox 'For nobody' | cut -d ' ' -f 1)" "refused"
check "nobody relays through it to another domain" \
    "$(outsider send friend@outside.test anna@example.com inbox 'Relay me' | cut -d ' ' -f 1)" "refused"
check "nor sends from the internet as the domain itself" \
    "$(outsider send noreply@easymusic.test "$OFFICIAL" inbox 'Pretending' | cut -d ' ' -f 1)" "refused"
check "spam is refused" \
    "$(outsider send friend@outside.test "$OFFICIAL" inbox 'XJS*C4JDBQADN1.NSBN3*2IDNEN*GTUBE-STANDARD-ANTI-UBE-TEST-EMAIL*C.34X' | cut -d ' ' -f 1)" "refused"
check "what may be spam is taken, to go to Junk" \
    "$(outsider send friend@outside.test "$OFFICIAL" inbox 'YJS*C4JDBQADN1.NSBN3*2IDNEN*GTUBE-STANDARD-ANTI-UBE-TEST-EMAIL*C.34X')" "sent"
check "the application's own mail to the mailbox is taken too" \
    "$(client send noreply@easymusic.test "$OFFICIAL" inbox 'From the application')" "sent"
until_is "it is all kept: three in the inbox from outside, one from the application, one in Junk" \
    "outsider read $OFFICIAL $SECRET | head -n 1" "inbox=4 junk=1"
check "  what may be spam is in Junk" \
    "$(outsider read "$OFFICIAL" "$SECRET" | grep -c '^junk: YJS')" "1"
check "  kept readable by the group of the backup, and by nobody else" \
    "$(compose exec -T inbox sh -c 'find /var/mail -type f -path "*/new/*" -exec stat -c %a {} +' | sort -u | tr -d '\r')" "640"
check "a wrong password reads nothing" \
    "$(outsider read "$OFFICIAL" a-guess-of-somebody | cut -d ' ' -f 1)" "refused"
check "nothing went to the next hop meanwhile" "$(client count)" "1"
check "Docker's gateway is not taken for the stack: a published port may hand it the internet" \
    "$(compose exec -T inbox postconf -h mynetworks | cut -d ' ' -f 1-2)" "!172.31.250.1 !172.31.251.1"

# --- a mail client sends, signed in
check "without signing in, a client sends nothing" \
    "$(outsider submit "$OFFICIAL" '' "$OFFICIAL" anna@example.com | cut -d ' ' -f 1)" "refused"
check "signed in, from its own address, it does" \
    "$(outsider submit "$OFFICIAL" "$SECRET" "$OFFICIAL" anna@example.com)" "sent"
until_is "and the message goes out" "client count" "2"
inbox_record="$(inbox dns | sed -n 's/.*_domainkey\.easymusic\.test\. *TXT *"\(.*\)"$/\1/p')"
check "  signed, as the application's mail is" "$(client verify "$inbox_record")" "valid"
check "not as another address, though signed in" \
    "$(outsider submit "$OFFICIAL" "$SECRET" noreply@easymusic.test anna@example.com | cut -d ' ' -f 1)" "refused"
check "the domain's records now name it as the mail exchanger" \
    "$(inbox dns | grep -c 'MX    10 mail.easymusic.test.')" "1"
check "the check says it receives, and that its certificate is its own" \
    "$(inbox check | grep -c '^warn  mail inbox: a certificate of its own')" "1"

# --- the installation's certificate (docker-compose.tls.yml) is taken up as it comes
compose exec -T inbox sh -c 'mkdir -p /etc/tls/live && openssl req -x509 -newkey rsa:2048 -nodes -days 90     -subj /CN=mail.easymusic.test -addext subjectAltName=DNS:mail.easymusic.test     -keyout /etc/tls/live/privkey.pem -out /etc/tls/live/fullchain.pem 2> /dev/null'
live="$(compose exec -T inbox openssl x509 -noout -serial -in /etc/tls/live/fullchain.pem | tr -d '\r')"
served() {
    compose exec -T inbox sh -c 'echo | openssl s_client -connect 127.0.0.1:993 2> /dev/null | openssl x509 -noout -serial' | tr -d '\r'
}
until_is "a certificate of the installation is served over IMAP, without a restart" "served" "$live"
check "and the check finds it real, and naming the mail server"     "$(inbox check | grep -c '^ok    mail inbox: receives for official@easymusic.test, certificate of mail.easymusic.test')" "1"

# --- a restart keeps the mail and the password
compose restart inbox > /dev/null 2>&1
compose up -d --wait inbox > /dev/null 2>&1
# Dovecot takes its port a moment after the container is up again, as a client would see.
until_is "after a restart, the mail and the password are kept" \
    "outsider read $OFFICIAL $SECRET 2> /dev/null | head -n 1" "inbox=4 junk=1"

echo "all mail checks passed"
