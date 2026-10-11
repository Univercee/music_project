import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';

import { AnswersReview, ScoreCard } from '@/features/attempts/AttemptReview';
import { HistoryList } from '@/features/history/HistoryList';
import { SubmissionPanel } from '@/features/submissions/SubmissionPanel';
import { useGetAttemptQuery } from '@/shared/api/endpoints';
import { useContentLocale } from '@/shared/lib/locale';
import { Alert, PageTitle, Spinner } from '@/shared/ui/primitives';

const linkButton =
  'inline-flex h-10 items-center rounded-lg border border-line bg-surface px-4 text-sm font-medium hover:bg-sunken';

/** `/history`: every test and check the learner has finished. */
export function HistoryPage() {
  const { t } = useTranslation('history');
  return (
    <>
      <PageTitle subtitle={t('subtitle')}>{t('title')}</PageTitle>
      <HistoryList />
    </>
  );
}

/** `/history/:attemptId`: one finished run, read again; nothing in it can be changed. */
export function HistoryAttemptPage() {
  const { t } = useTranslation(['history', 'common']);
  const { attemptId = '' } = useParams();
  const lang = useContentLocale();
  const attempt = useGetAttemptQuery({ id: attemptId, lang });
  const back = (
    <p className="mb-4">
      <Link to="/history" className="text-sm font-medium text-brand hover:underline">
        ← {t('title')}
      </Link>
    </p>
  );

  if (attempt.isError || (attempt.data && attempt.data.status !== 'finished')) {
    return (
      <>
        {back}
        <Alert tone="bad">{t('notFound')}</Alert>
      </>
    );
  }
  if (!attempt.data) return <Spinner label={t('common:loading')} />;
  const { kind, targetId } = attempt.data;
  return (
    <div className="space-y-6">
      {back}
      <PageTitle>{t(`kind.${kind as 'lesson_test' | 'topic_check'}`)}</PageTitle>
      <ScoreCard attempt={attempt.data}>
        {kind === 'lesson_test' ? (
          <Link to={`/lessons/${targetId}`} className={linkButton}>
            {t('toLesson')}
          </Link>
        ) : null}
      </ScoreCard>
      <SubmissionPanel attemptId={attempt.data.id} />
      <AnswersReview attempt={attempt.data} title={t('common:assessment.review')} />
    </div>
  );
}
