import { skipToken } from '@reduxjs/toolkit/query';
import { useId, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';

import { RichMarkdown } from '@/music/text/RichMarkdown';
import {
  useDeleteHelpArticleMutation,
  useGetHelpArticleQuery,
  useSaveHelpArticleMutation,
} from '@/shared/api/endpoints';
import type { HelpArticle, HelpAudience } from '@/shared/api/types';
import { LOCALE_NAMES, LOCALES, type Locale } from '@/shared/lib/locale';
import { ApiError } from '@/shared/ui/ApiError';
import { Button } from '@/shared/ui/Button';
import { useConfirm } from '@/shared/ui/confirm';
import { Alert, Card, Spinner, TextField } from '@/shared/ui/primitives';

const SLUG = /^[a-z0-9]+(-[a-z0-9]+)*$/;
const field = 'w-full rounded-lg border border-line bg-surface px-3 py-2';

interface FormProps {
  /** Null while a new article is being named. */
  slug: string | null;
  locale: Locale;
  /** The translation being edited, if this language has one. */
  current: HelpArticle | undefined;
  /** The article in whatever language it has: where a new translation takes its place from. */
  sibling: HelpArticle | undefined;
}

function Form({ slug, locale, current, sibling }: FormProps) {
  const { t } = useTranslation(['help', 'common']);
  const navigate = useNavigate();
  const bodyId = useId();
  const [save, saving] = useSaveHelpArticleMutation();
  const [remove, removing] = useDeleteHelpArticleMutation();
  const [name, setName] = useState('');
  const [title, setTitle] = useState(current?.title ?? '');
  const [body, setBody] = useState(current?.body ?? '');
  const [audience, setAudience] = useState<HelpAudience>(
    current?.audience ?? sibling?.audience ?? 'student',
  );
  const [position, setPosition] = useState(current?.position ?? sibling?.position ?? 0);

  const target = slug ?? name.trim();
  const valid = SLUG.test(target) && title.trim() !== '' && body.trim() !== '';
  const busy = saving.isLoading || removing.isLoading;
  const failure = saving.error ?? removing.error;

  const submit = async () => {
    const saved = await save({
      slug: target,
      locale,
      body: { title, body, audience, position, baseVersion: current?.version ?? null },
    });
    // A new article gets an address of its own: go on editing there.
    if (!('error' in saved) && slug === null) {
      await navigate(`/help/${target}/edit?lang=${locale}`, { replace: true });
    }
  };

  const [ask, question] = useConfirm();
  const drop = async (whole: boolean) => {
    if (!slug) return;
    const removed = await remove({ slug, locale: whole ? undefined : locale });
    if (!('error' in removed)) await navigate(whole ? '/help' : `/help/${slug}`);
  };
  // Deleting cannot be taken back: it is asked about first.
  const askToDrop = (whole: boolean) =>
    ask({
      title: whole ? t('editor.confirmDelete') : t('editor.confirmDeleteTranslation'),
      confirmLabel: whole ? t('editor.delete') : t('editor.deleteTranslation'),
      destructive: true,
      onConfirm: () => void drop(whole),
    });

  return (
    <div className="grid gap-6 lg:grid-cols-2">
      {question}
      <Card className="space-y-4">
        {slug === null ? (
          <TextField
            label={t('editor.slug')}
            hint={t('editor.slugHint')}
            value={name}
            onChange={(event) => setName(event.target.value)}
          />
        ) : null}
        <div className="grid gap-4 sm:grid-cols-2">
          <label className="block space-y-1">
            <span className="text-sm font-medium">{t('editor.audience')}</span>
            <select
              value={audience}
              onChange={(event) => setAudience(event.target.value as HelpAudience)}
              className={field}
            >
              <option value="student">{t('audience.student')}</option>
              <option value="teacher">{t('audience.teacher')}</option>
            </select>
          </label>
          <TextField
            label={t('editor.position')}
            type="number"
            min={0}
            max={10000}
            value={position}
            onChange={(event) => setPosition(Number(event.target.value) || 0)}
          />
        </div>
        <p className="text-xs text-muted">{t('editor.sharedHint')}</p>
        <TextField
          label={t('editor.title')}
          maxLength={200}
          value={title}
          onChange={(event) => setTitle(event.target.value)}
        />
        <div className="space-y-1">
          <label htmlFor={bodyId} className="block text-sm font-medium">
            {t('editor.body')}
          </label>
          <textarea
            id={bodyId}
            aria-describedby={`${bodyId}-hint`}
            value={body}
            rows={18}
            maxLength={50000}
            onChange={(event) => setBody(event.target.value)}
            className={`${field} font-mono text-sm`}
          />
          <p id={`${bodyId}-hint`} className="text-xs text-muted">
            {t('editor.bodyHint')}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-3">
          <Button disabled={!valid || busy} onClick={() => void submit()}>
            {t(current ? 'editor.save' : 'editor.create')}
          </Button>
          {saving.isSuccess && !busy ? (
            <span role="status" className="text-sm text-muted">
              {t('editor.saved')}
            </span>
          ) : null}
          {current && (current.locales?.length ?? 0) > 1 ? (
            <Button variant="ghost" disabled={busy} onClick={() => askToDrop(false)}>
              {t('editor.deleteTranslation')}
            </Button>
          ) : null}
          {slug && (current ?? sibling) ? (
            <Button variant="ghost" disabled={busy} onClick={() => askToDrop(true)}>
              {t('editor.delete')}
            </Button>
          ) : null}
        </div>
        <ApiError error={failure} />
      </Card>

      <Card role="region" aria-label={t('editor.preview')}>
        <p className="mb-3 text-xs font-medium tracking-wide text-muted uppercase">
          {t('editor.preview')}
        </p>
        <h1 className="mb-4 text-2xl font-bold">{title}</h1>
        <div className="prose-lesson">
          <RichMarkdown text={body} />
        </div>
      </Card>
    </div>
  );
}

interface ArticleEditorProps {
  /** Null for a new article. */
  slug: string | null;
  locale: Locale;
  onLocale: (locale: Locale) => void;
}

/**
 * Writes one article in one language, with the result beside the text.
 *
 * The language is chosen first: a language the article does not have yet starts a
 * new translation, in the same place and for the same readers as the others.
 */
export function ArticleEditor({ slug, locale, onLocale }: ArticleEditorProps) {
  const { t } = useTranslation(['help', 'common']);
  // The very translation, and the article in any language it has.
  const exact = useGetHelpArticleQuery(slug ? { slug, lang: locale, exact: true } : skipToken);
  const any = useGetHelpArticleQuery(slug ? { slug, lang: locale } : skipToken);
  const loading = slug !== null && (exact.isLoading || any.isLoading);
  const current = exact.isError ? undefined : exact.currentData;
  const sibling = any.isError ? undefined : any.currentData;

  return (
    <div className="space-y-6">
      <label className="flex flex-wrap items-center gap-3">
        <span className="text-sm font-medium">{t('editor.language')}</span>
        <select
          value={locale}
          onChange={(event) => onLocale(event.target.value as Locale)}
          className="rounded-lg border border-line bg-surface px-3 py-2"
        >
          {LOCALES.map((code) => (
            <option key={code} value={code}>
              {LOCALE_NAMES[code]}
              {sibling && !sibling.locales.includes(code) ? ` — ${t('editor.notWritten')}` : ''}
            </option>
          ))}
        </select>
      </label>
      {loading ? (
        <Spinner label={t('common:loading')} />
      ) : slug !== null && !sibling ? (
        <Alert tone="bad">{t('notFound')}</Alert>
      ) : (
        <>
          {slug !== null && !current ? <Alert>{t('editor.newTranslation')}</Alert> : null}
          {/* Keyed by what is edited: another article or language starts afresh. Not by
              the version: a save must leave the form, and its "Saved.", where they are. */}
          <Form
            key={`${slug}:${locale}`}
            slug={slug}
            locale={locale}
            current={current}
            sibling={sibling}
          />
        </>
      )}
    </div>
  );
}
