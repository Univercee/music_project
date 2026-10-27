/**
 * A form built from a JSON Schema.
 *
 * The editor has no form of its own for any exercise type. The server publishes
 * the schema of each type; this component walks it and puts the right control on
 * every field: a switch for a boolean, a list of choices for an enumeration, a
 * picker where the schema asks for one with `x-widget`, a field per language
 * where it says `x-l10n`. A new exercise type, or a new field of an old one,
 * therefore appears in the editor without a line written here. What the form
 * cannot make sense of is still editable: as JSON.
 */
import { useTranslation } from 'react-i18next';

import { useMusicFormatter } from '@/music/i18n/MusicI18n';
import type { LocalizedText } from '@/shared/api/types';
import { cn } from '@/shared/lib/cn';
import { Button } from '@/shared/ui/Button';

import { useEditLanguage } from '../EditorContext';
import {
  Checkbox,
  Foldable,
  ItemControls,
  JsonField,
  LocalizedField,
  NumberInput,
  Select,
  TextInput,
  useFolding,
} from '../fields';

import { kindsOf, resolve, sampleOf, shapeOf, type Defs, type JsonSchema } from './schema';
import { HIDDEN_WIDGETS, LIST_WIDGETS, WIDGETS } from './widgets';

type Json = Record<string, unknown>;

interface Context {
  defs: Defs;
  root: Json;
}

interface FieldProps extends Context {
  name: string;
  /** Said instead of the field's own name: an item of a list is "Sounds 2". */
  label?: string | undefined;
  schema: JsonSchema;
  value: unknown;
  onChange: (value: unknown) => void;
  parent: Json;
}

const isObject = (value: unknown): value is Json =>
  typeof value === 'object' && value !== null && !Array.isArray(value);

const humanize = (name: string) =>
  name.replace(/([a-z])([A-Z])/g, '$1 $2').replace(/^./, (first) => first.toUpperCase());

/** Names for fields and enumerated values, with the field's own name as a last resort. */
function useLabels() {
  const { t } = useTranslation('admin');
  const formatter = useMusicFormatter();
  return {
    field: (name: string) => t(`schema.fields.${name}`, { defaultValue: humanize(name) }),
    value: (value: string | number) => {
      const key = String(value);
      const known = t(`schema.values.${key}`, { defaultValue: '' });
      if (known) return known;
      // Chord qualities, scales and note values are named by the glossary.
      for (const kind of ['chord', 'scale', 'duration']) {
        const term = formatter.term(`${kind}:${key}`);
        if (term) return term.name;
      }
      return key;
    },
  };
}

/** Fields small enough to stand beside one another. */
function isCompact(schema: JsonSchema, nullable: boolean): boolean {
  if (schema['x-l10n'] || nullable) return false;
  const widget = schema['x-widget'];
  if (widget) return ['note', 'interval', 'key', 'time'].includes(widget);
  return Boolean(schema.enum) || ['boolean', 'integer', 'number', 'string'].includes(schema.type ?? '');
}

function CheckboxSet({
  label,
  options,
  value,
  onChange,
}: {
  label: string;
  options: { value: string; label: string }[];
  value: string[];
  onChange: (value: string[]) => void;
}) {
  return (
    <Foldable label={label}>
      <div className="grid gap-x-5 gap-y-2 sm:grid-cols-2 lg:grid-cols-3">
        {options.map((option) => (
          <Checkbox
            key={option.value}
            label={option.label}
            checked={value.includes(option.value)}
            // Kept in the order the schema lists them, whatever order they are ticked in.
            onChange={(checked) =>
              onChange(
                options
                  .map((known) => known.value)
                  .filter((known) => (known === option.value ? checked : value.includes(known))),
              )
            }
          />
        ))}
      </div>
    </Foldable>
  );
}

/** A few words on what a folded item of a list holds: its text, its term, its value. */
function summaryOf(entry: unknown, locale: string | undefined): string {
  if (typeof entry === 'string' || typeof entry === 'number') return String(entry);
  if (!isObject(entry)) return '';
  const texts = isObject(entry.text) && isObject(entry.text.$t) ? (entry.text.$t as Record<string, string>) : {};
  const text = (locale && texts[locale]) || Object.values(texts).find(Boolean);
  if (text) return text;
  return typeof entry.music === 'string' ? entry.music : '';
}

function ListField({ name, label: given, schema, value, onChange, parent, defs, root }: FieldProps) {
  const { t } = useTranslation('admin');
  const labels = useLabels();
  const folding = useFolding();
  const locale = useEditLanguage()?.locale;
  const label = given ?? labels.field(name);
  const items = Array.isArray(value) ? value : [];

  // A fixed number of places, each with its own meaning: a range from a note to a note.
  if (schema.prefixItems) {
    const places = schema.prefixItems;
    return (
      <fieldset>
        <legend className="mb-1 text-sm font-medium">{label}</legend>
        <div className="flex flex-wrap items-end gap-4">
          {places.map((place, index) => (
            <SchemaField
              key={index}
              name={places.length === 2 ? (index === 0 ? 'from' : 'to') : `${name}${index + 1}`}
              schema={place}
              value={items[index]}
              onChange={(next) => onChange(places.map((_, at) => (at === index ? next : items[at])))}
              parent={parent}
              defs={defs}
              root={root}
            />
          ))}
        </div>
      </fieldset>
    );
  }

  const item = resolve(schema.items ?? {}, defs);
  const ListWidget = item['x-widget'] ? LIST_WIDGETS[item['x-widget']] : undefined;
  if (ListWidget) {
    return <ListWidget label={label} value={items} onChange={onChange} schema={schema} parent={parent} root={root} />;
  }
  if (item.enum) {
    return (
      <CheckboxSet
        label={label}
        options={item.enum.map((option) => ({ value: String(option), label: labels.value(option) }))}
        value={items.map(String)}
        onChange={onChange}
      />
    );
  }

  const least = schema.minItems ?? 0;
  const most = schema.maxItems ?? Infinity;
  return (
    <Foldable label={label}>
      <ol className="space-y-3">
        {items.map((entry, index) => {
          const title = t('schema.item', { name: label, number: index + 1 });
          const unfolded = folding.isOpen(index);
          return (
            <li key={index} className="rounded-xl border border-line p-3">
              <div className={cn('flex items-center justify-between gap-3', unfolded && 'mb-2')}>
                <button
                  type="button"
                  aria-expanded={unfolded}
                  onClick={() => folding.toggle(index)}
                  className="flex min-w-0 flex-1 items-center gap-2 text-left text-xs font-semibold text-muted"
                >
                  <span aria-hidden>{unfolded ? '▾' : '▸'}</span>
                  <span className="shrink-0">{title}</span>
                  {unfolded ? null : (
                    <span aria-hidden className="min-w-0 truncate font-normal">
                      {summaryOf(entry, locale)}
                    </span>
                  )}
                </button>
                <ItemControls
                  name={title}
                  index={index}
                  count={items.length}
                  onMove={(delta) => {
                    const next = [...items];
                    const [moved] = next.splice(index, 1);
                    next.splice(index + delta, 0, moved);
                    onChange(next);
                    folding.reset();
                  }}
                  onRemove={
                    items.length > least
                      ? () => {
                          onChange(items.filter((_, at) => at !== index));
                          folding.reset();
                        }
                      : undefined
                  }
                />
              </div>
              {unfolded ? (
                <SchemaField
                  name={name}
                  label={title}
                  schema={item}
                  value={entry}
                  onChange={(next) => onChange(items.map((old, at) => (at === index ? next : old)))}
                  parent={parent}
                  defs={defs}
                  root={root}
                  bare
                />
              ) : null}
            </li>
          );
        })}
      </ol>
      <Button
        variant="secondary"
        size="sm"
        className="mt-2"
        disabled={items.length >= most}
        onClick={() => {
          onChange([...items, sampleOf(item, defs)]);
          folding.only(items.length); // the new one, ready to be filled in
        }}
      >
        {t('schema.add', { name: label })}
      </Button>
    </Foldable>
  );
}

interface ObjectFieldsProps extends Context {
  schema: JsonSchema;
  value: Json;
  onChange: (value: Json) => void;
  /** Properties not to show: edited elsewhere, or fixed. */
  omit?: readonly string[];
}

/** The properties of an object, small ones side by side, large ones on rows of their own. */
export function ObjectFields({ schema, value, onChange, omit = [], defs, root }: ObjectFieldsProps) {
  const properties = Object.entries(schema.properties ?? {}).filter(([name, property]) => {
    // A constant (the `type` or `kind` of the thing) is not something to edit.
    return !omit.includes(name) && resolve(property, defs).const === undefined;
  });
  return (
    <div className="flex flex-wrap items-end gap-x-4 gap-y-4">
      {properties.map(([name, property]) => {
        const shape = shapeOf(property, defs);
        const hidden = HIDDEN_WIDGETS.has(shape.schema['x-widget'] ?? '');
        return (
          <div
            key={name}
            className={cn(hidden ? 'contents' : !isCompact(shape.schema, shape.nullable) && 'basis-full')}
          >
            <SchemaField
              name={name}
              schema={property}
              value={value[name]}
              onChange={(next) => onChange({ ...value, [name]: next })}
              parent={value}
              defs={defs}
              root={root}
            />
          </div>
        );
      })}
    </div>
  );
}

/** One field: whatever its schema says it is. `bare` leaves out the frame of an object. */
export function SchemaField(props: FieldProps & { bare?: boolean }) {
  const { name, value, onChange, defs, root } = props;
  const { t } = useTranslation('admin');
  const labels = useLabels();
  const label = props.label ?? labels.field(name);
  const { schema, nullable, listOrOne, unknown } = shapeOf(props.schema, defs);
  const shown = value ?? schema.default ?? null;

  if (unknown) return <JsonField label={label} value={shown} onChange={onChange} rows={4} />;

  if (schema['x-l10n']) {
    return (
      <LocalizedField
        label={label}
        value={isObject(shown) ? (shown as unknown as LocalizedText) : null}
        onChange={onChange}
      />
    );
  }

  // One of several kinds, told apart by a field: choose the kind, then fill it in.
  const kinds = kindsOf(schema, defs);
  if (kinds) {
    const tag = schema.discriminator!.propertyName;
    const current = isObject(shown) && typeof shown[tag] === 'string' ? shown[tag] : '';
    const options = Object.keys(kinds).map((kind) => ({ value: kind, label: labels.value(kind) }));
    if (nullable) options.unshift({ value: '', label: t('schema.none') });
    const chosen = kinds[current];
    return (
      <fieldset className="space-y-3">
        <Select
          label={label}
          value={current}
          options={options}
          onChange={(kind) => onChange(kind ? sampleOf(kinds[kind]!, defs) : null)}
          className="max-w-xs"
        />
        {chosen && isObject(shown) ? (
          <ObjectFields schema={chosen} value={shown} onChange={onChange} defs={defs} root={root} />
        ) : null}
      </fieldset>
    );
  }

  const field = (
    <PresentField
      {...props}
      schema={schema}
      value={shown}
      label={label}
      nullable={nullable}
      listOrOne={listOrOne}
    />
  );
  if (!nullable || schema.enum) return field;

  // May be left unset: a switch turns it on, with a sensible first value.
  const set = shown !== null;
  return (
    <div className="space-y-2">
      <Checkbox
        label={t('schema.specify', { name: label })}
        checked={set}
        onChange={(on) => onChange(on ? sampleOf(schema, defs) : null)}
      />
      {set ? field : null}
    </div>
  );
}

interface PresentFieldProps extends FieldProps {
  label: string;
  nullable: boolean;
  listOrOne: boolean;
  bare?: boolean;
}

/** A field whose schema is settled: no "or null", no alternatives left to choose from. */
function PresentField({
  name,
  schema,
  value,
  onChange,
  parent,
  defs,
  root,
  label,
  nullable,
  listOrOne,
  bare,
}: PresentFieldProps) {
  const { t } = useTranslation('admin');
  const labels = useLabels();
  const widget = schema['x-widget'];
  const Widget = widget ? WIDGETS[widget] : undefined;
  if (Widget) {
    return (
      <Widget
        label={label}
        value={value}
        onChange={onChange}
        schema={schema}
        parent={parent}
        root={root}
      />
    );
  }
  if (schema.enum) {
    const options = schema.enum.map((option) => ({
      value: String(option),
      label: labels.value(option),
    }));
    // "Not set" stands for the default the server applies.
    if (nullable) options.unshift({ value: '', label: t('schema.default') });
    return (
      <Select
        label={label}
        value={value === null ? '' : String(value)}
        options={options}
        onChange={(next) => onChange(next === '' ? null : next)}
        className="w-56"
      />
    );
  }
  switch (schema.type) {
    case 'boolean':
      return <Checkbox label={label} checked={Boolean(value)} onChange={onChange} />;
    case 'integer':
    case 'number':
      return (
        <NumberInput
          label={label}
          value={typeof value === 'number' ? value : Number.NaN}
          min={schema.minimum}
          max={schema.maximum}
          step={schema.type === 'number' ? 0.05 : 1}
          onChange={onChange}
          className="w-36"
        />
      );
    case 'string':
      return (
        <TextInput
          label={label}
          value={typeof value === 'string' ? value : ''}
          onChange={onChange}
          className="w-56"
        />
      );
    case 'array':
      return (
        <ListField
          name={name}
          label={label}
          schema={schema}
          // A single value where a list is also allowed is edited as a list of one.
          value={listOrOne && value !== null && !Array.isArray(value) ? [value] : value}
          onChange={onChange}
          parent={parent}
          defs={defs}
          root={root}
        />
      );
    case 'object': {
      const fields = (
        <ObjectFields
          schema={schema}
          value={isObject(value) ? value : {}}
          onChange={onChange}
          defs={defs}
          root={root}
        />
      );
      if (bare) return fields;
      return (
        <fieldset className="rounded-xl border border-line p-4">
          <legend className="px-1 text-sm font-semibold">{label}</legend>
          {fields}
        </fieldset>
      );
    }
    default:
      return <JsonField label={label} value={value} onChange={onChange} rows={4} />;
  }
}

interface SchemaFormProps {
  /** The schema of the whole thing, with its `$defs`. */
  schema: JsonSchema;
  value: Json;
  onChange: (value: Json) => void;
  omit?: readonly string[];
}

/** The form of one exercise, or of one generator's settings. */
export function SchemaForm({ schema, value, onChange, omit }: SchemaFormProps) {
  const defs = schema.$defs ?? {};
  return (
    <ObjectFields
      schema={resolve(schema, defs)}
      value={value}
      onChange={onChange}
      omit={omit}
      defs={defs}
      root={value}
    />
  );
}
