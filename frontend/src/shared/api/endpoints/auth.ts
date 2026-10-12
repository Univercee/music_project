/** Accounts: registering, confirming the e-mail, signing in and out, one's own profile. */
import { createAsyncThunk } from '@reduxjs/toolkit';

import { baseApi, refreshSession, type RefreshOutcome } from '../baseApi';
import { sessionEnded, sessionStarted, userUpdated } from '../sessionSlice';
import type {
  HandleOut,
  LoginIn,
  RegisteredOut,
  RegisterIn,
  SessionOut,
  UserOut,
  UserPatch,
  VerificationOut,
  VerifiedOut,
  VerifyEmailIn,
} from '../types';

export const authApi = baseApi.injectEndpoints({
  endpoints: (build) => ({
    // Registering asks for no password and does not sign in: a link is mailed, and the
    // password is chosen on the page it leads to.
    register: build.mutation<RegisteredOut, RegisterIn>({
      query: (body) => ({ url: '/auth/register', method: 'POST', body }),
    }),
    // What the page that finishes a registration asks while it is filled in: whether
    // a typed handle can be had (or a free one for a name).
    checkHandle: build.query<HandleOut, { name?: string; handle?: string }>({
      query: (params) => ({ url: '/auth/handle', params }),
      keepUnusedDataFor: 0,
    }),
    // What a mailed link is for. Asking does not use the link up, so it is a query;
    // the token goes in the body to stay out of the server's access log.
    verification: build.query<VerificationOut, string>({
      query: (token) => ({ url: '/auth/verification', method: 'POST', body: { token } }),
      keepUnusedDataFor: 0,
    }),
    // Confirms the address. With a password (an account that has none yet) it also signs in.
    verifyEmail: build.mutation<VerifiedOut, VerifyEmailIn>({
      query: (body) => ({ url: '/auth/verify-email', method: 'POST', body }),
      async onQueryStarted(_, { dispatch, queryFulfilled }) {
        try {
          const { session } = (await queryFulfilled).data;
          if (session) dispatch(sessionStarted(session));
        } catch {
          // Shown by the page.
        }
      },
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
  useCheckHandleQuery,
  useRegisterMutation,
  useVerificationQuery,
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
