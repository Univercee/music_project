import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { Link, useLocation, useNavigate } from 'react-router';

import {
  useLoginMutation,
  useRegisterMutation,
  useResendVerificationMutation,
} from '@/shared/api/endpoints';
import { errorCode } from '@/shared/api/errors';
import { useContentLocale } from '@/shared/lib/locale';
import { homeFor } from '@/shared/lib/roles';
import { Button } from '@/shared/ui/Button';
import { Alert, Card, TextField } from '@/shared/ui/primitives';

import { useHandle } from './useHandle';

const ROLES = ['student', 'teacher'] as const;
type ChosenRole = (typeof ROLES)[number];

/** Sign-in and registration share one form; `mode` decides the fields and the request. */
export function AuthForm({ mode }: { mode: 'login' | 'register' }) {
  const { t } = useTranslation();
  const locale = useContentLocale();
  const navigate = useNavigate();
  const location = useLocation();
  const [login, loginState] = useLoginMutation();
  const [register, registerState] = useRegisterMutation();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [role, setRole] = useState<ChosenRole>('student');
  const handle = useHandle(mode === 'register' ? displayName : '');

  const state = mode === 'login' ? loginState : registerState;
  const code = state.error ? (errorCode(state.error) ?? 'unknown') : null;
  // The page that asked for the sign-in, if one did.
  const returnTo = (location.state as { from?: string } | null)?.from;

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    if (mode === 'register') {
      await register({
        email,
        displayName: displayName.trim(),
        // What the form showed is what is asked for; with nothing shown, the server chooses.
        ...(handle.chosen ? { handle: handle.chosen } : {}),
        locale,
        role,
      });
      return;
    }
    const signedIn = await login({ email, password });
    // Back to where the sign-in was asked for, or to where the interface of this role starts.
    if (signedIn.data) await navigate(returnTo ?? homeFor(signedIn.data.user.role), { replace: true });
  };

  // Asked for: the rest (the password) happens on the page the mailed link leads to. The
  // server answers the same for an address that already has an account, and so does this.
  if (mode === 'register' && registerState.data) {
    return (
      <Card className="mx-auto max-w-md space-y-4">
        <h1 className="text-2xl font-bold">{t('auth.confirm.title')}</h1>
        <p>{t('auth.confirm.sent', { email: registerState.data.email })}</p>
        <p className="text-sm text-muted">{t('auth.confirm.help')}</p>
        <ResendVerification email={registerState.data.email} />
        <p className="text-center text-sm">
          <Link to="/login" className="font-medium text-brand hover:underline">
            {t('auth.register.switchLink')}
          </Link>
        </p>
      </Card>
    );
  }

  return (
    <Card className="mx-auto max-w-md">
      <h1 className="mb-5 text-2xl font-bold">{t(`auth.${mode}.title`)}</h1>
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
        {mode === 'register' ? (
          <TextField
            label={t('auth.handle.label')}
            value={handle.value}
            onChange={(event) => handle.type(event.target.value.trim())}
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            maxLength={32}
            aria-invalid={!handle.ok}
            hint={
              handle.status === 'suggested' || handle.status === 'available'
                ? t('auth.handle.preview', { origin: window.location.host, handle: handle.value })
                : t(`auth.handle.${handle.status}`)
            }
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
        {mode === 'login' ? (
          <TextField
            label={t('auth.password')}
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
            required
          />
        ) : (
          <p className="text-sm text-muted">{t('auth.register.passwordLater')}</p>
        )}
        {mode === 'register' ? (
          <fieldset className="space-y-2">
            <legend className="mb-1 text-sm font-medium">{t('auth.role.title')}</legend>
            {ROLES.map((option) => (
              <label key={option} className="flex items-start gap-3">
                <input
                  type="radio"
                  name="role"
                  checked={role === option}
                  onChange={() => setRole(option)}
                  className="mt-1 size-4 accent-brand"
                />
                <span>
                  <span className="font-medium">{t(`roles.${option}`)}</span>
                  <span className="block text-sm text-muted">{t(`auth.role.${option}`)}</span>
                </span>
              </label>
            ))}
          </fieldset>
        ) : null}
        {code ? (
          <Alert tone="bad" live>
            {t(`errors.${code}`, { defaultValue: t('errors.unknown') })}
          </Alert>
        ) : null}
        {/* Signing in before the mail was opened: offer to send it again. */}
        {mode === 'login' && code === 'email_not_verified' ? (
          <ResendVerification email={email} />
        ) : null}
        <Button
          type="submit"
          size="lg"
          className="w-full"
          disabled={state.isLoading || (mode === 'register' && !handle.ok)}
        >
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

/** Asks for the confirmation mail once more. The server never says whether it sent one. */
function ResendVerification({ email }: { email: string }) {
  const { t } = useTranslation();
  const [resend, state] = useResendVerificationMutation();
  return (
    <div className="space-y-2">
      <Button
        variant="secondary"
        className="w-full"
        disabled={state.isLoading}
        onClick={() => void resend(email)}
      >
        {t('auth.confirm.resend')}
      </Button>
      {state.isSuccess ? (
        <Alert tone="ok" live>
          {t('auth.confirm.resent')}
        </Alert>
      ) : null}
      {state.isError ? (
        <Alert tone="bad" live>
          {t('errors.unknown')}
        </Alert>
      ) : null}
    </div>
  );
}
