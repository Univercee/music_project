import { createSlice, type PayloadAction } from '@reduxjs/toolkit';

import type { SessionOut, UserOut } from './types';

/**
 * The signed-in session. The access token lives only here, in memory: it is never
 * persisted, so a page script reading storage cannot steal it. The refresh token
 * is an httpOnly cookie the browser manages.
 */
export interface SessionState {
  /** `unknown` until the first refresh attempt on startup has finished. */
  status: 'unknown' | 'authenticated' | 'anonymous';
  accessToken: string | null;
  user: UserOut | null;
}

const initialState: SessionState = { status: 'unknown', accessToken: null, user: null };

const sessionSlice = createSlice({
  name: 'session',
  initialState,
  reducers: {
    sessionStarted(state, action: PayloadAction<SessionOut>) {
      state.status = 'authenticated';
      state.accessToken = action.payload.accessToken;
      state.user = action.payload.user;
    },
    sessionEnded(state) {
      state.status = 'anonymous';
      state.accessToken = null;
      state.user = null;
    },
    userUpdated(state, action: PayloadAction<UserOut>) {
      state.user = action.payload;
    },
  },
});

export const { sessionStarted, sessionEnded, userUpdated } = sessionSlice.actions;
export const sessionReducer = sessionSlice.reducer;

export interface WithSession {
  session: SessionState;
}

export const selectSessionStatus = (state: WithSession) => state.session.status;
export const selectAccessToken = (state: WithSession) => state.session.accessToken;
export const selectUser = (state: WithSession) => state.session.user;
/** Admins see the whole course unlocked and may edit it. The server enforces both. */
export const selectIsAdmin = (state: WithSession) => state.session.user?.role === 'admin';
