import type { ComponentType } from 'react';

import type { Answer, ItemResult, ResponseSpec, Stimulus } from '@/shared/api/types';

/**
 * Contract of a response widget: the control the learner answers with.
 *
 * It reports a complete answer through `onChange`, or null while the answer is
 * not ready to submit. With a revealed `result` it shows the graded answer and
 * the solution instead of accepting input.
 */
export interface ResponseProps<Spec extends ResponseSpec = ResponseSpec> {
  spec: Spec;
  /** The answer to start from: one saved earlier, if any. */
  initial: Answer | null;
  onChange: (answer: Answer | null) => void;
  disabled: boolean;
  /** Set once the answer has been graded and may be shown. */
  result: ItemResult | null;
}

export interface StimulusProps<Spec extends Stimulus = Stimulus> {
  spec: Spec;
  /** Position among the stimuli of the exercise. */
  index: number;
  /** No more interaction: the exercise has been answered. */
  disabled: boolean;
}

export type ResponseComponent<Kind extends ResponseSpec['kind']> = ComponentType<
  ResponseProps<Extract<ResponseSpec, { kind: Kind }>>
>;

export type StimulusComponent<Kind extends Stimulus['kind']> = ComponentType<
  StimulusProps<Extract<Stimulus, { kind: Kind }>>
>;

/** The graded part of a result, or null while it is still hidden. */
export function revealed(result: ItemResult | null): ItemResult | null {
  return result?.revealed ? result : null;
}
