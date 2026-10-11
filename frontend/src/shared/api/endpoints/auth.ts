/** Accounts: registering, confirming the e-mail, signing in and out, one's own profile. */
import { createAsyncThunk } from '@reduxjs/toolkit';

import { baseApi, refreshSession, type RefreshOutcome } from '../baseApi';
import { sessionEnded, sessionStarted, userUpdated } from '../sessionSlice';
import type {
  LoginIn,
  RegisteredOut,
  RegisterIn,
  SessionOut,
  UserOut,
  UserPatch,
} from '../types';

export const authApi = baseApi.injectEndpoints({
  endpoints: (build) => ({
    // Registering does not sign in: the account first confirms its e-mail.
    register: build.mutation<RegisteredOut, RegisterIn>({
      query: (body) => ({ url: '/auth/register', method: 'POST', body }),
    }),
    verifyEmail: build.mutation<void, string>({
      query: (token) => ({ url: '/auth/verify-email', method: 'POST', body: { token } }),
    }),
    resendVerification: build.mutation<void, string>({
      query: (email) => ({ url: '/auth/resend-verification', method: 'POST', body: { email } }),
    }),
    login: build.mutation<SessionOut, LoginIn>({
      query: (body) => ({ url: '/auth/login', method: 'POST', body }),
      async onQueryStarted(_, { dispatch, queryFulfilled }) {
        try {
          dispatch(sessionStarted((await queryFulfilled).data));
        } catch {
          // Shown by the form.
        }
      },
    }),
    logout: build.mutation<void, void>({
      query: () => ({ url: '/auth/logout', method: 'POST' }),
      async onQueryStarted(_, { dispatch, queryFulfilled }) {
        try {
          await queryFulfilled;
        } finally {
          // Sign out locally even if the server could not be reached.
          dispatch(sessionEnded());
          dispatch(baseApi.util.resetApiState());
        }
      },
    }),

    updateMe: build.mutation<UserOut, UserPatch>({
      query: (body) => ({ url: '/users/me', method: 'PATCH', body }),
      async onQueryStarted(_, { dispatch, queryFulfilled }) {
        try {
          dispatch(userUpdated((await queryFulfilled).data));
        } catch {
          // Preferences stay local; they sync on the next change.
        }
      },
    }),

    becomeTeacher: build.mutation<UserOut, void>({
      query: () => ({ url: '/users/me/teacher', method: 'POST' }),
      async onQueryStarted(_, { dispatch, queryFulfilled }) {
        try {
          dispatch(userUpdated((await queryFulfilled).data));
        } catch {
          // Shown where the button is.
        }
      },
    }),
  }),
});

export const {
  useRegisterMutation,
  useVerifyEmailMutation,
  useResendVerificationMutation,
  useBecomeTeacherMutation,
  useLoginMutation,
  useLogoutMutation,
  useUpdateMeMutation,
} = authApi;

/** On startup: turn the refresh cookie, if there is one, into a session. */
export const restoreSession = createAsyncThunk<RefreshOutcome>('session/restore', (_, thunkApi) =>
  refreshSession({ ...thunkApi, endpoint: 'restoreSession', type: 'mutation' }),
);
