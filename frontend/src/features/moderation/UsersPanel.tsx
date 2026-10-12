import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSelector } from 'react-redux';

import { useLiftBlockMutation, useListReportableUsersQuery } from '@/shared/api/endpoints';
import { selectCan } from '@/shared/api/sessionSlice';
import type { ModeratedUser } from '@/shared/api/types';
import { Button } from '@/shared/ui/Button';
import {
  Alert,
  Badge,
  SearchField,
  Spinner,
  Table,
  type TableColumn,
} from '@/shared/ui/primitives';

import { ReportButton } from './ReportButton';

/** Whether anything holds the account back, and why. */
function State({ user }: { user: ModeratedUser }) {
  const { t } = useTranslation('moderation');
  if (user.blocked) {
    return (
      <>
        <Badge tone="bad" icon="blocked">
          {t('users.blocked')}
        </Badge>
        {user.blockedReason ? <span className="mt-1 block">{user.blockedReason}</span> : null}
      </>
    );
  }
  if (user.openCase) return <Badge tone="warn">{t('users.underReview')}</Badge>;
  return <span className="text-muted">{t('users.fine')}</span>;
}

/** What the signed-in admin can do about the account: report it, or lift its block. */
function Action({ user }: { user: ModeratedUser }) {
  const { t } = useTranslation(['moderation', 'common']);
  const mayDecide = useSelector(selectCan('moderation.users.decide'));
  const [lift, lifting] = useLiftBlockMutation();
  if (user.openCase && !user.blocked) return null;
  if (!user.blocked) return <ReportButton kind="user" id={user.id} />;
  if (!mayDecide) return null;
  return (
    <>
      <Button
        variant="secondary"
        size="sm"
        disabled={lifting.isLoading}
        onClick={() => void lift({ kind: 'user', id: user.id })}
      >
        {t('users.lift')}
      </Button>
      {lifting.isError ? (
        <Alert tone="bad" live className="mt-2">
          {t('common:errors.unknown')}
        </Alert>
      ) : null}
    </>
  );
}

/** Finding an account to hand over for moderation, or to lift its block. */
export function UsersPanel() {
  const { t } = useTranslation(['moderation', 'common']);
  const [search, setSearch] = useState('');
  const users = useListReportableUsersQuery({ q: search.trim() || undefined });

  const columns: TableColumn<ModeratedUser>[] = [
    { id: 'account', header: t('users.columns.account'), primary: true, cell: (user) => user.displayName },
    { id: 'email', header: t('users.columns.email'), cell: (user) => user.email },
    {
      id: 'role',
      header: t('users.columns.role'),
      cell: (user) => t(`common:roles.${user.role}`, { defaultValue: user.role }),
    },
    { id: 'state', header: t('users.columns.state'), cell: (user) => <State user={user} /> },
    {
      id: 'action',
      header: t('users.columns.action'),
      width: '18rem',
      cell: (user) => <Action user={user} />,
    },
  ];

  return (
    <section aria-label={t('users.title')} className="space-y-4">
      <h2 className="text-xl font-bold">{t('users.title')}</h2>
      <SearchField
        label={t('users.search')}
        placeholder={t('users.search')}
        value={search}
        onChange={(event) => setSearch(event.target.value)}
        className="max-w-md"
      />
      {users.isError ? <Alert tone="bad">{t('common:errors.loadFailed')}</Alert> : null}
      {!users.data && !users.isError ? <Spinner label={t('common:loading')} /> : null}
      {users.data ? (
        <Table
          caption={t('users.title')}
          columns={columns}
          rows={users.data.items}
          rowKey={(user) => user.id}
          empty={t('users.none')}
        />
      ) : null}
    </section>
  );
}
