/** Small pure helpers for working with drafts in the content editor. */
import type { LocalizedText } from '@/shared/api/types';

/** Ids of topics, lessons and steps: lower-case words joined by hyphens. */
export const SLUG = /^[a-z0-9]+(-[a-z0-9]+)*$/;

/** A translatable field with nothing written yet. */
export function emptyText(locales: readonly string[]): LocalizedText {
  return { $t: Object.fromEntries(locales.map((locale) => [locale, ''])) };
}

/** The text to show for a translatable value: the given language, else any that is written. */
export function textIn(
  texts: Record<string, string> | undefined,
  locale: string,
  fallback = '',
): string {
  if (!texts) return fallback;
  return texts[locale]?.trim() || Object.values(texts).find((text) => text.trim()) || fallback;
}

/** A copy with the item at `index` moved by `delta` places; unchanged if it would leave the list. */
export function moved<T>(items: readonly T[], index: number, delta: number): T[] {
  const target = index + delta;
  if (index < 0 || index >= items.length || target < 0 || target >= items.length) {
    return [...items];
  }
  const next = [...items];
  const [item] = next.splice(index, 1);
  next.splice(target, 0, item!);
  return next;
}

export function without<T>(items: readonly T[], index: number): T[] {
  return items.filter((_, position) => position !== index);
}

export function replaced<T>(items: readonly T[], index: number, item: T): T[] {
  return items.map((current, position) => (position === index ? item : current));
}

/** An id like "step-3" that none of `taken` uses yet. */
export function freshId(prefix: string, taken: readonly string[]): string {
  for (let number = taken.length + 1; ; number += 1) {
    const candidate = `${prefix}-${number}`;
    if (!taken.includes(candidate)) return candidate;
  }
}

/** An independent deep copy, for inserting a template more than once. */
export function clone<T>(value: T): T {
  return structuredClone(value);
}

/** Whether two drafts hold the same content. Drafts are plain JSON, so this is exact. */
export function sameContent(first: unknown, second: unknown): boolean {
  return JSON.stringify(first) === JSON.stringify(second);
}

/**
 * How many texts of a draft are empty in a language: what is left to write, or to
 * translate. A text is any object with `$t`, wherever it is in the draft.
 */
export function missingTexts(draft: unknown, locale: string): number {
  if (Array.isArray(draft)) return draft.reduce((sum: number, item) => sum + missingTexts(item, locale), 0);
  if (typeof draft !== 'object' || draft === null) return 0;
  const texts = (draft as { $t?: unknown }).$t;
  if (typeof texts === 'object' && texts !== null) {
    const text = (texts as Record<string, unknown>)[locale];
    return typeof text === 'string' && text.trim() !== '' ? 0 : 1;
  }
  return Object.values(draft).reduce((sum: number, item) => sum + missingTexts(item, locale), 0);
}
