import { useTranslation } from 'react-i18next';
import { useSelector } from 'react-redux';
import { Link } from 'react-router';

import { selectRole } from '@/shared/api/sessionSlice';
import { APP_NAME } from '@/shared/lib/brand';
import { homeUrl } from '@/shared/lib/roles';
import { linkButton } from '@/shared/ui/Button';
import { Card } from '@/shared/ui/primitives';
import { Icon, type IconName } from '@/shared/ui/shell';

const POINTS: { id: string; icon: IconName }[] = [
  { id: 'learn', icon: 'library' },
  { id: 'hear', icon: 'mic' },
  { id: 'teach', icon: 'dictation' },
];

/**
 * The front page, at the domain itself: what the product is, and the ways in.
 * Whoever is signed in already is shown the way to where their work is instead.
 */
export function LandingPage() {
  const { t } = useTranslation('landing');
  const role = useSelector(selectRole);

  return (
    <div className="space-y-10 py-6">
      <header className="space-y-4 text-center">
        <h1 className="hs-display">{t('title', { app: APP_NAME })}</h1>
        <p className="hs-body-l mx-auto max-w-2xl text-muted">{t('lead')}</p>
        <p className="flex flex-wrap justify-center gap-3">
          {role ? (
            // On another host: a link of the browser, not of the router.
            <a href={homeUrl(role)} className={linkButton('primary')}>
              {t('continue')}
            </a>
          ) : (
            <>
              <Link to="/register" className={linkButton('primary')}>
                {t('register')}
              </Link>
              <Link to="/login" className={linkButton('secondary')}>
                {t('login')}
              </Link>
            </>
          )}
        </p>
      </header>

      <ul className="grid gap-4 sm:grid-cols-3">
        {POINTS.map((point) => (
          <li key={point.id}>
            <Card className="h-full space-y-2">
              <Icon name={point.icon} size={28} />
              <h2 className="text-lg font-semibold">{t(`points.${point.id}.title`)}</h2>
              <p className="text-sm text-muted">{t(`points.${point.id}.text`)}</p>
            </Card>
          </li>
        ))}
      </ul>
    </div>
  );
}
