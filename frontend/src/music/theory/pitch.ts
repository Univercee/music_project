/**
 * The little pitch and duration arithmetic the client needs to draw and play.
 * It never judges an answer: grading is the server's job. The cases in
 * pitch.test.ts mirror the backend's music core, to keep the two in agreement.
 */
import type { Duration } from '@/shared/api/types';

export interface Pitch {
  /** C, D, E, F, G, A or B. */
  letter: string;
  /** Semitones of alteration: -1 flat, 0 natural, 1 sharp. */
  alter: number;
  octave: number;
}

const LETTERS = 'CDEFGAB';
const SEMITONES: Record<string, number> = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };
const SHARP_NAMES = ['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'];
const PITCH_RE = /^([A-G])(##?|bb?)?(\d)$/;

export function parsePitch(text: string): Pitch {
  const match = PITCH_RE.exec(text);
  if (!match) throw new Error(`invalid pitch: ${text}`);
  const accidental = match[2] ?? '';
  const alter = accidental.startsWith('#') ? accidental.length : -accidental.length;
  return { letter: match[1]!, alter, octave: Number(match[3]) };
}

export function formatPitch({ letter, alter, octave }: Pitch): string {
  const accidental = alter >= 0 ? '#'.repeat(alter) : 'b'.repeat(-alter);
  return `${letter}${accidental}${octave}`;
}

export function midiOf(pitch: string | Pitch): number {
  const { letter, alter, octave } = typeof pitch === 'string' ? parsePitch(pitch) : pitch;
  return 12 * (octave + 1) + SEMITONES[letter]! + alter;
}

/** A pitch name for a MIDI number, spelled with sharps (what a piano key yields). */
export function pitchFromMidi(midi: number): string {
  const octave = Math.floor(midi / 12) - 1;
  return `${SHARP_NAMES[((midi % 12) + 12) % 12]}${octave}`;
}

/** Staff steps above C0, ignoring alteration: C4 is 28, D4 is 29. */
export function diatonicIndex({ letter, octave }: Pitch): number {
  return octave * 7 + LETTERS.indexOf(letter);
}

export function pitchFromDiatonic(index: number, alter = 0): Pitch {
  const step = ((index % 7) + 7) % 7;
  return { letter: LETTERS[step]!, alter, octave: Math.floor(index / 7) };
}

const DURATION_BEATS: Record<Duration, number> = { w: 4, h: 2, q: 1, '8': 0.5, '16': 0.25 };

/** Length in quarter notes; each dot adds half of the previous value. */
export function valueBeats(value: { dur: Duration; dots: number }): number {
  return DURATION_BEATS[value.dur] * (2 - 1 / 2 ** value.dots);
}

/** Length of one measure in quarter notes: "3/4" is 3, "6/8" is 3. */
export function measureBeats(time: string): number {
  const [count, unit] = time.split('/').map(Number);
  if (!count || !unit) throw new Error(`invalid time signature: ${time}`);
  return (count * 4) / unit;
}
