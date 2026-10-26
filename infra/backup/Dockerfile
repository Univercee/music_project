# Copies of the database, kept in S3 (docs/operations.md, "Резервные копии").
#
# The same PostgreSQL release as the server: pg_dump must not be older than what it reads.
FROM postgres:17-alpine

# age encrypts each copy before it leaves the server (common.sh, BACKUP_AGE_RECIPIENT).
RUN apk add --no-cache aws-cli python3 age

COPY common.sh backup.sh restore.sh entrypoint.sh metrics.py /usr/local/lib/backup/
RUN chmod 0755 /usr/local/lib/backup/*.sh \
    && mkdir -p /var/lib/backup \
    && chown postgres:postgres /var/lib/backup \
    # The group of the mailboxes (infra/mail/): their files are its to read, not to change.
    && addgroup -g 5000 mailbox \
    && addgroup postgres mailbox

# Nothing here needs root: it reads a database over the network, and the mailboxes as
# one of their group, and writes to a bucket.
USER postgres
WORKDIR /var/lib/backup
EXPOSE 9000

ENTRYPOINT ["/bin/sh", "/usr/local/lib/backup/entrypoint.sh"]
CMD ["schedule"]
