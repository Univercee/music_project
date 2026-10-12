import { useTranslation } from 'react-i18next';

const STYLES = {
  date: { dateStyle: 'medium' },
  dateTime: { dateStyle: 'medium', timeStyle: 'short' },
} as const satisfies Record<string, Intl.DateTimeFormatOptions>;

/**
 * A moment the API sent, written the way the reader's language writes dates:
 * the day alone, or the day and the time.
 */
export function useDate(style: keyof typeof STYLES = 'dateTime'): (iso: string) => string {
  const { i18n } = useTranslation();
  const format = new Intl.DateTimeFormat(i18n.language, STYLES[style]);
  return (iso) => format.format(new Date(iso));
}
