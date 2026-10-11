import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useNavigate } from 'react-router';

import { useVerifyEmailMutation } from '@/shared/api/endpoints';
import { errorCode } from '@/shared/api/errors';
import { homeFor } from '@/shared/lib/roles';
import { Button } from '@/shared/ui/Button';
import { Alert, TextField } from '@/shared/ui/primitives';

export const MIN_PASSWORD = 8;

/**
 * The last step of registering, on the page the mailed link leads to: the password
 * is chosen here, by whoever could open the mail. Saving it confirms the address
 * and signs in.
 */
export function SetPasswordForm({ token, email }: { token: string; email: string }) {
  const { t } = useTranslation();
  const navigate = useNavigate();
  const [verify, state] = useVerifyEmailMutation();
  const [password, setPassword] = useState('');
  const [repeated, setRepeated] = useState('');
  // Typed twice: there is no way to recover a password that was mistyped once.
  const [problem, setProblem] = useState<'short' | 'mismatch' | null>(null);

  const onSubmit = async (event: FormEvent) => {
    event.preventDefault();
    // The browser checks the length too; this does not depend on it.
    const found = password.length < MIN_PASSWORD ? 'short' : password !== repeated ? 'mismatch' : null;
    setProblem(found);
    if (found) return;
    const confirmed = await verify({ token, password });
    const user = confirmed.data?.session?.user;
    if (user) await navigate(homeFor(user.role), { replace: true });
  };

  const code = state.error ? (errorCode(state.error) ?? 'unknown') : null;
  return (
    <form className="space-y-4" noValidate onSubmit={(event) => void onSubmit(event)}>
      <p>{t('auth.verify.password.intro')}</p>
      {/* Read-only, and here for password managers too: what the password belongs to. */}
      <TextField label={t('auth.email')} type="email" value={email} autoComplete="username" readOnly />
      <TextField
        label={t('auth.password')}
        type="password"
        value={password}
        onChange={(event) => setPassword(event.target.value)}
        autoComplete="new-password"
        minLength={MIN_PASSWORD}
        maxLength={128}
        hint={t('auth.passwordHint', { count: MIN_PASSWORD })}
        required
      />
      <TextField
        label={t('auth.verify.password.repeat')}
        type="password"
        value={repeated}
        onChange={(event) => setRepeated(event.target.value)}
        autoComplete="new-password"
        maxLength={128}
        required
      />
      {problem ? (
        <Alert tone="bad" live>
          {problem === 'short'
            ? t('auth.passwordHint', { count: MIN_PASSWORD })
            : t('auth.verify.password.mismatch')}
        </Alert>
      ) : null}
      {code && !problem ? (
        <Alert tone="bad" live>
          {code === 'invalid_verification_token'
            ? t('auth.verify.failed')
            : t(`errors.${code}`, { defaultValue: t('errors.unknown') })}
        </Alert>
      ) : null}
      <Button type="submit" size="lg" className="w-full" disabled={state.isLoading}>
        {t('auth.verify.password.submit')}
      </Button>
    </form>
  );
}
