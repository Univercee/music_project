/** `/studio/:author/:course` and below: a course, its topics and its lessons. */
import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';
import { Outlet, useNavigate, useOutletContext, useParams, useSearchParams } from 'react-router';

import { ContentTree } from '@/features/content-editor/ContentTree';
import { textIn } from '@/features/content-editor/draft';
import { EditorEnvProvider, useEditorEnv } from '@/features/content-editor/EditorContext';
import { EditorFrame } from '@/features/content-editor/EditorFrame';
import { CourseForm, LessonForm, TopicForm } from '@/features/content-editor/forms';
import { lastPart, pageOf, studioOf, useCourseAddress } from '@/shared/lib/address';
import { SharingForm } from '@/features/studio/SharingForm';
import {
  useCreateLessonMutation,
  useCreateTopicMutation,
  useGetContentTreeQuery,
  useGetCourseDraftQuery,
  useGetEditorTemplatesQuery,
  useGetLessonDraftQuery,
  useGetTopicDraftQuery,
  usePublishCourseMutation,
  useSaveCourseMutation,
  useSaveLessonMutation,
  useSaveTopicMutation,
} from '@/shared/api/endpoints';
import type { ContentTree as Tree, DraftLesson, DraftTopic } from '@/shared/api/types';
import { useContentLocale } from '@/shared/lib/locale';
import { Alert, Spinner } from '@/shared/ui/primitives';

import { BackToStudio, Loading, previewLink, useCreationReport, useExerciseTools } from './shared';

// ------------------------------------------------------------------- a course

/** Frame of the course editor: the course tree beside whatever is being edited. */
export function CourseLayout() {
  const { t } = useTranslation(['admin', 'common']);
  const courseId = useCourseAddress();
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
        {/* Scrolls on its own: a long course stays reachable beside a long form. */}
        <aside className="lg:sticky lg:top-4 lg:max-h-[calc(100dvh-2rem)] lg:overflow-y-auto lg:overscroll-contain lg:pr-1">
          <ContentTree tree={tree.data} base={studioOf(courseId)} />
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

export function CoursePage() {
  const { t } = useTranslation('admin');
  const courseId = useCourseAddress();
  const tree = useOutletContext<Tree>();
  const titles = useTitles();
  const { data, isError, refetch } = useGetCourseDraftQuery(courseId);
  const [save] = useSaveCourseMutation();
  const [publish] = usePublishCourseMutation();
  if (!data) return <Loading failed={isError} />;

  return (
    <div className="space-y-6">
      <SharingForm
        id={courseId}
        publication={tree.publication}
        publish={(body) => publish({ id: courseId, body })}
      />
      <EditorFrame
        heading={t('tree.course')}
        source={data.course}
        save={(course, dryRun) =>
          save({ courseId, body: { baseRevision: data.revision, course }, dryRun })
        }
        onReload={() => void refetch()}
        toolbar={
          <a href={pageOf(courseId)} target="_blank" rel="noreferrer" className={previewLink}>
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
  // The course by its address; the topic by its name in the course, as the tree has it.
  const courseId = useCourseAddress();
  const { topic: topicId = '' } = useParams();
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
        <TopicForm
          draft={draft}
          onChange={change}
          isNew={false}
          lessonTitles={titles.lessons}
          addLesson={`${studioOf(courseId)}/new-lesson?topic=${topicId}`}
        />
      )}
    </EditorFrame>
  );
}

export function NewTopicPage() {
  const { t } = useTranslation('admin');
  const courseId = useCourseAddress();
  const navigate = useNavigate();
  const { templates } = useEditorEnv();
  const [create] = useCreateTopicMutation();

  return (
    <EditorFrame<DraftTopic>
      heading={t('new.topic')}
      source={templates.topic}
      save={(topic, dryRun) => create({ courseId, body: { topic }, dryRun })}
      // The server named it, after its title: go to where it now is.
      onSaved={(_topic, saved) =>
        void navigate(`${studioOf(courseId)}/topics/${lastPart(saved.id)}`, {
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
  const courseId = useCourseAddress();
  const { lesson: lessonId = '' } = useParams();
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
        save({ courseId, id: lessonId, body: { baseRevision: data.revision, lesson }, dryRun })
      }
      onReload={() => void refetch()}
      toolbar={
        // The author can open any lesson, hidden ones too: this is the preview.
        <a
          href={pageOf(`${courseId}/${lessonId}`)}
          target="_blank"
          rel="noreferrer"
          className={previewLink}
        >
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
  const courseId = useCourseAddress();
  const navigate = useNavigate();
  const tree = useOutletContext<Tree>();
  const titles = useTitles();
  const { templates } = useEditorEnv();
  const [create] = useCreateLessonMutation();
  const topicId = useSearchParams()[0].get('topic') ?? '';

  if (!tree.topics.some((topic) => topic.id === topicId)) {
    return <Alert tone="warn">{t('status.needsTopic')}</Alert>;
  }
  return (
    <EditorFrame<DraftLesson>
      key={topicId}
      heading={t('new.lesson', { topic: titles.topics[topicId] })}
      source={templates.lesson}
      save={(lesson, dryRun) => create({ courseId, body: { topicId, lesson }, dryRun })}
      onSaved={(_lesson, saved) =>
        void navigate(`${studioOf(courseId)}/lessons/${lastPart(saved.id)}`, {
          replace: true,
          state: { saved },
        })
      }
    >
      {(draft, change) => <LessonForm draft={draft} onChange={change} isNew />}
    </EditorFrame>
  );
}
