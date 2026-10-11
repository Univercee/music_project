import type { ThunkDispatch, UnknownAction } from '@reduxjs/toolkit';
import { useEffect, useState } from 'react';
import { useDispatch } from 'react-redux';

/**
 * Dispatch that also accepts thunks. The state type is left open on purpose:
 * lower layers must not import the store, which sits at the top of the app,
 * and each thunk states the slice of state it needs itself.
 */
// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type AppDispatch = ThunkDispatch<any, unknown, UnknownAction>;
export const useAppDispatch = useDispatch.withTypes<AppDispatch>();

/** Whether the browser currently reports a network connection. */
export function useOnline(): boolean {
  const [online, setOnline] = useState(() => navigator.onLine);
  useEffect(() => {
    const update = () => setOnline(navigator.onLine);
    window.addEventListener('online', update);
    window.addEventListener('offline', update);
    return () => {
      window.removeEventListener('online', update);
      window.removeEventListener('offline', update);
    };
  }, []);
  return online;
}

/**
 * True once `active` has stayed true for `ms` without a break. For notices about a
 * state that is normal when brief (a request in flight) and worth a word only when
 * it lasts: shown at once, they flash on every request.
 */
export function useHeld(active: boolean, ms: number): boolean {
  const [elapsed, setElapsed] = useState(false);
  useEffect(() => {
    if (!active) return;
    const timer = setTimeout(() => setElapsed(true), ms);
    return () => {
      clearTimeout(timer);
      setElapsed(false);
    };
  }, [active, ms]);
  return active && elapsed;
}
