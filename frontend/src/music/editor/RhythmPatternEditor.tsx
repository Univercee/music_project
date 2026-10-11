import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { Duration, RhythmValue } from '@/shared/api/types';
import { cn } from '@/shared/lib/cn';

import { useMusicFormatter } from '../i18n/MusicI18n';
import { NotationView, rhythmScore } from '../notation/Notation';
import { measureBeats, valueBeats } from '../theory/pitch';

import { DURATIONS } from './scoreModel';

/** SMuFL code points; the notation renderer registers the font that draws them. */
export const VALUE_GLYPHS: Record<Duration, { note: string; rest: string }> = {
  w: { note: '', rest: '' },
  h: { note: '', rest: '' },
  q: { note: '', rest: '' },
  '8': { note: '', rest: '' },
  '16': { note: '', rest: '' },
};
export const DOT_GLYPH = '';

const toggle = (pressed: boolean) =>
  cn(
    'inline-flex h-10 items-center justify-center rounded-lg border px-3 text-sm',
    pressed ? 'border-brand bg-brand-soft text-brand' : 'border-line bg-surface hover:bg-sunken',
  );

/** A rhythm value in words: "dotted quarter note", "eighth note rest". */
export function useValueName(): (value: RhythmValue) => string {
  const { t } = useTranslation('music');
  const formatter = useMusicFormatter();
  return (value) => {
    const duration = formatter.token(`duration:${value.dur}`);
    const dotted = (value.dots ?? 0) > 0 ? t('editor.value.dotted', { duration }) : duration;
    return value.rest ? t('editor.value.rest', { duration: dotted }) : dotted;
  };
}

export function ValueGlyph({ value }: { value: RhythmValue }) {
  return (
    <span aria-hidden className="music-glyph">
      {VALUE_GLYPHS[value.dur][value.rest ? 'rest' : 'note']}
      {(value.dots ?? 0) > 0 ? ` ${DOT_GLYPH.repeat(value.dots ?? 0)}` : ''}
    </span>
  );
}

interface RhythmPatternEditorProps {
  value: RhythmValue[];
  onChange: (value: RhythmValue[]) => void;
  label: string;
  /** Draws the values on a staff with bar lines, and counts measures. */
  time?: string | null;
  /** A set rather than a line: no staff, and a value can be there once. */
  unique?: boolean;
  /** At most one dot per value, as a rhythm cell allows. */
  maxDots?: 1 | 2;
}

/**
 * Builds a rhythm from note values: pick a length (dotted or not, sounding or
 * silent) and it is added to the end; any value already there can be taken out.
 */
export function RhythmPatternEditor({
  value,
  onChange,
  label,
  time,
  unique = false,
  maxDots = 2,
}: RhythmPatternEditorProps) {
  const { t } = useTranslation('music');
  const name = useValueName();
  const [dots, setDots] = useState(0);
  const [rest, setRest] = useState(false);

  const total = value.reduce((sum, item) => sum + valueBeats({ dur: item.dur, dots: item.dots ?? 0 }), 0);
  const same = (a: RhythmValue, b: RhythmValue) =>
    a.dur === b.dur && (a.dots ?? 0) === (b.dots ?? 0) && Boolean(a.rest) === Boolean(b.rest);
  const add = (dur: Duration) => {
    const next: RhythmValue = { dur, dots, rest };
    if (unique && value.some((item) => same(item, next))) return;
    onChange([...value, next]);
  };
  const measures = time ? total / measureBeats(time) : null;

  return (
    <fieldset className="space-y-3">
      <legend className="mb-1 text-sm font-medium">{label}</legend>
      {time && !unique ? (
        <div className="rounded-xl border border-line bg-surface">
          <NotationView score={rhythmScore(value as Required<RhythmValue>[], time)} />
        </div>
      ) : null}

      <ol aria-label={t('editor.rhythm.values')} className="flex flex-wrap gap-2">
        {value.map((item, index) => (
          <li key={index}>
            <button
              type="button"
              aria-label={t('editor.rhythm.remove', { number: index + 1, name: name(item) })}
              title={t('editor.rhythm.remove', { number: index + 1, name: name(item) })}
              onClick={() => onChange(value.filter((_, at) => at !== index))}
              className="group inline-flex h-12 min-w-10 items-center justify-center rounded-lg border border-line bg-surface px-2 text-2xl hover:border-bad"
            >
              <ValueGlyph value={item} />
              <span aria-hidden className="ml-1 text-xs text-muted group-hover:text-bad">
                ✕
              </span>
            </button>
          </li>
        ))}
        {value.length === 0 ? (
          <li className="text-sm text-muted">{t('editor.rhythm.empty')}</li>
        ) : null}
      </ol>

      <div className="flex flex-wrap items-center gap-2">
        <div role="group" aria-label={t('editor.rhythm.palette')} className="flex gap-1">
          {DURATIONS.map((dur) => {
            const candidate: RhythmValue = { dur, dots, rest };
            return (
              <button
                key={dur}
                type="button"
                aria-label={t('editor.rhythm.add', { name: name(candidate) })}
                title={t('editor.rhythm.add', { name: name(candidate) })}
                disabled={unique && value.some((item) => same(item, candidate))}
                onClick={() => add(dur)}
                className="inline-flex h-12 w-11 items-center justify-center rounded-lg border border-line bg-surface text-2xl hover:bg-sunken disabled:cursor-not-allowed disabled:opacity-40"
              >
                <ValueGlyph value={candidate} />
              </button>
            );
          })}
        </div>
        <button
          type="button"
          aria-pressed={dots > 0}
          className={toggle(dots > 0)}
          onClick={() => setDots((dots + 1) % (maxDots + 1))}
        >
          {t('editor.rhythm.dotted', { count: dots })}
        </button>
        <button
          type="button"
          aria-pressed={rest}
          className={toggle(rest)}
          onClick={() => setRest(!rest)}
        >
          {t('editor.rhythm.rests')}
        </button>
        <button
          type="button"
          className={toggle(false)}
          disabled={value.length === 0}
          onClick={() => onChange([])}
        >
          {t('editor.rhythm.clear')}
        </button>
        {unique ? null : (
          <span className="text-sm text-muted" aria-live="polite">
            {measures === null
              ? t('editor.rhythm.beats', { beats: total })
              : t('editor.rhythm.measures', { beats: total, measures: Number(measures.toFixed(2)) })}
          </span>
        )}
      </div>
    </fieldset>
  );
}
