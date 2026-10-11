import { skipToken } from '@reduxjs/toolkit/query';
import { useTranslation } from 'react-i18next';
import { useSelector } from 'react-redux';
import { Link, useParams } from 'react-router';

import { AssessmentRunner, type BackLink } from '@/features/assessment-runner/AssessmentRunner';
import { LessonPlayer } from '@/features/lesson-player/LessonPlayer';
import { ReportButton } from '@/features/moderation/ReportButton';
import { selectQueuedStep, type WithOutbox } from '@/features/outbox/outboxSlice';
import { RichText } from '@/music/text/RichText';
import {
  useGetCourseQuery,
  useGetLessonProgressQuery,
  useGetLessonQuery,
} from '@/shared/api/endpoints';
import { errorStatus } from '@/shared/api/errors';
import { useContentLocale } from '@/shared/lib/locale';
import { Alert, PageTitle, Spinner } from '@/shared/ui/primitives';
import { linkButton } from '@/shared/ui/Button';

const actionLink = linkButton('primary');

/** Where "back" leads: the course a lesson or topic belongs to, or the hub without one. */
function useBack(courseId: string | null | undefined): BackLink {
  const { t } = useTranslation();
  return courseId
    ? { to: `/courses/${courseId}`, label: t('nav.course') }
    : { to: '/', label: t('nav.hub') };
}

function Back({ link }: { link: BackLink }) {
  return (
    <Link to={link.to} className="mb-4 inline-block text-sm text-brand hover:underline">
      ← {link.label}
    </Link>
  );
}

/** `/lessons/:lessonId`: the lesson itself, part of a course or standing alone. */
export function LessonPage() {
  const { t } = useTranslation();
  const { lessonId = '' } = useParams();
  const lang = useContentLocale();
  const lesson = useGetLessonQuery({ id: lessonId, lang });
  const progress = useGetLessonProgressQuery(lessonId);
  // A step reached just before a reload may still be on its way to the server.
  const queuedStep = useSelector((state: WithOutbox) => selectQueuedStep(state, lessonId));
  const back = useBack(lesson.data?.courseId);

  if (lesson.isError || progress.isError) {
    const missing = errorStatus(lesson.error ?? progress.error) === 404;
    return <Alert tone="bad">{t(missing ? 'errors.lesson_not_found' : 'errors.loadFailed')}</Alert>;
  }
  if (!lesson.data || !progress.data) return <Spinner label={t('loading')} />;

  if (!progress.data.unlocked) {
    return (
      <>
        <Back link={back} />
        <Alert tone="warn">{t('lesson.locked')}</Alert>
      </>
    );
  }
  return (
    <>
      <Back link={back} />
      {/* A lesson of a course is reported as its course, from the course page. */}
      {lesson.data.courseId ? null : (
        <ReportButton kind="lesson" id={lesson.data.id} className="mb-4" />
      )}
      {/* Keyed by lesson: each lesson has its own step position. A language switch
          keeps the key, so the learner stays on the same step in the new language. */}
      <LessonPlayer
        key={lesson.data.id}
        lesson={lesson.data}
        initialStep={Math.max(progress.data.lastStep, queuedStep ?? 0)}
        // Its author walks through freely, to see the lesson as it reads.
        unrestricted={lesson.data.canEdit}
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
  const courseId = lesson.data?.courseId;
  // Only a lesson of a course has something that follows it.
  const course = useGetCourseQuery(courseId ? { id: courseId, lang } : skipToken);
  const back = useBack(courseId);

  const lessons = course.data?.topics.flatMap((topic) => topic.lessons) ?? [];
  const next = lessons[lessons.findIndex((entry) => entry.id === lessonId) + 1];
  const topic = course.data?.topics.find((entry) =>
    entry.lessons.some((item) => item.id === lessonId),
  );
  // After the last lesson of a topic, the way forward is the topic check.
  const nextInTopic = topic?.lessons.some((entry) => entry.id === next?.id) ? next : undefined;

  return (
    <>
      <Back link={back} />
      {/* A test page explains no terms, not even in its title: a hint there would be a crib. */}
      <PageTitle subtitle={lesson.data ? <RichText text={lesson.data.title} /> : null}>
        {t('assessment.lessonTest')}
      </PageTitle>
      <AssessmentRunner
        kind="lesson_test"
        targetId={lessonId}
        back={back}
        onPassed={
          nextInTopic ? (
            <Link to={`/lessons/${nextInTopic.id}`} className={actionLink}>
              {t('assessment.nextLesson')}
            </Link>
          ) : topic && courseId ? (
            <Link to={`/courses/${courseId}/topics/${topic.id}/check`} className={actionLink}>
              {t('assessment.toCheck')}
            </Link>
          ) : null
        }
      />
    </>
  );
}

/** `/courses/:courseId/topics/:topicId/check`: the check that completes a topic. */
export function TopicCheckPage() {
  const { t } = useTranslation();
  // An old link may lack the course: the check still runs, only without its title.
  const { courseId, topicId = '' } = useParams();
  const lang = useContentLocale();
  const course = useGetCourseQuery(courseId ? { id: courseId, lang } : skipToken);
  const topic = course.data?.topics.find((entry) => entry.id === topicId);
  const back = useBack(courseId);

  return (
    <>
      <Back link={back} />
      <PageTitle subtitle={topic ? <RichText text={topic.title} /> : null}>
        {t('assessment.topicCheck')}
      </PageTitle>
      <AssessmentRunner kind="topic_check" targetId={topicId} back={back} />
    </>
  );
}
