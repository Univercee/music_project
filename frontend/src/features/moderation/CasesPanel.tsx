import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useDecideCaseMutation, useListCasesQuery } from '@/shared/api/endpoints';
import type { ModerationCase } from '@/shared/api/types';
import { pageOf } from '@/shared/lib/address';
import { cn } from '@/shared/lib/cn';
import { urlOf } from '@/shared/lib/site';
import { useDate } from '@/shared/lib/useDate';
import { ApiError } from '@/shared/ui/ApiError';
import { Button } from '@/shared/ui/Button';
import { Pager } from '@/shared/ui/Pager';
import { Alert, Badge, Spinner, Table, type TableColumn, TextArea } from '@/shared/ui/primitives';

const STATUSES = ['open', 'resolved'] as const;
type Status = (typeof STATUSES)[number];

/** Where an admin can look at what a case is about, when there is a page for it. */
function hrefOf(target: ModerationCase['target']): string | null {
  if (!target.exists || target.kind === 'user') return null;
  return pageOf(target.id);
}

/** What the case is about: a user, a course or a lesson, and whose it is. */
function Target({ item }: { item: ModerationCase }) {
  const { t } = useTranslation('moderation');
  const { target } = item;
  const href = hrefOf(target);
  const whose = target.email ?? (target.owner ? t('case.by', { name: target.owner.name }) : null);
  return (
    <>
      <Badge tone="info" className="mr-2 align-middle">
        {t(`kind.${target.kind}`)}
      </Badge>
      {target.exists ? target.label : `${target.id} (${t('case.gone')})`}
      {target.blocked ? (
        <Badge tone="bad" icon="blocked" className="ml-2 align-middle">
          {t('case.blockedNow')}
        </Badge>
      ) : null}
      {whose ? <span className="mt-1 block text-xs font-normal text-muted">{whose}</span> : null}
      {href ? (
        // The course is in the learning part, which may be another host: a link of
        // the browser serves both.
        <a
          href={urlOf('app', href)}
          className="mt-1 inline-block text-sm font-medium text-brand hover:underline"
        >
          {t('case.view')}
        </a>
      ) : null}
    </>
  );
}

/** How the case stands: waiting, or how it ended, by whom and with what note. */
function Outcome({ item }: { item: ModerationCase }) {
  const { t } = useTranslation('moderation');
  const date = useDate();
  if (item.status !== 'resolved' || !item.decision) {
    return <Badge tone="warn">{t('cases.waiting')}</Badge>;
  }
  return (
    <>
      <Badge tone={item.decision === 'block' ? 'bad' : 'neutral'}>
        {t(`decision.${item.decision}`)}
      </Badge>
      {item.note ? <span className="mt-1 block whitespace-pre-wrap">{item.note}</span> : null}
      <span className="mt-1 block text-xs text-muted">
        {[
          item.decidedBy ? t('case.decided', { name: item.decidedBy.name }) : null,
          item.decidedAt ? date(item.decidedAt) : null,
        ]
          .filter(Boolean)
          .join(' · ')}
      </span>
    </>
  );
}

/** Under an undecided case: the decision, for an admin who may take it. */
function Decision({ item }: { item: ModerationCase }) {
  const { t } = useTranslation(['moderation', 'common']);
  const [decide, state] = useDecideCaseMutation();
  const [note, setNote] = useState('');
  const send = (decision: 'block' | 'dismiss') =>
    void decide({ id: item.id, decision, note: note.trim() || undefined });

  if (!item.canDecide) return <p className="text-sm text-muted">{t('case.noPermission')}</p>;
  return (
    <div className="max-w-2xl space-y-2">
      <TextArea
        label={t('case.note')}
        value={note}
        onChange={(event) => setNote(event.target.value)}
        rows={2}
        maxLength={2000}
      />
      <div className="flex gap-2">
        <Button size="sm" disabled={state.isLoading} onClick={() => send('block')}>
          {t('case.block')}
        </Button>
        <Button
          variant="secondary"
          size="sm"
          disabled={state.isLoading}
          onClick={() => send('dismiss')}
        >
          {t('case.dismiss')}
        </Button>
      </div>
      <ApiError error={state.error} />
    </div>
  );
}

/** The cases, undecided ones first to hand, a row each. The decision is under the row,
 * and only where the signed-in admin holds the permission for that kind of case. */
export function CasesPanel() {
  const { t } = useTranslation(['moderation', 'common']);
  const date = useDate();
  const [status, setStatus] = useState<Status>('open');
  const [cursors, setCursors] = useState<string[]>([]);
  const cases = useListCasesQuery({ status, cursor: cursors.at(-1) });

  const columns: TableColumn<ModerationCase>[] = [
    {
      id: 'target',
      header: t('cases.columns.target'),
      primary: true,
      cell: (item) => <Target item={item} />,
    },
    {
      id: 'reason',
      header: t('cases.columns.reason'),
      cell: (item) => <span className="whitespace-pre-wrap">{item.reason}</span>,
    },
    {
      id: 'reported',
      header: t('cases.columns.reported'),
      cell: (item) => (
        <>
          {item.submittedBy ? (
            <span className="block">{t('case.reported', { name: item.submittedBy.name })}</span>
          ) : null}
          <span className="block text-xs text-muted">{date(item.createdAt)}</span>
        </>
      ),
    },
    {
      id: 'outcome',
      header: t('cases.columns.outcome'),
      cell: (item) => <Outcome item={item} />,
    },
  ];

  return (
    <section aria-label={t('cases.title')} className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-bold">{t('cases.title')}</h2>
        <div role="tablist" className="flex gap-1 rounded-full bg-sunken p-1">
          {STATUSES.map((option) => (
            <button
              key={option}
              type="button"
              role="tab"
              aria-selected={status === option}
              onClick={() => {
                setStatus(option);
                setCursors([]);
              }}
              className={cn(
                'rounded-full px-4 py-1.5 text-sm font-semibold',
                status === option ? 'bg-brand text-on-brand shadow-sm' : 'text-muted hover:text-ink',
              )}
            >
              {t(`cases.${option}`)}
            </button>
          ))}
        </div>
      </div>

      {cases.isError ? <Alert tone="bad">{t('common:errors.loadFailed')}</Alert> : null}
      {!cases.data && !cases.isError ? <Spinner label={t('common:loading')} /> : null}
      {cases.data ? (
        <Table
          caption={t('cases.title')}
          columns={columns}
          rows={cases.data.items}
          rowKey={(item) => item.id}
          detail={(item) => (item.status === 'open' ? <Decision item={item} /> : null)}
          empty={t('cases.none')}
        />
      ) : null}
      <Pager
        cursors={cursors}
        next={cases.data?.nextCursor}
        onChange={setCursors}
        labels={{ previous: t('cases.previous'), next: t('cases.next') }}
      />
    </section>
  );
}
