import { createContext, useContext } from 'react';

/**
 * Where an exercise keeps how often each of its stimuli has been played.
 *
 * An exercise view is created anew every time the learner comes back to the
 * exercise, so a count held inside it would start over and a limit on listens
 * would mean nothing. Whoever shows the exercise as part of something longer
 * lived (an attempt) provides a counter; without one a stimulus counts for
 * itself, which is enough for a standalone exercise.
 */
export interface PlayCounter {
  /** Plays used so far by the stimulus at this position in the exercise. */
  count(stimulus: number): number;
  /** Record one more play of that stimulus. */
  played(stimulus: number): void;
}

const PlayCounterContext = createContext<PlayCounter | null>(null);

export const PlayCounterProvider = PlayCounterContext.Provider;

/** The counter of the surrounding exercise, or null when nobody keeps one. */
export function usePlayCounter(): PlayCounter | null {
  return useContext(PlayCounterContext);
}
