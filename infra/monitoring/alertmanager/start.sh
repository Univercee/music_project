#!/bin/sh
# Alertmanager does not read its settings from the environment, so the
# configuration is written here, at start, from the template that fits.
#
# With TG_BOT_TOKEN and TG_BOT_ADMIN_ID set, alerts go to that Telegram chat.
# Without them they are raised and shown (here and in Grafana) and nobody is told.
set -eu
# shellcheck disable=SC1091 # mounted from infra/monitoring/public-url.sh
. /etc/monitoring/public-url.sh

config=/tmp/alertmanager.yml

if [ -n "${TG_BOT_TOKEN:-}" ] && [ -n "${TG_BOT_ADMIN_ID:-}" ]; then
    case "$TG_BOT_ADMIN_ID" in
        *[!0-9-]*) echo "TG_BOT_ADMIN_ID must be the numeric id of a chat" >&2; exit 1 ;;
    esac
    # The token is kept out of the configuration (and of anything that prints it).
    umask 077
    printf '%s' "$TG_BOT_TOKEN" > /tmp/telegram-token
    sed -e "s|__CHAT_ID__|${TG_BOT_ADMIN_ID}|" /etc/alertmanager/telegram.yml > "$config"
    echo "alerts are sent to Telegram chat ${TG_BOT_ADMIN_ID}"
else
    cp /etc/alertmanager/silent.yml "$config"
    echo "TG_BOT_TOKEN and TG_BOT_ADMIN_ID are not set: alerts are shown, nobody is notified"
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
