import { useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useSearchParams } from 'react-router';

import { AuthForm } from '@/features/auth/AuthForm';
import { SetPasswordForm } from '@/features/auth/SetPasswordForm';
import { useVerificationQuery, useVerifyEmailMutation } from '@/shared/api/endpoints';
import { Alert, Card, Spinner } from '@/shared/ui/primitives';

export function LoginPage() {
  return <AuthForm mode="login" />;
}

export function RegisterPage() {
  return <AuthForm mode="register" />;
}

/**
 * Where the link in the mail leads. For a new account it is the last step of
 * registering: the password is chosen here. For an account that has a password
 * (the ones the installation starts with) it confirms the address and says so.
 */
export function VerifyEmailPage() {
  const { t } = useTranslation();
  const [params] = useSearchParams();
  const token = params.get('token');
  // Asked once: the answer stops being true the moment the link is used.
  const link = useVerificationQuery(token ?? '', {
    skip: !token,
    refetchOnFocus: false,
    refetchOnReconnect: false,
  });
  const [verify, state] = useVerifyEmailMutation();
  const confirmOnly = link.data?.passwordRequired === false;
  // A link works once: it must not be sent twice, even when effects run twice in development.
  const sent = useRef(false);

  useEffect(() => {
    if (!token || !confirmOnly || sent.current) return;
    sent.current = true;
    void verify({ token });
  }, [token, confirmOnly, verify]);

  const failed = !token || link.isError || state.isError;
  const choosing =
    !failed && token && link.data?.passwordRequired
      ? { token, email: link.data.email, handle: link.data.handle ?? '' }
      : null;
  return (
    <Card className="mx-auto max-w-md space-y-4">
      <h1 className="text-2xl font-bold">
        {t(choosing ? 'auth.verify.password.title' : 'auth.verify.title')}
      </h1>
      {failed ? (
        <Alert tone="bad" live>
          {t('auth.verify.failed')}
        </Alert>
      ) : choosing ? (
        <SetPasswordForm token={choosing.token} email={choosing.email} handle={choosing.handle} />
      ) : state.isSuccess ? (
        <Alert tone="ok" live>
          {t('auth.verify.done')}
        </Alert>
      ) : (
        <Spinner label={t('loading')} />
      )}
      {choosing ? null : (
        <p className="flex justify-center gap-6">
          <Link to="/login" className="font-medium text-brand hover:underline">
            {t('auth.login.submit')}
          </Link>
          {failed ? (
            <Link to="/register" className="font-medium text-brand hover:underline">
              {t('auth.verify.registerAgain')}
            </Link>
          ) : null}
        </p>
      )}
    </Card>
  );
}

export function NotFoundPage() {
  const { t } = useTranslation();
  return (
    <Card className="mx-auto max-w-md text-center">
      <h1 className="text-2xl font-bold">{t('notFound.title')}</h1>
      <p className="mt-2 text-muted">{t('notFound.text')}</p>
      <Link to="/" className="mt-4 inline-block font-medium text-brand hover:underline">
        {t('nav.hub')}
      </Link>
    </Card>
  );
}
