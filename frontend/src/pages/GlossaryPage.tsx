import { useEffect, useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useLocation } from 'react-router';

import { useMusicFormatter } from '@/music/i18n/MusicI18n';
import { termAnchor, type TermRef } from '@/music/text/segments';
import { cn } from '@/shared/lib/cn';
import { usePageTitle } from '@/shared/lib/usePageTitle';
import { Alert, PageTitle, SearchField } from '@/shared/ui/primitives';

/** The order of the page: the words of notation first, the families of terms after. */
const SECTIONS = [
  'notation',
  'accidentals',
  'rhythm',
  'pitch',
  'harmony',
  'interval',
  'chord',
  'scale',
  'duration',
] as const;
type Section = (typeof SECTIONS)[number];

const sectionOf = (term: TermRef): Section => term.category ?? (term.kind as Section);

function matches(term: TermRef, query: string): boolean {
  const haystack = [term.name, term.short ?? '', term.definition ?? '', ...term.forms].join('\n');
  return haystack.toLowerCase().includes(query);
}

/** `/glossary`: every term of the current language with what it means. */
export function GlossaryPage() {
  const { t } = useTranslation();
  const terms = useMusicFormatter().terms();
  usePageTitle(t('glossary.title'));
  const [search, setSearch] = useState('');
  const { hash } = useLocation();
  const target = decodeURIComponent(hash.slice(1));
  const query = search.trim().toLowerCase();
  const shown = query ? terms.filter((term) => matches(term, query)) : terms;

  // A link from a hint names its term: bring it into view once the terms are there.
  const ready = terms.length > 0;
  useEffect(() => {
    if (target && ready) document.getElementById(target)?.scrollIntoView?.({ block: 'center' });
  }, [target, ready]);

  return (
    <>
      <PageTitle subtitle={t('glossary.subtitle')}>{t('glossary.title')}</PageTitle>
      <SearchField
        label={t('glossary.search')}
        placeholder={t('glossary.search')}
        value={search}
        onChange={(event) => setSearch(event.target.value)}
        className="mb-6 max-w-md"
      />
      {terms.length === 0 ? <Alert>{t('glossary.empty')}</Alert> : null}
      {terms.length > 0 && shown.length === 0 ? <Alert>{t('glossary.nothing')}</Alert> : null}

      {SECTIONS.map((section) => {
        const entries = shown.filter((term) => sectionOf(term) === section);
        if (entries.length === 0) return null;
        const title = t(`glossary.sections.${section}`);
        return (
          <section key={section} aria-label={title} className="mb-8">
            <h2 className="mb-3 text-xl font-bold">{title}</h2>
            <dl className="grid gap-3 sm:grid-cols-2">
              {entries.map((term) => {
                const anchor = termAnchor(term.key);
                return (
                  <div
                    key={term.key}
                    id={anchor}
                    className={cn(
                      'scroll-mt-24 rounded-xl border bg-surface p-4',
                      anchor === target ? 'border-brand ring-2 ring-brand/30' : 'border-line',
                    )}
                  >
                    <dt className="font-semibold">
                      {term.name}
                      {term.short && term.short !== term.name ? (
                        <span className="ml-2 font-normal text-muted">{term.short}</span>
                      ) : null}
                    </dt>
                    <dd className="mt-1 text-sm">{term.definition}</dd>
                  </div>
                );
              })}
            </dl>
          </section>
        );
      })}
    </>
  );
}
