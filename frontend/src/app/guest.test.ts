import { describe, expect, it } from 'vitest';

import { createStore } from './store';
import { ensureSession } from '@/shared/api/endpoints';
import { selectIsGuest, selectRole, selectSignedIn, sessionEnded } from '@/shared/api/sessionSlice';
import { serve } from '@/test/server';
import { signedIn } from '@/test/session';

const GUEST = {
  accessToken: 'g',
  expiresIn: 900,
  user: { id: 'g1', email: 'g1@guest.invalid', displayName: 'Guest', handle: null, locale: 'ru', role: 'guest', permissions: [], settings: {} },
};

describe('doing something in a lesson without an account', () => {
  it('first makes a guest, once however many ask at the same moment', async () => {
    const calls = serve({ 'POST /auth/guest': GUEST });
    const store = createStore(undefined);
    store.dispatch(sessionEnded());

    await Promise.all([store.dispatch(ensureSession('ru')), store.dispatch(ensureSession('ru'))]);

    expect(calls.filter((call) => call.key === 'POST /auth/guest')).toEqual([
      { key: 'POST /auth/guest', body: { locale: 'ru' } },
    ]);
    const state = store.getState();
    expect(state.session.status).toBe('authenticated');
    // A guest has a session but no account: it is shown what a visitor is.
    expect(selectIsGuest(state)).toBe(true);
    expect(selectSignedIn(state)).toBe(false);
    expect(selectRole(state)).toBeUndefined();
  });

  it('asks nothing when there is a session already', async () => {
    const calls = serve({});
    const store = signedIn('student');
    await store.dispatch(ensureSession('en'));
    expect(calls).toEqual([]);
    expect(selectSignedIn(store.getState())).toBe(true);
  });
});
