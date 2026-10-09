import { PlayButton } from '@/music/audio/PlayButton';
import type { Stimulus } from '@/shared/api/types';

import type { StimulusProps } from '../types';

type Spec = Extract<Stimulus, { kind: 'audio' }>;

/** Something to listen to. Once the exercise is answered it may be replayed freely. */
export function AudioStimulus({ spec, disabled }: StimulusProps<Spec>) {
  return (
    <PlayButton
      audio={spec.audio}
      maxPlays={disabled ? null : spec.maxPlays}
      size="lg"
      variant="primary"
    />
  );
}
