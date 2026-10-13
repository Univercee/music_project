import { useTranslation } from 'react-i18next';
import { useSelector } from 'react-redux';
import { Outlet, useLocation, useSearchParams } from 'react-router';

import { selectRole, selectSessionStatus } from '@/shared/api/sessionSlice';
import type { Role } from '@/shared/api/types';
import { homeUrl } from '@/shared/lib/roles';
import { Spinner } from '@/shared/ui/primitives';

import { afterSignIn, GoTo, signInUrl } from './destination';

/** Routes below need a signed-in account; others are sent to sign in and brought back after. */
export function RequireAuth() {
  const { t } = useTranslation();
  const status = useSelector(selectSessionStatus);
  const location = useLocation();

  if (status === 'unknown') return <Spinner label={t('loading')} />;
  if (status === 'anonymous') {
    return <GoTo to={signInUrl(location)} state={{ from: location.pathname }} />;
  }
  return <Outlet />;
}

/**
 * Routes below belong to the interface of these roles. Others are sent to the home
 * of their own, on whichever host that is: the pages are not something they are
 * refused, they simply are not part of their application. This only keeps the
 * pages out of sight; the API checks every request.
 */
export function RequireRole({ roles }: { roles: readonly Role[] }) {
  const role = useSelector(selectRole);
  const allowed = role !== undefined && roles.includes(role);
  return allowed ? <Outlet /> : <GoTo to={homeUrl(role)} />;
}

/** A page that is nobody's own: whoever opens it is sent to where their role starts. */
export function ToHome() {
  return <GoTo to={homeUrl(useSelector(selectRole))} />;
}

/** The sign-in pages make no sense once signed in. */
export function RequireAnonymous() {
  const { t } = useTranslation();
  const status = useSelector(selectSessionStatus);
  const role = useSelector(selectRole);
  const location = useLocation();
  const [params] = useSearchParams();

  if (status === 'unknown') return <Spinner label={t('loading')} />;
  if (status === 'authenticated' && role) {
    // Back to the page that asked for the sign-in, or to where this role starts.
    const asked = params.get('next') ?? (location.state as { from?: string } | null)?.from;
    return <GoTo to={afterSignIn(role, asked)} />;
  }
  return <Outlet />;
}
