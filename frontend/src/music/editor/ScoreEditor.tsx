import { useMemo, useRef, useState, type KeyboardEvent, type PointerEvent } from 'react';
import { useTranslation } from 'react-i18next';

import type { Duration, Score } from '@/shared/api/types';
import { cn } from '@/shared/lib/cn';

import { PlayButton } from '../audio/PlayButton';
import { useMusicFormatter } from '../i18n/MusicI18n';
import type { RenderNote, RenderScore, ScoreLayout } from '../notation/renderer';
import { ScoreView } from '../notation/ScoreView';
import {
  clampPosition,
  MIDDLE_POSITION,
  nearest,
  pitchAt,
  positionAt,
  positionOf,
  type StaffClef,
} from '../notation/staffGeometry';
import { keyAlterations, KEY_SIGNATURES } from '../theory/keys';
import { formatPitch, parsePitch, valueBeats } from '../theory/pitch';

import { useValueName, ValueGlyph } from './RhythmPatternEditor';
import {
  asRest,
  audioOf,
  DURATIONS,
  filled,
  insertNote,
  measured,
  notesOf,
  removeNote,
  replaceNote,
  stepped,
  toggleKey,
  toScore,
  withPitch,
  type EditorNote,
} from './scoreModel';

type AccidentalMode = 'key' | 'sharp' | 'flat' | 'natural';
const ALTER: Record<Exclude<AccidentalMode, 'key'>, number> = { sharp: 1, flat: -1, natural: 0 };
const SIGN: Record<AccidentalMode, string> = { key: '—', sharp: '♯', flat: '♭', natural: '♮' };
const TIMES = ['2/4', '3/4', '4/4', '2/2', '3/8', '6/8', '9/8', '12/8'];
const CLEFS = ['treble', 'bass', 'percussion'] as const;
/** Where every sound of a one-line rhythm staff is written. */
const RHYTHM_KEY = 'B4';
const DURATION_KEYS: Record<string, Duration> = { '1': 'w', '2': 'h', '3': 'q', '4': '8', '5': '16' };

const control = 'h-10 rounded-lg border border-line bg-surface px-2 text-sm text-ink';
const tool = (pressed: boolean) =>
  cn(
    'inline-flex h-10 min-w-10 items-center justify-center rounded-lg border px-2 text-sm',
    'disabled:cursor-not-allowed disabled:opacity-40',
    pressed ? 'border-brand bg-brand-soft text-brand' : 'border-line bg-surface hover:bg-sunken',
  );

/**
 * What is drawn: the notes, the one being edited picked out, and an empty place
 * after the last one, where the next note is written.
 */
function drawn(
  frame: Pick<RenderScore, 'clef' | 'key'> & { time: string | null },
  notes: readonly EditorNote[],
  selected: number,
  placeholderLength: Duration,
): RenderScore {
  const { measures, problems } = measured(notes, frame.time);
  const starts = measures.map((_, at) =>
    measures.slice(0, at).reduce((count, measure) => count + measure.length, 0),
  );
  const result = measures.map((measure, at) =>
    measure.map(
      (note, offset): RenderNote => ({
        ...note,
        state: starts[at]! + offset === selected ? 'active' : undefined,
      }),
    ),
  );
  const placeholder: RenderNote = {
    keys: [],
    dur: placeholderLength,
    dots: 0,
    rest: false,
    empty: true,
    state: selected === notes.length ? 'active' : undefined,
  };
  const last = result.at(-1)!;
  const full =
    frame.time !== null && last.length > 0 && !problems.some((problem) => problem.kind === 'short');
  if (full) result.push([placeholder]);
  else last.push(placeholder);
  return { clef: frame.clef, key: frame.key, time: frame.time, measures: result };
}

interface ScoreEditorProps {
  value: Score;
  onChange: (score: Score) => void;
  /** What the fragment is, e.g. the label of the field it fills. */
  label: string;
  /** Tempo of "Listen", in quarter notes per minute. */
  tempo?: number;
}

/**
 * Writes a line of music on a staff.
 *
 * A click on the staff places a note of the chosen length at that pitch: on the
 * empty place at the end it adds one, on a note already there it moves it (or, in
 * chord mode, adds to it). Everything can be done from the keyboard too, and the
 * list under the staff names each note for those who cannot see the staff.
 */
export function ScoreEditor({ value, onChange, label, tempo = 80 }: ScoreEditorProps) {
  const { t } = useTranslation('music');
  const formatter = useMusicFormatter();
  const valueName = useValueName();
  const overlayRef = useRef<HTMLDivElement>(null);
  const [layout, setLayout] = useState<ScoreLayout | null>(null);
  const notes = useMemo(() => notesOf(value), [value]);
  // The place being edited: a note, or `notes.length` for the empty place after the last.
  const [cursor, setCursor] = useState(notes.length);
  const [length, setLength] = useState<{ dur: Duration; dots: number }>({ dur: 'q', dots: 0 });
  const [resting, setResting] = useState(false);
  const [accidental, setAccidental] = useState<AccidentalMode>('key');
  const [chord, setChord] = useState(false);

  const selected = Math.min(cursor, notes.length);
  const current = notes[selected];
  const rhythmOnly = value.clef === 'percussion';
  const clef: StaffClef = value.clef === 'bass' ? 'bass' : 'treble';
  const alterations = useMemo(() => keyAlterations(value.key ?? 'C'), [value.key]);
  const frame = { clef: value.clef, key: value.key ?? 'C', time: value.time ?? null };
  const { problems } = measured(notes, frame.time);

  const commit = (next: EditorNote[], at = selected) => {
    onChange(toScore(frame, next));
    setCursor(Math.max(0, Math.min(at, next.length)));
  };

  const pitchAtPosition = (position: number, mode: AccidentalMode = accidental): string => {
    if (rhythmOnly) return RHYTHM_KEY;
    const natural = pitchAt(clef, position);
    const alter = mode === 'key' ? (alterations[natural.letter] ?? 0) : ALTER[mode];
    return formatPitch({ ...natural, alter });
  };

  const fresh = (position: number): EditorNote =>
    resting
      ? { keys: [], rest: true, ...length }
      : { keys: [pitchAtPosition(position)], rest: false, ...length };

  /** Write at a place on the staff: add at the end, or change the note that is there. */
  const place = (index: number, position: number) => {
    const target = notes[index];
    if (!target) return commit([...notes, fresh(position)], notes.length + 1);
    const key = pitchAtPosition(position);
    commit(replaceNote(notes, index, chord ? toggleKey(target, key) : withPitch(target, key)), index);
  };

  const step = (steps: number) => {
    if (rhythmOnly) return;
    if (!current) return commit([...notes, fresh(MIDDLE_POSITION)], notes.length);
    if (current.rest) {
      return commit(replaceNote(notes, selected, withPitch(current, pitchAtPosition(MIDDLE_POSITION))));
    }
    const top = positionOf(clef, parsePitch(current.keys.at(-1)!));
    const bottom = positionOf(clef, parsePitch(current.keys[0]!));
    // Stay within what the staff can show: two ledger lines either way.
    if (clampPosition(top - steps) !== top - steps || clampPosition(bottom - steps) !== bottom - steps) {
      return;
    }
    commit(replaceNote(notes, selected, stepped(current, steps)));
  };

  const remove = () => {
    if (notes.length === 0) return;
    const index = current ? selected : notes.length - 1;
    commit(removeNote(notes, index), index);
  };

  const chooseLength = (next: { dur: Duration; dots: number }) => {
    setLength(next);
    if (current) commit(replaceNote(notes, selected, { ...current, ...next }));
  };

  const chooseResting = (next: boolean) => {
    setResting(next);
    if (!current) return;
    const changed = next
      ? asRest(current)
      : withPitch(current, pitchAtPosition(MIDDLE_POSITION));
    commit(replaceNote(notes, selected, changed));
  };

  const chooseAccidental = (next: AccidentalMode) => {
    setAccidental(next);
    // Re-spell the note being edited, so the button also works after placing it.
    if (!current || current.rest || rhythmOnly) return;
    const keys = current.keys.map((key) => pitchAtPosition(positionOf(clef, parsePitch(key)), next));
    commit(replaceNote(notes, selected, { ...current, keys }));
  };

  const select = (index: number) => {
    setCursor(index);
    const target = notes[index];
    // The tools show what the note is, so that changing one thing keeps the rest.
    if (target) {
      setLength({ dur: target.dur, dots: target.dots });
      setResting(target.rest);
    }
  };

  const score = useMemo(
    () => drawn(frame, notes, selected, length.dur),
    // The frame is rebuilt on every render; its parts are what matters.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [frame.clef, frame.key, frame.time, notes, selected, length.dur],
  );

  const locate = (event: PointerEvent<HTMLDivElement>) => {
    const overlay = overlayRef.current;
    if (!overlay || !layout) return null;
    const box = overlay.getBoundingClientRect();
    const places = Array.from({ length: notes.length + 1 }, (_, index) => index);
    return {
      index: nearest(layout.noteX, places, event.clientX - box.left),
      position: positionAt(event.clientY - box.top, layout),
    };
  };

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const actions: Record<string, () => void> = {
      ArrowUp: () => step(1),
      ArrowDown: () => step(-1),
      ArrowLeft: () => select(Math.max(0, selected - 1)),
      ArrowRight: () => select(Math.min(notes.length, selected + 1)),
      Backspace: remove,
      Delete: remove,
      '.': () => chooseLength({ ...length, dots: (length.dots + 1) % 3 }),
      r: () => chooseResting(!resting),
    };
    const duration = DURATION_KEYS[event.key];
    const action = duration ? () => chooseLength({ dur: duration, dots: 0 }) : actions[event.key];
    if (!action || event.ctrlKey || event.metaKey || event.altKey) return;
    event.preventDefault();
    action();
  };

  const describe = (note: EditorNote) => {
    const how = valueName(note);
    return note.rest ? how : `${note.keys.map((key) => formatter.note(key)).join(' + ')}, ${how}`;
  };

  return (
    <fieldset className="space-y-3">
      <legend className="mb-1 text-sm font-medium">{label}</legend>

      <div className="flex flex-wrap items-end gap-3">
        <label className="space-y-1">
          <span className="block text-xs text-muted">{t('editor.score.clef')}</span>
          <select
            value={frame.clef}
            onChange={(event) => onChange({ ...toScore(frame, notes), clef: event.target.value as Score['clef'] })}
            className={control}
          >
            {CLEFS.map((option) => (
              <option key={option} value={option}>
                {t(`clef.${option}`)}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1">
          <span className="block text-xs text-muted">{t('editor.score.key')}</span>
          <select
            value={frame.key}
            onChange={(event) => onChange({ ...toScore(frame, notes), key: event.target.value })}
            className={control}
          >
            {[...new Set([...KEY_SIGNATURES, frame.key])].map((key) => (
              <option key={key} value={key}>
                {key.replace('#', '♯').replace(/(?<=[A-G])b/, '♭')}
              </option>
            ))}
          </select>
        </label>
        <label className="space-y-1">
          <span className="block text-xs text-muted">{t('editor.score.time')}</span>
          <select
            value={frame.time ?? ''}
            onChange={(event) => onChange(toScore({ ...frame, time: event.target.value || null }, notes))}
            className={control}
          >
            <option value="">{t('editor.score.noTime')}</option>
            {[...new Set([...TIMES, ...(frame.time ? [frame.time] : [])])].map((time) => (
              <option key={time} value={time}>
                {time}
              </option>
            ))}
          </select>
        </label>
        <PlayButton audio={audioOf(notes, tempo)} size="sm" variant="secondary" />
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <div role="group" aria-label={t('editor.score.length')} className="flex gap-1">
          {DURATIONS.map((dur) => (
            <button
              key={dur}
              type="button"
              aria-pressed={length.dur === dur}
              aria-label={formatter.token(`duration:${dur}`)}
              title={formatter.token(`duration:${dur}`)}
              className={cn(tool(length.dur === dur), 'text-2xl')}
              onClick={() => chooseLength({ dur, dots: length.dots })}
            >
              <ValueGlyph value={{ dur, dots: 0, rest: resting }} />
            </button>
          ))}
        </div>
        <button
          type="button"
          aria-pressed={length.dots > 0}
          className={tool(length.dots > 0)}
          onClick={() => chooseLength({ ...length, dots: (length.dots + 1) % 3 })}
        >
          {t('editor.rhythm.dotted', { count: length.dots })}
        </button>
        <button
          type="button"
          aria-pressed={resting}
          className={tool(resting)}
          onClick={() => chooseResting(!resting)}
        >
          {t('editor.score.rest')}
        </button>
        {rhythmOnly ? null : (
          <>
            <div role="group" aria-label={t('staff.accidental')} className="flex gap-1">
              {(['key', 'sharp', 'flat', 'natural'] as const).map((option) => (
                <button
                  key={option}
                  type="button"
                  aria-pressed={accidental === option}
                  aria-label={t(`staff.accidentals.${option}`)}
                  title={t(`staff.accidentals.${option}`)}
                  className={cn(tool(accidental === option), 'text-lg')}
                  onClick={() => chooseAccidental(option)}
                >
                  {SIGN[option]}
                </button>
              ))}
            </div>
            <button
              type="button"
              aria-pressed={chord}
              className={tool(chord)}
              title={t('editor.score.chordHint')}
              onClick={() => setChord(!chord)}
            >
              {t('editor.score.chord')}
            </button>
          </>
        )}
      </div>

      <div className="relative rounded-xl border border-line bg-surface">
        <ScoreView score={score} label={label} onLayout={setLayout} />
        <div
          ref={overlayRef}
          role="group"
          tabIndex={0}
          aria-label={t('editor.score.staff')}
          className="absolute inset-0 cursor-crosshair touch-manipulation"
          onKeyDown={onKeyDown}
          onPointerUp={(event) => {
            if (event.button !== 0) return;
            const hit = locate(event);
            if (hit) place(hit.index, hit.position);
          }}
        />
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <button type="button" className={tool(false)} disabled={rhythmOnly} onClick={() => step(1)}>
          ▲<span className="sr-only">{t('staff.up')}</span>
        </button>
        <button type="button" className={tool(false)} disabled={rhythmOnly} onClick={() => step(-1)}>
          ▼<span className="sr-only">{t('staff.down')}</span>
        </button>
        <button
          type="button"
          className={tool(false)}
          onClick={() => commit(insertNote(notes, selected, fresh(MIDDLE_POSITION)), selected)}
        >
          {t(current ? 'editor.score.insert' : 'editor.score.add')}
        </button>
        <button type="button" className={tool(false)} disabled={notes.length === 0} onClick={remove}>
          {t('editor.score.delete')}
        </button>
        <button
          type="button"
          className={tool(false)}
          disabled={notes.length === 0}
          onClick={() => commit([], 0)}
        >
          {t('editor.rhythm.clear')}
        </button>
      </div>

      <ol aria-label={t('editor.score.notes')} className="flex flex-wrap gap-1">
        {notes.map((note, index) => (
          <li key={index}>
            <button
              type="button"
              aria-pressed={index === selected}
              className={cn(tool(index === selected), 'h-8 text-xs')}
              onClick={() => select(index)}
            >
              {index + 1}. {describe(note)}
            </button>
          </li>
        ))}
        <li>
          <button
            type="button"
            aria-pressed={selected === notes.length}
            className={cn(tool(selected === notes.length), 'h-8 text-xs')}
            onClick={() => select(notes.length)}
          >
            {t('editor.score.end')}
          </button>
        </li>
      </ol>

      {problems.map((problem) => (
        <p key={`${problem.measure}-${problem.kind}`} role="status" className="text-sm text-warn">
          {t(`editor.score.${problem.kind}`, {
            measure: problem.measure,
            beats: Number(problem.beats.toFixed(2)),
            expected: problem.expected,
          })}{' '}
          {problem.kind === 'short' ? (
            <button
              type="button"
              className="font-medium text-brand underline"
              onClick={() => commit(filled(notes, frame.time), notes.length)}
            >
              {t('editor.score.fill')}
            </button>
          ) : null}
        </p>
      ))}
      <p className="text-xs text-muted">
        {t('editor.score.hint', { beats: notes.reduce((sum, note) => sum + valueBeats(note), 0) })}
      </p>
    </fieldset>
  );
}
