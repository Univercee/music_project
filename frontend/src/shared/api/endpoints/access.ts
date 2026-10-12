/** The accounts of the installation and the permissions of its admins (root only). */
import { baseApi } from '../baseApi';
import type {
  AccountOut,
  AccountPageOut,
  Permission,
  Role,
} from '../types';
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
      async onQueryStarted({ id, permissions }, { dispatch, getState, queryFulfilled }) {
        const patches = accessApi.util
          .selectInvalidatedBy(getState(), ['Accounts'])
          .filter((entry) => entry.endpointName === 'listAccounts')
          .map((entry) =>
            dispatch(
              accessApi.util.updateQueryData('listAccounts', entry.originalArgs, (page) => {
                const account = page.items.find((item) => item.id === id);
                if (account) account.permissions = permissions;
              }),
            ),
          );
        try {
          await queryFulfilled;
        } catch {
          for (const patch of patches) patch.undo();
        }
      },
    }),
  }),
});

export const {
  useListAccountsQuery,
  useSetAccountPermissionsMutation,
} = accessApi;
