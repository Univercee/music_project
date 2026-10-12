import { useState } from 'react';

import { useCheckHandleQuery } from '@/shared/api/endpoints';
import { useDebounced } from '@/shared/lib/useDebounced';

/** How long typing has to pause before the server is asked. */
const PAUSE_MS = 300;

export type HandleStatus =
  /** Nothing to show yet: no name was typed, or the server has not answered. */
  | 'empty'
  /** Made from the display name, and free. */
  | 'suggested'
  | 'checking'
  | 'available'
  | 'taken'
  | 'reserved'
  | 'invalid';

export interface HandleState {
  /** What the field shows: what was typed, or the suggestion while nothing was. */
  value: string;
  status: HandleStatus;
  /** Whether registering with it can go ahead. */
  ok: boolean;
  /** What to send: undefined leaves the choice to the server. */
  chosen: string | undefined;
  type: (value: string) => void;
}

/**
 * The handle of an account being registered: what the addresses of everything it
 * publishes will start with.
 *
 * It follows the display name (the server makes a free one from it) until the
 * person types in the field, which is then theirs: what they type is checked as
 * they type, and an emptied field stays empty, to be typed into, in which case the
 * server chooses when the form is sent. It cannot be changed after registering, so
 * the form shows what it will be before anything is sent.
 */
export function useHandle(displayName: string): HandleState {
  const [typed, setTyped] = useState<string | null>(null);
  const name = useDebounced(displayName.trim(), PAUSE_MS);
  const own = useDebounced(typed ?? '', PAUSE_MS);
  const suggestion = useCheckHandleQuery({ name }, { skip: typed !== null || name === '' });
  const check = useCheckHandleQuery({ handle: own }, { skip: typed === null || own === '' });

  const type = (value: string) => setTyped(value.toLowerCase());

  if (typed === null) {
    const suggested = name !== '' && !suggestion.isFetching ? suggestion.data?.handle : undefined;
    return {
      value: suggested ?? '',
      status: suggested ? 'suggested' : 'empty',
      // With no suggestion (no name yet, or no answer) the server will choose.
      ok: true,
      chosen: suggested,
      type,
    };
  }
  if (typed === '') return { value: '', status: 'empty', ok: true, chosen: undefined, type };
  const answer = own === typed && !check.isFetching ? check.data : undefined;
  const status: HandleStatus = !answer
    ? 'checking'
    : answer.available
      ? 'available'
      : (answer.reason ?? 'invalid');
  return {
    value: typed,
    status,
    ok: status === 'available',
    chosen: status === 'available' ? answer?.handle : undefined,
    type,
  };
}
