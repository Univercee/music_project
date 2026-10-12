import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import { useMusicFormatter } from '@/music/i18n/MusicI18n';
import { MusicGlyph } from '@/music/notation/MusicGlyph';
import { NotationView, rhythmScore } from '@/music/notation/Notation';
import { valueBeats } from '@/music/theory/pitch';
import type { Answer, Duration, RhythmBuilderResponseSpec, RhythmValue } from '@/shared/api/types';
import { Button } from '@/shared/ui/Button';

import { revealed, type ResponseProps } from '../types';

/** SMuFL code points, drawn by `MusicGlyph`. */
const GLYPHS: Record<Duration, { note: string; rest: string }> = {
  w: { note: '', rest: '' },
  h: { note: '', rest: '' },
  q: { note: '', rest: '' },
  '8': { note: '', rest: '' },
  '16': { note: '', rest: '' },
};
const DOT = '';
const EPSILON = 1e-6;

function patternOf(answer: Answer | null | undefined): RhythmValue[] {
  return answer?.kind === 'rhythm' ? answer.pattern : [];
}

function total(pattern: readonly RhythmValue[]): number {
  return pattern.reduce((sum, value) => sum + valueBeats(value), 0);
}

/** Notate a rhythm by appending values from a palette until the measures are full. */
export function RhythmBuilderResponse({
  spec,
  initial,
  onChange,
  disabled,
  result,
}: ResponseProps<RhythmBuilderResponseSpec>) {
  const { t } = useTranslation('exercises');
  const formatter = useMusicFormatter();
  const [pattern, setPattern] = useState<RhythmValue[]>(() => patternOf(initial));
  const graded = revealed(result);
  const filled = total(pattern);

  const update = (next: RhythmValue[]) => {
    setPattern(next);
    const complete = Math.abs(total(next) - spec.totalBeats) < EPSILON;
    onChange(complete ? { kind: 'rhythm', pattern: next } : null);
  };

  const name = (value: RhythmValue) => {
    const duration = formatter.token(`duration:${value.dur}`);
    const dotted = value.dots > 0 ? t('rhythm.dotted', { duration }) : duration;
    return value.rest ? t('rhythm.rest', { duration: dotted }) : dotted;
  };

  return (
    <div className="space-y-4">
      <div className="rounded-xl border border-line bg-surface">
        <NotationView score={rhythmScore(pattern, spec.time)} />
      </div>

      {disabled ? null : (
        <>
          <div role="group" aria-label={t('rhythm.palette')} className="flex flex-wrap gap-2">
            {spec.palette.map((value) => {
              const fits = filled + valueBeats(value) <= spec.totalBeats + EPSILON;
              return (
                <button
                  key={`${value.dur}-${value.dots}-${value.rest}`}
                  type="button"
                  disabled={!fits}
                  aria-label={name(value)}
                  title={name(value)}
                  onClick={() => update([...pattern, value])}
                  className="flex h-20 w-16 flex-col items-center justify-end gap-1 rounded-xl border border-line bg-surface pb-2 hover:bg-sunken disabled:cursor-not-allowed disabled:opacity-40"
                >
                  <MusicGlyph className="text-4xl">
                    {GLYPHS[value.dur][value.rest ? 'rest' : 'note']}
                    {value.dots > 0 ? ` ${DOT.repeat(value.dots)}` : ''}
                  </MusicGlyph>
                </button>
              );
            })}
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Button
              variant="secondary"
              size="sm"
              disabled={pattern.length === 0}
              onClick={() => update(pattern.slice(0, -1))}
            >
              {t('rhythm.undo')}
            </Button>
            <Button
              variant="secondary"
              size="sm"
              disabled={pattern.length === 0}
              onClick={() => update([])}
            >
              {t('rhythm.clear')}
            </Button>
            <span className="text-sm text-muted" aria-live="polite">
              {t('rhythm.filled', { filled, total: spec.totalBeats })}
            </span>
          </div>
        </>
      )}

      {graded && graded.correct === false ? (
        <div>
          <p className="mb-2 text-sm font-medium text-muted">{t('feedback.solution')}</p>
          <div className="rounded-xl border border-line bg-surface">
            <NotationView score={rhythmScore(patternOf(graded.solution), spec.time)} />
          </div>
        </div>
      ) : null}
    </div>
  );
}
