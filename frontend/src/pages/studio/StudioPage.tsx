/** `/studio`: everything the teacher has made, and the way to make more. */
import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useNavigate } from 'react-router';

import { textIn } from '@/features/content-editor/draft';
import { LanguagePicker, type Languages } from '@/features/studio/LanguagePicker';
import { studioOf } from '@/shared/lib/address';
import { useCreateCourseMutation, useGetStudioQuery } from '@/shared/api/endpoints';
import type { Publication, StudioItem } from '@/shared/api/types';
import { LOCALE_NAMES, useContentLocale, type Locale } from '@/shared/lib/locale';
import { ApiError } from '@/shared/ui/ApiError';
import { Button } from '@/shared/ui/Button';
import { Badge, Card, PageTitle, TextField } from '@/shared/ui/primitives';

import { Loading, primaryLink } from './shared';

// ----------------------------------------------------------------------- the list

function PublicationBadges({ publication }: { publication: Publication }) {
  const { t } = useTranslation('admin');
  return (
    <span className="flex flex-wrap gap-2">
      <Badge tone={publication.visibility === 'public' ? 'ok' : 'neutral'}>
        {t(`publication.${publication.visibility}`)}
      </Badge>
      {publication.archived ? <Badge tone="warn">{t('publication.archived')}</Badge> : null}
      {publication.moderationState === 'blocked' ? (
        <Badge tone="bad" icon="blocked">
          {t('publication.blocked')}
        </Badge>
      ) : null}
    </span>
  );
}

function StudioRow({ item }: { item: StudioItem }) {
  const { t } = useTranslation('admin');
  const locale = useContentLocale();
  const title = textIn(item.title, locale, '') || textIn(item.title, item.defaultLocale ?? '', item.id);
  const to = studioOf(item.id);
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

/** Start a course: its languages and a title, which names it. It begins private and empty. */
function NewCourseForm({ languages, onCancel }: { languages: string[]; onCancel: () => void }) {
  const { t } = useTranslation(['admin', 'common']);
  const navigate = useNavigate();
  const interfaceLocale = useContentLocale();
  const [create, state] = useCreateCourseMutation();
  const [chosen, setChosen] = useState<Languages>(() => {
    const first = languages.includes(interfaceLocale) ? interfaceLocale : (languages[0] ?? '');
    return { locales: [first], defaultLocale: first };
  });
  const [title, setTitle] = useState<Record<string, string>>({});
  const ready = Boolean(title[chosen.defaultLocale]?.trim());

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const result = await create({
      locales: chosen.locales,
      defaultLocale: chosen.defaultLocale,
      title: Object.fromEntries(chosen.locales.map((locale) => [locale, title[locale] ?? ''])),
    });
    if ('data' in result && result.data) await navigate(studioOf(result.data.id));
  };

  return (
    <Card>
      <form className="space-y-4" onSubmit={(event) => void onSubmit(event)}>
        <h2 className="text-lg font-semibold">{t('studio.newCourse')}</h2>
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
        <p className="text-sm text-muted">{t('fields.addressNew')}</p>
        <ApiError error={state.error} />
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
