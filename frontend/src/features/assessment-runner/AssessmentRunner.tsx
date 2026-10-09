import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { AttemptItem } from '@/features/attempts/AttemptItem';
import { useAttempt, useUndeliveredAnswers } from '@/features/attempts/useAttempt';
import { useFinishAttemptMutation } from '@/shared/api/endpoints';
import { errorCode } from '@/shared/api/errors';
import type { Answer, AttemptOut } from '@/shared/api/types';
import { cn } from '@/shared/lib/cn';
import { useContentLocale } from '@/shared/lib/locale';
import { Button } from '@/shared/ui/Button';
import { Alert, Card, Spinner } from '@/shared/ui/primitives';

interface AssessmentRunnerProps {
  kind: 'lesson_test' | 'topic_check';
  targetId: string;
  /** Shown under the results of a passed assessment, e.g. a link to what it unlocked. */
  onPassed?: ReactNode;
}

/** A lesson test or topic check: answer every exercise, finish, then review the results. */
export function AssessmentRunner({ kind, targetId, onPassed }: AssessmentRunnerProps) {
  const { t } = useTranslation();
  const { attempt, error, startNew, submit } = useAttempt(kind, targetId);

  if (error) {
    const locked = errorCode(error) === 'locked';
    return (
      <Alert tone={locked ? 'warn' : 'bad'}>
        {locked ? t(`assessment.locked.${kind}`) : t('errors.loadFailed')}
      </Alert>
    );
  }
  if (!attempt) return <Spinner label={t('loading')} />;
  if (attempt.status === 'finished') {
    return <Results attempt={attempt} onRetry={() => startNew()} onPassed={onPassed} />;
  }
  if (attempt.status === 'abandoned') {
    return (
      <Alert tone="warn" title={t('assessment.replaced')}>
        <Button className="mt-3" onClick={() => startNew()}>
          {t('assessment.retry')}
        </Button>
      </Alert>
    );
  }
  // Keyed by attempt: a retake starts again from the first exercise.
  return <Sitting key={attempt.id} attempt={attempt} submit={submit} />;
}

interface SittingProps {
  attempt: AttemptOut;
  submit: (itemIndex: number, answer: Answer) => void;
}

function Sitting({ attempt, submit }: SittingProps) {
  const { t } = useTranslation();
  const lang = useContentLocale();
  const [finish, finishState] = useFinishAttemptMutation();
  const undelivered = useUndeliveredAnswers(attempt.id);
  const [index, setIndex] = useState(() => {
    const firstOpen = attempt.items.findIndex((item) => !item.result);
    return firstOpen === -1 ? 0 : firstOpen;
  });
  const [confirming, setConfirming] = useState(false);

  const total = attempt.items.length;
  const item = attempt.items[index]!;
  const unanswered = attempt.items.filter((entry) => !entry.result).length;

  const requestFinish = () => {
    if (unanswered > 0 && !confirming) setConfirming(true);
    else void finish({ id: attempt.id, lang });
  };

  return (
    <div className="space-y-5">
      <nav aria-label={t('assessment.items')} className="flex flex-wrap gap-2">
        {attempt.items.map((entry) => {
          const graded = entry.result?.revealed ? entry.result.correct : null;
          return (
            <button
              key={entry.index}
              type="button"
              aria-current={entry.index === index ? 'step' : undefined}
              aria-label={t('assessment.itemLabel', { number: entry.index + 1 })}
              onClick={() => setIndex(entry.index)}
              className={cn(
                'size-9 rounded-lg border text-sm font-medium',
                entry.index === index && 'ring-2 ring-brand ring-offset-2 ring-offset-canvas',
                graded === true && 'border-ok bg-ok-soft',
                graded === false && 'border-bad bg-bad-soft',
                graded == null && entry.result && 'border-brand bg-brand-soft',
                !entry.result && 'border-line bg-surface',
              )}
            >
              {entry.index + 1}
            </button>
          );
        })}
      </nav>

      <Card>
        <AttemptItem attempt={attempt} item={item} onSubmit={submit} />
      </Card>

      <div className="flex flex-wrap items-center justify-between gap-3">
        <div className="flex gap-2">
          <Button variant="secondary" disabled={index === 0} onClick={() => setIndex(index - 1)}>
            {t('assessment.previous')}
          </Button>
          <Button
            variant="secondary"
            disabled={index === total - 1}
            onClick={() => setIndex(index + 1)}
          >
            {t('assessment.next')}
          </Button>
        </div>
        <Button
          onClick={requestFinish}
          disabled={undelivered > 0 || finishState.isLoading}
          variant={unanswered === 0 ? 'primary' : 'secondary'}
        >
          {t('assessment.finish')}
        </Button>
      </div>

      {undelivered > 0 ? <Alert tone="warn">{t('assessment.undelivered')}</Alert> : null}
      {confirming && unanswered > 0 ? (
        <Alert tone="warn" live title={t('assessment.unanswered', { count: unanswered })}>
          <div className="mt-2 flex flex-wrap gap-2">
            <Button size="sm" onClick={() => void finish({ id: attempt.id, lang })}>
              {t('assessment.finishAnyway')}
            </Button>
            <Button size="sm" variant="secondary" onClick={() => setConfirming(false)}>
              {t('assessment.keepGoing')}
            </Button>
          </div>
        </Alert>
      ) : null}
      {finishState.isError ? <Alert tone="bad">{t('errors.finishFailed')}</Alert> : null}
    </div>
  );
}

interface ResultsProps {
  attempt: AttemptOut;
  onRetry: () => void;
  onPassed?: ReactNode;
}

function Results({ attempt, onRetry, onPassed }: ResultsProps) {
  const { t } = useTranslation();
  const percent = Math.round((attempt.score ?? 0) * 100);
  const needed = Math.round(attempt.passScore * 100);
  const correct = attempt.items.filter((item) => item.result?.correct).length;

  return (
    <div className="space-y-6">
      <Card className="text-center">
        <p className="text-5xl font-bold tabular-nums" data-testid="score">
          {percent}%
        </p>
        <p className="mt-2 text-muted">
          {t('assessment.correctCount', { correct, total: attempt.items.length })}
        </p>
        <Alert
          tone={attempt.passed ? 'ok' : 'warn'}
          className="mt-4 text-left"
          title={attempt.passed ? t('assessment.passed') : t('assessment.failed')}
        >
          {attempt.passed ? null : t('assessment.needed', { percent: needed })}
        </Alert>
        <div className="mt-5 flex flex-wrap justify-center gap-3">
          <Button variant={attempt.passed ? 'secondary' : 'primary'} onClick={onRetry}>
            {t('assessment.retry')}
          </Button>
          <Link
            to="/"
            className="inline-flex h-10 items-center rounded-lg border border-line bg-surface px-4 text-sm font-medium hover:bg-sunken"
          >
            {t('assessment.toCourse')}
          </Link>
          {attempt.passed ? onPassed : null}
        </div>
      </Card>

      <section aria-label={t('assessment.review')} className="space-y-4">
        <h2 className="text-lg font-semibold">{t('assessment.review')}</h2>
        {attempt.items.map((item) => (
          <Card key={item.index}>
            <p className="mb-3 text-sm font-medium text-muted">
              {t('assessment.itemLabel', { number: item.index + 1 })}
            </p>
            {item.result ? null : (
              <Alert tone="warn" className="mb-4">
                {t('assessment.noAnswer')}
              </Alert>
            )}
            <AttemptItem attempt={attempt} item={item} onSubmit={() => undefined} />
          </Card>
        ))}
      </section>
    </div>
  );
}
