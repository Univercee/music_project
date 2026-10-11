import { useTranslation } from 'react-i18next';

import {
  useGetGrantsQuery,
  useListStudentsQuery,
  useSetGrantsMutation,
} from '@/shared/api/endpoints';
import { errorCode } from '@/shared/api/errors';
import { Alert, Card } from '@/shared/ui/primitives';

interface AccessPanelProps {
  kind: 'course' | 'lesson';
  id: string;
}

/**
 * Which of the author's students may open a private course or lesson. Ticking a
 * box is saved at once; the whole set is sent, so two tabs cannot half-apply.
 */
export function AccessPanel({ kind, id }: AccessPanelProps) {
  const { t } = useTranslation(['teaching', 'common']);
  const students = useListStudentsQuery();
  const grants = useGetGrantsQuery({ kind, id });
  const [save, saving] = useSetGrantsMutation();
  if (!students.data || !grants.data) return null;

  const granted = new Set(grants.data.studentIds);
  const toggle = (studentId: string, on: boolean) => {
    const next = new Set(granted);
    if (on) next.add(studentId);
    else next.delete(studentId);
    void save({ kind, id, studentIds: [...next] });
  };
  const code = saving.error ? (errorCode(saving.error) ?? 'unknown') : null;

  return (
    <Card className="space-y-3" role="region" aria-label={t('access.title')}>
      <h2 className="text-lg font-semibold">{t('access.title')}</h2>
      <p className="text-sm text-muted">{t('access.help')}</p>
      {students.data.length === 0 ? <p className="text-muted">{t('access.none')}</p> : null}
      <fieldset disabled={saving.isLoading} className="space-y-2">
        {students.data.map((student) => (
          <label key={student.id} className="flex items-center gap-3">
            <input
              type="checkbox"
              checked={granted.has(student.id)}
              onChange={(event) => toggle(student.id, event.target.checked)}
              className="size-4 accent-brand"
            />
            <span>
              {student.name} <span className="text-xs text-muted">{student.email}</span>
            </span>
          </label>
        ))}
      </fieldset>
      {code ? (
        <Alert tone="bad" live>
          {t(`common:errors.${code}`, { defaultValue: t('common:errors.unknown') })}
        </Alert>
      ) : null}
    </Card>
  );
}
