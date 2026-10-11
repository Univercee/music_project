import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { AnswersReview, ScoreCard } from '@/features/attempts/AttemptReview';
import { RichText } from '@/music/text/RichText';
import {
  useGetInboxItemQuery,
  useListInboxQuery,
  useReviewInboxItemMutation,
} from '@/shared/api/endpoints';
import { errorCode } from '@/shared/api/errors';
import type { InboxItem } from '@/shared/api/types';
import { cn } from '@/shared/lib/cn';
import { useContentLocale } from '@/shared/lib/locale';
import { Button } from '@/shared/ui/Button';
import { Pager } from '@/shared/ui/Pager';
import { Alert, Card, Spinner } from '@/shared/ui/primitives';

function useDate() {
  const { i18n } = useTranslation();
  const format = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium', timeStyle: 'short' });
  return (iso: string) => format.format(new Date(iso));
}

function InboxLine({ item }: { item: InboxItem }) {
  const { t } = useTranslation(['teaching', 'history']);
  const date = useDate();
  return (
    <Link
      to={`/teaching/inbox/${item.id}`}
      className="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-xl border border-line bg-surface px-4 py-3 hover:border-brand"
    >
      <span className="min-w-0 flex-1">
        <span className={cn('block', item.reviewedAt ? 'font-medium' : 'font-bold')}>
          {item.student.name} · <RichText text={item.attempt.title} />
        </span>
        <span className="block text-xs text-muted">
          {[
            t(`history:kind.${item.attempt.kind}`),
            date(item.createdAt),
            t(`inbox.mode.${item.mode}`),
          ].join(' · ')}
        </span>
      </span>
      <span className="font-semibold tabular-nums">{Math.round(item.attempt.score * 100)}%</span>
      <span
        className={cn(
          'rounded-full px-2.5 py-1 text-xs font-medium',
          item.attempt.passed ? 'bg-ok-soft text-ok' : 'bg-warn-soft text-ink',
        )}
      >
        {t(item.attempt.passed ? 'history:passed' : 'history:failed')}
      </span>
      <span className="text-xs text-muted">
        {t(item.reviewedAt ? 'inbox.reviewed' : 'inbox.new')}
      </span>
    </Link>
  );
}

/** Results students sent to the teacher: what still waits first in mind, all on request. */
export function Inbox() {
  const { t } = useTranslation(['teaching', 'common']);
  const lang = useContentLocale();
  const [waitingOnly, setWaitingOnly] = useState(false);
  const [cursors, setCursors] = useState<string[]>([]);
  const inbox = useListInboxQuery({
    lang,
    reviewed: waitingOnly ? false : undefined,
    cursor: cursors.at(-1),
  });
  const items = inbox.data?.items;

  if (inbox.isError) return <Alert tone="bad">{t('common:errors.loadFailed')}</Alert>;
  if (!inbox.data || !items) return <Spinner label={t('common:loading')} />;
  return (
    <section aria-label={t('inbox.title')}>
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <p className="text-sm text-muted">{t('inbox.waiting', { count: inbox.data.unreviewed })}</p>
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={waitingOnly}
            onChange={(event) => {
              setWaitingOnly(event.target.checked);
              setCursors([]);
            }}
            className="size-4 accent-brand"
          />
          {t('inbox.waitingOnly')}
        </label>
      </div>
      {items.length === 0 ? <Alert>{t(waitingOnly ? 'inbox.noneWaiting' : 'inbox.none')}</Alert> : null}
      <ul className="space-y-2">
        {items.map((item) => (
          <li key={item.id}>
            <InboxLine item={item} />
          </li>
        ))}
      </ul>
      <Pager
        cursors={cursors}
        next={inbox.data.nextCursor}
        onChange={setCursors}
        labels={{ previous: t('inbox.newer'), next: t('inbox.older') }}
      />
    </section>
  );
}

/** The teacher's answer to one result: a comment, and the mark that it was looked at. */
function ReviewForm({ item }: { item: InboxItem }) {
  const { t } = useTranslation(['teaching', 'common']);
  const lang = useContentLocale();
  const [review, reviewing] = useReviewInboxItemMutation();
  const [comment, setComment] = useState(item.comment ?? '');
  const code = reviewing.error ? (errorCode(reviewing.error) ?? 'unknown') : null;

  return (
    <Card className="space-y-3" role="region" aria-label={t('inbox.review')}>
      <h2 className="text-lg font-semibold">{t('inbox.review')}</h2>
      <label className="block space-y-1">
        <span className="text-sm font-medium">{t('inbox.comment')}</span>
        <textarea
          value={comment}
          maxLength={4000}
          rows={3}
          onChange={(event) => setComment(event.target.value)}
          className="w-full rounded-lg border border-line bg-surface px-3 py-2"
        />
      </label>
      <div className="flex flex-wrap items-center gap-3">
        <Button
          disabled={reviewing.isLoading}
          onClick={() => void review({ id: item.id, lang, body: { reviewed: true, comment } })}
        >
          {t(item.reviewedAt ? 'inbox.save' : 'inbox.markReviewed')}
        </Button>
        {item.reviewedAt ? (
          <Button
            variant="ghost"
            disabled={reviewing.isLoading}
            onClick={() => void review({ id: item.id, lang, body: { reviewed: false } })}
          >
            {t('inbox.unmark')}
          </Button>
        ) : null}
        {reviewing.isSuccess && !reviewing.isLoading ? (
          <span role="status" className="text-sm text-muted">
            {t('inbox.saved')}
          </span>
        ) : null}
      </div>
      {code ? (
        <Alert tone="bad" live>
          {t(`common:errors.${code}`, { defaultValue: t('common:errors.unknown') })}
        </Alert>
      ) : null}
    </Card>
  );
}

/** One received result: who, what, the score, every answer, and the teacher's reply. */
export function InboxResult({ id }: { id: string }) {
  const { t } = useTranslation(['teaching', 'history', 'common']);
  const lang = useContentLocale();
  const date = useDate();
  const detail = useGetInboxItemQuery({ id, lang });

  if (detail.isError) return <Alert tone="bad">{t('inbox.notFound')}</Alert>;
  if (!detail.data) return <Spinner label={t('common:loading')} />;
  const { item, attempt } = detail.data;
  return (
    <div className="space-y-6">
      <div>
        <h1 className="text-2xl font-bold">
          <RichText text={item.attempt.title} />
        </h1>
        <p className="mt-1 text-sm text-muted">
          {[
            item.student.name,
            t(`history:kind.${item.attempt.kind}`),
            date(item.attempt.finishedAt),
            t(`inbox.mode.${item.mode}`),
          ].join(' · ')}
        </p>
      </div>
      <ScoreCard attempt={attempt} />
      {/* Keyed by the result: another one starts from its own comment. */}
      <ReviewForm key={item.id} item={item} />
      <AnswersReview attempt={attempt} title={t('inbox.answers')} />
    </div>
  );
}
