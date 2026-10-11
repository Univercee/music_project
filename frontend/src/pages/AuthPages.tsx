import { useEffect, useRef } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useSearchParams } from 'react-router';

import { AuthForm } from '@/features/auth/AuthForm';
import { useVerifyEmailMutation } from '@/shared/api/endpoints';
import { Alert, Card, Spinner } from '@/shared/ui/primitives';

export function LoginPage() {
  return <AuthForm mode="login" />;
}

export function RegisterPage() {
  return <AuthForm mode="register" />;
}

/** Where the link in the confirmation mail leads: it confirms the address and says so. */
export function VerifyEmailPage() {
  const { t } = useTranslation();
  const [params] = useSearchParams();
  const token = params.get('token');
  const [verify, state] = useVerifyEmailMutation();
  // A link works once: it must not be sent twice, even when effects run twice in development.
  const sent = useRef(false);

  useEffect(() => {
    if (!token || sent.current) return;
    sent.current = true;
    void verify(token);
  }, [token, verify]);

  return (
    <Card className="mx-auto max-w-md space-y-4">
      <h1 className="text-2xl font-bold">{t('auth.verify.title')}</h1>
      {!token || state.isError ? (
        <Alert tone="bad" live>
          {t('auth.verify.failed')}
        </Alert>
      ) : state.isSuccess ? (
        <Alert tone="ok" live>
          {t('auth.verify.done')}
        </Alert>
      ) : (
        <Spinner label={t('loading')} />
      )}
      <p className="text-center">
        <Link to="/login" className="font-medium text-brand hover:underline">
          {t('auth.login.submit')}
        </Link>
      </p>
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
