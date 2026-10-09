import { describe, expect, it } from 'vitest';

import { formatPitch, parsePitch } from '../theory/pitch';

import type { ScoreLayout } from './renderer';
import {
  ledgerLines,
  MAX_POSITION,
  MIN_POSITION,
  nearest,
  pitchAt,
  positionAt,
  positionOf,
  positionY,
} from './staffGeometry';

const layout: ScoreLayout = {
  width: 400,
  height: 170,
  topLineY: 50,
  lineSpacing: 10,
  noteX: [100, 150, 200],
};

describe('staff positions', () => {
  it('reads the treble staff: lines E G B D F from the bottom', () => {
    const lines = [8, 6, 4, 2, 0].map((position) => formatPitch(pitchAt('treble', position)));
    expect(lines).toEqual(['E4', 'G4', 'B4', 'D5', 'F5']);
    expect(formatPitch(pitchAt('treble', 10))).toBe('C4'); // first ledger line below
  });

  it('reads the bass staff: lines G B D F A from the bottom', () => {
    const lines = [8, 6, 4, 2, 0].map((position) => formatPitch(pitchAt('bass', position)));
    expect(lines).toEqual(['G2', 'B2', 'D3', 'F3', 'A3']);
  });

  it('inverts pitchAt', () => {
    for (let position = MIN_POSITION; position <= MAX_POSITION; position += 1) {
      expect(positionOf('treble', pitchAt('treble', position))).toBe(position);
    }
    // An accidental does not move a note on the staff.
    expect(positionOf('treble', parsePitch('F#4'))).toBe(positionOf('treble', parsePitch('F4')));
  });

  it('snaps a pointer to the nearest line or space', () => {
    expect(positionAt(50, layout)).toBe(0);
    expect(positionAt(54, layout)).toBe(1);
    expect(positionAt(57.4, layout)).toBe(1);
    expect(positionAt(57.6, layout)).toBe(2);
    expect(positionY(8, layout)).toBe(90);
  });

  it('keeps notes within reach of the staff', () => {
    expect(positionAt(-500, layout)).toBe(MIN_POSITION);
    expect(positionAt(5000, layout)).toBe(MAX_POSITION);
  });
});

describe('ledger lines', () => {
  it('needs none on the staff or just outside it', () => {
    for (const position of [-1, 0, 4, 8, 9]) expect(ledgerLines(position)).toEqual([]);
  });

  it('adds one line per two steps beyond the staff', () => {
    expect(ledgerLines(10)).toEqual([10]);
    expect(ledgerLines(13)).toEqual([10, 12]);
    expect(ledgerLines(-2)).toEqual([-2]);
    expect(ledgerLines(-5)).toEqual([-2, -4]);
  });
});

describe('nearest', () => {
  it('picks the closest candidate and ignores the others', () => {
    expect(nearest(layout.noteX, [0, 1, 2], 160)).toBe(1);
    expect(nearest(layout.noteX, [0, 2], 160)).toBe(2);
    expect(nearest(layout.noteX, [2], 0)).toBe(2);
  });
});
