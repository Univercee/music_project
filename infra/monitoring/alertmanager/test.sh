#!/bin/sh
# Who Alertmanager tells (start.sh), for each way an installation may be set up: the
# configuration it writes passes amtool and says what it should; settings that cannot
# work stop it, said in a word and without their secrets.
#
#   sh infra/monitoring/alertmanager/test.sh        from the root of the repository
#
# Needs Docker only. The alerts delivered, through a proxy and by mail:
# infra/telegram-test/test.sh.
set -eu
cd "$(dirname "$0")/../../.."
# Git Bash on Windows would rewrite the paths in the commands below.
export MSYS_NO_PATHCONV=1
# The directory as Docker takes it on any machine (Git Bash's own path would not do).
monitoring="$(cd infra/monitoring && (pwd -W 2> /dev/null || pwd))"
names="TG_BOT_TOKEN TG_BOT_ADMIN_ID TG_PROXY_URL ALERTS_EMAIL ALERTS_SMARTHOST ALERTS_MAIL_FROM ALERTS_SMTP_USERNAME ALERTS_SMTP_PASSWORD APP_NAME APP_BASE_DOMAIN APP_PUBLIC_URL ALERTS_DOCS_URL"

check() {
    if [ "$2" = "$3" ]; then
        echo "ok    $1"
    else
        echo "FAIL  $1: expected '$3', got '$2'"
        exit 1
    fi
}
# start.sh check with these settings (NAME=VALUE...) and nothing else: what it says
# (its errors too, in the same stream: Docker would not keep the order of two),
# then "---" and the configuration it wrote. Fails as start.sh does.
run() {
    (
        # shellcheck disable=SC2086 # one word per name
        unset $names
        for setting in "$@"; do export "${setting?}"; done
        # shellcheck disable=SC2046 # -e NAME: passed only if set here
        docker run --rm $(for name in $names; do printf -- '-e %s ' "$name"; done) \
            -v "$monitoring/alertmanager:/etc/alertmanager:ro" \
            -v "$monitoring/public-url.sh:/etc/monitoring/public-url.sh:ro" \
            --entrypoint /bin/sh prom/alertmanager:v0.28.1 \
            -c '/bin/sh /etc/alertmanager/start.sh check 2>&1; status=$?; echo ---; cat /tmp/alertmanager.yml
                cat /tmp/alertmanager-templates/docs.tmpl 2> /dev/null; exit $status' 2>&1
    )
}
# Alertmanager set up with these settings, which amtool must have taken: what start.sh
# said is in $said, the configuration it wrote in $written.
config() {
    if ! out="$(run "$@")"; then
        echo "FAIL  amtool did not take the configuration written with $*:"
        echo "$out"
        exit 1
    fi
    said="$(echo "$out" | sed '/^---$/,$d')"
    written="$(echo "$out" | sed '1,/^---$/d')"
}
# A setting that cannot work stops Alertmanager: says $2, and never the secret $3.
refused() {
    description="$1"
    expected="$2"
    secret="$3"
    shift 3
    if out="$(run "$@")"; then
        echo "FAIL  $description: it started"
        exit 1
    fi
    said="$(echo "$out" | sed '/^---$/,$d')"
    check "$description" "$(echo "$said" | grep -c "$expected")" "1"
    [ -z "$secret" ] || check "  and does not show the secret" "$(echo "$out" | grep -c "$secret" || true)" "0"
}
has() { echo "$1" | grep -cF -- "$2" || true; }

# --- nobody
config
check "with nothing set, alerts are only shown" "$(has "$said" "nobody is told")" "1"
check "  the receiver tells nobody" "$(has "$written" "_configs:")" "0"

# --- a Telegram chat
config TG_BOT_TOKEN=123:s3cret-token TG_BOT_ADMIN_ID=-100500
check "with a bot and a chat, alerts go to the chat" "$(has "$written" "chat_id: -100500")" "1"
check "  straight to Telegram" "$(has "$written" "proxy_url")" "0"
check "  the token is not in the configuration, but in a file of its own" \
    "$(has "$written" "s3cret-token")$(has "$written" "bot_token_file: /tmp/telegram-token")" "01"
check "  and it says so" "$(has "$said" "alerts are sent to: Telegram chat -100500")" "1"

config TG_BOT_TOKEN=123:token TG_BOT_ADMIN_ID=1 TG_PROXY_URL=http://easymusic:s3cret@proxy.example:3128
check "through a proxy, where Telegram is blocked" \
    "$(has "$written" "proxy_url: 'http://easymusic:s3cret@proxy.example:3128'")" "1"
check "  it says which, without its password" \
    "$(has "$said" "through the proxy proxy.example:3128")$(has "$said" "s3cret")" "10"

# --- mail
config ALERTS_EMAIL="team@example.com, ops@example.com" APP_BASE_DOMAIN=example.com
check "with addresses, alerts go by mail" \
    "$(has "$written" "to: 'team@example.com, ops@example.com'")" "1"
check "  from the address the application sends from" \
    "$(has "$written" "from: 'EasyMusic <noreply@example.com>'")" "1"
check "  through the installation's own mail server, which needs no account" \
    "$(has "$written" "smarthost: 'mail:25'")$(has "$written" "require_tls: false")$(has "$written" "auth_")" "110"
check "  and only by mail" "$(has "$written" "telegram_configs")" "0"

config ALERTS_EMAIL=team@example.com ALERTS_MAIL_FROM=me@gmail.com \
    ALERTS_SMARTHOST=smtp.gmail.com:587 ALERTS_SMTP_USERNAME=me@gmail.com ALERTS_SMTP_PASSWORD=s3cret-app-password
check "through another server, with an account, over TLS only" \
    "$(has "$written" "auth_username: 'me@gmail.com'")$(has "$written" "require_tls: true")" "11"
check "  its password is not in the configuration, but in a file of its own" \
    "$(has "$written" "s3cret")$(has "$written" "auth_password_file: /tmp/smtp-password")" "01"

config APP_NAME="O'Brien School" APP_BASE_DOMAIN=example.com ALERTS_EMAIL=team@example.com
check "a name with a quote in it is still valid YAML, and names the sender" \
    "$(has "$written" "from: 'O''Brien School <noreply@example.com>'")" "1"

# --- both
config TG_BOT_TOKEN=123:token TG_BOT_ADMIN_ID=1 ALERTS_EMAIL=team@example.com APP_BASE_DOMAIN=example.com
check "with both, alerts go to the chat and by mail" \
    "$(has "$written" "telegram_configs:")$(has "$written" "email_configs:")" "11"
check "  and it says so" "$(has "$said" "Telegram chat 1, and mail to team@example.com")" "1"

# --- what to do, linked
config TG_BOT_TOKEN=123:token TG_BOT_ADMIN_ID=1 APP_BASE_DOMAIN=example.com APP_PUBLIC_URL=https://example.com
check "with hosts, what to do is a link to the installation's own documentation"     "$(has "$written" '<a href="https://dev.example.com/docs/monitoring/#{{ .Annotations.runbook }}">')" "1"
config TG_BOT_TOKEN=123:token TG_BOT_ADMIN_ID=1 ALERTS_DOCS_URL=https://docs.example.org/monitoring/
check "  or to the documentation named"     "$(has "$written" '<a href="https://docs.example.org/monitoring/#{{ .Annotations.runbook }}">')" "1"
config TG_BOT_TOKEN=123:token TG_BOT_ADMIN_ID=1
check "  and without either, the section is named"     "$(has "$written" '"docs.link" }}docs/monitoring.md#{{ .Annotations.runbook }}')$(has "$written" '<a ')" "10"

# --- what cannot work
refused "a chat that is not a number stops it" "numeric id" "" \
    TG_BOT_TOKEN=123:token TG_BOT_ADMIN_ID=@channel
refused "a proxy Alertmanager cannot use stops it" "TG_PROXY_URL is not" "s3cret" \
    TG_BOT_TOKEN=123:token TG_BOT_ADMIN_ID=1 TG_PROXY_URL=http://easymusic:s3cret@proxy.example:port
refused "mail from nobody stops it" "set ALERTS_MAIL_FROM" "" ALERTS_EMAIL=team@example.com

echo "all Alertmanager checks passed"
