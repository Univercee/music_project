import { useTranslation } from 'react-i18next';

import { useLeaveTeacherMutation, useListMyTeachersQuery } from '@/shared/api/endpoints';
import { Button } from '@/shared/ui/Button';
import { useConfirm } from '@/shared/ui/confirm';
import { Card } from '@/shared/ui/primitives';

/** The teachers an account is a student of, and the way to stop being one. */
export function MyTeachers() {
  const { t } = useTranslation('teaching');
  const teachers = useListMyTeachersQuery();
  const [leave, leaving] = useLeaveTeacherMutation();
  const [ask, question] = useConfirm();
  if (!teachers.data) return null;

  return (
    <Card className="space-y-3" role="region" aria-label={t('teachers.title')}>
      <h2 className="text-lg font-semibold">{t('teachers.title')}</h2>
      {teachers.data.length === 0 ? (
        <p className="text-sm text-muted">{t('teachers.none')}</p>
      ) : null}
      <ul className="space-y-2">
        {teachers.data.map((teacher) => (
          <li
            key={teacher.id}
            className="flex items-center justify-between gap-3 rounded-xl border border-line px-4 py-2"
          >
            <span className="font-medium">{teacher.name}</span>
            <Button
              variant="ghost"
              size="sm"
              disabled={leaving.isLoading}
              onClick={() =>
                ask({
                  title: t('teachers.confirmLeave', { name: teacher.name }),
                  confirmLabel: t('teachers.leave'),
                  onConfirm: () => void leave(teacher.id),
                })
              }
            >
              {t('teachers.leave')}
            </Button>
          </li>
        ))}
      </ul>
      {question}
    </Card>
  );
}
