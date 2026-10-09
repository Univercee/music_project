import { useMemo } from 'react';
import { useTranslation } from 'react-i18next';

import type { RhythmValue, Score } from '@/shared/api/types';

import { useMusicFormatter } from '../i18n/MusicI18n';
import { measureBeats, valueBeats } from '../theory/pitch';

import { describeScore, type DescribeMode } from './describe';
import { toRenderScore, type RenderNote, type RenderScore } from './renderer';
import { ScoreView } from './ScoreView';

interface NotationViewProps {
  score: RenderScore;
  /** How to describe the notes to a screen reader. */
  describe?: DescribeMode;
  className?: string;
}

/** A read-only notated fragment with a spoken description. */
export function NotationView({ score, describe = 'names', className }: NotationViewProps) {
  const { t } = useTranslation('music');
  const formatter = useMusicFormatter();
  const label = describeScore(score, describe, formatter, t);
  return <ScoreView score={score} label={label} align="center" className={className} />;
}

/** `NotationView` for a score exactly as the API sends it. */
export function Notation({ score, ...rest }: Omit<NotationViewProps, 'score'> & { score: Score }) {
  const renderScore = useMemo(() => toRenderScore(score), [score]);
  return <NotationView score={renderScore} {...rest} />;
}

const EPSILON = 1e-6;

/**
 * A rhythm on a one-line percussion staff. Bar lines are drawn wherever the
 * values happen to fill a measure, so an unfinished rhythm can be shown too.
 */
export function rhythmScore(pattern: readonly RhythmValue[], time: string): RenderScore {
  const size = measureBeats(time);
  const measures: RenderNote[][] = [[]];
  let filled = 0;
  for (const value of pattern) {
    if (Math.abs(filled - size) < EPSILON) {
      measures.push([]);
      filled = 0;
    }
    filled += valueBeats(value);
    measures.at(-1)!.push({
      keys: value.rest ? [] : ['B4'],
      dur: value.dur,
      dots: value.dots,
      rest: value.rest,
    });
  }
  if (pattern.length === 0) {
    // An empty staff still needs something to lay out.
    measures[0] = [{ keys: [], dur: 'w', dots: 0, rest: false, empty: true }];
  }
  return { clef: 'percussion', key: 'C', time, measures };
}
