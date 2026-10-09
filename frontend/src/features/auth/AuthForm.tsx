import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation, useNavigate } from 'react-router';

import {
  useGetSetupQuery,
  useLoginMutation,
  useRegisterMutation,
} from '@/shared/api/endpoints';
import { errorCode } from '@/shared/api/errors';
import { useContentLocale } from '@/shared/lib/locale';
import { Button } from '@/shared/ui/Button';
import { Alert, Card, TextField } from '@/shared/ui/primitives';

const MIN_PASSWORD = 8;

/** Sign-in and registration share one form; `mode` decides the fields and the request. */
export function AuthForm({ mode }: { mode: 'login' | 'register' }) {
  const { t } = useTranslation();
  const locale = useContentLocale();
  const navigate = useNavigate();
  const location = useLocation();
  const [login, loginState] = useLoginMutation();
  const [register, registerState] = useRegisterMutation();
  // The first account of an installation becomes its admin: say so to whoever that is.
  const setup = useGetSetupQuery(undefined, { skip: mode !== 'register' });
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [displayName, setDisplayName] = useState('');

  const state = mode === 'login' ? loginState : registerState;
  const code = state.error ? (errorCode(state.error) ?? 'unknown') : null;
  const returnTo = (location.state as { from?: string } | null)?.from ?? '/';

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    const request =
      mode === 'login'
        ? login({ email, password })
        : register({ email, password, displayName: displayName.trim(), locale });
    if ('data' in (await request)) await navigate(returnTo, { replace: true });
  };

  return (
    <Card className="mx-auto max-w-md">
      <h1 className="mb-5 text-2xl font-bold">{t(`auth.${mode}.title`)}</h1>
      {setup.data?.hasAccounts === false ? (
        <Alert className="mb-4">{t('auth.firstAccount')}</Alert>
      ) : null}
      <form className="space-y-4" onSubmit={(event) => void onSubmit(event)}>
        {mode === 'register' ? (
          <TextField
            label={t('auth.displayName')}
            value={displayName}
            onChange={(event) => setDisplayName(event.target.value)}
            autoComplete="nickname"
            maxLength={80}
            required
          />
        ) : null}
        <TextField
          label={t('auth.email')}
          type="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          autoComplete="email"
          required
        />
        <TextField
          label={t('auth.password')}
          type="password"
          value={password}
          onChange={(event) => setPassword(event.target.value)}
          autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
          minLength={mode === 'register' ? MIN_PASSWORD : undefined}
          hint={mode === 'register' ? t('auth.passwordHint', { count: MIN_PASSWORD }) : undefined}
          required
        />
        {code ? (
          <Alert tone="bad" live>
            {t(`errors.${code}`, { defaultValue: t('errors.unknown') })}
          </Alert>
        ) : null}
        <Button type="submit" size="lg" className="w-full" disabled={state.isLoading}>
          {t(`auth.${mode}.submit`)}
        </Button>
      </form>
      <p className="mt-5 text-center text-sm text-muted">
        {t(`auth.${mode}.switchPrompt`)}{' '}
        <Link
          to={mode === 'login' ? '/register' : '/login'}
          state={location.state}
          className="font-medium text-brand hover:underline"
        >
          {t(`auth.${mode}.switchLink`)}
        </Link>
      </p>
    </Card>
  );
}
