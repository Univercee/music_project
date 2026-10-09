import { describe, expect, it } from 'vitest';

import {
  diatonicIndex,
  formatPitch,
  measureBeats,
  midiOf,
  parsePitch,
  pitchFromDiatonic,
  pitchFromMidi,
  valueBeats,
} from './pitch';

// The same cases as backend/tests/music/test_theory.py: both sides must agree.
describe('pitch', () => {
  it.each([
    ['C4', 60],
    ['A4', 69],
    ['C#4', 61],
    ['Db4', 61],
    ['B#3', 60],
    ['Cb4', 59],
    ['F##2', 43],
  ])('maps %s to MIDI %i', (pitch, midi) => {
    expect(midiOf(pitch)).toBe(midi);
  });

  it.each(['H4', 'C', 'c4', 'C#b4', 'C10', '', 'C###4'])('rejects %j', (text) => {
    expect(() => parsePitch(text)).toThrow();
  });

  it('round-trips text', () => {
    for (const text of ['C4', 'F#3', 'Bb5', 'G##2', 'Ebb4']) {
      expect(formatPitch(parsePitch(text))).toBe(text);
    }
  });

  it('spells piano keys with sharps', () => {
    expect([60, 61, 62, 70, 71, 72].map(pitchFromMidi)).toEqual([
      'C4', 'C#4', 'D4', 'A#4', 'B4', 'C5',
    ]); // prettier-ignore
  });

  it('counts staff steps', () => {
    expect(diatonicIndex(parsePitch('C4'))).toBe(28);
    expect(diatonicIndex(parsePitch('D#4'))).toBe(29);
    expect(formatPitch(pitchFromDiatonic(38))).toBe('F5');
    expect(formatPitch(pitchFromDiatonic(27, -1))).toBe('Bb3');
  });
});

describe('durations', () => {
  it('measures values in quarter notes', () => {
    expect(valueBeats({ dur: 'q', dots: 0 })).toBe(1);
    expect(valueBeats({ dur: 'q', dots: 1 })).toBe(1.5);
    expect(valueBeats({ dur: 'h', dots: 2 })).toBe(3.5);
    expect(valueBeats({ dur: '16', dots: 0 })).toBe(0.25);
  });

  it('measures measures', () => {
    expect(measureBeats('4/4')).toBe(4);
    expect(measureBeats('3/4')).toBe(3);
    expect(measureBeats('6/8')).toBe(3);
    expect(() => measureBeats('waltz')).toThrow();
  });
});
