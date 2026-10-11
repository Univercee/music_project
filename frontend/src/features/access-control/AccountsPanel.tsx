import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import {
  useListAccountsQuery,
  useSetAccountPermissionsMutation,
  useSetAccountRolesMutation,
} from '@/shared/api/endpoints';
import { errorCode } from '@/shared/api/errors';
import type { AccountOut, Permission, Role } from '@/shared/api/types';
import { Button } from '@/shared/ui/Button';
import { Alert, Card, Spinner, TextField } from '@/shared/ui/primitives';

/** Roles root can give and take. The root role itself belongs to one account for good. */
export const ASSIGNABLE_ROLES: Exclude<Role, 'root'>[] = ['student', 'teacher', 'admin'];
/** What an admin may be allowed to decide, beyond handing things over for moderation. */
export const PERMISSIONS: Permission[] = [
  'moderation.users.decide',
  'moderation.content.decide',
  'help.edit',
];

const ROLE_FILTERS: (Role | 'all')[] = ['all', 'student', 'teacher', 'admin'];

function toggled<T>(list: T[], value: T, on: boolean): T[] {
  return on ? [...new Set([...list, value])] : list.filter((item) => item !== value);
}

/**
 * The accounts of the installation, for the root account: who holds which role and
 * what each admin may decide. Every change is sent at once and takes effect on the
 * very next request of that account.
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

  return (
    <div className="space-y-4">
      <Card className="flex flex-wrap items-end gap-4">
        <TextField
          label={t('search')}
          type="search"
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
      {query.data?.items.length === 0 ? <Alert>{t('nobody')}</Alert> : null}

      <ul className="space-y-3">
        {query.data?.items.map((account) => <AccountRow key={account.id} account={account} />)}
      </ul>

      <div className="flex justify-between">
        <Button
          variant="secondary"
          disabled={cursors.length === 0}
          onClick={() => setCursors(cursors.slice(0, -1))}
        >
          {t('previous')}
        </Button>
        <Button
          variant="secondary"
          disabled={!query.data?.nextCursor}
          onClick={() => query.data?.nextCursor && setCursors([...cursors, query.data.nextCursor])}
        >
          {t('next')}
        </Button>
      </div>
    </div>
  );
}

function AccountRow({ account }: { account: AccountOut }) {
  const { t } = useTranslation('access');
  const [setRoles, rolesState] = useSetAccountRolesMutation();
  const [setPermissions, permissionsState] = useSetAccountPermissionsMutation();
  const isRoot = account.roles.includes('root');
  const isAdmin = account.roles.includes('admin');
  const busy = rolesState.isLoading || permissionsState.isLoading;
  const failure = rolesState.error ?? permissionsState.error;

  const changeRole = (role: Exclude<Role, 'root'>, on: boolean) => {
    const roles = toggled(
      account.roles.filter((held) => held !== 'root'),
      role,
      on,
    );
    void setRoles({ id: account.id, roles });
  };

  return (
    <li>
      <Card className="space-y-3">
        <div className="flex flex-wrap items-baseline justify-between gap-x-4">
          <h2 className="font-semibold">{account.displayName}</h2>
          <span className="text-sm text-muted">{account.email}</span>
        </div>
        <p className="flex flex-wrap gap-2 text-xs">
          {account.emailVerified ? null : <Badge>{t('state.unverified')}</Badge>}
          {account.disabled ? <Badge>{t('state.disabled')}</Badge> : null}
          {account.blocked ? <Badge>{t('state.blocked')}</Badge> : null}
        </p>

        {isRoot ? (
          <p className="text-sm text-muted">{t('rootNote')}</p>
        ) : (
          <>
            <fieldset disabled={busy} className="flex flex-wrap gap-x-5 gap-y-2">
              <legend className="mb-1 text-sm font-medium">{t('roles')}</legend>
              {ASSIGNABLE_ROLES.map((role) => {
                const held = account.roles.includes(role);
                // An account keeps at least one role.
                const last = held && account.roles.length === 1;
                return (
                  <label key={role} className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={held}
                      disabled={last}
                      onChange={(event) => changeRole(role, event.target.checked)}
                      className="size-4 accent-brand"
                    />
                    {t(`common:roles.${role}`)}
                  </label>
                );
              })}
            </fieldset>

            {isAdmin ? (
              <fieldset disabled={busy} className="space-y-2">
                <legend className="mb-1 text-sm font-medium">{t('permissions.title')}</legend>
                <p className="text-sm text-muted">{t('permissions.help')}</p>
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
            ) : null}
          </>
        )}

        {failure ? (
          <Alert tone="bad" live>
            {t(`common:errors.${errorCode(failure) ?? 'unknown'}`, {
              defaultValue: t('common:errors.unknown'),
            })}
          </Alert>
        ) : null}
      </Card>
    </li>
  );
}

function Badge({ children }: { children: string }) {
  return <span className="rounded-full bg-warn-soft px-2 py-0.5">{children}</span>;
}
