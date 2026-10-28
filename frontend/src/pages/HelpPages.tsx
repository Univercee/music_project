import { useTranslation } from 'react-i18next';
import { Link, useParams, useSearchParams } from 'react-router';

import { ArticleEditor } from '@/features/help/ArticleEditor';
import { RichMarkdown } from '@/music/text/RichMarkdown';
import { useGetHelpArticleQuery, useGetHelpIndexQuery } from '@/shared/api/endpoints';
import type { HelpAudience } from '@/shared/api/types';
import { isLocale, LOCALE_NAMES, useContentLocale, type Locale } from '@/shared/lib/locale';
import { usePageTitle } from '@/shared/lib/usePageTitle';
import { Alert, Card, PageTitle, Spinner } from '@/shared/ui/primitives';
import { linkButton } from '@/shared/ui/Button';

const AUDIENCES: HelpAudience[] = ['student', 'teacher'];
const actionLink = linkButton('secondary');

function Back() {
  const { t } = useTranslation('help');
  return (
    <p className="mb-4">
      <Link to="/help" className="text-sm font-medium text-brand hover:underline">
        ← {t('title')}
      </Link>
    </p>
  );
}

/** `/help`: the table of contents, for the reader's roles. */
export function HelpIndexPage() {
  const { t } = useTranslation(['help', 'common']);
  const lang = useContentLocale();
  const index = useGetHelpIndexQuery(lang);
  usePageTitle(t('title'));

  return (
    <>
      <PageTitle subtitle={t('subtitle')}>{t('title')}</PageTitle>
      {index.isError ? <Alert tone="bad">{t('common:errors.loadFailed')}</Alert> : null}
      {!index.data && !index.isError ? <Spinner label={t('common:loading')} /> : null}
      {index.data?.canEdit ? (
        <p className="mb-6">
          <Link to="/help/new" className={actionLink}>
            {t('editor.new')}
          </Link>
        </p>
      ) : null}
      {index.data?.articles.length === 0 ? <Alert>{t('empty')}</Alert> : null}
      {AUDIENCES.map((audience) => {
        const articles = index.data?.articles.filter((item) => item.audience === audience) ?? [];
        if (articles.length === 0) return null;
        const title = t(`audience.${audience}`);
        return (
          <section key={audience} aria-label={title} className="mb-8">
            <h2 className="mb-3 text-xl font-bold">{title}</h2>
            <ol className="space-y-2">
              {articles.map((item) => (
                <li key={item.slug}>
                  <Link
                    to={`/help/${item.slug}`}
                    className="block rounded-xl border border-line bg-surface px-4 py-3 font-medium hover:border-brand"
                  >
                    {item.title}
                  </Link>
                </li>
              ))}
            </ol>
          </section>
        );
      })}
    </>
  );
}

/** `/help/:slug`: one article, in the reader's language or the nearest it has. */
export function HelpArticlePage() {
  const { t } = useTranslation(['help', 'common']);
  const { slug = '' } = useParams();
  const lang = useContentLocale();
  const article = useGetHelpArticleQuery({ slug, lang });
  usePageTitle(article.data?.title);

  if (article.isError) {
    return (
      <>
        <Back />
        <Alert tone="bad">{t('notFound')}</Alert>
      </>
    );
  }
  if (!article.data) return <Spinner label={t('common:loading')} />;
  const data = article.data;
  return (
    <>
      <Back />
      {data.locale !== lang ? (
        <Alert className="mb-4">
          {t('fallback', {
            language: isLocale(data.locale) ? LOCALE_NAMES[data.locale] : data.locale,
          })}
        </Alert>
      ) : null}
      <Card>
        <article lang={data.locale}>
          <h1 className="mb-4 text-2xl font-bold sm:text-3xl">{data.title}</h1>
          <div className="prose-lesson">
            <RichMarkdown text={data.body} />
          </div>
        </article>
      </Card>
      {data.canEdit ? (
        <p className="mt-4">
          <Link to={`/help/${data.slug}/edit?lang=${lang}`} className={actionLink}>
            {t('editor.edit')}
          </Link>
        </p>
      ) : null}
    </>
  );
}

/** `/help/new` and `/help/:slug/edit`: for those who may edit the documentation. */
export function HelpEditPage() {
  const { t } = useTranslation('help');
  const { slug } = useParams();
  const [params, setParams] = useSearchParams();
  const interfaceLocale = useContentLocale();
  const asked = params.get('lang');
  const locale: Locale = isLocale(asked) ? asked : interfaceLocale;

  return (
    <>
      <Back />
      <PageTitle subtitle={slug ?? undefined}>{t(slug ? 'editor.edit' : 'editor.new')}</PageTitle>
      <ArticleEditor
        slug={slug ?? null}
        locale={locale}
        onLocale={(next) => setParams({ lang: next }, { replace: true })}
      />
    </>
  );
}
