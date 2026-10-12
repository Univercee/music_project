/** `/studio/:author/-/:lesson`: lessons that belong to no course. */
import { useMemo, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate, useParams } from 'react-router';

import { textIn } from '@/features/content-editor/draft';
import { EditorEnvProvider } from '@/features/content-editor/EditorContext';
import { EditorFrame } from '@/features/content-editor/EditorFrame';
import { LessonForm } from '@/features/content-editor/forms';
import { LanguagePicker, type Languages } from '@/features/studio/LanguagePicker';
import { NO_COURSE, pageOf, studioOf } from '@/shared/lib/address';
import { SharingForm } from '@/features/studio/SharingForm';
import {
  useCreateStandaloneLessonMutation,
  useGetEditorTemplatesQuery,
  useGetStandaloneLessonQuery,
  useGetStudioQuery,
  usePublishLessonMutation,
  useSaveStandaloneLessonMutation,
} from '@/shared/api/endpoints';
import type { DraftLesson } from '@/shared/api/types';
import { useContentLocale } from '@/shared/lib/locale';
import { Button } from '@/shared/ui/Button';
import { Card, PageTitle } from '@/shared/ui/primitives';

import { BackToStudio, Loading, previewLink, useCreationReport, useExerciseTools } from './shared';

// ---------------------------------------------------------- a lesson that stands alone

/** `/studio/:author/-/:lesson`: a lesson outside any course. */
export function StandaloneLessonPage() {
  const { t } = useTranslation('admin');
  const { author = '', lesson = '' } = useParams();
  const lessonId = `${author}/${NO_COURSE}/${lesson}`;
  const { data, isError, refetch } = useGetStandaloneLessonQuery(lessonId);
  const templates = useGetEditorTemplatesQuery(data?.locales ?? [], { skip: !data });
  const tools = useExerciseTools();
  const [save] = useSaveStandaloneLessonMutation();
  const [publish] = usePublishLessonMutation();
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
        <SharingForm
          id={lessonId}
          publication={data.publication}
          publish={(body) => publish({ id: lessonId, body })}
        />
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
            <a href={pageOf(lessonId)} target="_blank" rel="noreferrer" className={previewLink}>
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
  const [create] = useCreateStandaloneLessonMutation();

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
        save={(lesson, dryRun) => create({ body: { lesson, ...languages }, dryRun })}
        onSaved={(_lesson, saved) =>
          void navigate(studioOf(saved.id), { replace: true, state: { saved } })
        }
      >
        {(draft, change) => <LessonForm draft={draft} onChange={change} isNew standalone />}
      </EditorFrame>
    </EditorEnvProvider>
  );
}
