# Certificates for the gateway: issued and renewed by themselves (docs/operations.md,
# "TLS"). The build context is infra/: the server of metrics is shared with the backups.
FROM certbot/certbot:v4.2.0

RUN apk add --no-cache openssl

COPY tls/entrypoint.sh tls/expiry.py backup/metrics.py /usr/local/lib/tls/
RUN chmod 0755 /usr/local/lib/tls/entrypoint.sh \
    && mkdir -p /etc/tls/live /var/lib/tls /var/www/acme

EXPOSE 9000
HEALTHCHECK --interval=5s --timeout=3s --retries=12 \
    CMD ["test", "-s", "/etc/tls/live/fullchain.pem"]

ENTRYPOINT ["/bin/sh", "/usr/local/lib/tls/entrypoint.sh"]
CMD ["run"]
