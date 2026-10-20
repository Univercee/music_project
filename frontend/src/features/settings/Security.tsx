import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useSelector } from 'react-redux';

import { forgetConfirmation } from '@/features/access-control/confirmation';
import {
  useBeginSecondFactorMutation,
  useChangePasswordMutation,
  useEnableSecondFactorMutation,
  useLogoutEverywhereMutation,
} from '@/shared/api/endpoints';
import { errorCode } from '@/shared/api/errors';
import { selectUser } from '@/shared/api/sessionSlice';
import { Button } from '@/shared/ui/Button';
import { useConfirm } from '@/shared/ui/confirm';
import { Alert, Card, TextField } from '@/shared/ui/primitives';

const STAFF = ['root', 'admin', 'developer'];

/** The account's own safety: its password, its second factor, its sessions. */
export function Security() {
  const { t } = useTranslation();
  const user = useSelector(selectUser);
  if (!user || user.role === 'guest') return null;
  return (
    <Card id="security" className="space-y-6">
      <h2 className="text-lg font-semibold">{t('settings.security.title')}</h2>
      <SecondFactor />
      <ChangePassword minimum={STAFF.includes(user.role) ? 12 : 8} />
      <EverywhereOut />
    </Card>
  );
}

function ChangePassword({ minimum }: { minimum: number }) {
  const { t } = useTranslation();
  const [current, setCurrent] = useState('');
  const [next, setNext] = useState('');
  const [change, state] = useChangePasswordMutation();
  const failure = state.error ? (errorCode(state.error) ?? 'unknown') : null;
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    const done = await change({ currentPassword: current, newPassword: next });
    if (done.data) {
      setCurrent('');
      setNext('');
    }
  };
  return (
    <form className="space-y-3" onSubmit={(event) => void submit(event)}>
      <h3 className="font-medium">{t('settings.security.password.title')}</h3>
      <TextField
        label={t('settings.security.password.current')}
        type="password"
        value={current}
        onChange={(event) => setCurrent(event.target.value)}
        autoComplete="current-password"
        required
      />
      <TextField
        label={t('settings.security.password.new')}
        hint={t('settings.security.password.hint', { minimum })}
        type="password"
        value={next}
        onChange={(event) => setNext(event.target.value)}
        autoComplete="new-password"
        minLength={minimum}
        maxLength={128}
        required
      />
      {failure ? (
        <Alert tone="bad" live>
          {t(`errors.${failure}`, { defaultValue: t('errors.unknown'), minimum })}
        </Alert>
      ) : null}
      {state.isSuccess ? (
        <Alert tone="ok" live>
          {t('settings.security.password.done')}
        </Alert>
      ) : null}
      <Button type="submit" variant="secondary" disabled={state.isLoading}>
        {t('settings.security.password.submit')}
      </Button>
    </form>
  );
}

/**
 * Setting up the second factor: the secret goes into an authenticator app (typed in,
 * or opened from the link on the phone), and a code of it switches the factor on. The
 * recovery codes are shown once, then.
 */
function SecondFactor() {
  const { t } = useTranslation();
  const user = useSelector(selectUser);
  const [begin, begun] = useBeginSecondFactorMutation();
  const [enable, enabled] = useEnableSecondFactorMutation();
  const [code, setCode] = useState('');
  const failure = enabled.error ? (errorCode(enabled.error) ?? 'unknown') : null;

  if (enabled.data) {
    return (
      <section className="space-y-3">
        <h3 className="font-medium">{t('settings.security.factor.title')}</h3>
        <Alert tone="ok" live>
          {t('settings.security.factor.on')}
        </Alert>
        <p className="text-sm">{t('settings.security.factor.codes')}</p>
        <ul className="grid grid-cols-2 gap-1 font-mono text-sm sm:grid-cols-5">
          {enabled.data.recoveryCodes.map((recovery) => (
            <li key={recovery}>{recovery}</li>
          ))}
        </ul>
      </section>
    );
  }
  if (user?.secondFactor) {
    return (
      <section className="space-y-2">
        <h3 className="font-medium">{t('settings.security.factor.title')}</h3>
        <p className="text-sm text-muted">{t('settings.security.factor.set')}</p>
      </section>
    );
  }
  const submit = (event: FormEvent) => {
    event.preventDefault();
    void enable(code);
  };
  return (
    <section className="space-y-3">
      <h3 className="font-medium">{t('settings.security.factor.title')}</h3>
      {user?.secondFactorRequired ? (
        <Alert tone="warn">{t('settings.security.factor.required')}</Alert>
      ) : (
        <p className="text-sm text-muted">{t('settings.security.factor.help')}</p>
      )}
      {begun.data ? (
        <form className="space-y-3" onSubmit={submit}>
          <p className="text-sm">{t('settings.security.factor.scan')}</p>
          <p className="break-all rounded-lg border border-line bg-surface p-2 font-mono text-sm">{begun.data.secret}</p>
          <a href={begun.data.uri} className="text-sm font-medium text-brand hover:underline">
            {t('settings.security.factor.open')}
          </a>
          <TextField
            label={t('auth.code.label')}
            value={code}
            onChange={(event) => setCode(event.target.value)}
            autoComplete="one-time-code"
            inputMode="numeric"
            required
          />
          {failure ? (
            <Alert tone="bad" live>
              {t(`errors.${failure}`, { defaultValue: t('errors.unknown') })}
            </Alert>
          ) : null}
          <Button type="submit" disabled={enabled.isLoading}>
            {t('settings.security.factor.enable')}
          </Button>
        </form>
      ) : (
        <Button variant="secondary" disabled={begun.isLoading} onClick={() => void begin()}>
          {t('settings.security.factor.begin')}
        </Button>
      )}
    </section>
  );
}

function EverywhereOut() {
  const { t } = useTranslation();
  const [ask, question] = useConfirm();
  const [out, state] = useLogoutEverywhereMutation();
  return (
    <section className="space-y-2">
      <h3 className="font-medium">{t('settings.security.everywhere.title')}</h3>
      <p className="text-sm text-muted">{t('settings.security.everywhere.help')}</p>
      <Button
        variant="secondary"
        disabled={state.isLoading}
        onClick={() =>
          ask({
            title: t('settings.security.everywhere.question'),
            confirmLabel: t('settings.security.everywhere.submit'),
            onConfirm: () => {
              forgetConfirmation();
              void out();
            },
          })
        }
      >
        {t('settings.security.everywhere.submit')}
      </Button>
      {question}
    </section>
  );
}
