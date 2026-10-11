import type { ReactNode } from 'react';
import { useTranslation } from 'react-i18next';

import type { AttemptOut } from '@/shared/api/types';
import { Alert, Card } from '@/shared/ui/primitives';

import { AttemptItem } from './AttemptItem';

/** The outcome of a finished test in one card: the score and whether it passed. */
export function ScoreCard({ attempt, children }: { attempt: AttemptOut; children?: ReactNode }) {
  const { t } = useTranslation();
  const percent = Math.round((attempt.score ?? 0) * 100);
  const needed = Math.round(attempt.passScore * 100);
  const correct = attempt.items.filter((item) => item.result?.correct).length;

  return (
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
      {children ? <div className="mt-5 flex flex-wrap justify-center gap-3">{children}</div> : null}
    </Card>
  );
}

/** Every exercise of a finished attempt with the answer given and the solution. */
export function AnswersReview({ attempt, title }: { attempt: AttemptOut; title: string }) {
  const { t } = useTranslation();
  return (
    <section aria-label={title} className="space-y-4">
      <h2 className="text-lg font-semibold">{title}</h2>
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
  );
}
