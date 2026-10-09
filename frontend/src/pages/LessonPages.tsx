import { useTranslation } from 'react-i18next';
import { useSelector } from 'react-redux';
import { Link, useParams } from 'react-router';

import { AssessmentRunner } from '@/features/assessment-runner/AssessmentRunner';
import { LessonPlayer } from '@/features/lesson-player/LessonPlayer';
import { MusicText } from '@/music/i18n/MusicI18n';
import { useGetCourseQuery, useGetLessonQuery, useGetProgressQuery } from '@/shared/api/endpoints';
import { errorStatus } from '@/shared/api/errors';
import { selectIsAdmin } from '@/shared/api/sessionSlice';
import { useContentLocale } from '@/shared/lib/locale';
import { Alert, PageTitle, Spinner } from '@/shared/ui/primitives';

const linkButton =
  'inline-flex h-10 items-center rounded-lg bg-brand px-4 text-sm font-medium text-on-brand hover:bg-brand-strong';

function BackToCourse() {
  const { t } = useTranslation();
  return (
    <Link to="/" className="mb-4 inline-block text-sm text-brand hover:underline">
      ← {t('nav.course')}
    </Link>
  );
}

/** `/lessons/:lessonId`: the lesson itself. */
export function LessonPage() {
  const { t } = useTranslation();
  const { lessonId = '' } = useParams();
  const lang = useContentLocale();
  const lesson = useGetLessonQuery({ id: lessonId, lang });
  const progress = useGetProgressQuery();
  const isAdmin = useSelector(selectIsAdmin);

  if (lesson.isError) {
    const missing = errorStatus(lesson.error) === 404;
    return <Alert tone="bad">{t(missing ? 'errors.lesson_not_found' : 'errors.loadFailed')}</Alert>;
  }
  if (!lesson.data || !progress.data) return <Spinner label={t('loading')} />;

  const state = progress.data.lessons[lessonId];
  if (!state?.unlocked) {
    return (
      <>
        <BackToCourse />
        <Alert tone="warn">{t('lesson.locked')}</Alert>
      </>
    );
  }
  return (
    <>
      <BackToCourse />
      {/* Keyed by lesson: each lesson has its own step position. A language switch
          keeps the key, so the learner stays on the same step in the new language. */}
      <LessonPlayer
        key={lesson.data.id}
        lesson={lesson.data}
        initialStep={state.lastStep}
        unrestricted={isAdmin}
      />
    </>
  );
}

/** `/lessons/:lessonId/test`: the test that completes a lesson. */
export function LessonTestPage() {
  const { t } = useTranslation();
  const { lessonId = '' } = useParams();
  const lang = useContentLocale();
  const lesson = useGetLessonQuery({ id: lessonId, lang });
  const course = useGetCourseQuery(lang);

  const lessons = course.data?.topics.flatMap((topic) => topic.lessons) ?? [];
  const next = lessons[lessons.findIndex((entry) => entry.id === lessonId) + 1];
  const topic = course.data?.topics.find((entry) =>
    entry.lessons.some((item) => item.id === lessonId),
  );
  // After the last lesson of a topic, the way forward is the topic check.
  const nextInTopic = topic?.lessons.some((entry) => entry.id === next?.id) ? next : undefined;

  return (
    <>
      <BackToCourse />
      <PageTitle subtitle={lesson.data ? <MusicText text={lesson.data.title} /> : null}>
        {t('assessment.lessonTest')}
      </PageTitle>
      <AssessmentRunner
        kind="lesson_test"
        targetId={lessonId}
        onPassed={
          nextInTopic ? (
            <Link to={`/lessons/${nextInTopic.id}`} className={linkButton}>
              {t('assessment.nextLesson')}
            </Link>
          ) : topic ? (
            <Link to={`/topics/${topic.id}/check`} className={linkButton}>
              {t('assessment.toCheck')}
            </Link>
          ) : null
        }
      />
    </>
  );
}

/** `/topics/:topicId/check`: the check that completes a topic. */
export function TopicCheckPage() {
  const { t } = useTranslation();
  const { topicId = '' } = useParams();
  const lang = useContentLocale();
  const course = useGetCourseQuery(lang);
  const topic = course.data?.topics.find((entry) => entry.id === topicId);

  return (
    <>
      <BackToCourse />
      <PageTitle subtitle={topic ? <MusicText text={topic.title} /> : null}>
        {t('assessment.topicCheck')}
      </PageTitle>
      <AssessmentRunner kind="topic_check" targetId={topicId} />
    </>
  );
}
