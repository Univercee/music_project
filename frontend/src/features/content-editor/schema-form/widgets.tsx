/**
 * The pickers behind `x-widget`: what a field is edited with when a plain input
 * would not do. The server names the widget; this registry supplies it.
 *
 * To add one, write the component and enter it in `WIDGETS` (for a single value)
 * or `LIST_WIDGETS` (for a list whose items carry the mark). A name that is not
 * here is not an error: the form falls back to the field's plain type.
 */
import type { ComponentType } from 'react';
import { useTranslation } from 'react-i18next';

import { NoteListPicker, NotePicker } from '@/music/editor/NotePicker';
import { RhythmPatternEditor } from '@/music/editor/RhythmPatternEditor';
import { ScoreEditor } from '@/music/editor/ScoreEditor';
import { cellOf, valuesOf } from '@/music/editor/scoreModel';
import { useMusicFormatter } from '@/music/i18n/MusicI18n';
import { KEY_SIGNATURES } from '@/music/theory/keys';
import type { RhythmValue, Score } from '@/shared/api/types';
import { Button } from '@/shared/ui/Button';

import { ItemControls, Select, TextInput } from '../fields';

import type { JsonSchema } from './schema';

export interface WidgetProps {
  label: string;
  value: unknown;
  onChange: (value: unknown) => void;
  schema: JsonSchema;
  /** The object the field belongs to: some pickers look at a neighbouring field. */
  parent: Record<string, unknown>;
  /** The whole exercise or generator settings being edited. */
  root: Record<string, unknown>;
}

const text = (value: unknown, fallback = ''): string => (typeof value === 'string' ? value : fallback);
const list = <Item,>(value: unknown): Item[] => (Array.isArray(value) ? (value as Item[]) : []);

function NoteWidget({ label, value, onChange }: WidgetProps) {
  return <NotePicker label={label} value={text(value, 'C4')} onChange={onChange} />;
}

function IntervalWidget({ label, value, onChange }: WidgetProps) {
  const intervals = useMusicFormatter()
    .terms()
    .filter((term) => term.kind === 'interval');
  const current = text(value);
  const options = intervals.map((term) => ({ value: term.id, label: term.name }));
  if (current && !options.some((option) => option.value === current)) {
    options.push({ value: current, label: current });
  }
  return <Select label={label} value={current} options={options} onChange={onChange} className="w-56" />;
}

const pretty = (key: string) => key.replace('#', '♯').replace(/(?<=[A-G])b/, '♭');

function KeyWidget({ label, value, onChange }: WidgetProps) {
  const current = text(value, 'C');
  return (
    <Select
      label={label}
      value={current}
      options={[...new Set([...KEY_SIGNATURES, current])].map((key) => ({ value: key, label: pretty(key) }))}
      onChange={onChange}
      className="w-28"
    />
  );
}

const TIMES = ['2/4', '3/4', '4/4', '2/2', '3/8', '6/8', '9/8', '12/8'];

function TimeWidget({ label, value, onChange }: WidgetProps) {
  const current = text(value, '4/4');
  return (
    <Select
      label={label}
      value={current}
      options={[...new Set([...TIMES, current])].map((time) => ({ value: time, label: time }))}
      onChange={onChange}
      className="w-28"
    />
  );
}

function ScoreWidget({ label, value, onChange, parent }: WidgetProps) {
  const score = (value ?? { clef: 'treble', key: 'C', time: null, measures: [[]] }) as Score;
  const tempo = typeof parent.tempo === 'number' ? parent.tempo : undefined;
  return <ScoreEditor label={label} value={score} onChange={onChange} tempo={tempo} />;
}

const TOKEN_KINDS = ['note', 'interval', 'chord', 'scale', 'duration', 'term'] as const;

/** A music token: what kind of thing is named, and which one. */
function MusicTokenWidget({ label, value, onChange }: WidgetProps) {
  const { t } = useTranslation('admin');
  const terms = useMusicFormatter().terms();
  const current = text(value, 'interval:M3');
  const separator = current.indexOf(':');
  const kind = current.slice(0, separator);
  const id = current.slice(separator + 1);
  const ofKind = (wanted: string) => terms.filter((term) => term.kind === wanted);

  const choose = (next: string) => {
    if (next === 'note') return onChange('note:C4');
    onChange(`${next}:${ofKind(next)[0]?.id ?? ''}`);
  };
  const options = ofKind(kind).map((term) => ({ value: term.id, label: term.name }));
  if (id && !options.some((option) => option.value === id)) options.push({ value: id, label: id });

  return (
    <fieldset>
      <legend className="mb-1 text-sm font-medium">{label}</legend>
      <div className="flex flex-wrap items-end gap-2">
        <Select
          label={t('schema.tokenKind')}
          value={kind}
          options={TOKEN_KINDS.map((option) => ({ value: option, label: t(`schema.tokens.${option}`) }))}
          onChange={choose}
          className="w-40"
        />
        {kind === 'note' ? (
          <TextInput
            label={t('schema.tokenNote')}
            hint={t('schema.tokenNoteHint')}
            value={id}
            onChange={(next) => onChange(`note:${next}`)}
            className="w-40"
          />
        ) : (
          <Select
            label={t('schema.tokenValue')}
            value={id}
            options={options}
            onChange={(next) => onChange(`${kind}:${next}`)}
            className="w-64"
          />
        )}
      </div>
    </fieldset>
  );
}

/** Which options of a question are right: chosen among the options it has. */
function OptionIdsWidget({ label, value, onChange, root }: WidgetProps) {
  const { t } = useTranslation('admin');
  const data = (root.data ?? {}) as { options?: { id?: string }[] };
  const ids = (data.options ?? []).map((option) => option.id ?? '').filter(Boolean);
  const chosen = list<string>(value);
  const toggle = (id: string, on: boolean) =>
    onChange(on ? ids.filter((known) => known === id || chosen.includes(known)) : chosen.filter((x) => x !== id));
  return (
    <fieldset>
      <legend className="mb-1 text-sm font-medium">{label}</legend>
      {ids.length === 0 ? <p className="text-sm text-muted">{t('schema.noOptions')}</p> : null}
      <div className="flex flex-wrap gap-x-5 gap-y-2">
        {ids.map((id) => (
          <label key={id} className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={chosen.includes(id)}
              onChange={(event) => toggle(id, event.target.checked)}
              className="size-4 accent-brand"
            />
            {id}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function PaletteWidget({ label, value, onChange }: WidgetProps) {
  return <RhythmPatternEditor label={label} value={list<RhythmValue>(value)} onChange={onChange} unique />;
}

export const WIDGETS: Record<string, ComponentType<WidgetProps>> = {
  note: NoteWidget,
  interval: IntervalWidget,
  key: KeyWidget,
  time: TimeWidget,
  score: ScoreWidget,
  'music-token': MusicTokenWidget,
  'option-ids': OptionIdsWidget,
  'rhythm-palette': PaletteWidget,
};

// ------------------------------------------------------- lists of marked items

function NoteListWidget({ label, value, onChange, schema }: WidgetProps) {
  return (
    <NoteListPicker
      label={label}
      value={list<string>(value)}
      onChange={onChange}
      min={schema.minItems ?? 0}
      max={schema.maxItems ?? 8}
    />
  );
}

/** A pool of intervals: any of those the glossary names. */
function IntervalSetWidget({ label, value, onChange }: WidgetProps) {
  const intervals = useMusicFormatter()
    .terms()
    .filter((term) => term.kind === 'interval');
  const chosen = list<string>(value);
  const known = new Set(intervals.map((term) => term.id));
  const all = [...intervals.map((term) => ({ id: term.id, name: term.name })), ...chosen.filter((id) => !known.has(id)).map((id) => ({ id, name: id }))];
  return (
    <fieldset>
      <legend className="mb-1 text-sm font-medium">{label}</legend>
      <div className="grid gap-x-5 gap-y-2 sm:grid-cols-2 lg:grid-cols-3">
        {all.map((interval) => (
          <label key={interval.id} className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={chosen.includes(interval.id)}
              onChange={(event) =>
                onChange(
                  event.target.checked
                    ? all.map((item) => item.id).filter((id) => id === interval.id || chosen.includes(id))
                    : chosen.filter((id) => id !== interval.id),
                )
              }
              className="size-4 accent-brand"
            />
            {interval.name}
          </label>
        ))}
      </div>
    </fieldset>
  );
}

function RhythmWidget({ label, value, onChange, parent }: WidgetProps) {
  const time = typeof parent.time === 'string' ? parent.time : '4/4';
  return <RhythmPatternEditor label={label} value={list<RhythmValue>(value)} onChange={onChange} time={time} />;
}

/** The building blocks a rhythm generator draws from: each a short rhythm of its own. */
function CellListWidget({ label, value, onChange, schema }: WidgetProps) {
  const { t } = useTranslation('admin');
  const cells = list<string>(value);
  const least = schema.minItems ?? 0;
  return (
    <fieldset>
      <legend className="mb-1 text-sm font-medium">{label}</legend>
      <p className="mb-2 text-xs text-muted">{t('schema.cellsHint')}</p>
      <ol className="space-y-3">
        {cells.map((cell, index) => {
          const name = t('schema.cell', { number: index + 1 });
          return (
            <li key={index} className="rounded-xl border border-line p-3">
              <div className="flex items-start justify-between gap-3">
                <RhythmPatternEditor
                  label={name}
                  value={valuesOf(cell)}
                  maxDots={1}
                  onChange={(values) =>
                    onChange(cells.map((old, at) => (at === index ? cellOf(values) : old)))
                  }
                />
                <ItemControls
                  name={name}
                  index={index}
                  count={cells.length}
                  onMove={(delta) => {
                    const next = [...cells];
                    const [moved] = next.splice(index, 1);
                    next.splice(index + delta, 0, moved!);
                    onChange(next);
                  }}
                  onRemove={
                    cells.length > least ? () => onChange(cells.filter((_, at) => at !== index)) : undefined
                  }
                />
              </div>
            </li>
          );
        })}
      </ol>
      <Button variant="secondary" size="sm" className="mt-2" onClick={() => onChange([...cells, 'q'])}>
        {t('schema.addCell')}
      </Button>
    </fieldset>
  );
}

/** Keyed by the `x-widget` of a list's items. */
export const LIST_WIDGETS: Record<string, ComponentType<WidgetProps>> = {
  note: NoteListWidget,
  interval: IntervalSetWidget,
  'rhythm-value': RhythmWidget,
  'rhythm-cell': CellListWidget,
};

/** Every widget name this editor has something for. */
export const KNOWN_WIDGETS: ReadonlySet<string> = new Set([
  ...Object.keys(WIDGETS),
  ...Object.keys(LIST_WIDGETS),
]);
