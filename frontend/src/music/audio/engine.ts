/**
 * The audio port. Components make sound only through this interface; the Tone.js
 * adapter (toneEngine.ts) is the one place that knows the audio library.
 *
 * All times are seconds on the audio clock, the only clock precise enough for
 * rhythm. `setTimeout` and `Date.now()` drift by tens of milliseconds.
 */
import type { AudioSpec } from '@/shared/api/types';

export interface Playback {
  /** Audio-clock time of the first event, after any count-in. */
  startTime: number;
  /** Audio-clock time at which the last event has finished. */
  endTime: number;
  /** Resolves when playback has finished or was stopped. */
  done: Promise<void>;
  stop(): void;
}

export interface PlayOptions {
  /** Keep the metronome clicking through the fragment, not only during the count-in. */
  metronome?: boolean;
  /** Length in quarter notes to click through when `metronome` is set. */
  totalBeats?: number;
}

export interface AudioEngine {
  play(spec: AudioSpec, options?: PlayOptions): Playback;
  /** Sound notes at once, e.g. when a piano key is pressed. */
  playNotes(pitches: string[], seconds?: number): void;
  /** Current time on the audio clock. */
  now(): number;
  /**
   * The audio-clock moment that was audible when a DOM event happened. Output
   * latency is already accounted for, so a tap in time with what the learner
   * hears maps onto the scheduled time of that sound.
   */
  heardAt(event: { timeStamp: number }): number;
  /** 0..1. */
  setVolume(volume: number): void;
  stopAll(): void;
}

/** Seconds per quarter note at a tempo given in quarter notes per minute. */
export function quarterSeconds(tempo: number): number {
  return 60 / tempo;
}

/** Length of a fragment in quarter notes. */
export function specBeats(spec: AudioSpec): number {
  return spec.events.reduce((end, event) => Math.max(end, event.at + event.dur), 0);
}
