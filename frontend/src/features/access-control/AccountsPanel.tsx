import { useState, type FormEvent } from 'react';
import { useTranslation } from 'react-i18next';
import { useSelector } from 'react-redux';

import {
  useCreateAccountMutation,
  useDeleteAccountMutation,
  useForceNewPasswordMutation,
  useListAccountsQuery,
  useSetAccountDisabledMutation,
  useSetAccountPermissionsMutation,
  useSetAccountRoleMutation,
} from '@/shared/api/endpoints';
import { selectUser } from '@/shared/api/sessionSlice';
import type { AccountOut, AssignableRole, Permission, Role } from '@/shared/api/types';
import { useContentLocale } from '@/shared/lib/locale';
import { ApiError } from '@/shared/ui/ApiError';
import { Button } from '@/shared/ui/Button';
import { useConfirm } from '@/shared/ui/confirm';
import { Pager } from '@/shared/ui/Pager';
import {
  Alert,
  Badge,
  Card,
  Checkbox,
  SearchField,
  Select,
  Spinner,
  Table,
  TextField,
  type TableColumn,
} from '@/shared/ui/primitives';

import { useConfirmation } from './confirmation';

/**
 * What an account may be given beyond its role, and for which roles: as the server
 * has it (app/auth/permissions.py). `accounts.manage` only root gives.
 */
export const PERMISSIONS_OF: Partial<Record<Role, Permission[]>> = {
  admin: ['moderation.users.decide', 'moderation.content.decide', 'help.edit', 'seo.manage', 'accounts.manage'],
  developer: ['tools.database', 'accounts.manage'],
};
export const ROOT_GIVES: Permission[] = ['accounts.manage'];
const ASSIGNABLE: AssignableRole[] = ['student', 'teacher', 'admin', 'developer'];
// Removed rather than switched off: they own nothing of the product.
const REMOVABLE: Role[] = ['admin', 'developer'];

const ROLE_FILTERS: (Role | 'all')[] = ['all', 'student', 'teacher', 'admin', 'developer'];
const ROLE_TONES = {
  student: 'neutral',
  teacher: 'ok',
  admin: 'warn',
  developer: 'info',
  root: 'bad',
  // The server lists no guests here; the type of a role names them all the same.
  guest: 'neutral',
} as const;

function toggled<T>(list: T[], value: T, on: boolean): T[] {
  return on ? [...new Set([...list, value])] : list.filter((item) => item !== value);
}

/**
 * The accounts of the installation, for root and those it gave `accounts.manage`: who
 * there is, with which role and which permissions, and what to do about each. Every
 * change is confirmed with the password (and the code of the second factor) first,
 * then written to the journal below and told to the account's owner. Root's account,
 * one's own and (unless root looks) other managers' are shown, not changed.
 */
export function AccountsPanel() {
  const { t } = useTranslation('access');
  const viewer = useSelector(selectUser);
  const [search, setSearch] = useState('');
  const [role, setRole] = useState<Role | 'all'>('all');
  // Pages already passed: each entry is the cursor that opens the page after it.
  const [cursors, setCursors] = useState<string[]>([]);
  const query = useListAccountsQuery({
    q: search.trim() || undefined,
    role: role === 'all' ? undefined : role,
    cursor: cursors.at(-1),
  });
  const [confirmed, confirmation] = useConfirmation();

  const restart = () => setCursors([]);
  const isRoot = viewer?.role === 'root';
  const manageable = (account: AccountOut) =>
    account.role !== 'root' &&
    account.id !== viewer?.id &&
    (isRoot || !account.permissions.includes('accounts.manage'));

  const columns: TableColumn<AccountOut>[] = [
    {
      id: 'account',
      header: t('columns.account'),
      primary: true,
      cell: (account) => (
        <>
          <span className="block">{account.displayName}</span>
          <span className="block text-xs font-normal text-muted">{account.email}</span>
        </>
      ),
    },
    {
      id: 'role',
      header: t('columns.role'),
      cell: (account) =>
        manageable(account) ? (
          <RoleChoice account={account} confirmed={confirmed} />
        ) : (
          <Badge tone={ROLE_TONES[account.role]}>{t(`common:roles.${account.role}`)}</Badge>
        ),
    },
    { id: 'state', header: t('columns.state'), cell: (account) => <State account={account} /> },
    {
      id: 'permissions',
      header: t('columns.permissions'),
      cell: (account) => (
        <Permissions
          account={account}
          editable={manageable(account)}
          givesAll={isRoot}
          confirmed={confirmed}
        />
      ),
    },
    {
      id: 'actions',
      header: t('columns.actions'),
      cell: (account) =>
        manageable(account) ? <Actions account={account} confirmed={confirmed} /> : null,
    },
  ];

  return (
    <div className="space-y-4">
      <CreateAccount confirmed={confirmed} />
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
        <div className="text-sm font-medium">
          <span aria-hidden className="mb-1 block">
            {t('filter')}
          </span>
          <Select<Role | 'all'>
            label={t('filter')}
            value={role}
            options={ROLE_FILTERS.map((option) => ({
              value: option,
              label: option === 'all' ? t('everyone') : t(`common:roles.${option}`),
            }))}
            onChange={(next) => {
              setRole(next);
              restart();
            }}
          />
        </div>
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
      {confirmation}
    </div>
  );
}

type Confirmer = ReturnType<typeof useConfirmation>[0];

/** A new account: its owner is mailed the link where they choose the password. */
function CreateAccount({ confirmed }: { confirmed: Confirmer }) {
  const { t } = useTranslation('access');
  const locale = useContentLocale();
  const [create, state] = useCreateAccountMutation();
  const [email, setEmail] = useState('');
  const [displayName, setDisplayName] = useState('');
  const [role, setRole] = useState<AssignableRole>('admin');

  const submit = (event: FormEvent) => {
    event.preventDefault();
    confirmed(async (token) => {
      await create({ email, displayName: displayName.trim(), role, locale, confirmed: token }).unwrap();
      setEmail('');
      setDisplayName('');
    });
  };

  return (
    <Card>
      <h2 className="mb-3 text-lg font-semibold">{t('create.title')}</h2>
      <form className="flex flex-wrap items-end gap-4" onSubmit={submit}>
        <TextField
          label={t('create.email')}
          type="email"
          value={email}
          onChange={(event) => setEmail(event.target.value)}
          required
          className="min-w-56 flex-1"
        />
        <TextField
          label={t('create.name')}
          value={displayName}
          onChange={(event) => setDisplayName(event.target.value)}
          maxLength={80}
          required
          className="min-w-40 flex-1"
        />
        <div className="text-sm font-medium">
          <span aria-hidden className="mb-1 block">
            {t('columns.role')}
          </span>
          <Select<AssignableRole>
            label={t('columns.role')}
            value={role}
            options={ASSIGNABLE.map((option) => ({ value: option, label: t(`common:roles.${option}`) }))}
            onChange={setRole}
          />
        </div>
        <Button type="submit" disabled={state.isLoading}>
          {t('create.submit')}
        </Button>
      </form>
      <p className="mt-2 text-sm text-muted">{t('create.help')}</p>
      {state.isSuccess ? (
        <Alert tone="ok" live className="mt-2">
          {t('create.done', { email: state.data.email })}
        </Alert>
      ) : null}
      <ApiError error={state.error} className="mt-2" />
    </Card>
  );
}

function RoleChoice({ account, confirmed }: { account: AccountOut; confirmed: Confirmer }) {
  const { t } = useTranslation('access');
  const [setRole, state] = useSetAccountRoleMutation();
  if (account.role === 'guest' || account.role === 'root') return null;
  return (
    <>
      <Select<AssignableRole>
        label={t('roleOf', { name: account.displayName })}
        compact
        value={account.role}
        options={ASSIGNABLE.map((option) => ({ value: option, label: t(`common:roles.${option}`) }))}
        onChange={(role) =>
          confirmed((token) => setRole({ id: account.id, role, confirmed: token }).unwrap())
        }
      />
      <ApiError error={state.error} className="mt-2" />
    </>
  );
}

/** What stands in the way of the account, if anything does, and whether it has a second factor. */
function State({ account }: { account: AccountOut }) {
  const { t } = useTranslation('access');
  const marks = [
    account.emailVerified ? null : 'unverified',
    account.disabled ? 'disabled' : null,
    account.blocked ? 'blocked' : null,
  ].filter((mark) => mark !== null);
  return (
    <span className="flex flex-wrap gap-1">
      {marks.length === 0 ? <span className="text-muted">{t('state.ok')}</span> : null}
      {marks.map((mark) => (
        <Badge key={mark} tone={mark === 'blocked' ? 'bad' : 'warn'}>
          {t(`state.${mark}`)}
        </Badge>
      ))}
      {account.secondFactor ? <Badge tone="ok">{t('state.secondFactor')}</Badge> : null}
    </span>
  );
}

/** The permissions the account's role can hold, to tick; for anybody else, why there are none. */
function Permissions({
  account,
  editable,
  givesAll,
  confirmed,
}: {
  account: AccountOut;
  editable: boolean;
  givesAll: boolean;
  confirmed: Confirmer;
}) {
  const { t } = useTranslation('access');
  const [setPermissions, state] = useSetAccountPermissionsMutation();
  if (account.role === 'root') return <span className="text-muted">{t('rootNote')}</span>;
  const possible = PERMISSIONS_OF[account.role] ?? [];
  if (possible.length === 0) return <span className="text-muted">{t('permissions.none')}</span>;

  return (
    <>
      <fieldset disabled={state.isLoading || !editable} className="space-y-1">
        <legend className="sr-only">{t('permissions.of', { name: account.displayName })}</legend>
        {possible.map((permission) => (
          <Checkbox
            key={permission}
            checked={account.permissions.includes(permission)}
            disabled={!givesAll && ROOT_GIVES.includes(permission)}
            onChange={(event) => {
              const permissions = toggled(account.permissions, permission, event.target.checked);
              confirmed((token) =>
                setPermissions({ id: account.id, permissions, confirmed: token }).unwrap(),
              );
            }}
            label={t(`permissions.${permission.replaceAll('.', '_')}`)}
          />
        ))}
      </fieldset>
      <ApiError error={state.error} className="mt-2" />
    </>
  );
}

/** Switch off and on, a new password, removal: each asked about first if it is hard to undo. */
function Actions({ account, confirmed }: { account: AccountOut; confirmed: Confirmer }) {
  const { t } = useTranslation('access');
  const [ask, question] = useConfirm();
  const [setDisabled, disabling] = useSetAccountDisabledMutation();
  const [forceNewPassword, resetting] = useForceNewPasswordMutation();
  const [remove, removing] = useDeleteAccountMutation();
  const error = disabling.error ?? resetting.error ?? removing.error;

  return (
    <div className="flex flex-wrap gap-2">
      <Button
        size="sm"
        variant="secondary"
        disabled={disabling.isLoading}
        onClick={() =>
          confirmed((token) =>
            setDisabled({ id: account.id, disabled: !account.disabled, confirmed: token }).unwrap(),
          )
        }
      >
        {t(account.disabled ? 'actions.enable' : 'actions.disable')}
      </Button>
      {account.emailVerified ? (
        <Button
          size="sm"
          variant="secondary"
          disabled={resetting.isLoading}
          onClick={() =>
            ask({
              title: t('actions.resetQuestion', { name: account.displayName }),
              text: t('actions.resetText'),
              confirmLabel: t('actions.reset'),
              onConfirm: () =>
                confirmed((token) => forceNewPassword({ id: account.id, confirmed: token }).unwrap()),
            })
          }
        >
          {t('actions.reset')}
        </Button>
      ) : null}
      {REMOVABLE.includes(account.role) ? (
        <Button
          size="sm"
          variant="secondary"
          disabled={removing.isLoading}
          onClick={() =>
            ask({
              title: t('actions.deleteQuestion', { name: account.displayName }),
              text: t('actions.deleteText'),
              confirmLabel: t('actions.delete'),
              destructive: true,
              onConfirm: () => confirmed((token) => remove({ id: account.id, confirmed: token }).unwrap()),
            })
          }
        >
          {t('actions.delete')}
        </Button>
      ) : null}
      <ApiError error={error} className="w-full" />
      {question}
    </div>
  );
}
