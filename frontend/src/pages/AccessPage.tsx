import { useTranslation } from 'react-i18next';

import { AccountsPanel } from '@/features/access-control/AccountsPanel';
import { PageTitle } from '@/shared/ui/primitives';

/** Root only: the roles of every account and the permissions of every admin. */
export function AccessPage() {
  const { t } = useTranslation('access');
  return (
    <>
      <PageTitle subtitle={t('subtitle')}>{t('title')}</PageTitle>
      <AccountsPanel />
    </>
  );
}
