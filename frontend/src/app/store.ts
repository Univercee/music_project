import { combineReducers, configureStore } from '@reduxjs/toolkit';

import { flushWhenOnline, outboxListener } from '@/features/outbox/outboxMiddleware';
import {
  isOutboxState,
  outboxReducer,
  persistableOutbox,
  type OutboxState,
} from '@/features/outbox/outboxSlice';
import {
  initialSettings,
  isSettingsState,
  settingsReducer,
  type SettingsState,
} from '@/features/settings/settingsSlice';
import { baseApi } from '@/shared/api/baseApi';
import { rememberSession } from '@/shared/api/sessionHint';
import { sessionReducer } from '@/shared/api/sessionSlice';
import { createPersistence } from '@/shared/lib/persistence';

const rootReducer = combineReducers({
  [baseApi.reducerPath]: baseApi.reducer,
  session: sessionReducer,
  settings: settingsReducer,
  outbox: outboxReducer,
});

export type RootState = ReturnType<typeof rootReducer>;

/**
 * What survives a reload: device preferences and unsent work. Server data is
 * refetched and the access token is deliberately never stored.
 */
interface Persisted {
  settings: SettingsState;
  outbox: OutboxState;
}

const persistence = createPersistence<Persisted>({
  key: 'fml:state',
  // Bump when the shape of `Persisted` changes, and add a migration for old data.
  version: 1,
  migrations: {},
  validate: (state): state is Persisted =>
    typeof state === 'object' &&
    state !== null &&
    isSettingsState((state as Persisted).settings) &&
    isOutboxState((state as Persisted).outbox),
});

export function createStore(preloaded: Partial<Persisted> | undefined = persistence.load()) {
  const store = configureStore({
    reducer: rootReducer,
    preloadedState: preloaded
      ? {
          settings: { ...initialSettings, ...preloaded.settings },
          outbox: preloaded.outbox ?? { items: [], failures: {} },
        }
      : undefined,
    middleware: (getDefault) =>
      getDefault().prepend(outboxListener.middleware).concat(baseApi.middleware),
  });
  return store;
}

export type AppStore = ReturnType<typeof createStore>;

/** Wire the store to the browser: persistence and network recovery. Returns a cleanup. */
export function connectStore(store: AppStore): () => void {
  const detach = persistence.attach(
    store,
    (state: RootState): Persisted => ({
      settings: state.settings,
      outbox: persistableOutbox(state.outbox),
    }),
  );
  const stopListening = flushWhenOnline(store.dispatch);
  // Note on this device whether a session exists, so the next start knows whether to restore one.
  let status = store.getState().session.status;
  const unsubscribe = store.subscribe(() => {
    const next = store.getState().session.status;
    if (next === status) return;
    status = next;
    if (next !== 'unknown') rememberSession(next === 'authenticated');
  });
  return () => {
    detach();
    stopListening();
    unsubscribe();
  };
}
