#!/bin/sh
# The addresses the tools of monitoring give themselves (infra/monitoring/public-url.sh),
# for every kind of installation: with hosts or without, on a port or not.
#
#   sh infra/monitoring/public-url.test.sh        from the root of the repository
set -eu
cd "$(dirname "$0")/../.."

check() {
    if [ "$2" = "$3" ]; then
        echo "ok    $1"
    else
        echo "FAIL  $1: expected '$3', got '$2'"
        exit 1
    fi
}
at() {
    APP_BASE_DOMAIN="$1" APP_PUBLIC_URL="$2" sh -c '. infra/monitoring/public-url.sh; dev_url "$0"' "$3"
}

check "with hosts, a tool is at dev. of the domain" \
    "$(at example.com https://example.com prometheus)" "https://dev.example.com/prometheus/"
check "with the scheme of the public address" \
    "$(at example.com http://example.com/ alertmanager)" "http://dev.example.com/alertmanager/"
check "and its port, as on a developer's machine" \
    "$(at easymusic.localhost http://easymusic.localhost:8091 grafana)" \
    "http://dev.easymusic.localhost:8091/grafana/"
check "a public address without a scheme means https" \
    "$(at example.com example.com grafana)" "https://dev.example.com/grafana/"
check "with no public address at all, the domain is enough" \
    "$(APP_BASE_DOMAIN=example.com sh -c '. infra/monitoring/public-url.sh; dev_url prometheus')" \
    "https://dev.example.com/prometheus/"
check "without hosts, nothing: the tool keeps its own port" \
    "$(at '' https://learn.example.com prometheus)" ""

echo "all public-url checks passed"
