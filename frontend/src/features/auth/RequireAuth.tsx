import { useTranslation } from 'react-i18next';
import { useSelector } from 'react-redux';
import { Navigate, Outlet, useLocation } from 'react-router';

import { selectIsAdmin, selectSessionStatus } from '@/shared/api/sessionSlice';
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
 * Routes below are for admins. Others are sent to the course: the editor is not
 * something they are refused, it simply is not part of their app. This only keeps
 * the pages out of sight; the API checks the role on every request.
 */
export function RequireAdmin() {
  const isAdmin = useSelector(selectIsAdmin);
  return isAdmin ? <Outlet /> : <Navigate to="/" replace />;
}

/** The sign-in pages make no sense once signed in. */
export function RequireAnonymous() {
  const { t } = useTranslation();
  const status = useSelector(selectSessionStatus);
  const location = useLocation();

  if (status === 'unknown') return <Spinner label={t('loading')} />;
  if (status === 'authenticated') {
    const from = (location.state as { from?: string } | null)?.from ?? '/';
    return <Navigate to={from} replace />;
  }
  return <Outlet />;
}
