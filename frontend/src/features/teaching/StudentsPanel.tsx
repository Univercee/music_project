import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  useCreateInviteMutation,
  useListInvitesQuery,
  useListStudentsQuery,
  useRemoveStudentMutation,
  useRevokeInviteMutation,
} from '@/shared/api/endpoints';
import { errorCode } from '@/shared/api/errors';
import type { Invite } from '@/shared/api/types';
import { Button } from '@/shared/ui/Button';
import { Alert, Card, Spinner } from '@/shared/ui/primitives';

/** The address a student opens to accept an invitation. */
export const inviteLink = (code: string) => `${globalThis.location.origin}/join/${code}`;

function useDate() {
  const { i18n } = useTranslation();
  const format = new Intl.DateTimeFormat(i18n.language, { dateStyle: 'medium' });
  return (iso: string) => format.format(new Date(iso));
}

function InviteRow({ invite }: { invite: Invite }) {
  const { t } = useTranslation('teaching');
  const date = useDate();
  const [revoke, revoking] = useRevokeInviteMutation();
  const [copied, setCopied] = useState(false);
  const link = inviteLink(invite.code);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(link);
      setCopied(true);
    } catch {
      // No clipboard access: the link is on screen to be copied by hand.
    }
  };

  return (
    <li className="space-y-2 rounded-xl border border-line p-4">
      <input
        readOnly
        value={link}
        aria-label={t('invites.title')}
        onFocus={(event) => event.target.select()}
        className="h-10 w-full rounded-lg border border-line bg-sunken px-3 text-sm"
      />
      <p className="text-xs text-muted">
        {[
          t('invites.uses', { count: invite.uses }),
          invite.expiresAt
            ? t('invites.expires', { date: date(invite.expiresAt) })
            : t('invites.noExpiry'),
        ].join(' · ')}
      </p>
      <div className="flex gap-2">
        <Button variant="secondary" size="sm" onClick={() => void copy()}>
          {copied ? t('invites.copied') : t('invites.copy')}
        </Button>
        <Button
          variant="ghost"
          size="sm"
          disabled={revoking.isLoading}
          onClick={() => void revoke(invite.code)}
        >
          {t('invites.revoke')}
        </Button>
      </div>
    </li>
  );
}

/** A teacher's invitations and the students who joined through them. */
export function StudentsPanel() {
  const { t } = useTranslation(['teaching', 'common']);
  const date = useDate();
  const invites = useListInvitesQuery();
  const students = useListStudentsQuery();
  const [create, creating] = useCreateInviteMutation();
  const [remove, removing] = useRemoveStudentMutation();
  const code = creating.error ? (errorCode(creating.error) ?? 'unknown') : null;

  if (invites.isError || students.isError) {
    return <Alert tone="bad">{t('common:errors.loadFailed')}</Alert>;
  }
  if (!invites.data || !students.data) return <Spinner label={t('common:loading')} />;

  return (
    <div className="space-y-8">
      <Card className="space-y-4" role="region" aria-label={t('invites.title')}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <h2 className="text-lg font-semibold">{t('invites.title')}</h2>
          <Button disabled={creating.isLoading} onClick={() => void create()}>
            {t('invites.create')}
          </Button>
        </div>
        <p className="text-sm text-muted">{t('invites.help')}</p>
        {code ? (
          <Alert tone="bad" live>
            {t(`common:errors.${code}`, { defaultValue: t('common:errors.unknown') })}
          </Alert>
        ) : null}
        {invites.data.length === 0 ? <p className="text-muted">{t('invites.none')}</p> : null}
        <ul className="space-y-3">
          {invites.data.map((invite) => (
            <InviteRow key={invite.code} invite={invite} />
          ))}
        </ul>
      </Card>

      <Card className="space-y-4" role="region" aria-label={t('students.title')}>
        <h2 className="text-lg font-semibold">{t('students.title')}</h2>
        {students.data.length === 0 ? <p className="text-muted">{t('students.none')}</p> : null}
        <ul className="space-y-2">
          {students.data.map((student) => (
            <li
              key={student.id}
              className="flex flex-wrap items-center justify-between gap-3 rounded-xl border border-line px-4 py-3"
            >
              <span className="min-w-0">
                <span className="block font-medium">{student.name}</span>
                <span className="block text-xs text-muted">
                  {student.email} · {t('students.since', { date: date(student.since) })}
                </span>
              </span>
              <Button
                variant="ghost"
                size="sm"
                disabled={removing.isLoading}
                onClick={() => {
                  if (window.confirm(t('students.confirmRemove', { name: student.name }))) {
                    void remove(student.id);
                  }
                }}
              >
                {t('students.remove')}
              </Button>
            </li>
          ))}
        </ul>
      </Card>
    </div>
  );
}
