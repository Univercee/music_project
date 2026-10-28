import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';

import { useGetSeoSettingsQuery, useSaveSeoSettingsMutation } from '@/shared/api/endpoints';
import type { SeoSettings, SeoSettingsIn } from '@/shared/api/types';
import { LOCALE_NAMES, isLocale } from '@/shared/lib/locale';
import { urlOf } from '@/shared/lib/site';
import { ApiError } from '@/shared/ui/ApiError';
import { Button } from '@/shared/ui/Button';
import { Alert, Card, PageTitle, Spinner, TextArea, TextField, Toggle } from '@/shared/ui/primitives';

type Landing = Record<string, { title: string; description: string }>;

interface Draft {
  indexingEnabled: boolean;
  counter: string;
  webvisor: boolean;
  yandexVerification: string;
  googleVerification: string;
  landing: Landing;
}

const COUNTER = /^\d{1,12}$/;
const CODE = /^[A-Za-z0-9_-]{1,128}$/;

function draftOf(settings: SeoSettings): Draft {
  return {
    indexingEnabled: settings.indexingEnabled,
    counter: settings.yandexMetrikaId ? String(settings.yandexMetrikaId) : '',
    webvisor: settings.webvisor ?? false,
    yandexVerification: settings.yandexVerification ?? '',
    googleVerification: settings.googleVerification ?? '',
    landing: Object.fromEntries(
      settings.locales.map((locale) => {
        const meta = settings.landingMeta?.[locale];
        return [locale, { title: meta?.title ?? '', description: meta?.description ?? '' }];
      }),
    ),
  };
}

/** What the form sends: only the texts of the front page that were written. */
export function bodyOf(draft: Draft): SeoSettingsIn {
  const landingMeta = Object.fromEntries(
    Object.entries(draft.landing)
      .map(([locale, meta]) => [locale, { title: meta.title.trim(), description: meta.description.trim() }] as const)
      .filter(([, meta]) => meta.title || meta.description),
  );
  return {
    indexingEnabled: draft.indexingEnabled,
    yandexMetrikaId: draft.counter.trim() ? Number(draft.counter.trim()) : null,
    webvisor: draft.webvisor,
    yandexVerification: draft.yandexVerification.trim() || null,
    googleVerification: draft.googleVerification.trim() || null,
    landingMeta,
  };
}

/**
 * `/seo` at admin.: what search engines may index, the counter of visits, the codes that
 * confirm the site to Yandex and Google, and the front page's title and description.
 * For root and the admins given `seo.manage` (docs/seo.md).
 */
export function SeoPage() {
  const { t } = useTranslation('seo');
  const settings = useGetSeoSettingsQuery();
  return (
    <>
      <PageTitle subtitle={t('subtitle')}>{t('title')}</PageTitle>
      <ApiError error={settings.error} />
      {settings.data ? (
        // Saved settings come back new: the form starts again from them.
        <SeoForm key={settings.data.updatedAt ?? 'new'} settings={settings.data} />
      ) : settings.isLoading ? (
        <Spinner label={t('loading')} />
      ) : null}
    </>
  );
}

function SeoForm({ settings }: { settings: SeoSettings }) {
  const { t } = useTranslation('seo');
  const [draft, setDraft] = useState(() => draftOf(settings));
  const [save, saving] = useSaveSeoSettingsMutation();
  const change = (part: Partial<Draft>) => setDraft((before) => ({ ...before, ...part }));
  const changeLanding = (locale: string, part: Partial<Landing[string]>) =>
    setDraft((before) => ({
      ...before,
      landing: { ...before.landing, [locale]: { ...before.landing[locale]!, ...part } },
    }));

  const counterBad = draft.counter.trim() !== '' && !COUNTER.test(draft.counter.trim());
  const codeBad = (code: string) => code.trim() !== '' && !CODE.test(code.trim());
  // A language's texts go together: a title alone would stand beside the page's own description.
  const halfWritten = Object.entries(draft.landing).filter(
    ([, meta]) => !meta.title.trim() !== !meta.description.trim(),
  );
  const invalid =
    counterBad || codeBad(draft.yandexVerification) || codeBad(draft.googleVerification) || halfWritten.length > 0;

  const onSubmit = (event: FormEvent) => {
    event.preventDefault();
    if (!invalid) void save(bodyOf(draft));
  };

  return (
    <form onSubmit={onSubmit} className="space-y-6" noValidate>
      <Card className="space-y-3">
        <h2 className="text-lg font-semibold">{t('indexing.title')}</h2>
        {settings.indexingAllowed ? null : <Alert tone="warn">{t('indexing.forbidden')}</Alert>}
        <Toggle
          label={t('indexing.label')}
          description={t('indexing.help')}
          checked={draft.indexingEnabled}
          onChange={(on) => change({ indexingEnabled: on })}
        />
        <p className="flex flex-wrap gap-x-4 gap-y-1 text-sm">
          <a className="underline" href={urlOf('home', '/robots.txt')} target="_blank" rel="noreferrer">
            {t('indexing.robots')}
          </a>
          <a className="underline" href={urlOf('home', '/sitemap.xml')} target="_blank" rel="noreferrer">
            {t('indexing.sitemapFront')}
          </a>
          <a className="underline" href={urlOf('app', '/sitemap.xml')} target="_blank" rel="noreferrer">
            {t('indexing.sitemapApp')}
          </a>
        </p>
      </Card>

      <Card className="space-y-3">
        <h2 className="text-lg font-semibold">{t('metrika.title')}</h2>
        <p className="text-sm text-muted">{t('metrika.help')}</p>
        <TextField
          label={t('metrika.counter')}
          hint={counterBad ? t('metrika.counterBad') : t('metrika.counterHint')}
          invalid={counterBad}
          inputMode="numeric"
          value={draft.counter}
          onChange={(event) => change({ counter: event.target.value })}
        />
        <Toggle
          label={t('metrika.webvisor')}
          description={t('metrika.webvisorHelp')}
          checked={draft.webvisor}
          onChange={(on) => change({ webvisor: on })}
        />
      </Card>

      <Card className="space-y-3">
        <h2 className="text-lg font-semibold">{t('verification.title')}</h2>
        <p className="text-sm text-muted">{t('verification.help')}</p>
        <TextField
          label={t('verification.yandex')}
          hint={codeBad(draft.yandexVerification) ? t('verification.bad') : t('verification.yandexHint')}
          invalid={codeBad(draft.yandexVerification)}
          value={draft.yandexVerification}
          onChange={(event) => change({ yandexVerification: event.target.value })}
        />
        <TextField
          label={t('verification.google')}
          hint={codeBad(draft.googleVerification) ? t('verification.bad') : t('verification.googleHint')}
          invalid={codeBad(draft.googleVerification)}
          value={draft.googleVerification}
          onChange={(event) => change({ googleVerification: event.target.value })}
        />
      </Card>

      <Card className="space-y-4">
        <h2 className="text-lg font-semibold">{t('landing.title')}</h2>
        <p className="text-sm text-muted">{t('landing.help')}</p>
        {settings.locales.map((locale) => {
          const meta = draft.landing[locale]!;
          const name = isLocale(locale) ? LOCALE_NAMES[locale] : locale;
          const half = halfWritten.some(([other]) => other === locale);
          return (
            <fieldset key={locale} className="space-y-2" lang={locale}>
              <legend className="font-medium">{name}</legend>
              <TextField
                label={t('landing.pageTitle', { language: name })}
                maxLength={120}
                value={meta.title}
                invalid={half && !meta.title.trim()}
                onChange={(event) => changeLanding(locale, { title: event.target.value })}
              />
              <TextArea
                label={t('landing.description', { language: name })}
                maxLength={300}
                rows={2}
                value={meta.description}
                onChange={(event) => changeLanding(locale, { description: event.target.value })}
              />
              {half ? <Alert tone="warn">{t('landing.both')}</Alert> : null}
            </fieldset>
          );
        })}
      </Card>

      <ApiError error={saving.error} />
      {saving.isSuccess ? <Alert tone="ok">{t('saved')}</Alert> : null}
      <Button type="submit" disabled={invalid || saving.isLoading}>
        {t('save')}
      </Button>
    </form>
  );
}
