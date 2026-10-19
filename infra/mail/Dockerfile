# The application's own outgoing mail (docs/operations.md, "Почта"): Postfix hands the
# messages to the recipients' servers, OpenDKIM signs them. It receives nothing from
# the internet, so it has no spam filter and no virus scanner: those check what comes
# in. The build context is infra/: the server of metrics is shared with the backups.
FROM alpine:3.22

RUN apk add --no-cache postfix opendkim opendkim-utils python3 ca-certificates

COPY mail/entrypoint.sh backup/metrics.py /usr/local/lib/mail/
RUN chmod 0755 /usr/local/lib/mail/entrypoint.sh \
    && mkdir -p /var/lib/dkim /var/lib/mail \
    && chown opendkim:opendkim /var/lib/dkim

EXPOSE 25 9000
HEALTHCHECK --interval=5s --timeout=3s --retries=12 \
    CMD ["/bin/sh", "/usr/local/lib/mail/entrypoint.sh", "healthy"]

ENTRYPOINT ["/bin/sh", "/usr/local/lib/mail/entrypoint.sh"]
CMD ["run"]
