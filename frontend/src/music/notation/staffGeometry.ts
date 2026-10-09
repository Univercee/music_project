/**
 * Mapping between pointer coordinates and pitches on a five-line staff.
 *
 * A staff position counts half-spaces downwards from the top line: 0 is the top
 * line, 1 the space below it, 8 the bottom line. Negative positions are above the staff.
 */
import { diatonicIndex, pitchFromDiatonic, type Pitch } from '../theory/pitch';

import type { ScoreLayout } from './renderer';

export type StaffClef = 'treble' | 'bass';

/** Diatonic index of the note on the top line: F5 in treble clef, A3 in bass clef. */
const TOP_LINE: Record<StaffClef, number> = { treble: 38, bass: 26 };

/** Two ledger lines above and below the staff is as far as a beginner needs to write. */
export const MIN_POSITION = -5;
export const MAX_POSITION = 13;
export const MIDDLE_POSITION = 4;

export function clampPosition(position: number): number {
  return Math.min(MAX_POSITION, Math.max(MIN_POSITION, position));
}

/** The staff position closest to a vertical coordinate. */
export function positionAt(y: number, layout: ScoreLayout): number {
  return clampPosition(Math.round((y - layout.topLineY) / (layout.lineSpacing / 2)));
}

export function positionY(position: number, layout: ScoreLayout): number {
  return layout.topLineY + (position * layout.lineSpacing) / 2;
}

/** The natural note written at a staff position. */
export function pitchAt(clef: StaffClef, position: number): Pitch {
  return pitchFromDiatonic(TOP_LINE[clef] - position);
}

export function positionOf(clef: StaffClef, pitch: Pitch): number {
  return TOP_LINE[clef] - diatonicIndex(pitch);
}

/** Positions of the ledger lines needed to reach a position outside the staff. */
export function ledgerLines(position: number): number[] {
  const lines: number[] = [];
  for (let line = -2; line >= position; line -= 2) lines.push(line);
  for (let line = 10; line <= position; line += 2) lines.push(line);
  return lines;
}

/** Of the given candidate indices into `xs`, the one whose x is closest. */
export function nearest(xs: readonly number[], candidates: readonly number[], x: number): number {
  let best = candidates[0] ?? 0;
  let distance = Infinity;
  for (const index of candidates) {
    const current = Math.abs((xs[index] ?? Infinity) - x);
    if (current < distance) {
      best = index;
      distance = current;
    }
  }
  return best;
}
