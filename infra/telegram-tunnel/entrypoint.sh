#!/bin/sh
# The tunnel to the proxy to Telegram (Dockerfile): ssh forwards the port 8888 of this
# container, on the stack's network, to the proxy behind the SSH server of
# telegram-api-proxy (PROXY_AUTH=key). The backend and Alertmanager then name
# http://telegram-tunnel:8888 as their proxy (TG_PROXY_URL).
#
#   TUNNEL_HOST      the proxy's server
#   TUNNEL_PORT      its SSH port (PROXY_PORT there), 8888 unless said
#   TUNNEL_HOST_KEY  its own key, as `ssh-keyscan -p PORT HOST` prints it: nobody else
#                    is taken for it
#   /run/telegram-tunnel/key   the private key whose public half the proxy admits
#
#   entrypoint.sh          hold the tunnel; when it drops, ssh ends, and the container
#                          is started again
#   entrypoint.sh check    whether it is up (infra/deploy/release.sh check)
set -eu

FORWARDED=8888

die() {
    echo "telegram-tunnel: $*" >&2
    exit 1
}

if [ "${1:-}" = check ]; then
    if nc -z 127.0.0.1 "$FORWARDED" 2> /dev/null; then
        echo "ok    telegram-tunnel: forwarded to the proxy at ${TUNNEL_HOST:-?}:${TUNNEL_PORT:-8888}"
        exit 0
    fi
    echo "FAIL  telegram-tunnel: no tunnel to the proxy at ${TUNNEL_HOST:-?}:${TUNNEL_PORT:-8888} (see its log)"
    exit 1
fi

[ -n "${TUNNEL_HOST:-}" ] || die "TG_TUNNEL_HOST is not set: the address of the proxy's server"
port="${TUNNEL_PORT:-8888}"
case "$port" in '' | *[!0-9]*) die "TG_TUNNEL_PORT is not a port: '$port'" ;; esac
[ -f /run/telegram-tunnel/key ] ||
    die "no private key: TG_TUNNEL_KEY must name its file (ssh-keygen -t ed25519 -f ~/.ssh/telegram-proxy)"

# The proxy's key, from the line ssh-keyscan prints or just its last two words.
# shellcheck disable=SC2086 # split into words on purpose
set -- ${TUNNEL_HOST_KEY:-}
while [ $# -gt 2 ]; do shift; done
if [ $# -ne 2 ] || ! printf '%s' "$1" | grep -Eq '^(ssh-|ecdsa-|sk-)'; then
    die "TG_TUNNEL_HOST_KEY is not the proxy's key: set it to what 'ssh-keyscan -p $port $TUNNEL_HOST' prints, after checking its fingerprint against the proxy's log"
fi
if [ "$port" = 22 ]; then name="$TUNNEL_HOST"; else name="[$TUNNEL_HOST]:$port"; fi

umask 077
echo "$name $1 $2" > /tmp/known_hosts
# ssh takes a private key only if nobody else may read it: a copy of the mounted one.
cat /run/telegram-tunnel/key > /tmp/key

echo "telegram-tunnel: forwarding :$FORWARDED to the proxy at $TUNNEL_HOST:$port"
# Each failure ends ssh, and the container is started again: a dropped connection is
# made anew, a refused one is said in the log each time.
exec ssh -N -T \
    -i /tmp/key -o IdentitiesOnly=yes \
    -p "$port" \
    -o BatchMode=yes \
    -o StrictHostKeyChecking=yes -o UserKnownHostsFile=/tmp/known_hosts \
    -o ConnectTimeout=15 -o ServerAliveInterval=30 -o ServerAliveCountMax=3 \
    -o ExitOnForwardFailure=yes \
    -L "0.0.0.0:$FORWARDED:127.0.0.1:8889" \
    "tunnel@$TUNNEL_HOST"
