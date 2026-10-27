import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { DraftAssessment, DraftItemSource, LocalizedText } from '@/shared/api/types';
import { Button } from '@/shared/ui/Button';
import { Toggle } from '@/shared/ui/primitives';

import { clone, moved, replaced, without } from './draft';
import { useEditLanguage, useEditorEnv } from './EditorContext';
import {
  Checkbox,
  ChoiceCards,
  ItemControls,
  JsonField,
  LocalizedField,
  MoreSettings,
  NumberInput,
  Select,
  useFolding,
} from './fields';
import { ItemPreview } from './ItemPreview';
import type { JsonSchema } from './schema-form/schema';
import { SchemaForm } from './schema-form/SchemaForm';

type Json = Record<string, unknown>;
type Mode = 'exercise' | 'generator';

/** What an author writes by hand: a question with options to choose from. */
const QUESTION = 'theory-choice';

/** Exercise types by what they train, in the order an author looks for them. */
const TYPE_GROUPS: readonly { name: string; types: readonly string[] }[] = [
  { name: 'question', types: ['theory-choice'] },
  { name: 'notes', types: ['note-identify', 'note-place'] },
  { name: 'intervals', types: ['interval-build', 'interval-ear'] },
  { name: 'chords', types: ['chord-build', 'chord-ear'] },
  { name: 'scales', types: ['scale-ear'] },
  { name: 'dictation', types: ['melodic-dictation'] },
  { name: 'rhythm', types: ['rhythm-tap', 'rhythm-dictation'] },
];

/**
 * The available types, grouped. A type the groups do not know (the server added it)
 * still appears, under "other": nothing the server offers is hidden.
 */
export function typeGroups(available: readonly string[]): { name: string; types: string[] }[] {
  const known = new Set(TYPE_GROUPS.flatMap((group) => group.types));
  const groups = TYPE_GROUPS.map((group) => ({
    name: group.name,
    types: group.types.filter((type) => available.includes(type)),
  }));
  groups.push({ name: 'other', types: available.filter((type) => !known.has(type)) });
  return groups.filter((group) => group.types.length > 0);
}

/** Anything that carries either one authored exercise or a generator of several. */
interface Source {
  exercise?: DraftItemSource['exercise'];
  generator?: DraftItemSource['generator'];
}

interface ItemEditorProps<Item extends Source> {
  item: Item;
  onChange: (item: Item) => void;
}

/**
 * Chooses what a practice step or test item is: one ready-made exercise, or a
 * generator that deals fresh exercises every time. Picking a type inserts a valid
 * template from the server; its settings are then edited in a form built from the
 * type's schema. The same settings can always be opened as JSON instead.
 */
export function ItemEditor<Item extends Source>({ item, onChange }: ItemEditorProps<Item>) {
  const { t } = useTranslation('admin');
  const { templates, exerciseTypes } = useEditorEnv();
  const [asJson, setAsJson] = useState(false);
  const mode: Mode = item.generator ? 'generator' : 'exercise';
  const spec = (item.generator ?? item.exercise ?? {}) as Json;
  const type = typeof spec.type === 'string' ? spec.type : '';
  const pool = (kind: Mode) => (kind === 'generator' ? templates.generators : templates.exercises);
  const schema = (exerciseTypes?.types[type]?.[mode] ?? null) as JsonSchema | null;
  const form = schema !== null && !asJson;

  /** Replace the item's content, keeping whatever else the item holds (a step's id and title). */
  const put = (kind: Mode, value: Json) => {
    const { exercise: _exercise, generator: _generator, ...rest } = item;
    onChange({ ...rest, [kind]: value } as unknown as Item);
  };

  const choose = (kind: Mode, wanted: string) => {
    const available = pool(kind);
    const name = wanted in available ? wanted : (Object.keys(available)[0] ?? '');
    const template = available[name];
    if (template) put(kind, clone(template));
  };

  return (
    <div className="space-y-4">
      <ChoiceCards
        label={t('fields.source')}
        value={mode}
        groups={[
          {
            options: [
              { value: 'exercise', label: t('items.exercise'), hint: t('items.exerciseHint') },
              { value: 'generator', label: t('items.generator'), hint: t('items.generatorHint') },
            ],
          },
        ]}
        // What an author writes by hand is a question with options; a trainer is of any type.
        onChange={(kind) => choose(kind, kind === 'exercise' ? QUESTION : type)}
      />
      <ChoiceCards
        label={t('fields.type')}
        // A question with options is a type of its own: nothing else to choose.
        value={mode === 'generator' ? type : ''}
        disabled={mode === 'exercise'}
        hint={mode === 'exercise' ? t('items.typeForTrainer') : undefined}
        groups={typeGroups(Object.keys(pool('generator'))).map((group) => ({
          title: t(`schema.groups.${group.name}`),
          options: group.types.map((name) => ({
            value: name,
            label: t(`schema.types.${name}`, { defaultValue: name }),
            hint: t(`schema.typeHints.${name}`, { defaultValue: '' }) || undefined,
          })),
        }))}
        onChange={(name) => choose(mode, name)}
      />
      {mode === 'generator' ? (
        <NumberInput
          label={t('fields.count')}
          value={typeof spec.count === 'number' ? spec.count : 1}
          min={1}
          max={30}
          onChange={(count) => put('generator', { ...spec, count })}
          className="w-40"
        />
      ) : null}

      {mode === 'generator' ? (
        form ? (
          <SchemaForm
            // The settings of a generator are its `params`; `count` is edited above.
            schema={{ ...(schema.properties?.params ?? {}), $defs: schema.$defs ?? {} }}
            value={(spec.params ?? {}) as Json}
            onChange={(params) => put('generator', { ...spec, params })}
          />
        ) : (
          <JsonField
            label={t('fields.params')}
            hint={t('fields.paramsHint')}
            value={spec.params ?? {}}
            onChange={(params) => put('generator', { ...spec, params })}
          />
        )
      ) : (
        <ExerciseFields spec={spec} schema={form ? schema : null} onChange={(next) => put('exercise', next)} />
      )}

      {schema ? (
        <MoreSettings summary={asJson ? t('schema.json') : undefined} open={asJson}>
          <button
            type="button"
            aria-pressed={asJson}
            onClick={() => setAsJson(!asJson)}
            className="h-10 rounded-lg border border-line bg-surface px-3 text-sm hover:bg-sunken aria-pressed:border-brand aria-pressed:bg-brand-soft aria-pressed:text-brand"
          >
            {t('schema.json')}
          </button>
        </MoreSettings>
      ) : null}

      {/* Keyed by what the item is: a preview of another type of exercise would mislead. */}
      <ItemPreview key={`${mode}:${type}`} item={{ [mode]: spec }} />
    </div>
  );
}

interface ExerciseFieldsProps {
  spec: Json;
  /** Null: no form for this exercise, its settings are edited as JSON. */
  schema: JsonSchema | null;
  onChange: (spec: Json) => void;
}

function ExerciseFields({ spec, schema, onChange }: ExerciseFieldsProps) {
  const { t } = useTranslation('admin');
  const { type, prompt, ...settings } = spec;
  return (
    <>
      <LocalizedField
        label={t('fields.prompt')}
        hint={t('fields.promptHint')}
        placeholder={t('fields.promptPlaceholder')}
        value={prompt as LocalizedText | null | undefined}
        onChange={(next) => onChange({ ...spec, prompt: next })}
      />
      {schema ? (
        <SchemaForm schema={schema} value={spec} onChange={onChange} omit={['type', 'prompt']} />
      ) : (
        <JsonField
          label={t('fields.settings')}
          hint={t('fields.settingsHint')}
          rows={8}
          value={settings}
          onChange={(next) => onChange({ type, prompt, ...(next as Json) })}
        />
      )}
    </>
  );
}

interface AssessmentEditorProps {
  assessment: DraftAssessment;
  onChange: (assessment: DraftAssessment) => void;
  /** What taking in practice means here: the lesson's, or the lessons' of a topic. */
  includeLabel: string;
  includeHint: string;
}

const FEEDBACK = ['on_finish', 'immediate'] as const;

/** The graded set after a lesson (its test) or a topic (its check). */
export function AssessmentEditor({ assessment, onChange, includeLabel, includeHint }: AssessmentEditorProps) {
  const { t } = useTranslation('admin');
  const { templates } = useEditorEnv();
  const language = useEditLanguage();
  const folding = useFolding();
  const items = assessment.items ?? [];
  const included = assessment.includePractice ?? false;
  /** What an item is, for its folded line: the question it asks, or the trainer's type. */
  const describe = (item: DraftItemSource) => {
    if (item.generator) {
      const type = String((item.generator as Json).type ?? '');
      return t('items.trainerOf', { type: t(`schema.types.${type}`, { defaultValue: type }) });
    }
    const prompt = ((item.exercise as Json | undefined)?.prompt ?? {}) as LocalizedText;
    const texts = prompt.$t ?? {};
    return (language && texts[language.locale]) || Object.values(texts).find(Boolean) || t('items.exercise');
  };
  const setItems = (next: DraftItemSource[]) => onChange({ ...assessment, items: next });

  const percent = Math.round((assessment.passScore ?? 0.8) * 100);
  const feedback = assessment.feedback ?? 'on_finish';
  const shuffle = assessment.shuffle ?? false;
  const summary = [
    t('more.passFrom', { percent }),
    t(`more.feedback.${feedback}`),
    t(shuffle ? 'more.shuffled' : 'more.inOrder'),
  ].join(' · ');

  return (
    <div className="space-y-4">
      <Toggle
        label={includeLabel}
        description={includeHint}
        checked={included}
        onChange={(includePractice) => onChange({ ...assessment, includePractice })}
      />
      <MoreSettings summary={summary}>
        <div className="flex flex-wrap items-end gap-4">
          <NumberInput
            label={t('fields.passScore')}
            value={percent}
            min={1}
            max={100}
            onChange={(next) => onChange({ ...assessment, passScore: next / 100 })}
            className="w-36"
          />
          <Select
            label={t('fields.feedback')}
            value={feedback}
            options={FEEDBACK.map((value) => ({ value, label: t(`feedback.${value}`) }))}
            onChange={(next) => onChange({ ...assessment, feedback: next })}
            className="w-72"
          />
          <Checkbox
            label={t('fields.shuffle')}
            checked={shuffle}
            onChange={(next) => onChange({ ...assessment, shuffle: next })}
          />
        </div>
      </MoreSettings>

      {items.length === 0 ? <p className="text-sm text-muted">{t('items.onlyPractice')}</p> : null}
      <ol className="space-y-3">
        {items.map((item, index) => {
          const name = t('items.item', { number: index + 1 });
          const unfolded = folding.isOpen(index);
          return (
            <li key={index} className="rounded-xl border border-line">
              <div className="flex items-center justify-between gap-3 p-4">
                <button
                  type="button"
                  aria-expanded={unfolded}
                  onClick={() => folding.toggle(index)}
                  className="flex min-w-0 flex-1 items-center gap-2 text-left"
                >
                  <span aria-hidden className="text-muted">
                    {unfolded ? '▾' : '▸'}
                  </span>
                  <span className="shrink-0 text-sm font-semibold">{name}</span>
                  <span className="min-w-0 truncate text-sm text-muted">{describe(item)}</span>
                </button>
                <ItemControls
                  name={name}
                  index={index}
                  count={items.length}
                  onMove={(delta) => {
                    setItems(moved(items, index, delta));
                    folding.reset();
                  }}
                  // Something must be left to answer: an item, or the practice taken in.
                  onRemove={
                    items.length > 1 || included
                      ? () => {
                          setItems(without(items, index));
                          folding.reset();
                        }
                      : undefined
                  }
                />
              </div>
              {unfolded ? (
                <div className="border-t border-line p-4">
                  <ItemEditor item={item} onChange={(next) => setItems(replaced(items, index, next))} />
                </div>
              ) : null}
            </li>
          );
        })}
      </ol>
      <Button
        variant="secondary"
        size="sm"
        onClick={() => {
          setItems([...items, clone(templates.item as DraftItemSource)]);
          folding.only(items.length); // the new one, ready to be filled in
        }}
      >
        {t('items.add')}
      </Button>
    </div>
  );
}
