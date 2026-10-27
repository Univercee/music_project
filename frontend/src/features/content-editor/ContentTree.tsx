import { useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, NavLink, useLocation } from 'react-router';

import type { ContentTree as Tree } from '@/shared/api/types';
import { cn } from '@/shared/lib/cn';
import { useStoredState } from '@/shared/lib/hooks';
import { useContentLocale } from '@/shared/lib/locale';
import { Badge } from '@/shared/ui/primitives';
import { Icon } from '@/shared/ui/shell';

import { textIn } from './draft';

const item = ({ isActive }: { isActive: boolean }) =>
  cn(
    'flex min-w-0 flex-1 items-center justify-between gap-2 rounded-lg px-3 py-2 text-sm',
    isActive ? 'bg-brand-soft font-medium text-brand' : 'hover:bg-sunken',
  );

const add = 'block rounded-lg px-3 py-2 text-sm font-medium text-brand hover:bg-brand-soft';

// The way to the course's own settings stands out from the lessons below it.
const courseLink = ({ isActive }: { isActive: boolean }) =>
  cn(
    'flex items-center gap-2 rounded-xl px-3 py-2.5 text-sm font-semibold transition-colors',
    isActive ? 'bg-brand text-on-brand' : 'bg-brand-soft text-brand hover:bg-brand hover:text-on-brand',
  );

const tool = 'rounded-md px-2 py-1 text-xs text-muted hover:bg-sunken hover:text-ink';

function HiddenMark({ hidden }: { hidden: boolean }) {
  const { t } = useTranslation('admin');
  if (!hidden) return null;
  return <Badge className="shrink-0">{t('tree.hidden')}</Badge>;
}

const isNames = (value: unknown): value is string[] =>
  Array.isArray(value) && value.every((name) => typeof name === 'string');

/** The topic the open page belongs to: the topic itself, a lesson of it, or a new lesson for it. */
function activeTopic(tree: Tree, base: string, pathname: string, search: string): string | null {
  const rest = pathname.startsWith(base) ? pathname.slice(base.length) : '';
  const [, kind, name] = rest.split('/');
  if (kind === 'topics') return name ?? null;
  if (kind === 'lessons') {
    return tree.topics.find((topic) => topic.lessons.some((lesson) => lesson.id === name))?.id ?? null;
  }
  if (kind === 'new-lesson') return new URLSearchParams(search).get('topic');
  return null;
}

/**
 * Which topics show their lessons. The author's choice is kept for each course in
 * this browser; the topic of the open page is always unfolded, so the author sees
 * where they are.
 */
function useUnfoldedTopics(tree: Tree, base: string) {
  const { pathname, search } = useLocation();
  const active = activeTopic(tree, base, pathname, search);
  const [stored, setStored] = useStoredState<string[]>(`studio.tree:${base}`, [], isNames);
  const unfolded = new Set(stored);
  if (active) unfolded.add(active);
  const set = (names: Iterable<string>) => setStored([...new Set(names)]);
  return {
    unfolded,
    toggle: (name: string) => {
      const next = new Set(unfolded);
      if (!next.delete(name)) next.add(name);
      set(next);
    },
    unfoldAll: () => set(tree.topics.map((topic) => topic.id)),
    // The open page's topic stays unfolded: folding everything else is what is asked.
    foldAll: () => set([]),
  };
}

/**
 * The course as the editor sees it: every topic and lesson, hidden ones included.
 * `base` is where this course is edited: `/studio/<author>/<course>`.
 *
 * Topics fold, to keep a long course at hand. The tree scrolls on its own beside the
 * form (see `CourseLayout`), and brings the open page into view.
 */
export function ContentTree({ tree, base }: { tree: Tree; base: string }) {
  const { t } = useTranslation('admin');
  const locale = useContentLocale();
  const { pathname } = useLocation();
  const { unfolded, toggle, unfoldAll, foldAll } = useUnfoldedTopics(tree, base);
  const nav = useRef<HTMLElement>(null);

  useEffect(() => {
    const current = nav.current?.querySelector('[aria-current="page"]');
    // Not every environment can scroll (tests): then there is nothing to bring into view.
    current?.scrollIntoView?.({ block: 'nearest' });
  }, [pathname]);

  return (
    <nav ref={nav} aria-label={t('tree.label')} className="space-y-4">
      <NavLink to={base} end className={courseLink}>
        <Icon name="tune" size={18} />
        <span>{t('tree.course')}</span>
      </NavLink>
      {tree.topics.length > 1 ? (
        <div className="flex justify-end gap-1">
          <button type="button" className={tool} onClick={unfoldAll}>
            {t('tree.unfoldAll')}
          </button>
          <button type="button" className={tool} onClick={foldAll}>
            {t('tree.foldAll')}
          </button>
        </div>
      ) : null}

      {tree.topics.map((topic) => {
        const title = textIn(topic.title, locale, topic.id);
        const open = unfolded.has(topic.id);
        const hidden = topic.lessons.filter((lesson) => lesson.retired).length;
        const listId = `tree-${topic.id}`;
        return (
          <section key={topic.id} className="rounded-xl border border-line bg-surface p-2">
            <div className="flex items-center gap-1">
              <button
                type="button"
                aria-expanded={open}
                aria-controls={listId}
                aria-label={t('tree.toggle', { name: title })}
                onClick={() => toggle(topic.id)}
                className="inline-flex size-8 shrink-0 items-center justify-center rounded-lg text-muted hover:bg-sunken"
              >
                <span aria-hidden>{open ? '▾' : '▸'}</span>
              </button>
              <NavLink to={`${base}/topics/${topic.id}`} className={item}>
                <span className="min-w-0 font-semibold">{title}</span>
                <HiddenMark hidden={topic.retired} />
              </NavLink>
            </div>
            {open ? (
              <ul id={listId} className="mt-1 ml-4 space-y-0.5 border-l border-line pl-2">
                {topic.lessons.map((lesson) => (
                  <li key={lesson.id} className="flex">
                    <NavLink to={`${base}/lessons/${lesson.id}`} className={item}>
                      <span className="min-w-0">{textIn(lesson.title, locale, lesson.id)}</span>
                      <HiddenMark hidden={lesson.retired} />
                    </NavLink>
                  </li>
                ))}
                <li>
                  <Link to={`${base}/new-lesson?topic=${topic.id}`} className={add}>
                    {t('tree.addLesson')}
                  </Link>
                </li>
              </ul>
            ) : (
              <p className="mt-1 ml-10 text-xs text-muted">
                {t('tree.lessonCount', { count: topic.lessons.length })}
                {hidden > 0 ? ` · ${t('tree.hiddenCount', { count: hidden })}` : null}
              </p>
            )}
          </section>
        );
      })}

      <Link to={`${base}/new-topic`} className={add}>
        {t('tree.addTopic')}
      </Link>
    </nav>
  );
}
