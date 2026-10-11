import { useTranslation } from 'react-i18next';
import { Link, NavLink } from 'react-router';

import type { ContentTree as Tree } from '@/shared/api/types';
import { cn } from '@/shared/lib/cn';
import { useContentLocale } from '@/shared/lib/locale';

import { textIn } from './draft';

const item = ({ isActive }: { isActive: boolean }) =>
  cn(
    'flex items-center justify-between gap-2 rounded-lg px-3 py-2 text-sm',
    isActive ? 'bg-brand-soft font-medium text-brand' : 'hover:bg-sunken',
  );

const add = 'block rounded-lg px-3 py-2 text-sm font-medium text-brand hover:bg-brand-soft';

function HiddenMark({ hidden }: { hidden: boolean }) {
  const { t } = useTranslation('admin');
  if (!hidden) return null;
  return (
    <span className="shrink-0 rounded-full bg-sunken px-2 py-0.5 text-xs text-muted">
      {t('tree.hidden')}
    </span>
  );
}

/**
 * The course as the editor sees it: every topic and lesson, hidden ones included.
 * `base` is where this course is edited, e.g. `/studio/courses/<id>`.
 */
export function ContentTree({ tree, base }: { tree: Tree; base: string }) {
  const { t } = useTranslation('admin');
  const locale = useContentLocale();

  return (
    <nav aria-label={t('tree.label')} className="space-y-4">
      <NavLink to={base} end className={item}>
        {t('tree.course')}
      </NavLink>

      {tree.topics.map((topic) => (
        <section key={topic.id} className="rounded-xl border border-line bg-surface p-2">
          <NavLink to={`${base}/topics/${topic.id}`} className={item}>
            <span className="min-w-0 font-semibold">{textIn(topic.title, locale, topic.id)}</span>
            <HiddenMark hidden={topic.retired} />
          </NavLink>
          <ul className="mt-1 space-y-0.5 border-l border-line pl-2">
            {topic.lessons.map((lesson) => (
              <li key={lesson.id}>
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
        </section>
      ))}

      <Link to={`${base}/new-topic`} className={add}>
        {t('tree.addTopic')}
      </Link>
    </nav>
  );
}
