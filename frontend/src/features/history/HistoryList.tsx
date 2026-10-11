import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { RichText } from '@/music/text/RichText';
import { useListHistoryQuery } from '@/shared/api/endpoints';
import type { AttemptSummary } from '@/shared/api/types';
import { cn } from '@/shared/lib/cn';
import { useContentLocale } from '@/shared/lib/locale';
import { Pager } from '@/shared/ui/Pager';
import { Alert, Spinner } from '@/shared/ui/primitives';

/** One finished test as a line: what it was, when, and how it went. */
export function AttemptLine({ attempt, to }: { attempt: AttemptSummary; to: string }) {
  const { t, i18n } = useTranslation('history');
  const date = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium', timeStyle: 'short' });
  return (
    <Link
      to={to}
      className="flex flex-wrap items-center gap-x-4 gap-y-1 rounded-xl border border-line bg-surface px-4 py-3 hover:border-brand"
    >
      <span className="min-w-0 flex-1">
        <span className="block font-medium">
          <RichText text={attempt.title} />
        </span>
        <span className="block text-xs text-muted">
          {[t(`kind.${attempt.kind}`), date.format(new Date(attempt.finishedAt))].join(' · ')}
        </span>
      </span>
      <span className="font-semibold tabular-nums">{Math.round(attempt.score * 100)}%</span>
      <span
        className={cn(
          'rounded-full px-2.5 py-1 text-xs font-medium',
          attempt.passed ? 'bg-ok-soft text-ok' : 'bg-warn-soft text-ink',
        )}
      >
        {t(attempt.passed ? 'passed' : 'failed')}
      </span>
    </Link>
  );
}

/** Everything the learner has finished: each run of each test, the latest first. */
export function HistoryList() {
  const { t } = useTranslation(['history', 'common']);
  const lang = useContentLocale();
  const [cursors, setCursors] = useState<string[]>([]);
  const history = useListHistoryQuery({ lang, cursor: cursors.at(-1) });
  const items = history.data?.items;

  if (history.isError) return <Alert tone="bad">{t('common:errors.loadFailed')}</Alert>;
  if (!items) return <Spinner label={t('common:loading')} />;
  return (
    <>
      {items.length === 0 ? <Alert>{t('empty')}</Alert> : null}
      <ul className="space-y-2">
        {items.map((attempt) => (
          <li key={attempt.id}>
            <AttemptLine attempt={attempt} to={`/history/${attempt.id}`} />
          </li>
        ))}
      </ul>
      <Pager
        cursors={cursors}
        next={history.data?.nextCursor}
        onChange={setCursors}
        labels={{ previous: t('newer'), next: t('older') }}
      />
    </>
  );
}
