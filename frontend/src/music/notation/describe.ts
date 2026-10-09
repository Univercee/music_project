/**
 * Text alternatives for notation. A drawn staff is invisible to a screen reader,
 * so every score gets a spoken description.
 */
import type { TFunction } from 'i18next';

import type { MusicFormatter } from '../i18n/format';
import { parsePitch } from '../theory/pitch';

import type { RenderScore } from './renderer';
import { positionOf, type StaffClef } from './staffGeometry';

/**
 * names     - say what the notes are ("G4 quarter note"); for theory examples
 * positions - say where the notes sit ("second line"); for reading exercises,
 *             where naming the note would give the answer away
 */
export type DescribeMode = 'names' | 'positions';

function describePosition(clef: StaffClef, pitch: string, t: TFunction<'music'>): string {
  const position = positionOf(clef, parsePitch(pitch));
  if (position < 0) return t('position.above', { count: -position });
  if (position > 8) return t('position.below', { count: position - 8 });
  return position % 2 === 0
    ? t('position.line', { number: 5 - position / 2 })
    : t('position.space', { number: (9 - position) / 2 });
}

export function describeScore(
  score: RenderScore,
  mode: DescribeMode,
  formatter: MusicFormatter,
  t: TFunction<'music'>,
): string {
  const parts: string[] = [t(`clef.${score.clef}`)];
  if (score.time) parts.push(t('time', { time: score.time }));
  for (const measure of score.measures) {
    for (const note of measure) {
      const duration = formatter.token(`duration:${note.dur}`);
      if (note.rest) {
        parts.push(t('rest', { duration }));
      } else if (note.empty) {
        parts.push(t('emptySlot'));
      } else if (score.clef === 'percussion') {
        parts.push(duration);
      } else {
        const clef = score.clef;
        const names = note.keys.map((key) =>
          mode === 'names' ? formatter.note(key) : describePosition(clef, key, t),
        );
        parts.push(`${names.join(' + ')}, ${duration}`);
      }
    }
  }
  return parts.join('; ');
}
