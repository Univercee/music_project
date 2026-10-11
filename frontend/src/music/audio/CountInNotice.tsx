import { useTranslation } from 'react-i18next';

interface CountInNoticeProps {
  /** How many metronome clicks sound before the fragment itself. */
  count: number;
}

/**
 * Tells the listener that the clicks at the start are the metronome counting in,
 * so that they are not taken for the beginning of the rhythm or melody.
 */
export function CountInNotice({ count }: CountInNoticeProps) {
  const { t } = useTranslation('music');
  if (count <= 0) return null;
  return (
    <p className="text-sm text-muted" data-testid="count-in-notice">
      {t('audio.countInNotice', { count })}
    </p>
  );
}
