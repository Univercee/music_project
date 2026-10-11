import { useState } from 'react';
import { useTranslation } from 'react-i18next';
import { useSelector } from 'react-redux';

import { useLiftBlockMutation, useListReportableUsersQuery } from '@/shared/api/endpoints';
import { selectCan } from '@/shared/api/sessionSlice';
import type { ModeratedUser } from '@/shared/api/types';
import { Button } from '@/shared/ui/Button';
import { Alert, Card, SearchField, Spinner } from '@/shared/ui/primitives';

import { ReportButton } from './ReportButton';

function UserRow({ user }: { user: ModeratedUser }) {
  const { t } = useTranslation(['moderation', 'common']);
  const mayDecide = useSelector(selectCan('moderation.users.decide'));
  const [lift, lifting] = useLiftBlockMutation();

  return (
    <Card className="space-y-2">
      <div className="flex flex-wrap items-baseline justify-between gap-x-4">
        <h3 className="font-semibold">{user.displayName}</h3>
        <span className="text-sm text-muted">{user.email}</span>
      </div>
      <p className="text-xs text-muted">
        {user.roles.map((role) => t(`common:roles.${role}`, { defaultValue: role })).join(', ')}
      </p>
      {user.blocked ? (
        <Alert tone="bad" title={t('users.blocked')}>
          {user.blockedReason}
        </Alert>
      ) : null}

      {user.blocked ? (
        mayDecide ? (
          <Button
            variant="secondary"
            size="sm"
            disabled={lifting.isLoading}
            onClick={() => void lift({ kind: 'user', id: user.id })}
          >
            {t('users.lift')}
          </Button>
        ) : null
      ) : user.openCase ? (
        <p className="text-sm text-muted">{t('users.underReview')}</p>
      ) : (
        <ReportButton kind="user" id={user.id} />
      )}
      {lifting.isError ? (
        <Alert tone="bad" live>
          {t('common:errors.unknown')}
        </Alert>
      ) : null}
    </Card>
  );
}

/** Finding an account to hand over for moderation, or to lift its block. */
export function UsersPanel() {
  const { t } = useTranslation(['moderation', 'common']);
  const [search, setSearch] = useState('');
  const users = useListReportableUsersQuery({ q: search.trim() || undefined });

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
      {users.data?.items.length === 0 ? <p className="text-muted">{t('users.none')}</p> : null}
      <ul className="space-y-3">
        {users.data?.items.map((user) => (
          <li key={user.id}>
            <UserRow user={user} />
          </li>
        ))}
      </ul>
    </section>
  );
}
