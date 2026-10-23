#!/bin/sh
# Telegram through a proxy, end to end, in a stack of its own
# (docker-compose.telegram-test.yml): from a server with no way out, the backend's
# messages and Alertmanager's alerts reach Telegram's API through the proxy that
# TG_PROXY_URL names, with its password, and the alerts come by mail as well. Then over
# SSH: the tunnel (infra/telegram-tunnel/) to the proxy itself
# (telegram-api-proxy, PROXY_AUTH=key) comes up, takes no other server for it, and the
# backend reaches Telegram through it.
#
#   sh infra/telegram-test/test.sh        from the root of the repository
#
# With a password, the proxy here stands for any (infra/telegram-test/proxy.py); over
# SSH, it is telegram-api-proxy itself, built from GitHub. What the proxy refuses is
# tested in its own repository. Needs Docker, and the internet to build the images.
# Leaves nothing behind.
set -eu
cd "$(dirname "$0")/../.."
# Git Bash on Windows would rewrite the paths in the commands below.
export MSYS_NO_PATHCONV=1

compose() {
    docker compose -f docker-compose.telegram-test.yml "$@"
}
client() {
    compose exec -T client python3 /test/client.py "$@"
}
tunnels() {
    compose exec -T proxy cat /tmp/tunnels
}
asked() {
    compose exec -T telegram python3 /test/telegram.py asked
}
check() {
    if [ "$2" = "$3" ]; then
        echo "ok    $1"
    else
        echo "FAIL  $1: expected '$3', got '$2'"
        exit 1
    fi
}
# Wait until a command prints what is expected: Alertmanager sends in its own time, soon.
until_is() {
    tries=0
    while :; do
        # A count of nothing is a failure of grep, not of the test: it is tried again.
        got="$(eval "$2" || true)"
        [ "$got" = "$3" ] && break
        tries="$((tries + 1))"
        if [ "$tries" -ge 45 ]; then
            echo "FAIL  $1: expected '$3', still '$got' after a minute and a half"
            compose logs --no-color --tail 30 alertmanager proxy
            exit 1
        fi
        sleep 2
    done
    echo "ok    $1"
}

TEMP_LOG="$(mktemp)"
trap 'compose --profile tunnel --profile keygen down --volumes --remove-orphans > /dev/null 2>&1; rm -f "$TEMP_LOG"' EXIT
compose down --volumes --remove-orphans > /dev/null 2>&1 || true
compose --profile tunnel build --quiet
compose run --rm --no-deps keygen > /dev/null 2>&1
compose up -d --wait --quiet-pull > /dev/null 2>&1 || {
    compose ps --all
    compose logs --no-color --tail 30
    exit 1
}

# --- the backend's messages
check "straight, the server cannot reach Telegram, as where it is blocked" \
    "$(compose exec -T -e TG_PROXY_URL= client python3 /test/client.py notify verify | cut -c 1-4)" "FAIL"
said="$(compose exec -T -e TG_PROXY_URL=http://easymusic:a-wrong-password@proxy:8888 client \
    python3 /test/client.py notify verify)"
check "with a wrong password, the proxy's refusal is said, and the password is not" \
    "$(echo "$said" | grep -c '^FAIL .*through the proxy proxy:8888.*407')$(echo "$said" | grep -c 'a-wrong-password' || true)" "10"
check "through the proxy, the backend's check finds the chat" "$(client notify verify)" "ok"
check "and a message gets to it" "$(client notify send 'A report through the proxy')" "ok"
check "  as it was sent, with the bot's token" \
    "$(asked | grep -c '"method": "sendMessage", "token": true, "chat_id": "-100500", "text": "A report through the proxy"')" "1"
check "  through the proxy: tunnels to Telegram only" \
    "$(tunnels | sort -u)" "api.telegram.org:443"

# --- alerts
check "an alert is raised" "$(client alert ProxyTest 'Alerts get out')" "200"
until_is "it reaches the chat, through the proxy" \
    "asked | grep '\"method\": \"sendMessage\"' | grep -c 'Alerts get out'" "1"
check "  in the chat the alerts go to, as HTML" \
    "$(asked | grep 'Alerts get out' | grep -c '"chat_id": "-100500".*"parse_mode": "HTML"')" "1"
# The backend's two, and the alert's.
check "  through the proxy too" \
    "$([ "$(tunnels | grep -c '^api.telegram.org:443$')" -ge 3 ] && echo yes || echo no)" "yes"
until_is "and it comes by mail" "client mails | grep -c '^team@easymusic.test \[EasyMusic\] CRITICAL: Alerts get out$'" "1"

# --- over SSH, through the tunnel
# The proxy's own key, as the docs have one take it.
host_key="$(compose exec -T client ssh-keyscan -T 10 -p 8888 keyproxy 2> /dev/null | grep ssh-ed25519)"
check "the proxy's key can be read, to be pinned" "$(echo "$host_key" | cut -d' ' -f2)" "ssh-ed25519"
# Another key in its place: the tunnel does not take that server for the proxy.
TEST_TUNNEL_HOST_KEY="ssh-ed25519 AAAAC3NzaC1lZDI1NTE5AAAAIOMqqnkVzrm0SdG6UOoqKLsabgH5C9okWi0dh2l9GKJl" \
    compose --profile tunnel run --rm --no-deps telegram-tunnel > "$TEMP_LOG" 2>&1 || true
check "with another key pinned, no tunnel: the server is not the proxy" \
    "$(grep -c 'Host key verification failed' "$TEMP_LOG")" "1"
check "without one, it does not start, and says what to set" \
    "$(TEST_TUNNEL_HOST_KEY='' compose --profile tunnel run --rm --no-deps telegram-tunnel 2>&1 | grep -c 'TG_TUNNEL_HOST_KEY is not')" "1"
TEST_TUNNEL_HOST_KEY="$host_key" compose --profile tunnel up -d --wait telegram-tunnel > /dev/null 2>&1 || {
    compose --profile tunnel logs --no-color --tail 30 telegram-tunnel keyproxy
    exit 1
}
check "with its key pinned, the tunnel comes up" \
    "$(compose --profile tunnel exec -T telegram-tunnel /bin/sh /usr/local/lib/telegram-tunnel/entrypoint.sh check | cut -c 1-22)" \
    "ok    telegram-tunnel:"
check "the backend reaches the chat through it" \
    "$(compose exec -T -e TG_PROXY_URL=http://telegram-tunnel:8888 client python3 /test/client.py notify verify)" "ok"
# Dropped (the proxy restarts), the tunnel is made anew by itself.
compose restart keyproxy > /dev/null 2>&1
until_is "after the proxy restarted, the tunnel is back by itself" \
    "compose exec -T -e TG_PROXY_URL=http://telegram-tunnel:8888 client python3 /test/client.py notify verify" "ok"

echo "all checks of Telegram through a proxy passed"
