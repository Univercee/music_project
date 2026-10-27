/**
 * The pickers behind `x-widget`: what a field is edited with when a plain input
 * would not do. The server names the widget; this registry supplies it.
 *
 * To add one, write the component and enter it in `WIDGETS` (for a single value)
 * or `LIST_WIDGETS` (for a list whose items carry the mark). A name that is not
 * here is not an error: the form falls back to the field's plain type.
 */
import { useEffect, useId, type ComponentType } from 'react';
import { useTranslation } from 'react-i18next';

import { NoteListPicker, NotePicker } from '@/music/editor/NotePicker';
import { RhythmPatternEditor } from '@/music/editor/RhythmPatternEditor';
import { ScoreEditor } from '@/music/editor/ScoreEditor';
import { cellOf, valuesOf } from '@/music/editor/scoreModel';
import { useMusicFormatter } from '@/music/i18n/MusicI18n';
import { KEY_SIGNATURES } from '@/music/theory/keys';
import type { RhythmValue, Score } from '@/shared/api/types';
import { Button } from '@/shared/ui/Button';
import { cn } from '@/shared/lib/cn';
import { Radio } from '@/shared/ui/primitives';

import { useEditLanguage } from '../EditorContext';
import { Checkbox, Foldable, ItemControls, Select, TextInput } from '../fields';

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

  // The field's own name is said by the switch that turns it on: no heading of its own.
  // A note is typed, with a hint under it: then the fields line up at the top.
  return (
    <fieldset aria-label={label}>
      <div className={cn('flex flex-wrap gap-2', kind === 'note' ? 'items-start' : 'items-end')}>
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
            hideLabel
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

interface OptionSpec {
  id?: string;
  text?: { $t?: Record<string, string> } | null;
  music?: string | null;
}

const optionsOf = (root: Record<string, unknown>): OptionSpec[] =>
  list<OptionSpec>((root.data as { options?: unknown } | undefined)?.options);

/** An id no other option of the question has: a, b, c… */
export function freshOptionId(taken: readonly string[]): string {
  for (let index = 0; ; index += 1) {
    const id = index < 26 ? String.fromCharCode(97 + index) : `o${index}`;
    if (!taken.includes(id)) return id;
  }
}

/**
 * The id of an option of a question. Not shown: the author names options by their
 * place. A new option gets one here, the first free letter, since the answer refers
 * to options by id.
 */
function OptionIdWidget({ value, onChange, root }: WidgetProps) {
  const missing = typeof value !== 'string' || value === '';
  const taken = optionsOf(root)
    .map((option) => option.id ?? '')
    .filter(Boolean);
  const fresh = missing ? freshOptionId(taken) : '';
  useEffect(() => {
    if (fresh) onChange(fresh);
    // Once, for an option that has no id yet.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [fresh]);
  return null;
}

/**
 * Which options of a question are right, among those it has, named by their place.
 * Unless the question takes several answers, choosing one replaces the other: a
 * question with one right answer cannot be saved with two.
 */
function OptionIdsWidget({ label, value, onChange, root }: WidgetProps) {
  const { t } = useTranslation('admin');
  const formatter = useMusicFormatter();
  const language = useEditLanguage();
  const name = useId();
  const options = optionsOf(root).filter((option) => option.id);
  const ids = options.map((option) => option.id!);
  const multiple = Boolean((root.data as { multiple?: unknown } | undefined)?.multiple);
  const chosen = list<string>(value).filter((id) => ids.includes(id));
  const single = multiple ? chosen : chosen.slice(0, 1);
  const stale = single.length !== list<string>(value).length;
  useEffect(() => {
    // Ids that no longer exist, or a second answer left from when several were allowed.
    if (stale) onChange(single);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [stale]);

  const caption = (option: OptionSpec, index: number) => {
    const texts = option.text?.$t ?? {};
    const shown = (language && texts[language.locale]) || Object.values(texts).find(Boolean) || '';
    const music = option.music ? (formatter.term(option.music)?.name ?? option.music) : '';
    const what = (shown || music).trim();
    return what ? t('schema.optionNumbered', { number: index + 1, text: what }) : t('schema.optionNumber', { number: index + 1 });
  };
  const toggle = (id: string, on: boolean) =>
    onChange(on ? ids.filter((known) => known === id || single.includes(known)) : single.filter((x) => x !== id));
  return (
    <Foldable label={label}>
      {ids.length === 0 ? <p className="text-sm text-muted">{t('schema.noOptions')}</p> : null}
      <div className="flex flex-col gap-y-2">
        {options.map((option, index) =>
          multiple ? (
            <Checkbox
              key={option.id}
              label={caption(option, index)}
              checked={single.includes(option.id!)}
              onChange={(checked) => toggle(option.id!, checked)}
            />
          ) : (
            <Radio
              key={option.id}
              name={name}
              label={caption(option, index)}
              checked={single.includes(option.id!)}
              onChange={() => onChange([option.id!])}
            />
          ),
        )}
      </div>
    </Foldable>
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
  'option-id': OptionIdWidget,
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
    <Foldable label={label}>
      <div className="grid gap-x-5 gap-y-2 sm:grid-cols-2 lg:grid-cols-3">
        {all.map((interval) => (
          <Checkbox
            key={interval.id}
            label={interval.name}
            checked={chosen.includes(interval.id)}
            onChange={(checked) =>
              onChange(
                checked
                  ? all.map((item) => item.id).filter((id) => id === interval.id || chosen.includes(id))
                  : chosen.filter((id) => id !== interval.id),
              )
            }
          />
        ))}
      </div>
    </Foldable>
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
    <Foldable label={label}>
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
    </Foldable>
  );
}

/** Keyed by the `x-widget` of a list's items. */
export const LIST_WIDGETS: Record<string, ComponentType<WidgetProps>> = {
  note: NoteListWidget,
  interval: IntervalSetWidget,
  'rhythm-value': RhythmWidget,
  'rhythm-cell': CellListWidget,
};

/** Widgets that show nothing: their field is filled in by itself and takes no room. */
export const HIDDEN_WIDGETS: ReadonlySet<string> = new Set(['option-id']);

/** Every widget name this editor has something for. */
export const KNOWN_WIDGETS: ReadonlySet<string> = new Set([
  ...Object.keys(WIDGETS),
  ...Object.keys(LIST_WIDGETS),
]);
