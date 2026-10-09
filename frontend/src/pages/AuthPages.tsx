import { useTranslation } from 'react-i18next';
import { Link } from 'react-router';

import { AuthForm } from '@/features/auth/AuthForm';
import { Card } from '@/shared/ui/primitives';

export function LoginPage() {
  return <AuthForm mode="login" />;
}

export function RegisterPage() {
  return <AuthForm mode="register" />;
}

export function NotFoundPage() {
  const { t } = useTranslation();
  return (
    <Card className="mx-auto max-w-md text-center">
      <h1 className="text-2xl font-bold">{t('notFound.title')}</h1>
      <p className="mt-2 text-muted">{t('notFound.text')}</p>
      <Link to="/" className="mt-4 inline-block font-medium text-brand hover:underline">
        {t('nav.course')}
      </Link>
    </Card>
  );
}
