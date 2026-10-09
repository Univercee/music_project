/** The content editor: `/admin` and below. Loaded on demand, for admins only. */
import { useEffect, useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import {
  Outlet,
  useLocation,
  useNavigate,
  useOutletContext,
  useParams,
  useSearchParams,
} from 'react-router';

import { ContentTree } from '@/features/content-editor/ContentTree';
import { SLUG, textIn } from '@/features/content-editor/draft';
import { EditorEnvProvider, useEditorEnv } from '@/features/content-editor/EditorContext';
import { EditorFrame } from '@/features/content-editor/EditorFrame';
import { CourseForm, LessonForm, TopicForm } from '@/features/content-editor/forms';
import {
  useGetContentTreeQuery,
  useGetCourseDraftQuery,
  useGetEditorTemplatesQuery,
  useGetLessonDraftQuery,
  useGetTopicDraftQuery,
  useSaveCourseMutation,
  useSaveLessonMutation,
  useSaveTopicMutation,
} from '@/shared/api/endpoints';
import type { ContentTree as Tree, DraftLesson, DraftTopic, SaveOut } from '@/shared/api/types';
import { useContentLocale } from '@/shared/lib/locale';
import { Alert, Spinner } from '@/shared/ui/primitives';

const previewLink =
  'inline-flex h-10 items-center rounded-lg border border-line bg-surface px-4 text-sm font-medium hover:bg-sunken';

/** Frame of the editor: the course tree beside whatever is being edited. */
export function AdminLayout() {
  const { t } = useTranslation(['admin', 'common']);
  const tree = useGetContentTreeQuery();
  const templates = useGetEditorTemplatesQuery();

  const env = useMemo(
    () =>
      tree.data && templates.data
        ? {
            locales: tree.data.locales,
            defaultLocale: tree.data.defaultLocale,
            templates: templates.data,
          }
        : null,
    [tree.data, templates.data],
  );

  if (tree.isError || templates.isError) {
    return <Alert tone="bad">{t('common:errors.loadFailed')}</Alert>;
  }
  if (!env || !tree.data) return <Spinner label={t('common:loading')} />;

  return (
    <EditorEnvProvider value={env}>
      <div className="grid items-start gap-6 lg:grid-cols-[18rem_minmax(0,1fr)]">
        <aside className="lg:sticky lg:top-4">
          <ContentTree tree={tree.data} />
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

function Loading({ failed }: { failed: boolean }) {
  const { t } = useTranslation('common');
  return failed ? (
    <Alert tone="bad">{t('errors.loadFailed')}</Alert>
  ) : (
    <Spinner label={t('loading')} />
  );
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

// ------------------------------------------------------------------------ course

export function AdminCoursePage() {
  const { t } = useTranslation('admin');
  const titles = useTitles();
  const { data, isError, refetch } = useGetCourseDraftQuery();
  const [save] = useSaveCourseMutation();
  if (!data) return <Loading failed={isError} />;

  return (
    <EditorFrame
      heading={t('tree.course')}
      source={data.course}
      save={(course, dryRun) => save({ body: { baseRevision: data.revision, course }, dryRun })}
      onReload={() => void refetch()}
    >
      {(draft, change) => (
        <CourseForm draft={draft} onChange={change} topicTitles={titles.topics} />
      )}
    </EditorFrame>
  );
}

// ------------------------------------------------------------------------- topic

const idProblem = (id: string, message: string) => (SLUG.test(id) ? null : message);

export function AdminTopicPage() {
  const { topicId = '' } = useParams();
  const titles = useTitles();
  const { data, isError, refetch } = useGetTopicDraftQuery(topicId);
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
        save({ id: topicId, body: { baseRevision: data.revision, topic }, dryRun })
      }
      onReload={() => void refetch()}
    >
      {(draft, change) => (
        <TopicForm draft={draft} onChange={change} isNew={false} lessonTitles={titles.lessons} />
      )}
    </EditorFrame>
  );
}

export function AdminNewTopicPage() {
  const { t } = useTranslation('admin');
  const navigate = useNavigate();
  const { templates } = useEditorEnv();
  const [save] = useSaveTopicMutation();

  return (
    <EditorFrame<DraftTopic>
      heading={t('new.topic')}
      source={templates.topic}
      blocked={(draft) => idProblem(draft.id, t('status.invalidId'))}
      save={(topic, dryRun) =>
        save({ id: topic.id, body: { baseRevision: null, topic }, dryRun })
      }
      onSaved={(topic, saved) =>
        void navigate(`/admin/topics/${topic.id}`, { replace: true, state: { saved } })
      }
    >
      {(draft, change) => <TopicForm draft={draft} onChange={change} isNew lessonTitles={{}} />}
    </EditorFrame>
  );
}

// ------------------------------------------------------------------------ lesson

export function AdminLessonPage() {
  const { t } = useTranslation('admin');
  const { lessonId = '' } = useParams();
  const titles = useTitles();
  const { data, isError, refetch } = useGetLessonDraftQuery(lessonId);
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
          id: lessonId,
          body: { baseRevision: data.revision, topicId: data.topicId, lesson },
          dryRun,
        })
      }
      onReload={() => void refetch()}
      toolbar={
        // Admins can open any lesson, hidden ones too: this is the preview.
        <a href={`/lessons/${lessonId}`} target="_blank" rel="noreferrer" className={previewLink}>
          {t('actions.open')}
        </a>
      }
    >
      {(draft, change) => <LessonForm draft={draft} onChange={change} isNew={false} />}
    </EditorFrame>
  );
}

export function AdminNewLessonPage() {
  const { t } = useTranslation('admin');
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
        save({ id: lesson.id, body: { baseRevision: null, topicId, lesson }, dryRun })
      }
      onSaved={(lesson, saved) =>
        void navigate(`/admin/lessons/${lesson.id}`, { replace: true, state: { saved } })
      }
    >
      {(draft, change) => <LessonForm draft={draft} onChange={change} isNew />}
    </EditorFrame>
  );
}
