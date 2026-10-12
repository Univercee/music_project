import { useTranslation } from 'react-i18next';

import type { Student } from '@/shared/api/types';

interface AccessPanelProps {
  /** The author's students: only they can be given access. */
  students: Student[];
  /** Those ticked on screen. */
  value: string[];
  onChange: (studentIds: string[]) => void;
  disabled?: boolean;
}

/**
 * Which of the author's students may open a private course or lesson. It only
 * holds the ticks: they are sent, as one whole set, when the author saves (see
 * `SharingForm`).
 */
export function AccessPanel({ students, value, onChange, disabled }: AccessPanelProps) {
  const { t } = useTranslation('teaching');
  const granted = new Set(value);
  const toggle = (studentId: string, on: boolean) => {
    const next = new Set(granted);
    if (on) next.add(studentId);
    else next.delete(studentId);
    onChange([...next]);
  };

  return (
    <section className="space-y-3" role="region" aria-label={t('access.title')}>
      <h3 className="font-semibold">{t('access.title')}</h3>
      <p className="text-sm text-muted">{t('access.help')}</p>
      {students.length === 0 ? <p className="text-muted">{t('access.none')}</p> : null}
      <fieldset disabled={disabled} className="space-y-2">
        {students.map((student) => (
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
    </section>
  );
}
