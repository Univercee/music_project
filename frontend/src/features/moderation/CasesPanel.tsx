import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { useDecideCaseMutation, useListCasesQuery } from '@/shared/api/endpoints';
import { errorCode } from '@/shared/api/errors';
import type { ModerationCase } from '@/shared/api/types';
import { cn } from '@/shared/lib/cn';
import { Button } from '@/shared/ui/Button';
import { Alert, Card, Spinner } from '@/shared/ui/primitives';

const STATUSES = ['open', 'resolved'] as const;
type Status = (typeof STATUSES)[number];

/** Where an admin can look at what a case is about, when there is a page for it. */
function hrefOf(target: ModerationCase['target']): string | null {
  if (!target.exists || target.kind === 'user') return null;
  return target.kind === 'course' ? `/courses/${target.id}` : `/lessons/${target.id}`;
}

function CaseCard({ item }: { item: ModerationCase }) {
  const { t, i18n } = useTranslation(['moderation', 'common']);
  const [decide, state] = useDecideCaseMutation();
  const [note, setNote] = useState('');
  const { target } = item;
  const href = hrefOf(target);
  const code = state.error ? (errorCode(state.error) ?? 'unknown') : null;
  const date = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium', timeStyle: 'short' });

  const send = (decision: 'block' | 'dismiss') =>
    void decide({ id: item.id, decision, note: note.trim() || undefined });

  return (
    <Card className="space-y-3">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4 gap-y-1">
        <h3 className="font-semibold">
          <span className="mr-2 rounded-full bg-brand-soft px-2.5 py-1 text-xs font-medium text-brand">
            {t(`kind.${target.kind}`)}
          </span>
          {target.exists ? target.label : `${target.id} (${t('case.gone')})`}
          {target.blocked ? (
            <span className="ml-2 rounded-full bg-bad-soft px-2 py-0.5 text-xs text-bad">
              {t('case.blockedNow')}
            </span>
          ) : null}
        </h3>
        <span className="text-sm text-muted">
          {target.email ?? (target.owner ? t('case.by', { name: target.owner.name }) : null)}
        </span>
      </div>

      <p className="whitespace-pre-wrap">{item.reason}</p>
      <p className="text-xs text-muted">
        {[
          item.submittedBy ? t('case.reported', { name: item.submittedBy.name }) : null,
          date.format(new Date(item.createdAt)),
        ]
          .filter(Boolean)
          .join(' · ')}
      </p>
      {href ? (
        <Link to={href} className="inline-block text-sm font-medium text-brand hover:underline">
          {t('case.view')}
        </Link>
      ) : null}

      {item.status === 'resolved' && item.decision ? (
        <Alert tone={item.decision === 'block' ? 'bad' : 'info'} title={t(`decision.${item.decision}`)}>
          {item.note ? <p>{item.note}</p> : null}
          <p className="text-xs text-muted">
            {[
              item.decidedBy ? t('case.decided', { name: item.decidedBy.name }) : null,
              item.decidedAt ? date.format(new Date(item.decidedAt)) : null,
            ]
              .filter(Boolean)
              .join(' · ')}
          </p>
        </Alert>
      ) : null}

      {item.status === 'open' && item.canDecide ? (
        <div className="space-y-2">
          <label className="block text-sm font-medium">
            <span className="mb-1 block">{t('case.note')}</span>
            <textarea
              value={note}
              onChange={(event) => setNote(event.target.value)}
              rows={2}
              maxLength={2000}
              className="w-full rounded-lg border border-line bg-surface px-3 py-2 font-normal"
            />
          </label>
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
        </div>
      ) : null}
      {item.status === 'open' && !item.canDecide ? (
        <p className="text-sm text-muted">{t('case.noPermission')}</p>
      ) : null}
      {code ? (
        <Alert tone="bad" live>
          {t(`common:errors.${code}`, { defaultValue: t('common:errors.unknown') })}
        </Alert>
      ) : null}
    </Card>
  );
}

/** The cases, undecided ones first to hand. Decision buttons appear only where the
 * signed-in admin holds the permission for that kind of case. */
export function CasesPanel() {
  const { t } = useTranslation(['moderation', 'common']);
  const [status, setStatus] = useState<Status>('open');
  const [cursors, setCursors] = useState<string[]>([]);
  const cases = useListCasesQuery({ status, cursor: cursors.at(-1) });
  const next = cases.data?.nextCursor;

  return (
    <section aria-label={t('cases.title')} className="space-y-4">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="text-xl font-bold">{t('cases.title')}</h2>
        <div role="tablist" className="flex gap-1">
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
                'rounded-lg px-3 py-2 text-sm font-medium',
                status === option ? 'bg-brand-soft text-brand' : 'text-muted hover:text-ink',
              )}
            >
              {t(`cases.${option}`)}
            </button>
          ))}
        </div>
      </div>

      {cases.isError ? <Alert tone="bad">{t('common:errors.loadFailed')}</Alert> : null}
      {!cases.data && !cases.isError ? <Spinner label={t('common:loading')} /> : null}
      {cases.data?.items.length === 0 ? <p className="text-muted">{t('cases.none')}</p> : null}
      <ul className="space-y-3">
        {cases.data?.items.map((item) => (
          <li key={item.id}>
            <CaseCard item={item} />
          </li>
        ))}
      </ul>
      {cursors.length > 0 || next ? (
        <div className="flex justify-between">
          <Button
            variant="secondary"
            disabled={cursors.length === 0}
            onClick={() => setCursors(cursors.slice(0, -1))}
          >
            {t('cases.previous')}
          </Button>
          <Button
            variant="secondary"
            disabled={!next}
            onClick={() => next && setCursors([...cursors, next])}
          >
            {t('cases.next')}
          </Button>
        </div>
      ) : null}
    </section>
  );
}
