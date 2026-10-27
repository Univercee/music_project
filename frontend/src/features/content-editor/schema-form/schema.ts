/**
 * Reading the JSON Schemas the server publishes for exercise types.
 *
 * Only what those schemas actually use is understood here: references into
 * `$defs`, "this or nothing", "one of these kinds, told apart by a field", and
 * "one value or a list of them". Anything else is reported as `unknown`, and the
 * form then offers the field as JSON instead of guessing.
 */

export interface JsonSchema {
  $ref?: string;
  $defs?: Record<string, JsonSchema>;
  type?: string;
  title?: string;
  description?: string;
  properties?: Record<string, JsonSchema>;
  required?: string[];
  items?: JsonSchema;
  prefixItems?: JsonSchema[];
  anyOf?: JsonSchema[];
  oneOf?: JsonSchema[];
  discriminator?: { propertyName: string; mapping?: Record<string, string> };
  enum?: (string | number)[];
  const?: unknown;
  default?: unknown;
  minimum?: number;
  maximum?: number;
  minItems?: number;
  maxItems?: number;
  'x-widget'?: string;
  'x-l10n'?: boolean;
}

export type Defs = Record<string, JsonSchema>;

/** Follow `$ref`; what is written beside it (a default, a title) is kept. */
export function resolve(schema: JsonSchema, defs: Defs): JsonSchema {
  let current = schema;
  for (let depth = 0; current.$ref && depth < 16; depth += 1) {
    const { $ref, ...beside } = current;
    const target = defs[$ref.slice($ref.lastIndexOf('/') + 1)];
    if (!target) return beside;
    current = { ...target, ...beside };
  }
  return current;
}

export interface Shape {
  schema: JsonSchema;
  /** The value may also be null: the field can be left unset. */
  nullable: boolean;
  /** The schema allows one value or a list of them; the form always edits the list. */
  listOrOne: boolean;
  /** The alternatives are not something a form can be made for. */
  unknown: boolean;
}

const same = (a: unknown, b: unknown) => JSON.stringify(a) === JSON.stringify(b);

/** What a field really is, with "or null" and "one or many" taken off. */
export function shapeOf(raw: JsonSchema, defs: Defs): Shape {
  const schema = resolve(raw, defs);
  if (!schema.anyOf) return { schema, nullable: false, listOrOne: false, unknown: false };

  const { anyOf, ...beside } = schema;
  const options = anyOf.map((option) => resolve(option, defs));
  const real = options.filter((option) => option.type !== 'null');
  const nullable = real.length < options.length;
  if (real.length === 1) {
    return { schema: { ...real[0], ...beside }, nullable, listOrOne: false, unknown: false };
  }
  const list = real.find((option) => option.type === 'array' && option.items);
  const one = real.find((option) => option !== list);
  if (real.length === 2 && list && one && same(resolve(list.items!, defs), one)) {
    return { schema: { ...list, ...beside }, nullable, listOrOne: true, unknown: false };
  }
  return { schema, nullable, listOrOne: false, unknown: true };
}

/** The kinds a "one of" field can be, by the value of the field that tells them apart. */
export function kindsOf(schema: JsonSchema, defs: Defs): Record<string, JsonSchema> | null {
  const tag = schema.discriminator?.propertyName;
  if (!schema.oneOf || !tag) return null;
  const kinds: Record<string, JsonSchema> = {};
  for (const option of schema.oneOf) {
    const resolved = resolve(option, defs);
    const value = resolve(resolved.properties?.[tag] ?? {}, defs).const;
    if (typeof value !== 'string') return null;
    kinds[value] = resolved;
  }
  return kinds;
}

/** Values that make sense as a first value of a widget, where an empty one would not. */
const WIDGET_SAMPLES: Record<string, unknown> = {
  note: 'C4',
  interval: 'M3',
  key: 'C',
  time: '4/4',
  'rhythm-cell': 'q',
  'rhythm-value': { dur: 'q', dots: 0, rest: false },
  'music-token': 'interval:M3',
  // Sets that start empty: the author ticks or adds what belongs in them.
  'rhythm-palette': [],
  'option-ids': [],
  // Made by the widget itself, the first letter no other option has.
  'option-id': '',
  score: {
    clef: 'treble',
    key: 'C',
    time: null,
    measures: [[{ keys: ['C4'], dur: 'w', dots: 0, rest: false }]],
  },
};

/**
 * A valid starting value for a field that is switched on or added: its default if
 * it has one, otherwise the smallest thing its schema accepts.
 */
export function sampleOf(raw: JsonSchema, defs: Defs): unknown {
  const { schema } = shapeOf(raw, defs);
  if (schema.default !== undefined && schema.default !== null) return structuredClone(schema.default);
  if (schema.const !== undefined) return schema.const;
  const widget = schema['x-widget'];
  if (widget && widget in WIDGET_SAMPLES) return structuredClone(WIDGET_SAMPLES[widget]);
  if (schema['x-l10n']) return { $t: {} };
  if (schema.enum) return schema.enum[0];
  const kinds = kindsOf(schema, defs);
  if (kinds) return sampleOf(Object.values(kinds)[0]!, defs);
  switch (schema.type) {
    case 'boolean':
      return false;
    case 'integer':
    case 'number':
      return schema.minimum ?? 0;
    case 'string':
      return '';
    case 'array': {
      if (schema.prefixItems) return schema.prefixItems.map((item) => sampleOf(item, defs));
      const item = schema.items;
      if (!item) return [];
      // A list of notes or of note values with nothing in it is silence: start with one.
      const least = resolve(item, defs)['x-widget'] ? 1 : 0;
      const count = Math.max(schema.minItems ?? 0, least);
      return Array.from({ length: count }, () => sampleOf(item, defs));
    }
    case 'object': {
      const required = new Set(schema.required ?? []);
      return Object.fromEntries(
        Object.entries(schema.properties ?? {})
          .filter(([name, property]) => required.has(name) || resolve(property, defs).const !== undefined)
          .map(([name, property]) => [name, sampleOf(property, defs)]),
      );
    }
    default:
      return null;
  }
}

/** Every property name and every enumerated value in a schema: what needs a label. */
export function vocabulary(schema: JsonSchema): { fields: Set<string>; values: Set<string> } {
  const fields = new Set<string>();
  const values = new Set<string>();
  const walk = (node: unknown) => {
    if (Array.isArray(node)) return node.forEach(walk);
    if (typeof node !== 'object' || node === null) return;
    const current = node as JsonSchema;
    for (const name of Object.keys(current.properties ?? {})) fields.add(name);
    for (const value of current.enum ?? []) values.add(String(value));
    if (typeof current.const === 'string') values.add(current.const);
    Object.values(current).forEach(walk);
  };
  walk(schema);
  return { fields, values };
}
