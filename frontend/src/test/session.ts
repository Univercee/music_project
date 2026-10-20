/** An account that is signed in, for tests of what the application shows to whom. */
import { createStore } from '@/app/store';
import { sessionStarted } from '@/shared/api/sessionSlice';
import type { Permission, Role } from '@/shared/api/types';

/** A store of the application with a session of an account of this role. */
export function signedIn(role: Role, permissions: Permission[] = []) {
  const store = createStore(undefined);
  store.dispatch(
    sessionStarted({
      accessToken: 't',
      expiresIn: 900,
      user: {
        id: 'me',
        email: 'me@example.com',
        displayName: 'Me',
        handle: 'me',
        locale: 'en',
        role,
        permissions,
        settings: {},
        secondFactor: false,
        secondFactorRequired: false,
      },
    }),
  );
  return store;
}
