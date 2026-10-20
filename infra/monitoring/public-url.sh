# Where people open a tool of monitoring, sourced by the start scripts of Prometheus,
# Alertmanager and Grafana (they need to know it to build their own links).
#
#   . /etc/monitoring/public-url.sh
#   dev_url prometheus      # https://dev.example.com/prometheus/, or nothing
#
# With hosts of its own (APP_BASE_DOMAIN set), the tools are behind the gateway at
# dev.<domain>/<tool>/ (infra/gateway/hosts.conf), with the scheme and the port of
# APP_PUBLIC_URL, as Settings.host_url("dev") of the backend says. Without a domain they
# are on ports of their own, and nothing is printed: the caller keeps its own default.

dev_url() {
    [ -n "${APP_BASE_DOMAIN:-}" ] || return 0
    public="${APP_PUBLIC_URL:-https://$APP_BASE_DOMAIN}"
    scheme="${public%%://*}"
    [ "$scheme" != "$public" ] || scheme=https
    authority="${public#*://}"
    authority="${authority%%/*}"
    port=""
    case "$authority" in
        *:*) port=":${authority##*:}" ;;
    esac
    echo "$scheme://dev.$APP_BASE_DOMAIN$port/$1/"
}
