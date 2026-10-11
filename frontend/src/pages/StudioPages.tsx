/** The studio: `/studio` and below. Loaded on demand, for teachers only. */
import { useEffect, useMemo, useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Link,
  Outlet,
  useLocation,
  useNavigate,
  useOutletContext,
  useParams,
  useSearchParams,
} from 'react-router';

import { ContentTree } from '@/features/content-editor/ContentTree';
import { SLUG, textIn } from '@/features/content-editor/draft';
import {
  EditorEnvProvider,
  useEditorEnv,
  type EditorEnv,
  type PreviewResult,
} from '@/features/content-editor/EditorContext';
import { EditorFrame } from '@/features/content-editor/EditorFrame';
import { CourseForm, LessonForm, TopicForm } from '@/features/content-editor/forms';
import { LanguagePicker, type Languages } from '@/features/studio/LanguagePicker';
import { PublicationPanel } from '@/features/studio/PublicationPanel';
import { AccessPanel } from '@/features/teaching/AccessPanel';
import {
  useCreateCourseMutation,
  useGetContentTreeQuery,
  useGetCourseDraftQuery,
  useGetEditorTemplatesQuery,
  useGetExerciseTypesQuery,
  usePreviewItemMutation,
  useGetLessonDraftQuery,
  useGetStandaloneLessonQuery,
  useGetStudioQuery,
  useGetTopicDraftQuery,
  usePublishCourseMutation,
  usePublishLessonMutation,
  useSaveCourseMutation,
  useSaveLessonMutation,
  useSaveStandaloneLessonMutation,
  useSaveTopicMutation,
} from '@/shared/api/endpoints';
import { errorCode } from '@/shared/api/errors';
import type {
  ContentTree as Tree,
  DraftLesson,
  DraftTopic,
  Publication,
  SaveOut,
  StudioItem,
} from '@/shared/api/types';
import { cn } from '@/shared/lib/cn';
import { LOCALE_NAMES, useContentLocale, type Locale } from '@/shared/lib/locale';
import { Button } from '@/shared/ui/Button';
import { Alert, Card, PageTitle, Spinner, TextField } from '@/shared/ui/primitives';

const previewLink =
  'inline-flex h-10 items-center rounded-lg border border-line bg-surface px-4 text-sm font-medium hover:bg-sunken';
const primaryLink =
  'inline-flex h-10 items-center rounded-lg bg-brand px-4 text-sm font-medium text-on-brand hover:bg-brand-strong';

function Loading({ failed }: { failed: boolean }) {
  const { t } = useTranslation('common');
  return failed ? (
    <Alert tone="bad">{t('errors.loadFailed')}</Alert>
  ) : (
    <Spinner label={t('loading')} />
  );
}

function BackToStudio() {
  const { t } = useTranslation('admin');
  return (
    <Link to="/studio" className="mb-4 inline-block text-sm text-brand hover:underline">
      {t('tree.back')}
    </Link>
  );
}

const idProblem = (id: string, message: string) => (SLUG.test(id) ? null : message);

// ----------------------------------------------------------------------- the list

function PublicationBadges({ publication }: { publication: Publication }) {
  const { t } = useTranslation('admin');
  const badge = 'shrink-0 rounded-full px-2.5 py-1 text-xs font-medium';
  return (
    <span className="flex flex-wrap gap-2">
      <span
        className={cn(
          badge,
          publication.visibility === 'public' ? 'bg-ok-soft text-ok' : 'bg-sunken text-muted',
        )}
      >
        {t(`publication.${publication.visibility}`)}
      </span>
      {publication.archived ? (
        <span className={cn(badge, 'bg-warn-soft')}>{t('publication.archived')}</span>
      ) : null}
      {publication.moderationState === 'blocked' ? (
        <span className={cn(badge, 'bg-bad-soft text-bad')}>{t('publication.blocked')}</span>
      ) : null}
    </span>
  );
}

function StudioRow({ item }: { item: StudioItem }) {
  const { t } = useTranslation('admin');
  const locale = useContentLocale();
  const title = textIn(item.title, locale, '') || textIn(item.title, item.defaultLocale ?? '', item.id);
  const to = item.kind === 'course' ? `/studio/courses/${item.id}` : `/studio/lessons/${item.id}`;
  return (
    <Link
      to={to}
      className="flex items-start justify-between gap-4 rounded-xl border border-line bg-surface p-4 transition-colors hover:border-brand"
    >
      <span className="min-w-0">
        <span className="block font-semibold">{title}</span>
        <span className="mt-1 block text-xs text-muted">
          {[
            item.id,
            item.locales.map((code) => LOCALE_NAMES[code as Locale] ?? code).join(', '),
            item.kind === 'course'
              ? t('studio.counts', { topics: item.topicCount ?? 0, lessons: item.lessonCount ?? 0 })
              : null,
          ]
            .filter(Boolean)
            .join(' · ')}
        </span>
      </span>
      <PublicationBadges publication={item.publication} />
    </Link>
  );
}

/** Start a course: an id, its languages and a title. It begins private and empty. */
function NewCourseForm({ languages, onCancel }: { languages: string[]; onCancel: () => void }) {
  const { t } = useTranslation(['admin', 'common']);
  const navigate = useNavigate();
  const interfaceLocale = useContentLocale();
  const [create, state] = useCreateCourseMutation();
  const [id, setId] = useState('');
  const [chosen, setChosen] = useState<Languages>(() => {
    const first = languages.includes(interfaceLocale) ? interfaceLocale : (languages[0] ?? '');
    return { locales: [first], defaultLocale: first };
  });
  const [title, setTitle] = useState<Record<string, string>>({});
  const ready = SLUG.test(id) && Boolean(title[chosen.defaultLocale]?.trim());
  const code = state.error ? (errorCode(state.error) ?? 'unknown') : null;

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const result = await create({
      id,
      locales: chosen.locales,
      defaultLocale: chosen.defaultLocale,
      title: Object.fromEntries(chosen.locales.map((locale) => [locale, title[locale] ?? ''])),
    });
    if ('data' in result && result.data) await navigate(`/studio/courses/${result.data.id}`);
  };

  return (
    <Card>
      <form className="space-y-4" onSubmit={(event) => void onSubmit(event)}>
        <h2 className="text-lg font-semibold">{t('studio.newCourse')}</h2>
        <TextField
          label={t('fields.id')}
          value={id}
          onChange={(event) => setId(event.target.value)}
          hint={t('fields.idHint')}
          className="max-w-xl"
          required
        />
        <LanguagePicker available={languages} value={chosen} onChange={setChosen} />
        {chosen.locales.map((locale) => (
          <TextField
            key={locale}
            label={`${t('studio.courseTitle')} (${locale.toUpperCase()})`}
            value={title[locale] ?? ''}
            onChange={(event) => setTitle({ ...title, [locale]: event.target.value })}
            required={locale === chosen.defaultLocale}
            className="max-w-xl"
          />
        ))}
        {code ? (
          <Alert tone="bad" live>
            {t(`common:errors.${code}`, { defaultValue: t('common:errors.unknown') })}
          </Alert>
        ) : null}
        <div className="flex gap-2">
          <Button type="submit" disabled={!ready || state.isLoading}>
            {t('studio.create')}
          </Button>
          <Button variant="ghost" onClick={onCancel}>
            {t('studio.cancel')}
          </Button>
        </div>
      </form>
    </Card>
  );
}

/** `/studio`: everything the teacher has authored, and where new things are started. */
export function StudioPage() {
  const { t } = useTranslation('admin');
  const studio = useGetStudioQuery();
  const [creating, setCreating] = useState(false);
  if (!studio.data) return <Loading failed={studio.isError} />;
  const { courses, lessons, languages } = studio.data;

  return (
    <>
      <PageTitle subtitle={t('studio.subtitle')}>{t('studio.title')}</PageTitle>
      <div className="space-y-8">
        <section aria-label={t('studio.courses')} className="space-y-3">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-xl font-bold">{t('studio.courses')}</h2>
            {creating ? null : (
              <Button onClick={() => setCreating(true)}>{t('studio.newCourse')}</Button>
            )}
          </div>
          {creating ? (
            <NewCourseForm languages={languages} onCancel={() => setCreating(false)} />
          ) : null}
          {courses.length === 0 && !creating ? (
            <p className="text-muted">{t('studio.noCourses')}</p>
          ) : null}
          <ul className="space-y-3">
            {courses.map((item) => (
              <li key={item.id}>
                <StudioRow item={item} />
              </li>
            ))}
          </ul>
        </section>

        <section aria-label={t('studio.lessons')} className="space-y-3">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-xl font-bold">{t('studio.lessons')}</h2>
            <Link to="/studio/new-lesson" className={primaryLink}>
              {t('studio.newLesson')}
            </Link>
          </div>
          {lessons.length === 0 ? <p className="text-muted">{t('studio.noLessons')}</p> : null}
          <ul className="space-y-3">
            {lessons.map((item) => (
              <li key={item.id}>
                <StudioRow item={item} />
              </li>
            ))}
          </ul>
        </section>
      </div>
    </>
  );
}

type PreviewIn = Parameters<NonNullable<EditorEnv['preview']>>[0];

/**
 * What the forms of an exercise need from the API, whichever page they are on: the
 * schemas of the exercise types, and a way to ask how an item looks to a learner.
 */
function useExerciseTools(): Pick<EditorEnv, 'exerciseTypes' | 'preview'> {
  const types = useGetExerciseTypesQuery();
  const [request] = usePreviewItemMutation();
  return useMemo(
    () => ({
      exerciseTypes: types.data,
      preview: async (body: PreviewIn): Promise<PreviewResult> => {
        const outcome = await request(body);
        if (!('error' in outcome)) return { data: outcome.data };
        const failure = (outcome.error as { data?: { error?: { message?: string; details?: unknown } } })
          .data?.error;
        const problems = (failure?.details as { problems?: { where: string; message: string }[] })
          ?.problems;
        return {
          problems: problems?.map((problem) => `${problem.where}: ${problem.message}`) ?? [
            failure?.message ?? '',
          ],
        };
      },
    }),
    [types.data, request],
  );
}

// ------------------------------------------------------------------- a course

/** Frame of the course editor: the course tree beside whatever is being edited. */
export function CourseLayout() {
  const { t } = useTranslation(['admin', 'common']);
  const { courseId = '' } = useParams();
  const tree = useGetContentTreeQuery(courseId);
  const templates = useGetEditorTemplatesQuery(tree.data?.locales ?? [], { skip: !tree.data });
  const tools = useExerciseTools();

  const env = useMemo(
    () =>
      tree.data && templates.data
        ? {
            locales: tree.data.locales,
            defaultLocale: tree.data.defaultLocale,
            templates: templates.data,
            ...tools,
          }
        : null,
    [tree.data, templates.data, tools],
  );

  if (tree.isError || templates.isError) {
    return (
      <>
        <BackToStudio />
        <Alert tone="bad">{t('common:errors.loadFailed')}</Alert>
      </>
    );
  }
  if (!env || !tree.data) return <Spinner label={t('common:loading')} />;

  return (
    <EditorEnvProvider value={env}>
      <BackToStudio />
      <div className="grid items-start gap-6 lg:grid-cols-[18rem_minmax(0,1fr)]">
        <aside className="lg:sticky lg:top-4">
          <ContentTree tree={tree.data} base={`/studio/courses/${courseId}`} />
        </aside>
        <div className="min-w-0">
          <Outlet context={tree.data} />
        </div>
      </div>
    </EditorEnvProvider>
  );
}

/** Display names for the ids in an order list, in the interface language. */
function useTitles(): { topics: Record<string, string>; lessons: Record<string, string> } {
  const tree = useOutletContext<Tree>();
  const locale = useContentLocale();
  return useMemo(() => {
    const topics: Record<string, string> = {};
    const lessons: Record<string, string> = {};
    for (const topic of tree.topics) {
      topics[topic.id] = textIn(topic.title, locale, topic.id);
      for (const lesson of topic.lessons) {
        lessons[lesson.id] = textIn(lesson.title, locale, lesson.id);
      }
    }
    return { topics, lessons };
  }, [tree, locale]);
}

/** What the page that created a document hands to the page that goes on editing it. */
interface Handover {
  saved?: SaveOut;
}

/**
 * The outcome of the save that created the document being opened, if it was just
 * created: the page that made the save has been left, so this one reports it.
 */
function useCreationReport(ready: boolean): SaveOut | undefined {
  const location = useLocation();
  const navigate = useNavigate();
  const saved = (location.state as Handover | null)?.saved;
  // Once the editor has taken it, drop it from history: a reload should not repeat it.
  useEffect(() => {
    if (ready && saved) void navigate(location.pathname, { replace: true, state: null });
  }, [ready, saved, navigate, location.pathname]);
  return saved;
}

export function CoursePage() {
  const { t } = useTranslation('admin');
  const { courseId = '' } = useParams();
  const tree = useOutletContext<Tree>();
  const titles = useTitles();
  const { data, isError, refetch } = useGetCourseDraftQuery(courseId);
  const [save] = useSaveCourseMutation();
  const [publish, publishing] = usePublishCourseMutation();
  if (!data) return <Loading failed={isError} />;

  return (
    <div className="space-y-6">
      <PublicationPanel
        publication={tree.publication}
        onChange={(body) => publish({ id: courseId, body })}
        busy={publishing.isLoading}
        failed={publishing.isError}
      />
      {tree.publication.visibility === 'private' ? <AccessPanel kind="course" id={courseId} /> : null}
      <EditorFrame
        heading={t('tree.course')}
        source={data.course}
        save={(course, dryRun) =>
          save({ courseId, body: { baseRevision: data.revision, course }, dryRun })
        }
        onReload={() => void refetch()}
        toolbar={
          <a href={`/courses/${courseId}`} target="_blank" rel="noreferrer" className={previewLink}>
            {t('actions.openCourse')}
          </a>
        }
      >
        {(draft, change) => (
          <CourseForm draft={draft} onChange={change} topicTitles={titles.topics} />
        )}
      </EditorFrame>
    </div>
  );
}

export function TopicPage() {
  const { courseId = '', topicId = '' } = useParams();
  const titles = useTitles();
  const { data, isError, refetch } = useGetTopicDraftQuery({ courseId, id: topicId });
  const [save] = useSaveTopicMutation();
  const created = useCreationReport(Boolean(data));
  if (!data) return <Loading failed={isError} />;

  return (
    <EditorFrame
      // A different topic is a different editing session.
      key={topicId}
      heading={titles.topics[topicId] ?? topicId}
      source={data.topic}
      created={created}
      save={(topic, dryRun) =>
        save({ courseId, id: topicId, body: { baseRevision: data.revision, topic }, dryRun })
      }
      onReload={() => void refetch()}
    >
      {(draft, change) => (
        <TopicForm draft={draft} onChange={change} isNew={false} lessonTitles={titles.lessons} />
      )}
    </EditorFrame>
  );
}

export function NewTopicPage() {
  const { t } = useTranslation('admin');
  const { courseId = '' } = useParams();
  const navigate = useNavigate();
  const { templates } = useEditorEnv();
  const [save] = useSaveTopicMutation();

  return (
    <EditorFrame<DraftTopic>
      heading={t('new.topic')}
      source={templates.topic}
      blocked={(draft) => idProblem(draft.id, t('status.invalidId'))}
      save={(topic, dryRun) =>
        save({ courseId, id: topic.id, body: { baseRevision: null, topic }, dryRun })
      }
      onSaved={(topic, saved) =>
        void navigate(`/studio/courses/${courseId}/topics/${topic.id}`, {
          replace: true,
          state: { saved },
        })
      }
    >
      {(draft, change) => <TopicForm draft={draft} onChange={change} isNew lessonTitles={{}} />}
    </EditorFrame>
  );
}

export function LessonPage() {
  const { t } = useTranslation('admin');
  const { courseId = '', lessonId = '' } = useParams();
  const titles = useTitles();
  const { data, isError, refetch } = useGetLessonDraftQuery({ courseId, id: lessonId });
  const [save] = useSaveLessonMutation();
  const created = useCreationReport(Boolean(data));
  if (!data) return <Loading failed={isError} />;

  return (
    <EditorFrame
      key={lessonId}
      heading={titles.lessons[lessonId] ?? lessonId}
      source={data.lesson}
      created={created}
      save={(lesson, dryRun) =>
        save({
          courseId,
          id: lessonId,
          body: { baseRevision: data.revision, topicId: data.topicId, lesson },
          dryRun,
        })
      }
      onReload={() => void refetch()}
      toolbar={
        // The author can open any lesson, hidden ones too: this is the preview.
        <a href={`/lessons/${lessonId}`} target="_blank" rel="noreferrer" className={previewLink}>
          {t('actions.open')}
        </a>
      }
    >
      {(draft, change) => <LessonForm draft={draft} onChange={change} isNew={false} />}
    </EditorFrame>
  );
}

export function NewLessonPage() {
  const { t } = useTranslation('admin');
  const { courseId = '' } = useParams();
  const navigate = useNavigate();
  const tree = useOutletContext<Tree>();
  const titles = useTitles();
  const { templates } = useEditorEnv();
  const [save] = useSaveLessonMutation();
  const topicId = useSearchParams()[0].get('topic') ?? '';

  if (!tree.topics.some((topic) => topic.id === topicId)) {
    return <Alert tone="warn">{t('status.needsTopic')}</Alert>;
  }
  return (
    <EditorFrame<DraftLesson>
      key={topicId}
      heading={t('new.lesson', { topic: titles.topics[topicId] })}
      source={templates.lesson}
      blocked={(draft) => idProblem(draft.id, t('status.invalidId'))}
      save={(lesson, dryRun) =>
        save({ courseId, id: lesson.id, body: { baseRevision: null, topicId, lesson }, dryRun })
      }
      onSaved={(lesson, saved) =>
        void navigate(`/studio/courses/${courseId}/lessons/${lesson.id}`, {
          replace: true,
          state: { saved },
        })
      }
    >
      {(draft, change) => <LessonForm draft={draft} onChange={change} isNew />}
    </EditorFrame>
  );
}

// ---------------------------------------------------------- a lesson that stands alone

/** `/studio/lessons/:lessonId`: a lesson outside any course. */
export function StandaloneLessonPage() {
  const { t } = useTranslation('admin');
  const { lessonId = '' } = useParams();
  const { data, isError, refetch } = useGetStandaloneLessonQuery(lessonId);
  const templates = useGetEditorTemplatesQuery(data?.locales ?? [], { skip: !data });
  const tools = useExerciseTools();
  const [save] = useSaveStandaloneLessonMutation();
  const [publish, publishing] = usePublishLessonMutation();
  const created = useCreationReport(Boolean(data));

  const env = useMemo(
    () =>
      data && templates.data
        ? {
            locales: data.locales,
            defaultLocale: data.defaultLocale,
            templates: templates.data,
            ...tools,
          }
        : null,
    [data, templates.data, tools],
  );
  if (!data || !env) {
    return (
      <>
        <BackToStudio />
        <Loading failed={isError || templates.isError} />
      </>
    );
  }
  const title = textIn(data.lesson.title.$t, data.defaultLocale, lessonId);

  return (
    <EditorEnvProvider value={env}>
      <BackToStudio />
      <div className="space-y-6">
        <PublicationPanel
          publication={data.publication}
          onChange={(body) => publish({ id: lessonId, body })}
          busy={publishing.isLoading}
          failed={publishing.isError}
        />
        {data.publication.visibility === 'private' ? (
          <AccessPanel kind="lesson" id={lessonId} />
        ) : null}
        <EditorFrame
          key={lessonId}
          heading={title}
          source={data.lesson}
          created={created}
          save={(lesson, dryRun) =>
            save({ id: lessonId, body: { baseRevision: data.revision, lesson }, dryRun })
          }
          onReload={() => void refetch()}
          toolbar={
            <a href={`/lessons/${lessonId}`} target="_blank" rel="noreferrer" className={previewLink}>
              {t('actions.open')}
            </a>
          }
        >
          {(draft, change) => <LessonForm draft={draft} onChange={change} isNew={false} standalone />}
        </EditorFrame>
      </div>
    </EditorEnvProvider>
  );
}

/** `/studio/new-lesson`: choose the languages, then write the lesson. */
export function NewStandaloneLessonPage() {
  const { t } = useTranslation('admin');
  const interfaceLocale = useContentLocale();
  const studio = useGetStudioQuery();
  const [chosen, setChosen] = useState<Languages | null>(null);
  const [confirmed, setConfirmed] = useState(false);

  if (!studio.data) {
    return (
      <>
        <BackToStudio />
        <Loading failed={studio.isError} />
      </>
    );
  }
  const { languages } = studio.data;
  const first = languages.includes(interfaceLocale) ? interfaceLocale : (languages[0] ?? '');
  const value = chosen ?? { locales: [first], defaultLocale: first };

  if (!confirmed) {
    return (
      <>
        <BackToStudio />
        <PageTitle subtitle={t('studio.chooseLanguages')}>{t('new.standaloneLesson')}</PageTitle>
        <Card className="space-y-4">
          <LanguagePicker available={languages} value={value} onChange={setChosen} />
          <Button
            onClick={() => {
              setChosen(value);
              setConfirmed(true);
            }}
          >
            {t('studio.continue')}
          </Button>
        </Card>
      </>
    );
  }
  return <NewStandaloneLessonEditor languages={value} />;
}

function NewStandaloneLessonEditor({ languages }: { languages: Languages }) {
  const { t } = useTranslation('admin');
  const navigate = useNavigate();
  const templates = useGetEditorTemplatesQuery(languages.locales);
  const tools = useExerciseTools();
  const [save] = useSaveStandaloneLessonMutation();

  const env = useMemo(
    () => (templates.data ? { ...languages, templates: templates.data, ...tools } : null),
    [languages, templates.data, tools],
  );
  if (!env) {
    return (
      <>
        <BackToStudio />
        <Loading failed={templates.isError} />
      </>
    );
  }
  return (
    <EditorEnvProvider value={env}>
      <BackToStudio />
      <EditorFrame<DraftLesson>
        heading={t('new.standaloneLesson')}
        source={env.templates.lesson}
        blocked={(draft) => idProblem(draft.id, t('status.invalidId'))}
        save={(lesson, dryRun) =>
          save({ id: lesson.id, body: { baseRevision: null, lesson, ...languages }, dryRun })
        }
        onSaved={(lesson, saved) =>
          void navigate(`/studio/lessons/${lesson.id}`, { replace: true, state: { saved } })
        }
      >
        {(draft, change) => <LessonForm draft={draft} onChange={change} isNew standalone />}
      </EditorFrame>
    </EditorEnvProvider>
  );
}
