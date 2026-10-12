import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSelector } from 'react-redux';

import {
  useGetAttemptSubmissionsQuery,
  useListMyTeachersQuery,
  useSendAttemptMutation,
} from '@/shared/api/endpoints';
import { errorCode } from '@/shared/api/errors';
import { selectRole } from '@/shared/api/sessionSlice';
import { Button } from '@/shared/ui/Button';
import { Alert, Card } from '@/shared/ui/primitives';

/**
 * Where a finished test went, and the way to send it on.
 *
 * A test of private content went to its author by itself. One of public content
 * is the student's to send: to any of their teachers, each at most once. Nobody
 * but a student has teachers, so nobody else is shown this.
 */
export function SubmissionPanel({ attemptId }: { attemptId: string }) {
  const { t } = useTranslation(['history', 'common']);
  const student = useSelector(selectRole) === 'student';
  const submissions = useGetAttemptSubmissionsQuery(attemptId, { skip: !student });
  const teachers = useListMyTeachersQuery(undefined, { skip: !student });
  const [send, sending] = useSendAttemptMutation();
  const [chosen, setChosen] = useState<string[]>([]);
  const data = submissions.data;
  if (!data) return null;
  if (!data.automatic && !data.canSend && data.sent.length === 0) return null;

  const has = new Set(data.sent.map((entry) => entry.teacher.id));
  const others = data.canSend ? (teachers.data ?? []).filter((teacher) => !has.has(teacher.id)) : [];
  const picked = chosen.filter((id) => others.some((teacher) => teacher.id === id));
  const code = sending.error ? (errorCode(sending.error) ?? 'unknown') : null;

  return (
    <Card className="space-y-3" role="region" aria-label={t('send.title')}>
      <h2 className="text-lg font-semibold">{t('send.title')}</h2>
      {data.automatic ? <p className="text-sm text-muted">{t('send.automatic')}</p> : null}

      {data.sent.length > 0 ? (
        <ul className="space-y-2">
          {data.sent.map((entry) => (
            <li key={entry.id} className="rounded-xl border border-line px-4 py-2">
              <p>
                <span className="font-medium">{t('send.sentTo', { name: entry.teacher.name })}</span>{' '}
                <span className="text-xs text-muted">
                  {t(entry.reviewedAt ? 'send.reviewed' : 'send.waiting')}
                </span>
              </p>
              {entry.comment ? (
                <p className="mt-1 text-sm whitespace-pre-line">
                  <span className="text-muted">{t('send.comment')}</span> {entry.comment}
                </p>
              ) : null}
            </li>
          ))}
        </ul>
      ) : null}

      {data.canSend && teachers.data?.length === 0 ? (
        <p className="text-sm text-muted">{t('send.noTeachers')}</p>
      ) : null}
      {others.length > 0 ? (
        <fieldset disabled={sending.isLoading} className="space-y-2">
          <legend className="mb-2 text-sm text-muted">{t('send.choose')}</legend>
          {others.map((teacher) => (
            <label key={teacher.id} className="flex items-center gap-3">
              <input
                type="checkbox"
                checked={picked.includes(teacher.id)}
                onChange={(event) =>
                  setChosen(
                    event.target.checked
                      ? [...picked, teacher.id]
                      : picked.filter((id) => id !== teacher.id),
                  )
                }
                className="size-4 accent-brand"
              />
              <span>{teacher.name}</span>
            </label>
          ))}
          <Button
            className="mt-2"
            disabled={picked.length === 0}
            onClick={() => void send({ attemptId, teacherIds: picked })}
          >
            {t('send.send')}
          </Button>
        </fieldset>
      ) : null}
      {code ? (
        <Alert tone="bad" live>
          {t(`common:errors.${code}`, { defaultValue: t('common:errors.unknown') })}
        </Alert>
      ) : null}
    </Card>
  );
}
