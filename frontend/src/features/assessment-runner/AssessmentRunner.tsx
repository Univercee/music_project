import { useState, type ReactNode } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { AttemptItem } from '@/features/attempts/AttemptItem';
import { AnswersReview, ScoreCard } from '@/features/attempts/AttemptReview';
import { useAttempt, useUndeliveredAnswers } from '@/features/attempts/useAttempt';
import { GuestNotice } from '@/features/auth/GuestNotice';
import { SubmissionPanel } from '@/features/submissions/SubmissionPanel';
import { useFinishAttemptMutation } from '@/shared/api/endpoints';
import { errorCode } from '@/shared/api/errors';
import type { Answer, AttemptOut } from '@/shared/api/types';
import { analytics } from '@/shared/lib/analytics';
import { cn } from '@/shared/lib/cn';
import { useHeld } from '@/shared/lib/hooks';
import { useContentLocale } from '@/shared/lib/locale';
import { Button, linkButton } from '@/shared/ui/Button';
import { Alert, Card, Spinner } from '@/shared/ui/primitives';

interface AssessmentRunnerProps {
  kind: 'lesson_test' | 'topic_check';
  targetId: string;
  /** Shown under the results of a passed assessment, e.g. a link to what it unlocked. */
  onPassed?: ReactNode;
  /** Where "back" leads from the results: the course the target belongs to, or the hub. */
  back: BackLink;
}

/** How long answers may wait to be sent before the page says so. Sending one takes far less. */
export const UNDELIVERED_NOTICE_MS = 2000;

export interface BackLink {
  to: string;
  label: string;
}

/** A lesson test or topic check: answer every exercise, finish, then review the results. */
export function AssessmentRunner({ kind, targetId, onPassed, back }: AssessmentRunnerProps) {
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
    return (
      <Results attempt={attempt} onRetry={() => startNew()} onPassed={onPassed} back={back} />
    );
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
  // Every answer is undelivered for the moment it takes to send: say so only if it lasts.
  const stuck = useHeld(undelivered > 0, UNDELIVERED_NOTICE_MS);
  const [index, setIndex] = useState(() => {
    const firstOpen = attempt.items.findIndex((item) => !item.result);
    return firstOpen === -1 ? 0 : firstOpen;
  });
  const [confirming, setConfirming] = useState(false);

  const total = attempt.items.length;
  const item = attempt.items[index]!;
  const unanswered = attempt.items.filter((entry) => !entry.result).length;

  // A pass is counted when it happens, not each time its results are shown again.
  const close = () =>
    void finish({ id: attempt.id, lang })
      .unwrap()
      .then((done) => {
        if (done.passed) analytics.goal(done.kind === 'topic_check' ? 'topic_passed' : 'lesson_passed');
      })
      .catch(() => undefined);

  const requestFinish = () => {
    if (unanswered > 0 && !confirming) setConfirming(true);
    else close();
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

      {stuck ? (
        <Alert tone="warn" live>
          {t('assessment.undelivered')}
        </Alert>
      ) : null}
      {confirming && unanswered > 0 ? (
        <Alert tone="warn" live title={t('assessment.unanswered', { count: unanswered })}>
          <div className="mt-2 flex flex-wrap gap-2">
            <Button size="sm" onClick={close}>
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
  back: BackLink;
}

function Results({ attempt, onRetry, onPassed, back }: ResultsProps) {
  const { t } = useTranslation();
  return (
    <div className="space-y-6">
      <ScoreCard attempt={attempt}>
        <Button variant={attempt.passed ? 'secondary' : 'primary'} onClick={onRetry}>
          {t('assessment.retry')}
        </Button>
        <Link
          to={back.to}
          className={linkButton('secondary')}
        >
          {back.label}
        </Link>
        {attempt.passed ? onPassed : null}
      </ScoreCard>
      <SubmissionPanel attemptId={attempt.id} />
      <GuestNotice />
      <AnswersReview attempt={attempt} title={t('assessment.review')} />
    </div>
  );
}
