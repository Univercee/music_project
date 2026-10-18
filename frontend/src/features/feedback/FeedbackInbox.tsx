import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useListFeedbackQuery, useMarkFeedbackMutation, type FeedbackState } from '@/shared/api/endpoints';
import type { FeedbackItem } from '@/shared/api/types';
import { cn } from '@/shared/lib/cn';
import { isOwnUrl } from '@/shared/lib/site';
import { useDate } from '@/shared/lib/useDate';
import { ApiError } from '@/shared/ui/ApiError';
import { Button } from '@/shared/ui/Button';
import { Pager } from '@/shared/ui/Pager';
import { Alert, Badge, Spinner, Table, type TableColumn } from '@/shared/ui/primitives';

const STATES: readonly FeedbackState[] = ['open', 'handled', 'all'];
const KIND_TONES = { bug: 'bad', idea: 'info', other: 'neutral' } as const;

/** Who wrote it: an account, a guest or a visitor, and where to answer them. */
function Author({ item }: { item: FeedbackItem }) {
  const { t } = useTranslation(['feedback', 'common']);
  if (item.author && item.role !== 'guest') {
    return (
      <>
        <span className="block">{item.author.displayName}</span>
        <span className="block text-xs text-muted">
          {item.author.email}
          {item.role ? ` · ${t(`common:roles.${item.role}`)}` : ''}
        </span>
      </>
    );
  }
  return (
    <>
      <span className="block">{item.role === 'guest' ? t('inbox.guest') : t('inbox.visitor')}</span>
      {item.contact ? (
        <span className="block text-xs text-muted">{t('inbox.answerAt', { contact: item.contact })}</span>
      ) : null}
    </>
  );
}

/** Under a message: mark it handled, or open it again. */
function Handling({ item }: { item: FeedbackItem }) {
  const { t } = useTranslation('feedback');
  const [mark, marking] = useMarkFeedbackMutation();
  const handled = item.handledAt !== null;
  return (
    <div className="space-y-2">
      <Button
        size="sm"
        variant={handled ? 'secondary' : 'primary'}
        disabled={marking.isLoading}
        onClick={() => void mark({ id: item.id, handled: !handled })}
      >
        {handled ? t('inbox.reopen') : t('inbox.handle')}
      </Button>
      <ApiError error={marking.error} />
    </div>
  );
}

/** What people wrote to the team, the newest first, a row each; handled under the row. */
export function FeedbackInbox() {
  const { t } = useTranslation(['feedback', 'common']);
  const date = useDate();
  const [state, setState] = useState<FeedbackState>('open');
  const [cursors, setCursors] = useState<string[]>([]);
  const cursor = cursors.at(-1);
  const page = useListFeedbackQuery({ state, cursor: cursor === undefined ? undefined : Number(cursor) });

  const columns: TableColumn<FeedbackItem>[] = [
    {
      id: 'message',
      header: t('inbox.message'),
      primary: true,
      cell: (item) => (
        <>
          <Badge tone={KIND_TONES[item.kind]} className="mr-2 align-middle">
            {t(`kind.${item.kind}`)}
          </Badge>
          <span className="whitespace-pre-wrap">{item.message}</span>
          {item.notified ? null : (
            <Badge tone="warn" className="ml-2 align-middle">
              {t('inbox.notNotified')}
            </Badge>
          )}
        </>
      ),
    },
    { id: 'from', header: t('inbox.from'), cell: (item) => <Author item={item} /> },
    {
      id: 'page',
      header: t('inbox.page'),
      // An address of the installation is a link; anything else is only shown.
      cell: (item) =>
        item.page && isOwnUrl(item.page) ? (
          <a href={item.page} className="break-all text-brand hover:underline">
            {item.page}
          </a>
        ) : (
          <span className="break-all">{item.page}</span>
        ),
    },
    { id: 'when', header: t('inbox.when'), cell: (item) => <span className="whitespace-nowrap">{date(item.createdAt)}</span> },
  ];

  return (
    <section aria-label={t('inbox.caption')} className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted">{page.data ? t('inbox.waiting', { count: page.data.open }) : null}</p>
        <div role="tablist" aria-label={t('inbox.filter')} className="flex gap-1 rounded-full bg-sunken p-1">
          {STATES.map((option) => (
            <button
              key={option}
              type="button"
              role="tab"
              aria-selected={state === option}
              onClick={() => {
                setState(option);
                setCursors([]);
              }}
              className={cn(
                'rounded-full px-4 py-1.5 text-sm font-semibold',
                state === option ? 'bg-brand text-on-brand shadow-sm' : 'text-muted hover:text-ink',
              )}
            >
              {t(`inbox.${option}`)}
            </button>
          ))}
        </div>
      </div>

      {page.isError ? <Alert tone="bad">{t('common:errors.loadFailed')}</Alert> : null}
      {!page.data && !page.isError ? <Spinner label={t('common:loading')} /> : null}
      {page.data ? (
        <Table
          caption={t('inbox.caption')}
          columns={columns}
          rows={page.data.items}
          rowKey={(item) => item.id}
          detail={(item) => <Handling item={item} />}
          empty={t('inbox.empty')}
        />
      ) : null}
      <Pager
        cursors={cursors}
        next={page.data?.nextCursor == null ? null : String(page.data.nextCursor)}
        onChange={setCursors}
        labels={{ previous: t('inbox.previous'), next: t('inbox.next') }}
      />
    </section>
  );
}
