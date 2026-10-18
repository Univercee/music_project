import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useSelector } from 'react-redux';

import { useSendFeedbackMutation } from '@/shared/api/endpoints';
import { selectSignedIn } from '@/shared/api/sessionSlice';
import type { FeedbackKind } from '@/shared/api/types';
import { useContentLocale } from '@/shared/lib/locale';
import { ApiError } from '@/shared/ui/ApiError';
import { Button } from '@/shared/ui/Button';
import { Alert, Select, TextArea, TextField } from '@/shared/ui/primitives';

const KINDS: readonly FeedbackKind[] = ['bug', 'idea', 'other'];
const MAX_MESSAGE = 4000;

/**
 * A message to the team: an error, an idea, anything else. Anybody may write; an
 * account is answered at its own address, anybody else may leave one. The page the
 * writer came from (`page`) goes with it: it says where to look.
 */
export function FeedbackForm({ page, onWritten }: { page: string; onWritten?: () => void }) {
  const { t } = useTranslation('feedback');
  const locale = useContentLocale();
  const signedIn = useSelector(selectSignedIn);
  const [send, sending] = useSendFeedbackMutation();
  const [kind, setKind] = useState<FeedbackKind>('bug');
  const [message, setMessage] = useState('');
  const [contact, setContact] = useState('');
  const [sent, setSent] = useState(false);

  if (sent) {
    return (
      <div className="space-y-4">
        <Alert tone="ok">{t('sent')}</Alert>
        <Button
          variant="secondary"
          onClick={() => {
            setMessage('');
            setSent(false);
            sending.reset();
          }}
        >
          {t('again')}
        </Button>
      </div>
    );
  }

  const submit = (event: FormEvent) => {
    event.preventDefault();
    void send({
      kind,
      message: message.trim(),
      page,
      locale,
      contact: !signedIn && contact.trim() ? contact.trim() : undefined,
    })
      .unwrap()
      .then(() => {
        setSent(true);
        onWritten?.();
      })
      // Shown under the form.
      .catch(() => undefined);
  };

  return (
    <form onSubmit={submit} className="max-w-2xl space-y-5">
      <div className="space-y-1.5">
        <span aria-hidden className="block text-sm font-semibold">
          {t('kind.label')}
        </span>
        <Select<FeedbackKind>
          label={t('kind.label')}
          value={kind}
          options={KINDS.map((value) => ({ value, label: t(`kind.${value}`) }))}
          onChange={setKind}
        />
      </div>
      <TextArea
        label={t('message.label')}
        hint={t('message.hint')}
        value={message}
        rows={6}
        minLength={3}
        maxLength={MAX_MESSAGE}
        required
        onChange={(event) => setMessage(event.target.value)}
      />
      {signedIn ? null : (
        <TextField
          label={t('contact.label')}
          hint={t('contact.hint')}
          type="email"
          autoComplete="email"
          value={contact}
          maxLength={254}
          onChange={(event) => setContact(event.target.value)}
        />
      )}
      {page ? <p className="break-all text-xs text-muted">{t('page', { page })}</p> : null}
      <ApiError error={sending.error} />
      <Button type="submit" disabled={sending.isLoading || message.trim().length < 3}>
        {t('send')}
      </Button>
    </form>
  );
}
