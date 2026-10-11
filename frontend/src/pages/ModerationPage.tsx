import { useTranslation } from 'react-i18next';

import { CasesPanel } from '@/features/moderation/CasesPanel';
import { UsersPanel } from '@/features/moderation/UsersPanel';
import { PageTitle } from '@/shared/ui/primitives';

/** `/moderation`, for admins: the cases, and the accounts that can be reported. */
export function ModerationPage() {
  const { t } = useTranslation('moderation');
  return (
    <>
      <PageTitle subtitle={t('subtitle')}>{t('title')}</PageTitle>
      <div className="space-y-10">
        <CasesPanel />
        <UsersPanel />
      </div>
    </>
  );
}
