# The tunnel to the proxy to Telegram, for a server that cannot reach Telegram
# (docker-compose.telegram-tunnel.yml): ssh, holding a port forwarded to the proxy of
# https://github.com/Univercee/telegram-api-proxy in its key mode (PROXY_AUTH=key).
FROM alpine:3.22

RUN apk add --no-cache openssh-client-default

COPY entrypoint.sh /usr/local/lib/telegram-tunnel/entrypoint.sh

EXPOSE 8888
HEALTHCHECK --interval=10s --timeout=5s --start-period=20s \
    CMD nc -z 127.0.0.1 8888 || exit 1
ENTRYPOINT ["/bin/sh", "/usr/local/lib/telegram-tunnel/entrypoint.sh"]
