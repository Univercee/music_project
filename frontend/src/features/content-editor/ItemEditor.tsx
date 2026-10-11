import { useState } from 'react';
import { useTranslation } from 'react-i18next';

import type { DraftAssessment, DraftItemSource, LocalizedText } from '@/shared/api/types';
import { Button } from '@/shared/ui/Button';

import { clone, moved, replaced, without } from './draft';
import { useEditorEnv } from './EditorContext';
import {
  Checkbox,
  ItemControls,
  JsonField,
  LocalizedField,
  NumberInput,
  Select,
} from './fields';
import { ItemPreview } from './ItemPreview';
import type { JsonSchema } from './schema-form/schema';
import { SchemaForm } from './schema-form/SchemaForm';

type Json = Record<string, unknown>;
type Mode = 'exercise' | 'generator';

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
      <div className="flex flex-wrap items-end gap-4">
        <Select
          label={t('fields.source')}
          value={mode}
          options={[
            { value: 'generator', label: t('items.generator') },
            { value: 'exercise', label: t('items.exercise') },
          ]}
          onChange={(kind) => choose(kind, type)}
          className="w-64"
        />
        <Select
          label={t('fields.type')}
          value={type}
          options={Object.keys(pool(mode)).map((name) => ({
            value: name,
            label: t(`schema.types.${name}`, { defaultValue: name }),
          }))}
          onChange={(name) => choose(mode, name)}
          className="w-64"
        />
        {mode === 'generator' ? (
          <NumberInput
            label={t('fields.count')}
            value={typeof spec.count === 'number' ? spec.count : 1}
            min={1}
            max={30}
            onChange={(count) => put('generator', { ...spec, count })}
            className="w-28"
          />
        ) : null}
        {schema ? (
          <button
            type="button"
            aria-pressed={asJson}
            onClick={() => setAsJson(!asJson)}
            className="h-10 rounded-lg border border-line bg-surface px-3 text-sm hover:bg-sunken aria-pressed:border-brand aria-pressed:bg-brand-soft aria-pressed:text-brand"
          >
            {t('schema.json')}
          </button>
        ) : null}
      </div>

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
}

const FEEDBACK = ['on_finish', 'immediate'] as const;

/** The graded set after a lesson (its test) or a topic (its check). */
export function AssessmentEditor({ assessment, onChange }: AssessmentEditorProps) {
  const { t } = useTranslation('admin');
  const { templates } = useEditorEnv();
  const items = assessment.items;
  const setItems = (next: DraftItemSource[]) => onChange({ ...assessment, items: next });

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-end gap-4">
        <NumberInput
          label={t('fields.passScore')}
          value={Math.round((assessment.passScore ?? 0.8) * 100)}
          min={1}
          max={100}
          onChange={(percent) => onChange({ ...assessment, passScore: percent / 100 })}
          className="w-36"
        />
        <Select
          label={t('fields.feedback')}
          value={assessment.feedback ?? 'on_finish'}
          options={FEEDBACK.map((value) => ({ value, label: t(`feedback.${value}`) }))}
          onChange={(feedback) => onChange({ ...assessment, feedback })}
          className="w-72"
        />
        <Checkbox
          label={t('fields.shuffle')}
          checked={assessment.shuffle ?? false}
          onChange={(shuffle) => onChange({ ...assessment, shuffle })}
        />
      </div>

      <ol className="space-y-3">
        {items.map((item, index) => {
          const name = t('items.item', { number: index + 1 });
          return (
            <li key={index} className="rounded-xl border border-line p-4">
              <div className="mb-3 flex items-center justify-between gap-3">
                <h4 className="text-sm font-semibold">{name}</h4>
                <ItemControls
                  name={name}
                  index={index}
                  count={items.length}
                  onMove={(delta) => setItems(moved(items, index, delta))}
                  onRemove={items.length > 1 ? () => setItems(without(items, index)) : undefined}
                />
              </div>
              <ItemEditor item={item} onChange={(next) => setItems(replaced(items, index, next))} />
            </li>
          );
        })}
      </ol>
      <Button
        variant="secondary"
        size="sm"
        onClick={() => setItems([...items, clone(templates.item as DraftItemSource)])}
      >
        {t('items.add')}
      </Button>
    </div>
  );
}
