import { useTranslation } from 'react-i18next';
import { Link, useParams } from 'react-router';

import { ReportButton } from '@/features/moderation/ReportButton';
import { RichText } from '@/music/text/RichText';
import { useGetCourseProgressQuery, useGetCourseQuery } from '@/shared/api/endpoints';
import { errorStatus } from '@/shared/api/errors';
import type { LessonProgress, LessonSummary, TopicOut, TopicProgress } from '@/shared/api/types';
import { cn } from '@/shared/lib/cn';
import { useContentLocale } from '@/shared/lib/locale';
import { Alert, Card, PageTitle, Spinner } from '@/shared/ui/primitives';

const percent = (score: number) => `${Math.round(score * 100)}%`;

function StatusBadge({ status, unlocked }: { status: LessonProgress['status']; unlocked: boolean }) {
  const { t } = useTranslation();
  const key = unlocked ? status : 'locked';
  return (
    <span
      className={cn(
        'shrink-0 rounded-full px-2.5 py-1 text-xs font-medium',
        key === 'completed' && 'bg-ok-soft text-ok',
        key === 'in_progress' && 'bg-brand-soft text-brand',
        key === 'not_started' && 'bg-sunken text-muted',
        key === 'locked' && 'bg-sunken text-muted',
      )}
    >
      {key === 'locked' ? '🔒 ' : key === 'completed' ? '✓ ' : ''}
      {t(`status.${key}`)}
    </span>
  );
}

interface RowProps {
  to: string;
  unlocked: boolean;
  status: LessonProgress['status'];
  title: string;
  description: string;
  meta: string;
}

/** A lesson or check in the course map: a link when open, plain text when locked. */
function Row({ to, unlocked, status, title, description, meta }: RowProps) {
  const body = (
    <>
      <div className="min-w-0">
        <p className="font-semibold">
          <RichText text={title} />
        </p>
        {description ? (
          <p className="mt-0.5 text-sm text-muted">
            <RichText text={description} />
          </p>
        ) : null}
        <p className="mt-1 text-xs text-muted">{meta}</p>
      </div>
      <StatusBadge status={status} unlocked={unlocked} />
    </>
  );
  const layout = 'flex items-start justify-between gap-4 rounded-xl border border-line p-4';
  if (!unlocked) {
    return (
      <div className={cn(layout, 'bg-sunken opacity-70')} aria-disabled>
        {body}
      </div>
    );
  }
  return (
    <Link to={to} className={cn(layout, 'bg-surface transition-colors hover:border-brand')}>
      {body}
    </Link>
  );
}

function LessonRow({ lesson, progress }: { lesson: LessonSummary; progress?: LessonProgress }) {
  const { t } = useTranslation();
  const best = progress?.bestScore;
  return (
    <Row
      to={`/lessons/${lesson.id}`}
      unlocked={progress?.unlocked ?? false}
      status={progress?.status ?? 'not_started'}
      title={lesson.title}
      description={lesson.description ?? ''}
      meta={[
        t('course.minutes', { count: lesson.estimatedMinutes }),
        best == null ? null : t('course.best', { score: percent(best) }),
      ]
        .filter(Boolean)
        .join(' · ')}
    />
  );
}

function TopicSection({
  courseId,
  topic,
  progress,
  lessons,
}: {
  courseId: string;
  topic: TopicOut;
  progress?: TopicProgress;
  lessons: Record<string, LessonProgress>;
}) {
  const { t } = useTranslation();
  const best = progress?.bestScore;
  return (
    <Card>
      <h2 className="text-xl font-bold">
        <RichText text={topic.title} />
      </h2>
      {topic.description ? (
        <p className="mt-1 text-muted">
          <RichText text={topic.description} />
        </p>
      ) : null}
      <ol className="mt-5 space-y-3">
        {topic.lessons.map((lesson) => (
          <li key={lesson.id}>
            <LessonRow lesson={lesson} progress={lessons[lesson.id]} />
          </li>
        ))}
        <li>
          <Row
            to={`/courses/${courseId}/topics/${topic.id}/check`}
            unlocked={progress?.checkUnlocked ?? false}
            status={progress?.status === 'completed' ? 'completed' : 'not_started'}
            title={t('course.check')}
            description={t('course.checkDescription')}
            meta={[
              t('course.questions', { count: topic.check.itemCount }),
              best == null ? null : t('course.best', { score: percent(best) }),
            ]
              .filter(Boolean)
              .join(' · ')}
          />
        </li>
      </ol>
    </Card>
  );
}

function BackToHub() {
  const { t } = useTranslation();
  return (
    <Link to="/" className="mb-4 inline-block text-sm text-brand hover:underline">
      ← {t('nav.hub')}
    </Link>
  );
}

/** `/courses/:courseId`: a course at a glance: topics, lessons, what is done and what is open. */
export function CourseMapPage() {
  const { t } = useTranslation();
  const { courseId = '' } = useParams();
  const lang = useContentLocale();
  const course = useGetCourseQuery({ id: courseId, lang });
  const progress = useGetCourseProgressQuery(courseId);

  if (course.isError || progress.isError) {
    // A course one may not see answers exactly like one that does not exist.
    const missing = errorStatus(course.error ?? progress.error) === 404;
    return (
      <>
        <BackToHub />
        <Alert tone="bad">{t(missing ? 'errors.course_not_found' : 'errors.loadFailed')}</Alert>
      </>
    );
  }
  if (!course.data || !progress.data) return <Spinner label={t('loading')} />;

  const { author } = course.data;
  return (
    <>
      <BackToHub />
      <PageTitle subtitle={author ? t('hub.by', { name: author.name }) : null}>
        <RichText text={course.data.title} />
      </PageTitle>
      <ReportButton kind="course" id={courseId} className="mb-6" />
      <div className="space-y-6">
        {course.data.topics.map((topic) => (
          <TopicSection
            key={topic.id}
            courseId={courseId}
            topic={topic}
            progress={progress.data?.topics[topic.id]}
            lessons={progress.data?.lessons ?? {}}
          />
        ))}
      </div>
    </>
  );
}
