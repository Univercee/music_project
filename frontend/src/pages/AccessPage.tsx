import { useTranslation } from 'react-i18next';

import { AccountsPanel } from '@/features/access-control/AccountsPanel';
import { Journal } from '@/features/access-control/Journal';
import { PageTitle } from '@/shared/ui/primitives';

/** For root, and those it gave `accounts.manage`: the accounts, and what was done to them. */
export function AccessPage() {
  const { t } = useTranslation('access');
  return (
    <>
      <PageTitle subtitle={t('subtitle')}>{t('title')}</PageTitle>
      <div className="space-y-8">
        <AccountsPanel />
        <Journal />
      </div>
    </>
  );
}
