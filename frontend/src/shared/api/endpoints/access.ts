/** The accounts of the installation and the permissions of its admins (root only). */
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
    // Shows the change at once in every list on screen and takes it back if the
    // server refuses; the lists are then read again, which settles filters and paging.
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
  useSetAccountPermissionsMutation,
} = accessApi;
