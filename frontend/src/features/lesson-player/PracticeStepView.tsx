import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';

import { AttemptItem } from '@/features/attempts/AttemptItem';
import { useAttempt } from '@/features/attempts/useAttempt';
import type { Answer, AttemptOut } from '@/shared/api/types';
import { Button } from '@/shared/ui/Button';
import { Alert, Spinner } from '@/shared/ui/primitives';

interface PracticeStepViewProps {
  lessonId: string;
  stepId: string;
  /** Told whenever the learner has, or has not yet, answered every exercise. */
  onCompleteChange: (complete: boolean) => void;
}

/** Ungraded practice inside a lesson: exercises one at a time, each marked at once. */
export function PracticeStepView({ lessonId, stepId, onCompleteChange }: PracticeStepViewProps) {
  const { t } = useTranslation();
  const { attempt, error, startNew, submit } = useAttempt('practice', `${lessonId}/${stepId}`);

  const complete = Boolean(attempt) && attempt!.items.every((item) => item.result);
  useEffect(() => {
    onCompleteChange(complete);
  }, [complete, onCompleteChange]);

  if (error) return <Alert tone="bad">{t('errors.loadFailed')}</Alert>;
  if (!attempt) return <Spinner label={t('loading')} />;
  return (
    // Keyed by attempt: practising again starts from the first exercise of the new set.
    <PracticeRun
      key={attempt.id}
      attempt={attempt}
      submit={submit}
      onAgain={() => startNew({ discard: true })}
    />
  );
}

interface PracticeRunProps {
  attempt: AttemptOut;
  submit: (itemIndex: number, answer: Answer) => void;
  onAgain: () => void;
}

function PracticeRun({ attempt, submit, onAgain }: PracticeRunProps) {
  const { t } = useTranslation();
  const total = attempt.items.length;
  // Which exercise is on screen. It opens on the first one not answered yet and then
  // moves only when the learner asks: an answered exercise stays up so that its
  // verdict and solution can be read.
  const [index, setIndex] = useState(() => {
    const firstOpen = attempt.items.findIndex((item) => !item.result);
    return firstOpen === -1 ? total : firstOpen;
  });
  const item = attempt.items[index];

  if (!item) {
    const correct = attempt.items.filter((entry) => entry.result?.correct).length;
    return (
      <div className="space-y-4">
        <Alert tone={correct === total ? 'ok' : 'info'} title={t('practice.doneTitle')}>
          {t('practice.summary', { correct, total })}
        </Alert>
        <Button variant="secondary" onClick={onAgain}>
          {t('practice.again')}
        </Button>
      </div>
    );
  }

  return (
    <div className="space-y-5">
      <p className="text-sm text-muted" aria-live="polite">
        {t('practice.counter', { current: index + 1, total })}
      </p>
      <AttemptItem attempt={attempt} item={item} onSubmit={submit} />
      {item.result?.revealed ? (
        <Button onClick={() => setIndex(index + 1)}>
          {index + 1 < total ? t('practice.next') : t('practice.finish')}
        </Button>
      ) : null}
    </div>
  );
}
