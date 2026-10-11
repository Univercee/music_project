import { useTranslation } from 'react-i18next';

import { LOCALE_NAMES, type Locale } from '@/shared/lib/locale';

export interface Languages {
  locales: string[];
  defaultLocale: string;
}

interface LanguagePickerProps {
  /** Languages content can be written in: those the installation has a glossary for. */
  available: string[];
  value: Languages;
  onChange: (value: Languages) => void;
}

const nameOf = (locale: string) => LOCALE_NAMES[locale as Locale] ?? locale;

/**
 * The languages of a new course or lesson, and which of them is the main one.
 * They are chosen once: every text is then written in each of them.
 */
export function LanguagePicker({ available, value, onChange }: LanguagePickerProps) {
  const { t } = useTranslation('admin');

  const toggle = (locale: string, on: boolean) => {
    // Kept in the order the installation lists them, whatever order they were ticked in.
    const locales = available.filter((item) =>
      item === locale ? on : value.locales.includes(item),
    );
    const defaultLocale = locales.includes(value.defaultLocale)
      ? value.defaultLocale
      : (locales[0] ?? '');
    onChange({ locales, defaultLocale });
  };

  return (
    <div className="space-y-4">
      <fieldset>
        <legend className="mb-1 text-sm font-medium">{t('studio.languages')}</legend>
        <div className="flex flex-wrap gap-x-5 gap-y-2">
          {available.map((locale) => (
            <label key={locale} className="flex items-center gap-2">
              <input
                type="checkbox"
                checked={value.locales.includes(locale)}
                // A course or lesson is written in at least one language.
                disabled={value.locales.length === 1 && value.locales[0] === locale}
                onChange={(event) => toggle(locale, event.target.checked)}
                className="size-4 accent-brand"
              />
              {nameOf(locale)}
            </label>
          ))}
        </div>
        <p className="mt-1 text-xs text-muted">{t('studio.languagesHint')}</p>
      </fieldset>

      <label className="block text-sm font-medium">
        <span className="mb-1 block">{t('studio.defaultLanguage')}</span>
        <select
          value={value.defaultLocale}
          onChange={(event) => onChange({ ...value, defaultLocale: event.target.value })}
          className="h-10 rounded-lg border border-line bg-surface px-3"
        >
          {value.locales.map((locale) => (
            <option key={locale} value={locale}>
              {nameOf(locale)}
            </option>
          ))}
        </select>
        <span className="mt-1 block text-xs font-normal text-muted">
          {t('studio.defaultLanguageHint')}
        </span>
      </label>
    </div>
  );
}
