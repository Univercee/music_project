import { describe, expect, it } from 'vitest';

import type { Score } from '@/shared/api/types';

import { keyAlterations, KEY_SIGNATURES, signatureOf } from '../theory/keys';
import { valueBeats } from '../theory/pitch';
import {
  asRest,
  audioOf,
  cellOf,
  DURATIONS,
  filled,
  insertNote,
  measured,
  notesOf,
  removeNote,
  replaceNote,
  restsFor,
  stepped,
  toggleKey,
  toScore,
  valuesOf,
  withPitch,
  type EditorNote,
} from './scoreModel';

const note = (key: string, dur: EditorNote['dur'] = 'q', dots = 0): EditorNote => ({
  keys: [key],
  dur,
  dots,
  rest: false,
});
const rest = (dur: EditorNote['dur'] = 'q', dots = 0): EditorNote => ({
  keys: [],
  dur,
  dots,
  rest: true,
});
const beats = (notes: readonly EditorNote[]) =>
  notes.reduce((sum, item) => sum + valueBeats(item), 0);

describe('reading a score', () => {
  it('flattens its measures and spells out what content leaves to defaults', () => {
    const score = {
      measures: [[{ keys: ['C4'], dur: 'q' }, { dur: 'q', rest: true }], [{ keys: ['E4', 'G4'], dur: 'h', dots: 1 }]],
    } as unknown as Score;
    expect(notesOf(score)).toEqual([
      note('C4'),
      rest(),
      { keys: ['E4', 'G4'], dur: 'h', dots: 1, rest: false },
    ]);
  });

  it('copies: changing the notes leaves the score alone', () => {
    const score = toScore({ clef: 'treble', key: 'C', time: null }, [note('C4')]);
    notesOf(score)[0]!.keys.push('E4');
    expect(score.measures[0]![0]!.keys).toEqual(['C4']);
  });
});

describe('measures', () => {
  it('are one free measure when there is no time signature', () => {
    const notes = [note('C4', 'w'), note('D4', '16'), rest('h')];
    expect(measured(notes, null)).toEqual({ measures: [notes], problems: [] });
    expect(measured([], undefined)).toEqual({ measures: [[]], problems: [] });
  });

  it('end where they are full', () => {
    const notes = [note('C4'), note('D4'), note('E4'), note('F4', 'h'), note('G4')];
    const { measures, problems } = measured(notes, '3/4');
    expect(measures.map((measure) => measure.length)).toEqual([3, 2]);
    expect(problems).toEqual([]);
  });

  it('count dots and compound time', () => {
    const six = [note('C4', 'q', 1), note('D4', '8'), note('E4', '8'), note('F4', '8')];
    expect(measured(six, '6/8').problems).toEqual([]);
    expect(measured([note('C4', 'h', 1), note('D4')], '4/4').measures).toHaveLength(1);
  });

  it('report a measure a note runs over, and go on after it', () => {
    const notes = [note('C4', 'h'), note('D4', 'h', 1), note('E4', 'w')];
    const { measures, problems } = measured(notes, '4/4');
    expect(measures.map((measure) => measure.length)).toEqual([2, 1]);
    expect(problems).toEqual([{ measure: 1, kind: 'long', beats: 5, expected: 4 }]);
  });

  it('report the last measure when it is not full yet', () => {
    const { measures, problems } = measured([note('C4', 'w'), note('D4')], '4/4');
    expect(measures).toHaveLength(2);
    expect(problems).toEqual([{ measure: 2, kind: 'short', beats: 1, expected: 4 }]);
  });

  it('are at least one, even with nothing written', () => {
    expect(measured([], '4/4')).toEqual({ measures: [[]], problems: [] });
    expect(toScore({ clef: 'bass', key: 'F', time: '2/4' }, [])).toEqual({
      clef: 'bass',
      key: 'F',
      time: '2/4',
      measures: [[]],
    });
  });

  it('make the score the notes are written into', () => {
    const score = toScore({ clef: 'treble', key: 'G', time: '2/4' }, [
      note('G4'),
      note('A4'),
      note('B4', 'h'),
    ]);
    expect(score.measures).toEqual([[note('G4'), note('A4')], [note('B4', 'h')]]);
    expect(notesOf(score)).toHaveLength(3);
    expect(toScore({ clef: 'treble', key: 'C' } as Score, []).time).toBeNull();
  });
});

describe('filling up with rests', () => {
  it('uses the fewest rests, the longest first', () => {
    expect(restsFor(3)).toEqual([rest('h', 1)]);
    expect(restsFor(2.75)).toEqual([rest('h'), rest('8', 1)]);
    expect(restsFor(0.25)).toEqual([rest('16')]);
    expect(restsFor(0)).toEqual([]);
    for (const amount of [0.25, 0.5, 0.75, 1, 1.25, 1.75, 2.5, 3.5, 3.75, 4]) {
      expect(beats(restsFor(amount))).toBeCloseTo(amount);
    }
  });

  it('completes a short last measure and touches nothing else', () => {
    const notes = [note('C4', 'w'), note('D4'), note('E4', '8')];
    const done = filled(notes, '4/4');
    expect(done.slice(0, 3)).toEqual(notes);
    expect(done.slice(3)).toEqual([rest('h'), rest('8')]);
    expect(measured(done, '4/4').problems).toEqual([]);
    // Full, free or empty: nothing to add.
    expect(filled([note('C4', 'w')], '4/4')).toEqual([note('C4', 'w')]);
    expect(filled([note('C4')], null)).toEqual([note('C4')]);
    expect(filled([], '3/4')).toEqual([]);
  });
});

describe('editing the list', () => {
  const notes = [note('C4'), note('D4'), note('E4')];

  it('inserts, replaces and removes by place, without changing the original', () => {
    expect(insertNote(notes, 1, rest()).map((item) => item.keys[0] ?? '-')).toEqual([
      'C4',
      '-',
      'D4',
      'E4',
    ]);
    expect(insertNote(notes, 3, note('F4'))).toHaveLength(4);
    expect(replaceNote(notes, 2, note('G4'))[2]).toEqual(note('G4'));
    expect(removeNote(notes, 0)).toEqual([note('D4'), note('E4')]);
    expect(notes).toEqual([note('C4'), note('D4'), note('E4')]);
  });
});

describe('the pitch of a note', () => {
  it('is replaced, and a rest given one sounds', () => {
    expect(withPitch(note('C4', 'h', 1), 'A4')).toEqual(note('A4', 'h', 1));
    expect(withPitch(rest('8'), 'F#4')).toEqual(note('F#4', '8'));
    expect(asRest({ keys: ['C4', 'E4'], dur: 'h', dots: 0, rest: false })).toEqual(rest('h'));
  });

  it('moves by staff steps, keeping its accidental, across octaves', () => {
    expect(stepped(note('B4'), 1).keys).toEqual(['C5']);
    expect(stepped(note('C4'), -1).keys).toEqual(['B3']);
    expect(stepped(note('F#4'), 2).keys).toEqual(['A#4']);
    expect(stepped({ ...note('C4'), keys: ['C4', 'E4', 'G4'] }, 1).keys).toEqual(['D4', 'F4', 'A4']);
    expect(stepped(rest(), 3)).toEqual(rest());
    // Nothing is written below octave 0 or above octave 9.
    expect(stepped(note('C0'), -1).keys).toEqual(['C0']);
    expect(stepped(note('B9'), 1).keys).toEqual(['B9']);
  });
});

describe('a chord', () => {
  it('grows by a key, in order of pitch', () => {
    const triad = toggleKey(toggleKey(note('E4'), 'G4'), 'C4');
    expect(triad.keys).toEqual(['C4', 'E4', 'G4']);
  });

  it('loses a key written again, but never its last one', () => {
    const third = toggleKey(note('C4'), 'E4');
    expect(toggleKey(third, 'E4').keys).toEqual(['C4']);
    expect(toggleKey(note('C4'), 'C4').keys).toEqual(['C4']);
  });

  it('holds one key in a staff place: another accidental there replaces it', () => {
    const chord = { ...note('C4'), keys: ['C4', 'F4'] };
    expect(toggleKey(chord, 'F#4').keys).toEqual(['C4', 'F#4']);
  });

  it('starts from a rest, and stops at eight keys', () => {
    expect(toggleKey(rest('h'), 'D4')).toEqual(note('D4', 'h'));
    const full = { ...note('C3'), keys: ['C3', 'D3', 'E3', 'F3', 'G3', 'A3', 'B3', 'C4'] };
    expect(toggleKey(full, 'D4')).toBe(full);
    // Replacing in place is still possible when full.
    expect(toggleKey(full, 'C#3').keys).toHaveLength(8);
  });
});

describe('listening to what is written', () => {
  it('plays each note where the one before ends, and is silent in rests', () => {
    const audio = audioOf(
      [note('C4'), rest('8'), { keys: ['E4', 'G4'], dur: 'q', dots: 1, rest: false }],
      90,
    );
    expect(audio).toEqual({
      tempo: 90,
      timbre: 'piano',
      countInBeats: 0,
      beat: 1,
      events: [
        { notes: ['C4'], at: 0, dur: 1 },
        { notes: ['E4', 'G4'], at: 1.5, dur: 1.5 },
      ],
    });
    expect(audioOf([], 60).events).toEqual([]);
  });
});

describe('rhythm cells', () => {
  it('are written and read back the same', () => {
    const values = [
      { dur: 'q', dots: 0, rest: false },
      { dur: '8', dots: 1, rest: false },
      { dur: '16', dots: 0, rest: true },
    ] as const;
    expect(cellOf(values)).toBe('q-8.-16r');
    expect(valuesOf('q-8.-16r')).toEqual(values);
    for (const cell of ['w', 'h.', 'q-q', '8-8-8', '16-16-8', 'qr', 'h.r']) {
      expect(cellOf(valuesOf(cell))).toBe(cell);
    }
  });

  it('skip what is not a value', () => {
    expect(valuesOf('q-x-8')).toHaveLength(2);
    expect(valuesOf('')).toEqual([]);
    expect(cellOf([])).toBe('');
  });
});

describe('key signatures', () => {
  it('raise or lower the right letters', () => {
    expect(keyAlterations('C')).toEqual({});
    expect(keyAlterations('G')).toEqual({ F: 1 });
    expect(keyAlterations('A')).toEqual({ F: 1, C: 1, G: 1 });
    expect(keyAlterations('F')).toEqual({ B: -1 });
    expect(keyAlterations('Eb')).toEqual({ B: -1, E: -1, A: -1 });
    expect(keyAlterations('Em')).toEqual(keyAlterations('G'));
    expect(keyAlterations('Cm')).toEqual(keyAlterations('Eb'));
    expect(Object.keys(keyAlterations('C#'))).toHaveLength(7);
    expect(Object.keys(keyAlterations('Cb'))).toHaveLength(7);
    expect(keyAlterations('H')).toEqual({});
  });

  it('are offered once each, with every relative minor', () => {
    expect(new Set(KEY_SIGNATURES).size).toBe(30);
    for (const key of KEY_SIGNATURES) expect(key).toMatch(/^[A-G](#|b)?m?$/);
    expect(signatureOf('F#')).toBe(6);
    expect(signatureOf('Abm')).toBe(-7);
    expect(DURATIONS).toEqual(['w', 'h', 'q', '8', '16']);
  });
});
