import { PlayButton } from '@/music/audio/PlayButton';
import type { Stimulus } from '@/shared/api/types';

import { usePlayCounter } from '../playCount';
import type { StimulusProps } from '../types';

type Spec = Extract<Stimulus, { kind: 'audio' }>;

/** Something to listen to. Once the exercise is answered it may be replayed freely. */
export function AudioStimulus({ spec, index, disabled }: StimulusProps<Spec>) {
  const counter = usePlayCounter();
  return (
    <PlayButton
      audio={spec.audio}
      maxPlays={disabled ? null : spec.maxPlays}
      plays={counter?.count(index)}
      onPlayed={counter ? () => counter.played(index) : undefined}
      size="lg"
      variant="primary"
    />
  );
}
