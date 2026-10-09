import { useTranslation } from 'react-i18next';

export const LOCALES = ['en', 'ru', 'zh'] as const;
export type Locale = (typeof LOCALES)[number];

/** Each language's own name, shown in the language switcher whatever the current language. */
export const LOCALE_NAMES: Record<Locale, string> = {
  en: 'English',
  ru: 'Русский',
  zh: '中文',
};

/** Where an explicit language choice made on this device is kept. */
export const LOCALE_STORAGE_KEY = 'fml:lang';

export function isLocale(value: string | null | undefined): value is Locale {
  return (LOCALES as readonly string[]).includes(value ?? '');
}

/** The language to request content in: the interface language, resolved to a supported one. */
export function useContentLocale(): Locale {
  const { i18n } = useTranslation();
  return isLocale(i18n.resolvedLanguage) ? i18n.resolvedLanguage : 'en';
}

/** Remember a language the learner picked themselves; it then wins over any other source. */
export function rememberLocale(locale: Locale): void {
  try {
    localStorage.setItem(LOCALE_STORAGE_KEY, locale);
  } catch {
    // Storage may be unavailable; the choice then lasts for this visit only.
  }
}

export function hasRememberedLocale(): boolean {
  try {
    return isLocale(localStorage.getItem(LOCALE_STORAGE_KEY));
  } catch {
    return false;
  }
}
