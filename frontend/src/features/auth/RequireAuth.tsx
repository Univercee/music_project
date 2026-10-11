import { useTranslation } from 'react-i18next';
import { useSelector } from 'react-redux';
import { Navigate, Outlet, useLocation } from 'react-router';

import { selectRole, selectSessionStatus } from '@/shared/api/sessionSlice';
import type { Role } from '@/shared/api/types';
import { homeFor } from '@/shared/lib/roles';
import { Spinner } from '@/shared/ui/primitives';

/** Routes below need a signed-in learner; others are sent to sign in and brought back after. */
export function RequireAuth() {
  const { t } = useTranslation();
  const status = useSelector(selectSessionStatus);
  const location = useLocation();

  if (status === 'unknown') return <Spinner label={t('loading')} />;
  if (status === 'anonymous') {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />;
  }
  return <Outlet />;
}

/**
 * Routes below belong to the interface of these roles. Others are sent to the home
 * of their own: the pages are not something they are refused, they simply are not
 * part of their application. This only keeps the pages out of sight; the API
 * checks every request.
 */
export function RequireRole({ roles }: { roles: readonly Role[] }) {
  const role = useSelector(selectRole);
  const allowed = role !== undefined && roles.includes(role);
  return allowed ? <Outlet /> : <Navigate to={homeFor(role)} replace />;
}

/** The sign-in pages make no sense once signed in. */
export function RequireAnonymous() {
  const { t } = useTranslation();
  const status = useSelector(selectSessionStatus);
  const role = useSelector(selectRole);
  const location = useLocation();

  if (status === 'unknown') return <Spinner label={t('loading')} />;
  if (status === 'authenticated') {
    // Back to the page that asked for the sign-in, or to where this role starts.
    const from = (location.state as { from?: string } | null)?.from ?? homeFor(role);
    return <Navigate to={from} replace />;
  }
  return <Outlet />;
}
