import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { RichText } from '@/music/text/RichText';
import { useGetCatalogQuery, useGetSharedQuery } from '@/shared/api/endpoints';
import type { CatalogItem } from '@/shared/api/types';
import { useContentLocale } from '@/shared/lib/locale';
import { Button } from '@/shared/ui/Button';
import { Alert, PageTitle, Spinner, TextField } from '@/shared/ui/primitives';

/** Where an entry of the hub leads: a course to its map, a lesson straight to itself. */
const hrefOf = (item: CatalogItem) =>
  item.kind === 'course' ? `/courses/${item.id}` : `/lessons/${item.id}`;

function CatalogCard({ item }: { item: CatalogItem }) {
  const { t } = useTranslation();
  const facts =
    item.kind === 'course'
      ? [
          t('hub.topics', { count: item.topicCount ?? 0 }),
          t('hub.lessons', { count: item.lessonCount ?? 0 }),
        ]
      : [t('course.minutes', { count: item.estimatedMinutes ?? 0 })];
  return (
    <Link
      to={hrefOf(item)}
      className="flex h-full flex-col rounded-2xl border border-line bg-surface p-5 shadow-sm transition-colors hover:border-brand"
    >
      <p className="mb-2 flex flex-wrap items-center gap-2 text-xs font-medium">
        <span className="rounded-full bg-brand-soft px-2.5 py-1 text-brand">
          {t(`hub.kind.${item.kind}`)}
        </span>
        {item.author.official ? (
          <span className="rounded-full bg-ok-soft px-2.5 py-1 text-ok">{t('hub.official')}</span>
        ) : null}
      </p>
      <h2 className="text-lg font-bold">
        <RichText text={item.title} />
      </h2>
      {item.description ? (
        <p className="mt-1 text-sm text-muted">
          <RichText text={item.description} />
        </p>
      ) : null}
      <p className="mt-auto pt-4 text-xs text-muted">
        {[...facts, t('hub.by', { name: item.author.name })].join(' · ')}
      </p>
    </Link>
  );
}

/**
 * The hub: everything published for everyone. A course is one card, whatever is in
 * it; a lesson that stands alone is a card of its own.
 */
export function HubPage() {
  const { t } = useTranslation();
  const lang = useContentLocale();
  const [search, setSearch] = useState('');
  // Pages already passed: each entry is the cursor that opens the page after it.
  const [cursors, setCursors] = useState<string[]>([]);
  const query = search.trim();
  const catalog = useGetCatalogQuery({ lang, q: query || undefined, cursor: cursors.at(-1) });
  const items = catalog.data?.items;
  const next = catalog.data?.nextCursor;
  // Private things a teacher shared with this account: they are in nobody's hub.
  const shared = useGetSharedQuery(lang);

  return (
    <>
      <PageTitle subtitle={t('hub.subtitle')}>{t('hub.title')}</PageTitle>
      {shared.data && shared.data.length > 0 ? (
        <section aria-label={t('hub.shared')} className="mb-10">
          <h2 className="mb-1 text-xl font-bold">{t('hub.shared')}</h2>
          <p className="mb-4 text-sm text-muted">{t('hub.sharedHint')}</p>
          <ul className="grid gap-4 sm:grid-cols-2">
            {shared.data.map((item) => (
              <li key={`${item.kind}:${item.id}`}>
                <CatalogCard item={item} />
              </li>
            ))}
          </ul>
        </section>
      ) : null}

      <TextField
        label={t('hub.search')}
        type="search"
        value={search}
        onChange={(event) => {
          setSearch(event.target.value);
          setCursors([]);
        }}
        className="mb-6 max-w-md"
      />

      {catalog.isError ? <Alert tone="bad">{t('errors.loadFailed')}</Alert> : null}
      {!items && !catalog.isError ? <Spinner label={t('loading')} /> : null}
      {items?.length === 0 ? (
        <Alert>{t(query ? 'hub.nothingFound' : 'hub.empty')}</Alert>
      ) : null}

      <ul className="grid gap-4 sm:grid-cols-2">
        {items?.map((item) => (
          <li key={`${item.kind}:${item.id}`}>
            <CatalogCard item={item} />
          </li>
        ))}
      </ul>

      {cursors.length > 0 || next ? (
        <div className="mt-6 flex justify-between">
          <Button
            variant="secondary"
            disabled={cursors.length === 0}
            onClick={() => setCursors(cursors.slice(0, -1))}
          >
            {t('hub.previous')}
          </Button>
          <Button
            variant="secondary"
            disabled={!next}
            onClick={() => next && setCursors([...cursors, next])}
          >
            {t('hub.next')}
          </Button>
        </div>
      ) : null}
    </>
  );
}
