# The application's own mail (docs/operations.md, "Почта"). Postfix hands the messages
# to the recipients' servers, OpenDKIM signs them. With MAIL_MAILBOXES it also receives
# for a few addresses of the domain (docker-compose.mail-inbox.yml): Rspamd filters what
# comes in, Dovecot keeps it and serves it over IMAP. No virus scanner: ClamAV alone
# would take more memory than the server has to spare. The build context is infra/: the
# server of metrics is shared with the backups.
FROM alpine:3.22

RUN apk add --no-cache postfix opendkim opendkim-utils python3 ca-certificates openssl \
        dovecot dovecot-lmtpd dovecot-pigeonhole-plugin rspamd rspamd-client

COPY mail/entrypoint.sh backup/metrics.py /usr/local/lib/mail/
COPY mail/dovecot.conf mail/junk.sieve /usr/local/lib/mail/inbox/
COPY mail/rspamd/ /usr/local/lib/mail/inbox/rspamd/
RUN chmod 0755 /usr/local/lib/mail/entrypoint.sh \
    && mkdir -p /var/lib/dkim /var/lib/mail /var/mail /var/lib/mail-users \
    && chown opendkim:opendkim /var/lib/dkim \
    # The owner of the mailboxes, as dovecot.conf names it.
    && addgroup -g 5000 mailbox \
    && adduser -D -H -u 5000 -G mailbox -s /sbin/nologin mailbox \
    && chown mailbox:mailbox /var/mail

EXPOSE 25 587 993 9000
# Rspamd takes a while to load its rules: a minute before a failure counts.
HEALTHCHECK --interval=5s --timeout=3s --retries=12 --start-period=60s \
    CMD ["/bin/sh", "/usr/local/lib/mail/entrypoint.sh", "healthy"]

ENTRYPOINT ["/bin/sh", "/usr/local/lib/mail/entrypoint.sh"]
CMD ["run"]
