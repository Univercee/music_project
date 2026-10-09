import { useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react';
import { useTranslation } from 'react-i18next';

import type { RhythmValue } from '@/shared/api/types';
import { cn } from '@/shared/lib/cn';

import { formatPitch, parsePitch, type Pitch } from '../theory/pitch';

import type { NoteState, RenderNote, RenderScore, ScoreLayout } from './renderer';
import { ScoreView } from './ScoreView';
import {
  clampPosition,
  ledgerLines,
  MIDDLE_POSITION,
  nearest,
  pitchAt,
  positionAt,
  positionOf,
  positionY,
  type StaffClef,
} from './staffGeometry';

export type StaffMode = 'single' | 'chord' | 'sequence';

/**
 * single   - `value` is one pitch or null; `fixed` notes are drawn before it
 * chord    - `value` is the learner's pitches; `fixed` pitches are part of the chord
 * sequence - `value` has one entry per sounding value of `measures`; the first
 *            `fixed.length` entries are given and cannot be changed
 */
export interface StaffInputProps {
  mode: StaffMode;
  clef: StaffClef;
  keySignature: string;
  /** Alteration the key signature gives each letter, e.g. { F: 1 } in G major. */
  keyAlterations: Record<string, number>;
  time?: string | null;
  fixed: string[];
  measures?: RhythmValue[][] | null;
  /** Offer sharp, flat and natural. */
  accidentals: boolean;
  value: (string | null)[];
  onChange: (value: (string | null)[]) => void;
  disabled?: boolean;
  /** Per-entry verdicts to show after grading. */
  marks?: (boolean | null)[];
  label: string;
}

type AccidentalMode = 'key' | 'sharp' | 'flat' | 'natural';

const ACCIDENTAL_ALTER: Record<Exclude<AccidentalMode, 'key'>, number> = {
  sharp: 1,
  flat: -1,
  natural: 0,
};
const ACCIDENTAL_GLYPH: Record<AccidentalMode, string> = {
  key: '—',
  sharp: '♯',
  flat: '♭',
  natural: '♮',
};
const MAX_CHORD_NOTES = 5;

interface Slot {
  /** Index into the flattened notes of the rendered score. */
  noteIndex: number;
  /** Index into `value`. */
  valueIndex: number;
  locked: boolean;
}

interface Built {
  score: RenderScore;
  slots: Slot[];
}

function markState(mark: boolean | null | undefined): NoteState | undefined {
  if (mark === true) return 'correct';
  if (mark === false) return 'wrong';
  return undefined;
}

function build(props: StaffInputProps, active: number): Built {
  const { mode, clef, keySignature, time, fixed, value, marks } = props;
  const base = { clef, key: keySignature } as const;

  if (mode === 'single') {
    const given: RenderNote[] = fixed.map((key) => ({
      keys: [key],
      dur: 'w',
      dots: 0,
      rest: false,
      state: 'locked',
    }));
    const pitch = value[0] ?? null;
    const answer: RenderNote = {
      keys: pitch ? [pitch] : [],
      dur: 'w',
      dots: 0,
      rest: false,
      empty: !pitch,
      state: markState(marks?.[0]),
    };
    return {
      score: { ...base, measures: [[...given, answer]] },
      slots: [{ noteIndex: given.length, valueIndex: 0, locked: false }],
    };
  }

  if (mode === 'chord') {
    const chosen = value.filter((key): key is string => key !== null);
    const keys = [...new Set([...fixed, ...chosen])];
    const chord: RenderNote = {
      keys,
      dur: 'w',
      dots: 0,
      rest: false,
      empty: keys.length === 0,
      state: markState(marks?.[0]),
    };
    return {
      score: { ...base, measures: [[chord]] },
      slots: [{ noteIndex: 0, valueIndex: 0, locked: false }],
    };
  }

  const slots: Slot[] = [];
  let noteIndex = 0;
  let valueIndex = 0;
  const measures = (props.measures ?? []).map((measure) =>
    measure.map((item): RenderNote => {
      const current = noteIndex;
      noteIndex += 1;
      if (item.rest) return { keys: [], dur: item.dur, dots: item.dots, rest: true };
      const index = valueIndex;
      valueIndex += 1;
      const locked = index < fixed.length;
      const pitch = value[index] ?? null;
      slots.push({ noteIndex: current, valueIndex: index, locked });
      const state =
        markState(marks?.[index]) ?? (locked ? 'locked' : index === active ? 'active' : undefined);
      return {
        keys: pitch ? [pitch] : [],
        dur: item.dur,
        dots: item.dots,
        rest: false,
        empty: !pitch,
        state,
      };
    }),
  );
  return { score: { ...base, time, measures }, slots };
}

/** A staff the learner writes notes on, by pointer or with the step buttons and arrow keys. */
export function StaffInput(props: StaffInputProps) {
  const { mode, clef, keyAlterations, fixed, value, onChange, disabled, accidentals, label } =
    props;
  const { t } = useTranslation('music');
  const overlayRef = useRef<HTMLDivElement>(null);
  const [layout, setLayout] = useState<ScoreLayout | null>(null);
  const [accidental, setAccidental] = useState<AccidentalMode>('key');
  const [hover, setHover] = useState<{ slot: number; position: number } | null>(null);
  const [activeSlot, setActiveSlot] = useState(() => (mode === 'sequence' ? fixed.length : 0));

  const { score, slots } = useMemo(() => build(props, activeSlot), [props, activeSlot]);
  const editable = useMemo(() => slots.filter((slot) => !slot.locked), [slots]);
  const active = slots.find((slot) => slot.valueIndex === activeSlot && !slot.locked) ?? editable[0];

  const alterFor = (letter: string, mode_: AccidentalMode): number =>
    mode_ === 'key' ? (keyAlterations[letter] ?? 0) : ACCIDENTAL_ALTER[mode_];

  const pitchAtPosition = (position: number, mode_: AccidentalMode = accidental): string => {
    const natural = pitchAt(clef, position);
    return formatPitch({ ...natural, alter: alterFor(natural.letter, mode_) });
  };

  const samePlace = (a: Pitch, b: Pitch) => a.letter === b.letter && a.octave === b.octave;

  const place = (slot: Slot, position: number) => {
    const pitch = pitchAtPosition(position);
    if (mode === 'chord') {
      const target = parsePitch(pitch);
      if (fixed.some((key) => samePlace(parsePitch(key), target))) return;
      const chosen = value.filter((key): key is string => key !== null);
      const existing = chosen.find((key) => samePlace(parsePitch(key), target));
      const others = chosen.filter((key) => key !== existing);
      if (existing === pitch) onChange(others);
      else if (others.length < MAX_CHORD_NOTES) onChange([...others, pitch]);
      return;
    }
    const next = [...value];
    next[slot.valueIndex] = pitch;
    onChange(next);
    if (mode === 'sequence') {
      const following = editable.find(
        (candidate) => candidate.valueIndex > slot.valueIndex && !next[candidate.valueIndex],
      );
      setActiveSlot((following ?? slot).valueIndex);
    }
  };

  const locate = (event: PointerEvent<HTMLDivElement>) => {
    const overlay = overlayRef.current;
    if (!overlay || !layout || editable.length === 0) return null;
    const box = overlay.getBoundingClientRect();
    const index = nearest(
      layout.noteX,
      editable.map((slot) => slot.noteIndex),
      event.clientX - box.left,
    );
    const slot = editable.find((candidate) => candidate.noteIndex === index);
    return slot ? { slot, position: positionAt(event.clientY - box.top, layout) } : null;
  };

  const activePitch = active && mode !== 'chord' ? (value[active.valueIndex] ?? null) : null;

  /** Move the active note by staff steps; an empty slot starts from the middle line. */
  const step = (delta: number) => {
    if (!active || mode === 'chord') return;
    const position = activePitch
      ? clampPosition(positionOf(clef, parsePitch(activePitch)) - delta)
      : MIDDLE_POSITION;
    const next = [...value];
    next[active.valueIndex] = pitchAtPosition(position);
    onChange(next);
  };

  const clear = () => {
    if (mode === 'chord') return onChange([]);
    if (!active) return;
    const next = [...value];
    next[active.valueIndex] = null;
    onChange(next);
  };

  const chooseAccidental = (next: AccidentalMode) => {
    setAccidental(next);
    // Re-spell the note being edited, so the toolbar also works after placing it.
    if (activePitch && active) {
      const updated = [...value];
      updated[active.valueIndex] = pitchAtPosition(
        positionOf(clef, parsePitch(activePitch)),
        next,
      );
      onChange(updated);
    }
  };

  const moveActive = (delta: number) => {
    if (!active) return;
    const index = editable.indexOf(active);
    const target = editable[index + delta];
    if (target) setActiveSlot(target.valueIndex);
  };

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const actions: Record<string, () => void> = {
      ArrowUp: () => step(1),
      ArrowDown: () => step(-1),
      ArrowLeft: () => moveActive(-1),
      ArrowRight: () => moveActive(1),
      Backspace: clear,
      Delete: clear,
    };
    const action = actions[event.key];
    if (!action || disabled) return;
    event.preventDefault();
    action();
  };

  const ghost =
    hover && layout && !disabled
      ? {
          x: layout.noteX[hover.slot] ?? 0,
          y: positionY(hover.position, layout),
          ledgers: ledgerLines(hover.position).map((line) => positionY(line, layout)),
          width: layout.lineSpacing * 1.25,
          height: layout.lineSpacing * 0.9,
        }
      : null;

  const toolButton = (pressed: boolean) =>
    cn(
      'inline-flex h-10 min-w-10 items-center justify-center rounded-lg border px-2 text-lg',
      'disabled:cursor-not-allowed disabled:opacity-40',
      pressed ? 'border-brand bg-brand-soft text-brand' : 'border-line bg-surface hover:bg-sunken',
    );

  return (
    <div>
      <div
        className={cn('relative rounded-xl border border-line bg-surface', disabled && 'opacity-90')}
      >
        <ScoreView score={score} label={label} onLayout={setLayout} />
        <div
          ref={overlayRef}
          role="group"
          tabIndex={disabled ? -1 : 0}
          aria-label={t('staff.inputLabel')}
          aria-disabled={disabled}
          className={cn('absolute inset-0 touch-manipulation', !disabled && 'cursor-crosshair')}
          onKeyDown={onKeyDown}
          onPointerMove={(event) => {
            if (event.pointerType !== 'mouse' || disabled) return;
            const hit = locate(event);
            setHover(hit ? { slot: hit.slot.noteIndex, position: hit.position } : null);
          }}
          onPointerLeave={() => setHover(null)}
          onPointerUp={(event) => {
            if (disabled || event.button !== 0) return;
            const hit = locate(event);
            if (!hit) return;
            setActiveSlot(hit.slot.valueIndex);
            place(hit.slot, hit.position);
          }}
        >
          {ghost ? (
            <>
              {ghost.ledgers.map((y) => (
                <span
                  key={y}
                  aria-hidden
                  className="absolute h-px bg-brand/60"
                  style={{ left: ghost.x - ghost.width, top: y, width: ghost.width * 2 }}
                />
              ))}
              <span
                aria-hidden
                className="absolute -rotate-12 rounded-[50%] bg-brand/40"
                style={{
                  left: ghost.x - ghost.width / 2,
                  top: ghost.y - ghost.height / 2,
                  width: ghost.width,
                  height: ghost.height,
                }}
              />
            </>
          ) : null}
        </div>
      </div>

      {disabled ? null : (
        <div className="mt-3 flex flex-wrap items-center gap-2">
          {accidentals ? (
            <div role="group" aria-label={t('staff.accidental')} className="flex gap-1">
              {(['key', 'sharp', 'flat', 'natural'] as const).map((option) => (
                <button
                  key={option}
                  type="button"
                  aria-pressed={accidental === option}
                  aria-label={t(`staff.accidentals.${option}`)}
                  title={t(`staff.accidentals.${option}`)}
                  className={toolButton(accidental === option)}
                  onClick={() => chooseAccidental(option)}
                >
                  {ACCIDENTAL_GLYPH[option]}
                </button>
              ))}
            </div>
          ) : null}
          {mode === 'chord' ? null : (
            <div className="flex gap-1">
              <button
                type="button"
                className={toolButton(false)}
                aria-label={t('staff.up')}
                title={t('staff.up')}
                onClick={() => step(1)}
              >
                ▲
              </button>
              <button
                type="button"
                className={toolButton(false)}
                aria-label={t('staff.down')}
                title={t('staff.down')}
                onClick={() => step(-1)}
              >
                ▼
              </button>
            </div>
          )}
          <button type="button" className={cn(toolButton(false), 'text-sm')} onClick={clear}>
            {t('staff.clear')}
          </button>
          <p className="basis-full text-xs text-muted">{t(`staff.hint.${mode}`)}</p>
        </div>
      )}
    </div>
  );
}
