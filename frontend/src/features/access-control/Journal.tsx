import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useListAuditQuery } from '@/shared/api/endpoints';
import type { AuditEventOut } from '@/shared/api/types';
import { Pager } from '@/shared/ui/Pager';
import { Alert, Spinner, Table, type TableColumn } from '@/shared/ui/primitives';

/** The details of an entry, in a line: "before: student, after: teacher". */
function details(event: AuditEventOut): string {
  return Object.entries(event.details)
    .map(([key, value]) => `${key}: ${Array.isArray(value) ? value.join(', ') || '—' : String(value)}`)
    .join('; ');
}

/**
 * What was done to accounts, newest first: by whom (or from the server), to whom,
 * from where. Nothing in it can be changed, here or anywhere in the application.
 */
export function Journal() {
  const { t, i18n } = useTranslation('access');
  const [befores, setBefores] = useState<string[]>([]);
  const query = useListAuditQuery({ before: befores.at(-1) });
  const when = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium', timeStyle: 'short' });

  const columns: TableColumn<AuditEventOut>[] = [
    { id: 'at', header: t('journal.at'), cell: (event) => when.format(new Date(event.at)) },
    {
      id: 'actor',
      header: t('journal.actor'),
      primary: true,
      cell: (event) => event.actorEmail ?? t('journal.server'),
    },
    {
      id: 'action',
      header: t('journal.action'),
      cell: (event) => t(`journal.actions.${event.action.replace('.', '_')}`, { defaultValue: event.action }),
    },
    { id: 'target', header: t('journal.target'), cell: (event) => event.targetEmail ?? '—' },
    { id: 'details', header: t('journal.details'), cell: details },
    { id: 'ip', header: t('journal.ip'), cell: (event) => event.ip ?? '—' },
  ];

  return (
    <section className="space-y-3">
      <h2 className="text-lg font-semibold">{t('journal.title')}</h2>
      <p className="text-sm text-muted">{t('journal.help')}</p>
      {query.isLoading ? <Spinner label={t('common:loading')} /> : null}
      {query.isError ? <Alert tone="bad">{t('common:errors.loadFailed')}</Alert> : null}
      {query.data ? (
        <Table
          caption={t('journal.title')}
          columns={columns}
          rows={query.data.items}
          rowKey={(event) => event.id}
          empty={t('journal.empty')}
        />
      ) : null}
      <Pager
        cursors={befores}
        next={query.data?.nextBefore}
        onChange={setBefores}
        labels={{ previous: t('journal.newer'), next: t('journal.older') }}
      />
    </section>
  );
}
