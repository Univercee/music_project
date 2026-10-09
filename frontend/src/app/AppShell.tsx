import { Suspense } from 'react';
import { useTranslation } from 'react-i18next';
import { useSelector } from 'react-redux';
import { NavLink, Outlet, useMatches } from 'react-router';

import { LanguageSwitcher } from '@/features/settings/LanguageSwitcher';
import { useLogoutMutation } from '@/shared/api/endpoints';
import { selectIsAdmin, selectSessionStatus } from '@/shared/api/sessionSlice';
import { cn } from '@/shared/lib/cn';
import { useOnline } from '@/shared/lib/hooks';
import { Button } from '@/shared/ui/Button';
import { Spinner } from '@/shared/ui/primitives';

const navLink = ({ isActive }: { isActive: boolean }) =>
  cn(
    'rounded-lg px-3 py-2 text-sm font-medium',
    isActive ? 'bg-brand-soft text-brand' : 'text-muted hover:text-ink',
  );

/** The frame around every page: header with navigation, language and session controls. */
export function AppShell() {
  const { t } = useTranslation();
  const signedIn = useSelector(selectSessionStatus) === 'authenticated';
  const isAdmin = useSelector(selectIsAdmin);
  const online = useOnline();
  // A route may ask for a wider page (the content editor does).
  const wide = useMatches().some((match) => (match.handle as { wide?: boolean } | null)?.wide);
  const width = wide ? 'max-w-7xl' : 'max-w-4xl';
  const [logout] = useLogoutMutation();

  return (
    <div className="flex min-h-dvh flex-col">
      <a
        href="#main"
        className="sr-only focus:not-sr-only focus:absolute focus:top-2 focus:left-2 focus:z-10 focus:rounded-lg focus:bg-surface focus:px-3 focus:py-2"
      >
        {t('nav.skip')}
      </a>
      <header className="border-b border-line bg-surface">
        <div className={cn('mx-auto flex flex-wrap items-center gap-x-4 gap-y-2 px-4 py-3', width)}>
          <NavLink to="/" className="mr-auto flex items-center gap-2 font-bold">
            <img src="/favicon.svg" alt="" className="size-7" />
            FiftyMinutesLearn
          </NavLink>
          {signedIn ? (
            <nav aria-label={t('nav.main')} className="flex items-center gap-1">
              <NavLink to="/" end className={navLink}>
                {t('nav.course')}
              </NavLink>
              {isAdmin ? (
                <NavLink to="/admin" className={navLink}>
                  {t('nav.editor')}
                </NavLink>
              ) : null}
              <NavLink to="/settings" className={navLink}>
                {t('nav.settings')}
              </NavLink>
            </nav>
          ) : null}
          <LanguageSwitcher />
          {signedIn ? (
            <Button variant="ghost" size="sm" onClick={() => void logout()}>
              {t('nav.logout')}
            </Button>
          ) : null}
        </div>
        {online ? null : (
          <p role="status" className="bg-warn-soft px-4 py-2 text-center text-sm">
            {t('offline')}
          </p>
        )}
      </header>
      <main id="main" className={cn('mx-auto w-full flex-1 px-4 py-6 sm:py-8', width)}>
        <Suspense fallback={<Spinner label="…" />}>
          <Outlet />
        </Suspense>
      </main>
    </div>
  );
}
