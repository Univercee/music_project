import type { AnalyticsConfig } from './config';

/** A counter, started for a page: what it is told as the visitor goes on. */
export interface Counter {
  /** A page is shown: its address (already stripped of what is private) and where from. */
  page(url: string, referrer: string | undefined): void;
  /** Something worth counting happened: `registered`, `lesson_passed`, … */
  goal(name: Goal): void;
}

/**
 * A service that counts visits (docs/seo.md, "Как добавить счётчик"). It starts only with
 * the visitor's consent and only where the page names it (config.ts): null when the page
 * names none of its own.
 */
export interface AnalyticsProvider {
  name: string;
  start(config: AnalyticsConfig): Counter | null;
}

/** What is counted besides the pages. */
export type Goal = 'registered' | 'lesson_passed' | 'topic_passed';
