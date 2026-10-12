import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useListAccountsQuery, useSetAccountPermissionsMutation } from '@/shared/api/endpoints';
import { errorCode } from '@/shared/api/errors';
import type { AccountOut, Permission, Role } from '@/shared/api/types';
import { Pager } from '@/shared/ui/Pager';
import {
  Alert,
  Badge,
  Card,
  SearchField,
  Spinner,
  Table,
  type TableColumn,
} from '@/shared/ui/primitives';

/** What an admin may be allowed to decide, beyond handing things over for moderation. */
export const PERMISSIONS: Permission[] = [
  'moderation.users.decide',
  'moderation.content.decide',
  'help.edit',
];

const ROLE_FILTERS: (Role | 'all')[] = ['all', 'student', 'teacher', 'admin'];
const ROLE_TONES = { student: 'neutral', teacher: 'ok', admin: 'warn', root: 'bad' } as const;

function toggled<T>(list: T[], value: T, on: boolean): T[] {
  return on ? [...new Set([...list, value])] : list.filter((item) => item !== value);
}

/**
 * The accounts of the installation, for the root account: a table of who there is,
 * which role each has and what each admin may decide. A role is read here, not set:
 * it is chosen at registration, and nobody changes it through the application. A
 * permission is sent as soon as it is ticked and takes effect on the very next
 * request of that admin.
 */
export function AccountsPanel() {
  const { t } = useTranslation('access');
  const [search, setSearch] = useState('');
  const [role, setRole] = useState<Role | 'all'>('all');
  // Pages already passed: each entry is the cursor that opens the page after it.
  const [cursors, setCursors] = useState<string[]>([]);
  const query = useListAccountsQuery({
    q: search.trim() || undefined,
    role: role === 'all' ? undefined : role,
    cursor: cursors.at(-1),
  });

  const restart = () => setCursors([]);

  const columns: TableColumn<AccountOut>[] = [
    {
      id: 'account',
      header: t('columns.account'),
      primary: true,
      cell: (account) => (
        <>
          <span className="block">{account.displayName}</span>
          {account.handle ? (
            <span className="block text-xs font-normal text-muted">@{account.handle}</span>
          ) : null}
        </>
      ),
    },
    { id: 'email', header: t('columns.email'), cell: (account) => account.email },
    {
      id: 'role',
      header: t('columns.role'),
      cell: (account) => (
        <Badge tone={ROLE_TONES[account.role]}>{t(`common:roles.${account.role}`)}</Badge>
      ),
    },
    { id: 'state', header: t('columns.state'), cell: (account) => <State account={account} /> },
    {
      id: 'permissions',
      header: t('columns.permissions'),
      cell: (account) => <Permissions account={account} />,
    },
  ];

  return (
    <div className="space-y-4">
      <Card className="flex flex-wrap items-end gap-4">
        <SearchField
          label={t('search')}
          placeholder={t('search')}
          value={search}
          onChange={(event) => {
            setSearch(event.target.value);
            restart();
          }}
          className="min-w-56 flex-1"
        />
        <label className="text-sm font-medium">
          <span className="mb-1 block">{t('filter')}</span>
          <select
            value={role}
            onChange={(event) => {
              setRole(event.target.value as Role | 'all');
              restart();
            }}
            className="h-10 rounded-lg border border-line bg-surface px-3"
          >
            {ROLE_FILTERS.map((option) => (
              <option key={option} value={option}>
                {option === 'all' ? t('everyone') : t(`common:roles.${option}`)}
              </option>
            ))}
          </select>
        </label>
      </Card>

      {query.isLoading ? <Spinner label={t('common:loading')} /> : null}
      {query.isError ? <Alert tone="bad">{t('common:errors.loadFailed')}</Alert> : null}
      {query.data ? (
        <Table
          caption={t('table')}
          columns={columns}
          rows={query.data.items}
          rowKey={(account) => account.id}
          empty={t('nobody')}
        />
      ) : null}

      <Pager
        cursors={cursors}
        next={query.data?.nextCursor}
        onChange={setCursors}
        labels={{ previous: t('previous'), next: t('next') }}
      />
    </div>
  );
}

/** What stands in the way of the account, if anything does. */
function State({ account }: { account: AccountOut }) {
  const { t } = useTranslation('access');
  const marks = [
    account.emailVerified ? null : 'unverified',
    account.disabled ? 'disabled' : null,
    account.blocked ? 'blocked' : null,
  ].filter((mark) => mark !== null);
  if (marks.length === 0) return <span className="text-muted">{t('state.ok')}</span>;
  return (
    <span className="flex flex-wrap gap-1">
      {marks.map((mark) => (
        <Badge key={mark} tone={mark === 'blocked' ? 'bad' : 'warn'}>
          {t(`state.${mark}`)}
        </Badge>
      ))}
    </span>
  );
}

/** The permissions of an admin, to tick; for anybody else, why there are none to set. */
function Permissions({ account }: { account: AccountOut }) {
  const { t } = useTranslation('access');
  const [setPermissions, state] = useSetAccountPermissionsMutation();
  if (account.role === 'root') return <span className="text-muted">{t('rootNote')}</span>;
  if (account.role !== 'admin') return <span className="text-muted">{t('permissions.none')}</span>;

  return (
    <>
      <fieldset disabled={state.isLoading} className="space-y-1">
        <legend className="sr-only">
          {t('permissions.of', { name: account.displayName })}
        </legend>
        {PERMISSIONS.map((permission) => (
          <label key={permission} className="flex items-center gap-2">
            <input
              type="checkbox"
              checked={account.permissions.includes(permission)}
              onChange={(event) =>
                void setPermissions({
                  id: account.id,
                  permissions: toggled(account.permissions, permission, event.target.checked),
                })
              }
              className="size-4 accent-brand"
            />
            {t(`permissions.${permission.replaceAll('.', '_')}`)}
          </label>
        ))}
      </fieldset>
      {state.error ? (
        <Alert tone="bad" live className="mt-2">
          {t(`common:errors.${errorCode(state.error) ?? 'unknown'}`, {
            defaultValue: t('common:errors.unknown'),
          })}
        </Alert>
      ) : null}
    </>
  );
}
