#!/bin/sh
# Alertmanager does not read its settings from the environment, so the configuration
# is written here, at each start: the routes of routes.yml, and who is told.
#
#   Telegram  TG_BOT_TOKEN and TG_BOT_ADMIN_ID: a bot and its chat. Through the HTTP
#             proxy TG_PROXY_URL where the server cannot reach Telegram itself.
#   mail      ALERTS_EMAIL: the addresses, comma-separated. Handed to ALERTS_SMARTHOST,
#             the installation's own mail server (mail:25) unless said.
#
# Both, either, or neither: then alerts are raised and shown (here and in Grafana),
# and nobody is told.
#
#   start.sh [FLAGS...]   write it, and run Alertmanager
#   start.sh check        write it, and check it with amtool (infra/monitoring/alertmanager/test.sh)
set -eu
# shellcheck disable=SC1091 # mounted from infra/monitoring/public-url.sh
. /etc/monitoring/public-url.sh

config=/tmp/alertmanager.yml
# The secrets are kept out of the configuration (and of anything that prints it).
umask 077

# A value as YAML reads it, whatever is in it: in single quotes, doubled inside.
quoted() {
    printf "'%s'" "$(printf '%s' "$1" | sed "s/'/''/g")"
}

telegram() {
    case "$TG_BOT_ADMIN_ID" in
        *[!0-9-]*)
            echo "TG_BOT_ADMIN_ID must be the numeric id of a chat" >&2
            exit 1
            ;;
    esac
    printf '%s' "$TG_BOT_TOKEN" > /tmp/telegram-token
    cat << EOF
    telegram_configs:
      - bot_token_file: /tmp/telegram-token
        chat_id: $TG_BOT_ADMIN_ID
        parse_mode: HTML
        send_resolved: true
        message: '{{ template "telegram.message" . }}'
EOF
    [ -n "${TG_PROXY_URL:-}" ] || return 0
    # Alertmanager would print an address it cannot read, password and all.
    if ! printf '%s' "$TG_PROXY_URL" | grep -Eq '^http://([^:@/]+:[^@/]+@)?[^:@/]+:[0-9]+/?$'; then
        echo "TG_PROXY_URL is not http://user:password@host:port" >&2
        exit 1
    fi
    cat << EOF
        http_config:
          proxy_url: $(quoted "$TG_PROXY_URL")
EOF
}

email() {
    from="${ALERTS_MAIL_FROM:-}"
    if [ -z "$from" ]; then
        if [ -z "${APP_BASE_DOMAIN:-}" ]; then
            echo "ALERTS_EMAIL is set, and nothing says whom the alerts come from: set ALERTS_MAIL_FROM" >&2
            exit 1
        fi
        # The address the application itself sends from (docker-compose.mail.yml).
        from="${APP_NAME:-EasyMusic} <noreply@$APP_BASE_DOMAIN>"
    fi
    subject="[${APP_NAME:-EasyMusic}] {{ template \"email.subject\" . }}"
    cat << EOF
    email_configs:
      - to: $(quoted "$ALERTS_EMAIL")
        from: $(quoted "$from")
        smarthost: $(quoted "${ALERTS_SMARTHOST:-mail:25}")
        send_resolved: true
        headers:
          Subject: $(quoted "$subject")
EOF
    if [ -n "${ALERTS_SMTP_USERNAME:-}" ]; then
        # An account on a server elsewhere: its password never travels in the clear.
        printf '%s' "${ALERTS_SMTP_PASSWORD:-}" > /tmp/smtp-password
        cat << EOF
        auth_username: $(quoted "$ALERTS_SMTP_USERNAME")
        auth_password_file: /tmp/smtp-password
        require_tls: true
EOF
    else
        # The installation's own server, inside its network: no account, nothing to hide.
        echo "        require_tls: false"
    fi
}

# What an alert says to do is a section of docs/monitoring.md: a link to it on the
# installation's own documentation (dev.<domain>/docs/, docker-compose.hosts.yml), or
# ALERTS_DOCS_URL, the page of monitoring.md elsewhere; without either, its name.
docs_link() {
    page="${ALERTS_DOCS_URL:-}"
    if [ -z "$page" ] && [ -n "$(dev_url docs)" ]; then
        page="$(dev_url docs)monitoring/"
    fi
    case "$page" in
        *'"'* | *'<'* | *'>'* | *'{'* | *'}'*)
            echo "ALERTS_DOCS_URL is not an address: the alerts name the section without a link" >&2
            page=""
            ;;
    esac
    mkdir -p /tmp/alertmanager-templates
    if [ -n "$page" ]; then
        echo "{{ define \"docs.link\" }}<a href=\"$page#{{ .Annotations.runbook }}\">docs/monitoring.md#{{ .Annotations.runbook }}</a>{{ end }}"
    else
        echo '{{ define "docs.link" }}docs/monitoring.md#{{ .Annotations.runbook }}{{ end }}'
    fi > /tmp/alertmanager-templates/docs.tmpl
}
docs_link

told=""
{
    cat /etc/alertmanager/routes.yml
    echo
    echo "receivers:"
    echo "  - name: team"
    if [ -n "${TG_BOT_TOKEN:-}" ] && [ -n "${TG_BOT_ADMIN_ID:-}" ]; then
        telegram
        # Where the proxy is, without its password.
        through="$(printf '%s' "${TG_PROXY_URL:-}" | sed -E 's|^http://([^@]*@)?||; s|/$||')"
        told="Telegram chat $TG_BOT_ADMIN_ID${through:+ through the proxy $through}"
    fi
    if [ -n "${ALERTS_EMAIL:-}" ]; then
        email
        told="${told:+$told, and }mail to $ALERTS_EMAIL"
    fi
} > "$config"

if [ -n "$told" ]; then
    echo "alerts are sent to: $told"
else
    echo "TG_BOT_TOKEN and TG_BOT_ADMIN_ID, or ALERTS_EMAIL, are not set: alerts are shown, nobody is told"
fi

if [ "${1:-}" = check ]; then
    exec amtool check-config "$config"
fi

# Where people open it: ALERTMANAGER_EXTERNAL_URL, when set; then dev.<domain>/alertmanager/
# of an installation with hosts; then its own port. Its links in the alerts point there.
external="${ALERTMANAGER_EXTERNAL_URL:-$(dev_url alertmanager)}"
external="${external:-http://localhost:9093}"

exec /bin/alertmanager \
    --config.file="$config" \
    --storage.path=/alertmanager \
    --web.external-url="$external" \
    --web.route-prefix=/ \
    "$@"
