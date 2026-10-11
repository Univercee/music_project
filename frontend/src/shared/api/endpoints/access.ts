/** The role and the permissions of accounts (root only). */
import { baseApi } from '../baseApi';
import type {
  AccountOut,
  AccountPageOut,
  Permission,
  Role,
} from '../types';
interface AccountLifecycle {
  dispatch: (action: never) => unknown;
  getState: () => unknown;
  queryFulfilled: Promise<unknown>;
}

/** Apply a change to an account wherever it is listed, undoing it if the request fails. */
async function patchAccount(
  id: string,
  change: Partial<AccountOut>,
  { dispatch, getState, queryFulfilled }: AccountLifecycle,
): Promise<void> {
  const send = dispatch as (action: unknown) => { undo: () => void };
  const lists = accessApi.util.selectInvalidatedBy(getState() as never, ['Accounts']);
  const patches = lists
    .filter((entry) => entry.endpointName === 'listAccounts')
    .map((entry) =>
      send(
        accessApi.util.updateQueryData('listAccounts', entry.originalArgs as never, (page) => {
          const account = page.items.find((item) => item.id === id);
          if (account) Object.assign(account, change);
        }),
      ),
    );
  try {
    await queryFulfilled;
  } catch {
    for (const patch of patches) patch.undo();
  }
}

export const accessApi = baseApi.injectEndpoints({
  endpoints: (build) => ({
    listAccounts: build.query<
      AccountPageOut,
      { q?: string | undefined; role?: Role | undefined; cursor?: string | undefined }
    >({
      query: (params) => ({ url: '/access/users', params }),
      providesTags: ['Accounts'],
    }),
    // Both show the change at once in every list on screen and take it back if the
    // server refuses; the lists are then read again, which settles filters and paging.
    setAccountRole: build.mutation<AccountOut, { id: string; role: Exclude<Role, 'root'> }>({
      query: ({ id, role }) => ({ url: `/access/users/${id}/role`, method: 'PUT', body: { role } }),
      invalidatesTags: ['Accounts'],
      // Whoever stops being an admin loses the permissions with the role.
      onQueryStarted: ({ id, role }, lifecycle) =>
        patchAccount(id, { role, ...(role === 'admin' ? {} : { permissions: [] }) }, lifecycle),
    }),
    setAccountPermissions: build.mutation<AccountOut, { id: string; permissions: Permission[] }>({
      query: ({ id, permissions }) => ({
        url: `/access/users/${id}/permissions`,
        method: 'PUT',
        body: { permissions },
      }),
      invalidatesTags: ['Accounts'],
      onQueryStarted: ({ id, permissions }, lifecycle) => patchAccount(id, { permissions }, lifecycle),
    }),
  }),
});

export const {
  useListAccountsQuery,
  useSetAccountRoleMutation,
  useSetAccountPermissionsMutation,
} = accessApi;
