import { Notation } from '@/music/notation/Notation';
import type { Stimulus } from '@/shared/api/types';

import type { StimulusProps } from '../types';

type Spec = Extract<Stimulus, { kind: 'notation' }>;

/** Notes to read. Described to screen readers by position, never by name. */
export function NotationStimulus({ spec }: StimulusProps<Spec>) {
  return (
    <div className="rounded-xl border border-line bg-surface">
      <Notation score={spec.score} describe="positions" />
    </div>
  );
}
