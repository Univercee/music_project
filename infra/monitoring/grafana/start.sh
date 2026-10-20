#!/bin/sh
# Grafana, set up for where people open it. Behind the gateway of an installation with
# hosts (APP_BASE_DOMAIN set) it lives at dev.<domain>/grafana/, and the gateway names
# the account the backend let through (X-WEBAUTH-USER): Grafana signs that account in,
# no second password. On its own port (no domain) it keeps its own sign-in.
# GRAFANA_ROOT_URL, GRAFANA_SERVE_FROM_SUB_PATH and GRAFANA_AUTH_PROXY, when set, win.
set -eu
# shellcheck disable=SC1091 # mounted from infra/monitoring/public-url.sh
. /etc/monitoring/public-url.sh

behind="$(dev_url grafana)"
GF_SERVER_ROOT_URL="${GRAFANA_ROOT_URL:-$behind}"
if [ -n "$behind" ]; then
    GF_SERVER_SERVE_FROM_SUB_PATH="${GRAFANA_SERVE_FROM_SUB_PATH:-true}"
    GF_AUTH_PROXY_ENABLED="${GRAFANA_AUTH_PROXY:-true}"
else
    GF_SERVER_SERVE_FROM_SUB_PATH="${GRAFANA_SERVE_FROM_SUB_PATH:-false}"
    GF_AUTH_PROXY_ENABLED="${GRAFANA_AUTH_PROXY:-false}"
fi
export GF_SERVER_ROOT_URL GF_SERVER_SERVE_FROM_SUB_PATH GF_AUTH_PROXY_ENABLED
exec /run.sh "$@"
