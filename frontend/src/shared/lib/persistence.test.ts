import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { createPersistence } from './persistence';

interface Prefs {
  volume: number;
  naming: string;
}

const isPrefs = (state: unknown): state is Prefs =>
  typeof state === 'object' && state !== null && typeof (state as Prefs).volume === 'number';

describe('persistence', () => {
  beforeEach(() => vi.useFakeTimers());
  afterEach(() => vi.useRealTimers());

  it('returns nothing when nothing was saved', () => {
    expect(createPersistence<Prefs>({ key: 'k', version: 1 }).load()).toBeUndefined();
  });

  it('round-trips state', () => {
    const persistence = createPersistence<Prefs>({ key: 'k', version: 1 });
    persistence.save({ volume: 0.5, naming: 'letters' });
    expect(persistence.load()).toEqual({ volume: 0.5, naming: 'letters' });
  });

  it('upgrades old data through every migration in order', () => {
    localStorage.setItem('k', JSON.stringify({ version: 1, state: { loudness: 50 } }));
    const persistence = createPersistence<Prefs>({
      key: 'k',
      version: 3,
      migrations: {
        2: ({ loudness, ...rest }) => ({ ...rest, volume: (loudness as number) / 100 }),
        3: (state) => ({ ...state, naming: 'auto' }),
      },
      validate: isPrefs,
    });
    expect(persistence.load()).toEqual({ volume: 0.5, naming: 'auto' });
  });

  it.each([
    ['corrupt JSON', '{not json'],
    ['a foreign shape', JSON.stringify({ hello: 'world' })],
    ['a newer version than the app knows', JSON.stringify({ version: 9, state: { volume: 1 } })],
    ['a version with no migration path', JSON.stringify({ version: 0, state: { volume: 1 } })],
    ['state that fails validation', JSON.stringify({ version: 1, state: { volume: 'loud' } })],
  ])('discards %s instead of crashing', (_, raw) => {
    localStorage.setItem('k', raw);
    const persistence = createPersistence<Prefs>({ key: 'k', version: 1, validate: isPrefs });
    expect(persistence.load()).toBeUndefined();
  });

  it('survives storage that throws', () => {
    const storage = {
      getItem: () => {
        throw new Error('blocked');
      },
      setItem: () => {
        throw new Error('quota');
      },
      removeItem: () => undefined,
    };
    const persistence = createPersistence<Prefs>({ key: 'k', version: 1, storage });
    expect(persistence.load()).toBeUndefined();
    expect(() => persistence.save({ volume: 1, naming: 'x' })).not.toThrow();
  });

  it('saves changes of the selected slice, throttled', () => {
    let state = { prefs: { volume: 1, naming: 'a' }, other: 0 };
    const listeners = new Set<() => void>();
    const store = {
      getState: () => state,
      subscribe: (listener: () => void) => {
        listeners.add(listener);
        return () => listeners.delete(listener);
      },
    };
    const set = (next: typeof state) => {
      state = next;
      listeners.forEach((listener) => listener());
    };
    const persistence = createPersistence<{ prefs: Prefs }>({ key: 'k', version: 1 });
    const detach = persistence.attach(store, (s: typeof state) => ({ prefs: s.prefs }));

    set({ ...state, other: 1 }); // unrelated change
    vi.advanceTimersByTime(1000);
    expect(localStorage.getItem('k')).toBeNull();

    set({ ...state, prefs: { volume: 0.2, naming: 'a' } });
    set({ ...state, prefs: { volume: 0.3, naming: 'a' } });
    expect(localStorage.getItem('k')).toBeNull(); // still within the throttle window
    vi.advanceTimersByTime(500);
    expect(persistence.load()).toEqual({ prefs: { volume: 0.3, naming: 'a' } });

    // A change made just before the tab closes is not lost.
    set({ ...state, prefs: { volume: 0.9, naming: 'a' } });
    detach();
    expect(persistence.load()).toEqual({ prefs: { volume: 0.9, naming: 'a' } });
  });
});
