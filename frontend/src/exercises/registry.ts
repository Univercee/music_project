/**
 * The exercise registry. The server describes an exercise as stimuli plus a
 * response widget, and this file maps each kind to the component that draws it.
 *
 * Nothing else in the app knows a concrete exercise type. A new type built from
 * existing kinds needs no code here at all, only its default prompt in the
 * `exercises` locale files. A new kind is one component and one line below.
 */
import type { ResponseSpec, Stimulus } from '@/shared/api/types';

import { ChoiceResponse } from './responses/ChoiceResponse';
import { KeyboardResponse } from './responses/KeyboardResponse';
import { RhythmBuilderResponse } from './responses/RhythmBuilderResponse';
import { StaffResponse } from './responses/StaffResponse';
import { TapResponse } from './responses/TapResponse';
import { AudioStimulus } from './stimuli/AudioStimulus';
import { NotationStimulus } from './stimuli/NotationStimulus';
import type { ResponseComponent, StimulusComponent } from './types';

export const RESPONSES: { [Kind in ResponseSpec['kind']]: ResponseComponent<Kind> } = {
  choice: ChoiceResponse,
  staff: StaffResponse,
  keyboard: KeyboardResponse,
  tap: TapResponse,
  'rhythm-builder': RhythmBuilderResponse,
};

export const STIMULI: { [Kind in Stimulus['kind']]: StimulusComponent<Kind> } = {
  notation: NotationStimulus,
  audio: AudioStimulus,
};
