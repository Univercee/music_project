#!/bin/sh
# Prometheus, with the address people open it at worked out at start: its links (in
# alerts, in its own pages) must point there. PROMETHEUS_EXTERNAL_URL, when set, wins;
# then dev.<domain>/prometheus/ of an installation with hosts; then its own port.
set -eu
# shellcheck disable=SC1091 # mounted from infra/monitoring/public-url.sh
. /etc/monitoring/public-url.sh

external="${PROMETHEUS_EXTERNAL_URL:-$(dev_url prometheus)}"
# The gateway strips the prefix, so the routes stay at /.
exec /bin/prometheus "$@" \
    --web.external-url="${external:-http://localhost:9090}" \
    --web.route-prefix=/
