/**
 * What the score editor does to a score, as plain functions: no drawing, no state.
 *
 * The editor works on a flat list of notes. Bar lines are not something an author
 * places: with a time signature the notes are dealt into measures as they fill them,
 * and a measure that comes out too long or too short is reported, not prevented, so
 * that a half-written line can be looked at and listened to.
 */
import type { AudioSpec, Duration, RhythmValue, Score } from '@/shared/api/types';

import { diatonicIndex, formatPitch, measureBeats, midiOf, parsePitch, valueBeats } from '../theory/pitch';

export interface EditorNote {
  /** Several keys make a chord; none, with `rest`, a rest. */
  keys: string[];
  dur: Duration;
  dots: number;
  rest: boolean;
}

export const DURATIONS: readonly Duration[] = ['w', 'h', 'q', '8', '16'];
export const MAX_CHORD_KEYS = 8;
const EPSILON = 1e-6;

/** The notes of a score in reading order, with every default spelled out. */
export function notesOf(score: Pick<Score, 'measures'>): EditorNote[] {
  return score.measures.flat().map((note) => ({
    keys: [...(note.keys ?? [])],
    dur: note.dur,
    dots: note.dots ?? 0,
    rest: note.rest ?? false,
  }));
}

export interface MeasureProblem {
  /** Counted from 1, as an author would. */
  measure: number;
  kind: 'long' | 'short';
  beats: number;
  expected: number;
}

export interface Measured {
  measures: EditorNote[][];
  problems: MeasureProblem[];
}

/**
 * Deal notes into measures. Without a time signature there is one measure of free
 * notes. With one, a measure ends as soon as it is full; a note that overshoots the
 * bar line stays in its measure, which is then reported as too long.
 */
export function measured(notes: readonly EditorNote[], time: string | null | undefined): Measured {
  if (!time) return { measures: [[...notes]], problems: [] };
  const expected = measureBeats(time);
  const measures: EditorNote[][] = [[]];
  const problems: MeasureProblem[] = [];
  let beats = 0;
  for (const note of notes) {
    measures.at(-1)!.push(note);
    beats += valueBeats(note);
    if (beats >= expected - EPSILON) {
      if (beats > expected + EPSILON) {
        problems.push({ measure: measures.length, kind: 'long', beats, expected });
      }
      measures.push([]);
      beats = 0;
    }
  }
  if (measures.length > 1 && measures.at(-1)!.length === 0) measures.pop();
  else if (beats > EPSILON) {
    problems.push({ measure: measures.length, kind: 'short', beats, expected });
  }
  return { measures, problems };
}

type Frame = Pick<Score, 'clef' | 'key' | 'time'>;

/** The score these notes make. Every note is written out in full, defaults included. */
export function toScore(frame: Frame, notes: readonly EditorNote[]): Score {
  return {
    clef: frame.clef,
    key: frame.key,
    time: frame.time ?? null,
    measures: measured(notes, frame.time).measures.map((measure) =>
      measure.map((note) => ({ ...note, keys: [...note.keys] })),
    ),
  };
}

export const insertNote = (notes: readonly EditorNote[], index: number, note: EditorNote) => [
  ...notes.slice(0, index),
  note,
  ...notes.slice(index),
];

export const removeNote = (notes: readonly EditorNote[], index: number) =>
  notes.filter((_, at) => at !== index);

export const replaceNote = (notes: readonly EditorNote[], index: number, note: EditorNote) =>
  notes.map((current, at) => (at === index ? note : current));

const byPitch = (a: string, b: string) => midiOf(a) - midiOf(b) || a.localeCompare(b);

/** A single sounding note at this pitch, keeping the note's length. */
export function withPitch(note: EditorNote, key: string): EditorNote {
  return { ...note, keys: [key], rest: false };
}

/** A rest of the note's length. */
export function asRest(note: EditorNote): EditorNote {
  return { ...note, keys: [], rest: true };
}

const samePlace = (a: string, b: string) => {
  const [first, second] = [parsePitch(a), parsePitch(b)];
  return first.letter === second.letter && first.octave === second.octave;
};

/**
 * Add a key to a chord, or take it out. A staff place holds one key: writing F sharp
 * where F natural stands replaces it, and writing the very same key again removes it.
 * The last key of a note is never removed: a note without keys would be a rest.
 */
export function toggleKey(note: EditorNote, key: string): EditorNote {
  if (note.rest || note.keys.length === 0) return withPitch(note, key);
  const there = note.keys.find((existing) => samePlace(existing, key));
  const others = note.keys.filter((existing) => existing !== there);
  if (there === key) return others.length > 0 ? { ...note, keys: others } : note;
  if (!there && note.keys.length >= MAX_CHORD_KEYS) return note;
  return { ...note, keys: [...others, key].sort(byPitch) };
}

/** Move every key of a note by staff steps, keeping each key's accidental. */
export function stepped(note: EditorNote, steps: number): EditorNote {
  if (note.rest) return note;
  const keys = note.keys.map((key) => {
    const pitch = parsePitch(key);
    const index = diatonicIndex(pitch) + steps;
    const octave = Math.floor(index / 7);
    if (octave < 0 || octave > 9) return key;
    return formatPitch({ letter: 'CDEFGAB'[((index % 7) + 7) % 7]!, alter: pitch.alter, octave });
  });
  return { ...note, keys };
}

/** Rests that, added to these beats, fill up to `total`: the fewest, longest first. */
export function restsFor(beats: number): EditorNote[] {
  const values: RhythmValue[] = [
    { dur: 'w', dots: 0, rest: true },
    { dur: 'h', dots: 1, rest: true },
    { dur: 'h', dots: 0, rest: true },
    { dur: 'q', dots: 1, rest: true },
    { dur: 'q', dots: 0, rest: true },
    { dur: '8', dots: 1, rest: true },
    { dur: '8', dots: 0, rest: true },
    { dur: '16', dots: 0, rest: true },
  ];
  const rests: EditorNote[] = [];
  let left = beats;
  for (const value of values) {
    while (valueBeats(value) <= left + EPSILON) {
      rests.push({ keys: [], dur: value.dur, dots: value.dots ?? 0, rest: true });
      left -= valueBeats(value);
    }
  }
  return rests;
}

/** The notes with the last measure filled up with rests, when it is short. */
export function filled(notes: readonly EditorNote[], time: string | null | undefined): EditorNote[] {
  const short = measured(notes, time).problems.find((problem) => problem.kind === 'short');
  return short ? [...notes, ...restsFor(short.expected - short.beats)] : [...notes];
}

/** The notes as sound: each starts where the one before it ends. */
export function audioOf(notes: readonly EditorNote[], tempo: number): AudioSpec {
  const events: AudioSpec['events'] = [];
  let at = 0;
  for (const note of notes) {
    const dur = valueBeats(note);
    if (!note.rest && note.keys.length > 0) events.push({ notes: [...note.keys], at, dur });
    at += dur;
  }
  return { tempo, timbre: 'piano', events, countInBeats: 0, beat: 1 };
}

// ------------------------------------------------------------------- rhythm cells

/** A rhythm cell as content writes it, "q-8.-8r", from its values. */
export function cellOf(values: readonly RhythmValue[]): string {
  return values
    .map((value) => `${value.dur}${(value.dots ?? 0) > 0 ? '.' : ''}${value.rest ? 'r' : ''}`)
    .join('-');
}

/** The values of a cell. Parts that are not values are skipped. */
export function valuesOf(cell: string): RhythmValue[] {
  return cell.split('-').flatMap((part) => {
    const match = /^(w|h|q|8|16)(\.?)(r?)$/.exec(part);
    return match
      ? [{ dur: match[1] as Duration, dots: match[2] ? 1 : 0, rest: match[3] === 'r' }]
      : [];
  });
}
