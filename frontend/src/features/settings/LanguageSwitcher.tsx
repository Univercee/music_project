import { useTranslation } from 'react-i18next';
import { useSelector } from 'react-redux';

import { useUpdateMeMutation } from '@/shared/api/endpoints';
import { selectSessionStatus } from '@/shared/api/sessionSlice';
import {
  LOCALE_NAMES,
  LOCALES,
  rememberLocale,
  useContentLocale,
  type Locale,
} from '@/shared/lib/locale';

/**
 * Switches the interface and content language at once. Every language is listed
 * under its own name, so it can be found whatever language is active.
 */
export function LanguageSwitcher() {
  const { t, i18n } = useTranslation();
  const current = useContentLocale();
  const signedIn = useSelector(selectSessionStatus) === 'authenticated';
  const [updateMe] = useUpdateMeMutation();

  const change = (locale: Locale) => {
    rememberLocale(locale);
    void i18n.changeLanguage(locale);
    // Saved on the account too: a device with no choice of its own starts in it.
    if (signedIn) void updateMe({ locale });
  };

  return (
    <label className="inline-flex items-center gap-2 text-sm">
      <span className="sr-only">{t('language')}</span>
      <span aria-hidden>🌐</span>
      <select
        value={current}
        onChange={(event) => change(event.target.value as Locale)}
        className="h-9 rounded-lg border border-line bg-surface px-2 text-ink"
      >
        {LOCALES.map((locale) => (
          <option key={locale} value={locale} lang={locale}>
            {LOCALE_NAMES[locale]}
          </option>
        ))}
      </select>
    </label>
  );
}
