/**
 * The exercise forms, built from what the server really publishes:
 * `fixtures/exercise-types.json` is exported by the backend
 * (python -m scripts.export_schemas) from the exercise models themselves.
 */
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState } from 'react';
import { describe, expect, it, vi } from 'vitest';

import type { DraftBlock, EditorTemplates, ExerciseTypes, PreviewOut } from '@/shared/api/types';
import editor from '@/test/fixtures/editor.json';
import fixture from '@/test/fixtures/exercise-types.json';
import { renderWithMusic } from '@/test/harness';
import { choose, optionsOf } from '@/test/select';

import admin from '../../../../public/locales/en/admin.json';
import glossary from '../../../../../content/glossary/en.json';
import { BlockEditor } from '../BlockEditor';
import { EditorEnvProvider, type EditorEnv, type PreviewResult } from '../EditorContext';
import { ItemEditor } from '../ItemEditor';

import { kindsOf, resolve, sampleOf, shapeOf, vocabulary, type JsonSchema } from './schema';
import { SchemaForm } from './SchemaForm';
import { KNOWN_WIDGETS } from './widgets';

type Json = Record<string, unknown>;

const types = fixture.types as unknown as Record<string, { exercise: JsonSchema; generator: JsonSchema | null }>;
const templates = editor.templates as unknown as EditorTemplates;
const exerciseTypes = fixture as unknown as ExerciseTypes;
const env: EditorEnv = {
  locales: ['en', 'ru'],
  defaultLocale: 'en',
  templates,
  exerciseTypes,
};

/** A form over a value it holds, as the editor does; `last()` is what would be saved. */
function showForm(schema: JsonSchema, initial: Json, omit?: string[]) {
  const changes: Json[] = [];
  function Host() {
    const [value, setValue] = useState(initial);
    return (
      <EditorEnvProvider value={env}>
        <SchemaForm
          schema={schema}
          value={value}
          omit={omit}
          onChange={(next) => {
            changes.push(next);
            setValue(next);
          }}
        />
      </EditorEnvProvider>
    );
  }
  renderWithMusic(<Host />);
  return { changes, last: () => changes.at(-1) ?? initial, user: userEvent.setup() };
}

const paramsOf = (name: string): JsonSchema => {
  const generator = types[name]!.generator!;
  return { ...generator.properties!.params, $defs: generator.$defs ?? {} };
};
const exercise = (name: string) => structuredClone(templates.exercises[name]) as Json;
const generator = (name: string) => structuredClone(templates.generators[name]) as Json;

// ---------------------------------------------------------------- reading schemas

describe('reading a schema', () => {
  const choice = types['theory-choice']!.exercise;
  const defs = choice.$defs!;

  it('follows references and keeps what is written beside them', () => {
    const data = resolve(choice.properties!.data!, defs);
    expect(data.type).toBe('object');
    expect(Object.keys(data.properties!)).toEqual(['stimulus', 'options', 'multiple']);
    expect(resolve({ $ref: '#/$defs/Nothing', title: 'kept' }, defs)).toEqual({ title: 'kept' });
  });

  it('takes "or nothing" off a field', () => {
    const option = resolve({ $ref: '#/$defs/ChoiceOptionSpec' }, defs);
    const text = shapeOf(option.properties!.text!, defs);
    expect(text).toMatchObject({ nullable: true, listOrOne: false, unknown: false });
    expect(text.schema['x-l10n']).toBe(true);
    expect(shapeOf(option.properties!.id!, defs).nullable).toBe(false);
  });

  it('recognises "one value or a list of them" and edits the list', () => {
    const ear = types['interval-ear']!.generator!;
    const params = resolve(ear.properties!.params!, ear.$defs!);
    const mode = shapeOf(params.properties!.mode!, ear.$defs!);
    expect(mode).toMatchObject({ listOrOne: true, nullable: false, unknown: false });
    expect(mode.schema.type).toBe('array');
  });

  it('says so when alternatives are not something a form can be made for', () => {
    const odd = { anyOf: [{ type: 'string' }, { type: 'integer' }] };
    expect(shapeOf(odd, {}).unknown).toBe(true);
  });

  it('finds the kinds of a "one of" field by the field that tells them apart', () => {
    const data = resolve(choice.properties!.data!, defs);
    const { schema, nullable } = shapeOf(data.properties!.stimulus!, defs);
    expect(nullable).toBe(true);
    expect(Object.keys(kindsOf(schema, defs)!)).toEqual(['notation', 'audio']);
    expect(kindsOf({ type: 'string' }, defs)).toBeNull();
  });

  it('makes a first value that the schema accepts', () => {
    const data = resolve(choice.properties!.data!, defs);
    const kinds = kindsOf(shapeOf(data.properties!.stimulus!, defs).schema, defs)!;
    expect(sampleOf(kinds.audio!, defs)).toEqual({ kind: 'audio', sequence: [['C4']] });
    expect(sampleOf(kinds.notation!, defs)).toMatchObject({
      kind: 'notation',
      score: { clef: 'treble', measures: [[{ keys: ['C4'], dur: 'w' }]] },
    });
    expect(sampleOf({ $ref: '#/$defs/ChoiceOptionSpec' }, defs)).toEqual({ id: '' });
    expect(sampleOf({ type: 'integer', minimum: 3 }, {})).toBe(3);
    expect(sampleOf({ type: 'boolean' }, {})).toBe(false);
    expect(sampleOf({ enum: ['a', 'b'] }, {})).toBe('a');
    expect(sampleOf({ type: 'integer', default: 72 }, {})).toBe(72);
    expect(sampleOf({ type: 'array', minItems: 2, items: { type: 'string', 'x-widget': 'note' } }, {})).toEqual(
      ['C4', 'C4'],
    );
    expect(sampleOf({}, {})).toBeNull();
  });
});

// ------------------------------------------------- the contract with the server

describe('what the server publishes', () => {
  it('asks only for pickers this editor has', () => {
    expect(fixture.widgets.filter((name) => !KNOWN_WIDGETS.has(name))).toEqual([]);
  });

  it('names no field and no value the editor has no words for', () => {
    const terms = new Set([
      ...Object.keys(glossary.chords),
      ...Object.keys(glossary.scales),
      ...Object.keys(glossary.durations),
    ]);
    const fields = new Set<string>();
    const values = new Set<string>();
    for (const type of Object.values(types)) {
      for (const schema of [type.exercise, type.generator]) {
        if (!schema) continue;
        const found = vocabulary(schema);
        found.fields.forEach((name) => fields.add(name));
        found.values.forEach((value) => values.add(value));
      }
    }
    const known = admin.schema.fields as Record<string, string>;
    expect([...fields].filter((name) => !(name in known) && name !== 'type' && name !== 'prompt')).toEqual([]);
    const labelled = admin.schema.values as Record<string, string>;
    const typeNames = new Set(Object.keys(types));
    expect(
      [...values].filter((value) => !(value in labelled) && !terms.has(value) && !typeNames.has(value)),
    ).toEqual([]);
    // Every type has a name of its own in the list of types.
    expect(Object.keys(types).filter((name) => !(name in admin.schema.types))).toEqual([]);
  });

  it.each(Object.keys(types))('gives %s a form with no field left as JSON', (name) => {
    const { changes } = showForm(types[name]!.exercise, exercise(name) ?? { type: name }, ['type', 'prompt']);
    expect(screen.queryByLabelText(/JSON/)).not.toBeInTheDocument();
    expect(document.querySelector('textarea.font-mono')).toBeNull();
    // Showing a value changes nothing: what is saved untouched is what was loaded.
    expect(changes).toEqual([]);
  });

  it.each(Object.keys(types).filter((name) => types[name]!.generator))(
    'gives the generator of %s a form with no field left as JSON',
    (name) => {
      const { changes } = showForm(paramsOf(name), (generator(name).params ?? {}) as Json);
      expect(document.querySelector('textarea.font-mono')).toBeNull();
      expect(changes).toEqual([]);
    },
  );
});

// --------------------------------------------------------------------- the fields

describe('a form', () => {
  it('edits a note with a picker and an enumeration with named choices', async () => {
    const { last, user } = showForm(types['note-identify']!.exercise, exercise('note-identify'), [
      'type',
      'prompt',
    ]);
    const data = within(screen.getByRole('group', { name: 'The exercise' }));
    const note = within(data.getByRole('group', { name: 'Note' }));
    await choose(user, note.getByRole('combobox', { name: 'Note name' }), 'A');
    expect(last()).toMatchObject({ type: 'note-identify', data: { clef: 'treble', note: 'A4' } });
    await choose(user, data.getByRole('combobox', { name: 'Clef' }), 'Bass clef');
    await choose(user, 
      data.getByRole('combobox', { name: 'How the learner answers' }),
      'On the piano keyboard',
    );
    expect(last().data).toEqual({ clef: 'bass', note: 'A4', input: 'keyboard' });
  });

  it('shows the default of a field the draft does not hold, and writes only what is changed', async () => {
    const { last, user } = showForm(paramsOf('note-identify'), { range: ['C4', 'C5'] });
    expect(screen.getByRole('combobox', { name: 'Clef' })).toHaveTextContent('Treble clef');
    const sharps = screen.getByRole('checkbox', { name: 'With sharps and flats' });
    expect(sharps).not.toBeChecked();
    await user.click(sharps);
    expect(last()).toEqual({ range: ['C4', 'C5'], accidentals: true });
  });

  it('edits a range as two notes, from and to', async () => {
    const { last, user } = showForm(paramsOf('note-identify'), { range: ['C4', 'C5'] });
    const range = within(screen.getByRole('group', { name: 'Range of notes' }));
    const to = within(range.getByRole('group', { name: 'To' }));
    await choose(user, to.getByRole('combobox', { name: 'Octave' }), '6');
    expect(last().range).toEqual(['C4', 'C6']);
    const from = within(range.getByRole('group', { name: 'From' }));
    await choose(user, from.getByRole('combobox', { name: 'Note name' }), 'E');
    expect(last().range).toEqual(['E4', 'C6']);
  });

  it('offers a pool of intervals by name, kept in the order of the glossary', async () => {
    const { last, user } = showForm(paramsOf('interval-build'), {
      intervals: ['M2', 'P5'],
      rootRange: ['C4', 'G4'],
    });
    const pool = within(screen.getByRole('group', { name: 'Intervals to draw from' }));
    expect(pool.getByRole('checkbox', { name: 'major second' })).toBeChecked();
    expect(pool.getByRole('checkbox', { name: 'minor third' })).not.toBeChecked();
    await user.click(pool.getByRole('checkbox', { name: 'minor third' }));
    expect(last().intervals).toEqual(['M2', 'm3', 'P5']);
    await user.click(pool.getByRole('checkbox', { name: 'major second' }));
    expect(last().intervals).toEqual(['m3', 'P5']);
  });

  it('names chords and scales as the glossary does', async () => {
    const { last, user } = showForm(paramsOf('chord-ear'), { qualities: ['maj', 'min'] });
    const pool = within(screen.getByRole('group', { name: 'Chords to draw from' }));
    expect(pool.getByRole('checkbox', { name: 'major triad' })).toBeChecked();
    await user.click(pool.getByRole('checkbox', { name: 'dominant seventh chord' }));
    expect(last().qualities).toEqual(['maj', 'min', 'dom7']);
  });

  it('edits "one or several" as several, whichever was stored', async () => {
    const { last, user } = showForm(paramsOf('interval-ear'), {
      intervals: ['M3', 'P5'],
      mode: 'harmonic',
    });
    const mode = within(screen.getByRole('group', { name: 'How it sounds' }));
    expect(mode.getByRole('checkbox', { name: 'Together' })).toBeChecked();
    await user.click(mode.getByRole('checkbox', { name: 'One after another, upwards' }));
    expect(last().mode).toEqual(['melodic-asc', 'harmonic']);
  });

  it('lets a setting with a usual value be left to it', async () => {
    const { last, user } = showForm(types['interval-build']!.exercise, exercise('interval-build'), [
      'type',
      'prompt',
    ]);
    const grading = within(screen.getByRole('group', { name: 'How it is marked' }));
    const spelling = grading.getByRole('combobox', { name: 'Spelling' });
    expect(spelling).toHaveTextContent('as usual for this exercise');
    expect(await optionsOf(user, spelling)).toContain('Exactly as written');
    await choose(user, spelling, 'Exactly as written');
    expect(last().grading).toEqual({ enharmonic: 'strict' });
    await choose(user, spelling, 'as usual for this exercise');
    expect(last().grading).toEqual({ enharmonic: null });
  });

  it('edits numbers within their limits', async () => {
    showForm(types['rhythm-tap']!.exercise, exercise('rhythm-tap'), ['type', 'prompt']);
    const tempo = screen.getByRole('spinbutton', { name: 'Tempo' });
    expect(tempo).toHaveValue(72);
    expect(tempo).toHaveAttribute('min', '40');
    expect(tempo).toHaveAttribute('max', '160');
  });

  it('writes a rhythm by adding values, drawn in the time signature beside it', async () => {
    const { last, user } = showForm(types['rhythm-tap']!.exercise, exercise('rhythm-tap'), [
      'type',
      'prompt',
    ]);
    const rhythm = within(screen.getByRole('group', { name: 'Rhythm' }));
    expect(rhythm.getByText('Beats: 4 (measures: 1)')).toBeVisible();
    await user.click(rhythm.getByRole('button', { name: 'Add: half note' }));
    expect((last().data as Json).pattern).toHaveLength(5);
    expect(rhythm.getByText('Beats: 6 (measures: 1.5)')).toBeVisible();
    await choose(user, screen.getByRole('combobox', { name: 'Time signature' }), '3/4');
    expect(rhythm.getByText('Beats: 6 (measures: 2)')).toBeVisible();
  });

  it('builds the rhythm cells of a generator, each a short rhythm', async () => {
    const { last, user } = showForm(paramsOf('rhythm-tap'), { cells: ['q', '8-8'] });
    const cells = within(screen.getByRole('group', { name: 'Rhythm cells' }));
    const second = within(cells.getByRole('group', { name: 'Cell 2' }));
    await user.click(second.getByRole('button', { name: 'Add: sixteenth note' }));
    expect(last().cells).toEqual(['q', '8-8-16']);
    await user.click(cells.getByRole('button', { name: '+ Add a cell' }));
    expect(last().cells).toEqual(['q', '8-8-16', 'q']);
    await user.click(cells.getByRole('button', { name: 'Remove: Cell 1' }));
    expect(last().cells).toEqual(['8-8-16', 'q']);
    await user.click(cells.getByRole('button', { name: 'Move down: Cell 1' }));
    expect(last().cells).toEqual(['q', '8-8-16']);
  });

  it('switches an optional list on with a first value, and off again', async () => {
    const { last, user } = showForm(types['rhythm-dictation']!.exercise, exercise('rhythm-dictation'), [
      'type',
      'prompt',
    ]);
    expect(screen.queryByRole('group', { name: 'Values offered to the learner' })).not.toBeInTheDocument();
    const on = screen.getByRole('checkbox', { name: 'Set: Values offered to the learner' });
    await user.click(on);
    expect((last().data as Json).palette).toEqual([]);
    const palette = within(screen.getByRole('group', { name: 'Values offered to the learner' }));
    await user.click(palette.getByRole('button', { name: 'Add: quarter note' }));
    await user.click(palette.getByRole('button', { name: 'Add: half note' }));
    expect((last().data as Json).palette).toEqual([
      { dur: 'q', dots: 0, rest: false },
      { dur: 'h', dots: 0, rest: false },
    ]);
    // A set: the same value is not offered twice.
    expect(palette.getByRole('button', { name: 'Add: quarter note' })).toBeDisabled();
    await user.click(on);
    expect((last().data as Json).palette).toBeNull();
  });

  it('writes the melody of a dictation on a staff', async () => {
    const { last, user } = showForm(types['melodic-dictation']!.exercise, exercise('melodic-dictation'), [
      'type',
      'prompt',
    ]);
    const melody = within(screen.getByRole('group', { name: 'Melody' }));
    expect(melody.getByRole('button', { name: '1. C4, quarter note' })).toBeVisible();
    await user.click(melody.getByRole('button', { name: '2. D4, quarter note' }));
    await user.click(melody.getByRole('button', { name: /^▲/ }));
    const score = (last().data as { score: { measures: { keys: string[] }[][] } }).score;
    expect(score.measures[0]!.map((note) => note.keys[0])).toEqual(['C4', 'E4', 'E4', 'C4']);
  });
});

describe('a question with options', () => {
  const question = (): Json => ({
    type: 'theory-choice',
    prompt: { $t: { en: 'Which?', ru: '' } },
    data: {
      options: [
        { id: 'a', text: { $t: { en: 'First', ru: '' } } },
        { id: 'b', text: { $t: { en: 'Second', ru: '' } } },
      ],
    },
    solution: { correct: ['a'] },
  });
  const show = () => showForm(types['theory-choice']!.exercise, question(), ['type', 'prompt']);

  it('writes each option in every language of the content', async () => {
    // Texts are written one language at a time; this author writes in Russian.
    localStorage.setItem('studio.editLanguage', JSON.stringify('ru'));
    const { last, user } = show();
    const options = within(screen.getByRole('group', { name: 'Options to choose from' }));
    await user.type(options.getAllByRole('textbox', { name: 'Text (RU)' })[0]!, 'Первый');
    const data = last().data as { options: { text: { $t: Json } }[] };
    expect(data.options[0]!.text.$t).toEqual({ en: 'First', ru: 'Первый' });
    localStorage.clear();
  });

  it('adds, moves and removes options, never below the two a question needs', async () => {
    const { last, user } = show();
    const options = within(screen.getByRole('group', { name: 'Options to choose from' }));
    expect(options.queryByRole('button', { name: /^Remove:/ })).not.toBeInTheDocument();
    // Options are named by their place: nobody types an id, a new one is given the next letter.
    expect(options.queryByRole('textbox', { name: 'Id' })).not.toBeInTheDocument();
    await user.click(options.getByRole('button', { name: '+ Add: Options to choose from' }));
    expect((last().data as { options: Json[] }).options).toHaveLength(3);
    await waitFor(() => expect((last().data as { options: Json[] }).options[2]).toEqual({ id: 'c' }));
    await user.click(options.getByRole('button', { name: 'Move up: Options to choose from 3' }));
    expect((last().data as { options: { id: string }[] }).options.map((option) => option.id)).toEqual([
      'a',
      'c',
      'b',
    ]);
    await user.click(options.getByRole('button', { name: 'Remove: Options to choose from 1' }));
    expect((last().data as { options: { id: string }[] }).options.map((option) => option.id)).toEqual([
      'c',
      'b',
    ]);
  });

  it('marks the right option by its number, one unless the question takes several', async () => {
    const { last, user } = show();
    const right = () => within(screen.getByRole('group', { name: 'Right options' }));
    // One right answer: choosing another replaces it.
    expect(right().getByRole('radio', { name: '1. First' })).toBeChecked();
    await user.click(right().getByRole('radio', { name: '2. Second' }));
    expect(last().solution).toEqual({ correct: ['b'] });
    expect(right().getByRole('radio', { name: '1. First' })).not.toBeChecked();

    // Several: each is ticked on its own.
    await user.click(screen.getByRole('checkbox', { name: 'Several right options' }));
    await user.click(right().getByRole('checkbox', { name: '1. First' }));
    expect(last().solution).toEqual({ correct: ['a', 'b'] });
    await user.click(right().getByRole('checkbox', { name: '2. Second' }));
    expect(last().solution).toEqual({ correct: ['a'] });

    // Back to one: a second answer would not be saved, so it is dropped.
    await user.click(right().getByRole('checkbox', { name: '2. Second' }));
    await user.click(screen.getByRole('checkbox', { name: 'Several right options' }));
    await waitFor(() => expect(last().solution).toEqual({ correct: ['a'] }));
  });

  it('folds every option but the first, saying what a folded one holds', async () => {
    const { user } = show();
    const options = within(screen.getByRole('group', { name: 'Options to choose from' }));
    const second = options.getByRole('button', { name: /^Options to choose from 2/ });
    expect(options.getByRole('button', { name: /^Options to choose from 1/ })).toHaveAttribute('aria-expanded', 'true');
    expect(second).toHaveAttribute('aria-expanded', 'false');
    expect(second).toHaveTextContent('Second');
    expect(options.getAllByRole('textbox', { name: 'Text (EN)' })).toHaveLength(1);
    await user.click(second);
    expect(options.getAllByRole('textbox', { name: 'Text (EN)' })).toHaveLength(2);
  });

  it('lets an option show a term of the glossary instead of a text', async () => {
    const { last, user } = show();
    const options = within(screen.getByRole('group', { name: 'Options to choose from' }));
    await user.click(options.getAllByRole('checkbox', { name: 'Set: A term instead of text' })[0]!);
    const first = () => (last().data as { options: { music?: string }[] }).options[0]!;
    expect(first().music).toBe('interval:M3');
    await choose(user, options.getByRole('combobox', { name: 'Category' }), 'A chord');
    expect(first().music).toBe('chord:maj');
    await choose(user, options.getByRole('combobox', { name: 'Which one' }), 'minor triad');
    expect(first().music).toBe('chord:min');
    await choose(user, options.getByRole('combobox', { name: 'Category' }), 'A note');
    expect(first().music).toBe('note:C4');
  });

  it('puts a notated or a sounding example with the question, or nothing', async () => {
    const { last, user } = show();
    const kind = screen.getByRole('combobox', { name: 'Shown or played with the question' });
    expect(kind).toHaveTextContent('nothing');
    await choose(user, kind, 'A notated example');
    expect((last().data as { stimulus: Json }).stimulus).toMatchObject({ kind: 'notation' });
    expect(screen.getByRole('group', { name: /Staff for writing music/ })).toBeVisible();

    await choose(user, kind, 'A sound example');
    expect((last().data as { stimulus: Json }).stimulus).toEqual({ kind: 'audio', sequence: [['C4']] });
    const sounds = within(screen.getByRole('group', { name: 'Sounds' }));
    await user.click(sounds.getByRole('button', { name: '+ Add: Sounds' }));
    expect((last().data as { stimulus: { sequence: string[][] } }).stimulus.sequence).toEqual([
      ['C4'],
      ['C4'],
    ]);
    // How many times it may be played is unlimited unless a number is set.
    await user.click(screen.getByRole('checkbox', { name: 'Set: Listens allowed' }));
    expect((last().data as { stimulus: Json }).stimulus).toMatchObject({ maxPlays: 1 });

    await choose(user, kind, 'nothing');
    expect((last().data as { stimulus: unknown }).stimulus).toBeNull();
  });
});

// ------------------------------------------------------------- inside the editor

/** An item editor over a value it holds, with whatever environment the test gives. */
function showItem(initial: Json, environment: EditorEnv = env) {
  const changes: Json[] = [];
  function Host() {
    const [item, setItem] = useState(initial);
    return (
      <EditorEnvProvider value={environment}>
        <ItemEditor
          item={item}
          onChange={(next) => {
            changes.push(next);
            setItem(next);
          }}
        />
      </EditorEnvProvider>
    );
  }
  renderWithMusic(<Host />);
  return { changes, last: () => changes.at(-1) ?? initial, user: userEvent.setup() };
}

describe('an item of a lesson', () => {
  it('is edited in a form, with the same data one press away as JSON', async () => {
    const { last, user } = showItem({ exercise: exercise('note-place') });
    // Written by hand, it is not of a trainer's type: there is nothing to choose there.
    expect(screen.getByRole('radio', { name: /^A question with options/ })).toBeChecked();
    expect(screen.getByRole('button', { name: 'Which exercise' })).toBeDisabled();
    expect(screen.queryByRole('radio', { name: /^Write the note/ })).not.toBeInTheDocument();
    expect(screen.getByRole('group', { name: 'Note' })).toBeVisible();
    expect(screen.queryByLabelText('Exercise (JSON)')).not.toBeInTheDocument();

    // JSON is for those who know it: it waits under "More settings".
    expect(screen.queryByRole('button', { name: 'JSON' })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'More settings' }));
    const toggle = screen.getByRole('button', { name: 'JSON' });
    await user.click(toggle);
    expect(toggle).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByLabelText('Exercise (JSON)')).toHaveValue(
      JSON.stringify({ data: { clef: 'treble', note: 'A4' } }, null, 2),
    );
    expect(screen.queryByRole('group', { name: 'Note' })).not.toBeInTheDocument();

    await user.click(toggle);
    const note = within(screen.getByRole('group', { name: 'Note' }));
    await choose(user, note.getByRole('combobox', { name: 'Note name' }), 'B');
    expect(last()).toEqual({ exercise: { type: 'note-place', data: { clef: 'treble', note: 'B4' } } });
  });

  it('edits the settings of a generator, and how many it deals', async () => {
    const { last, user } = showItem({ generator: generator('note-identify') });
    await user.click(screen.getByRole('checkbox', { name: 'With sharps and flats' }));
    expect(last()).toEqual({
      generator: { ...generator('note-identify'), params: { range: ['C4', 'C5'], accidentals: true } },
    });
    expect(screen.getByRole('spinbutton', { name: 'How many exercises' })).toHaveValue(4);
  });

  it('starts another type from its template, with that type’s own form', async () => {
    const { last, user } = showItem({ generator: generator('note-identify') });
    await user.click(screen.getByRole('radio', { name: /^Chord by ear/ }));
    expect(last()).toEqual({ generator: templates.generators['chord-ear'] });
    expect(screen.getByRole('group', { name: 'Chords to draw from' })).toBeVisible();
  });

  it('falls back to JSON when the schemas are not there, or do not know the type', () => {
    showItem({ exercise: exercise('note-place') }, { ...env, exerciseTypes: undefined });
    expect(screen.getByLabelText('Exercise (JSON)')).toBeVisible();
    expect(screen.queryByRole('button', { name: 'JSON' })).not.toBeInTheDocument();
  });

  it('keeps a type this editor has never heard of editable', () => {
    showItem(
      { generator: { type: 'brand-new', count: 2, params: { anything: 1 } } },
      { ...env, exerciseTypes: { types: {}, widgets: [] } },
    );
    expect(screen.getByLabelText('Generator settings (JSON)')).toHaveValue(
      JSON.stringify({ anything: 1 }, null, 2),
    );
  });
});

describe('the preview of an item', () => {
  const shown: PreviewOut = {
    items: [
      {
        exercise: {
          type: 'theory-choice',
          prompt: { text: 'Which sign raises a note?', params: {} },
          stimuli: [],
          response: {
            kind: 'choice',
            multiple: false,
            options: [
              { id: 'sharp', text: 'The sharp', music: null },
              { id: 'flat', text: 'The flat', music: null },
            ],
          },
        },
        solution: { kind: 'choice', selected: ['sharp'] },
      },
    ],
  };
  const withPreview = (answer: PreviewResult) => {
    const preview = vi.fn<NonNullable<EditorEnv['preview']>>(() => Promise.resolve(answer));
    return { preview, environment: { ...env, preview } };
  };

  it('is not offered where nothing can produce it', () => {
    showItem({ exercise: exercise('note-place') });
    expect(screen.queryByRole('button', { name: 'Preview' })).not.toBeInTheDocument();
  });

  it('shows the exercise as a learner gets it, built from the draft as it stands', async () => {
    const { preview, environment } = withPreview({ data: shown });
    const { user } = showItem({ exercise: exercise('note-place') }, environment);
    await user.click(screen.getByRole('button', { name: 'Preview' }));
    expect(preview).toHaveBeenCalledWith({
      item: { exercise: exercise('note-place') },
      locale: 'en',
      defaultLocale: 'en',
      seed: 0,
    });
    const sample = within(await screen.findByRole('list', { name: 'Preview' }));
    expect(sample.getByRole('heading', { name: 'Which sign raises a note?' })).toBeVisible();
    expect(sample.getByText('As a learner sees it')).toBeVisible();
    // It can be tried: answering shows the right answer, nothing is graded or sent.
    expect(sample.getByRole('radio', { name: 'The sharp' })).not.toBeChecked();
    await user.click(sample.getByRole('button', { name: 'Show the answer' }));
    await waitFor(() => expect(sample.getByRole('radio', { name: /The sharp/ })).toBeChecked());
    await user.click(sample.getByRole('button', { name: 'Hide the answer' }));
    expect(sample.getByRole('radio', { name: 'The sharp' })).not.toBeChecked();
  });

  it('asks again in another language, and closes', async () => {
    const { preview, environment } = withPreview({ data: shown });
    const { user } = showItem({ exercise: exercise('note-place') }, environment);
    await user.click(screen.getByRole('button', { name: 'Preview' }));
    await screen.findByRole('list', { name: 'Preview' });
    await choose(user, screen.getByRole('combobox', { name: 'Language' }), 'RU');
    await waitFor(() => expect(preview).toHaveBeenLastCalledWith(expect.objectContaining({ locale: 'ru' })));
    await user.click(await screen.findByRole('button', { name: 'Close' }));
    expect(screen.queryByRole('list', { name: 'Preview' })).not.toBeInTheDocument();
  });

  it('deals other examples from a generator', async () => {
    const two = { items: [shown.items[0]!, shown.items[0]!] };
    const { preview, environment } = withPreview({ data: two });
    const { user } = showItem({ generator: generator('note-identify') }, environment);
    await user.click(screen.getByRole('button', { name: 'Preview' }));
    expect(await screen.findByText('Example 2 of 2')).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Other examples' }));
    await waitFor(() => expect(preview).toHaveBeenLastCalledWith(expect.objectContaining({ seed: 1 })));
    // One fixed exercise has no other examples to deal.
    expect(preview.mock.calls[0]![0].item).toHaveProperty('generator');
  });

  it('says why a draft cannot be shown yet', async () => {
    const { environment } = withPreview({
      problems: ['exercise.note-place.data.note: String should match pattern'],
    });
    const { user } = showItem({ exercise: exercise('note-place') }, environment);
    await user.click(screen.getByRole('button', { name: 'Preview' }));
    expect(await screen.findByText('This cannot be shown yet:')).toBeVisible();
    expect(screen.getByText(/data\.note: String should match pattern/)).toBeVisible();
    expect(screen.queryByRole('list', { name: 'Preview' })).not.toBeInTheDocument();
  });
});

// ------------------------------------------------------------- blocks of theory

function showBlock(initial: DraftBlock) {
  const changes: DraftBlock[] = [];
  function Host() {
    const [block, setBlock] = useState(initial);
    return (
      <EditorEnvProvider value={env}>
        <BlockEditor
          block={block}
          onChange={(next) => {
            changes.push(next);
            setBlock(next);
          }}
        />
      </EditorEnvProvider>
    );
  }
  renderWithMusic(<Host />);
  return { changes, last: () => changes.at(-1) ?? initial, user: userEvent.setup() };
}

describe('the music of a theory block', () => {
  const block = (type: string) => structuredClone(templates.blocks[type]) as DraftBlock;

  it('is written on a staff, or opened as JSON', async () => {
    const { last, user } = showBlock(block('notation'));
    const staff = within(screen.getByRole('group', { name: 'Score' }));
    await user.click(staff.getByRole('button', { name: 'Add a note' }));
    const written = last() as Extract<DraftBlock, { type: 'notation' }>;
    expect(written.score.measures.flat().length).toBeGreaterThan(0);

    await user.click(screen.getByRole('button', { name: 'More settings' }));
    await user.click(screen.getByRole('button', { name: 'JSON' }));
    expect(screen.getByLabelText('Score (JSON)')).toHaveValue(JSON.stringify(written.score, null, 2));
    expect(screen.queryByRole('group', { name: 'Score' })).not.toBeInTheDocument();
  });

  it('lists the sounds of an example, each a note or several together', async () => {
    const { last, user } = showBlock({ ...block('audio'), sequence: [['C4'], ['E4']] } as DraftBlock);
    const sounds = within(screen.getByRole('group', { name: 'Sounds, one after another' }));
    const second = within(sounds.getByRole('group', { name: 'Sound 2' }));
    await user.click(second.getByRole('button', { name: 'Add a note' }));
    await user.click(sounds.getByRole('button', { name: 'Add a sound' }));
    await user.click(sounds.getByRole('button', { name: 'Remove sound 1' }));
    expect((last() as { sequence: string[][] }).sequence).toEqual([['E4', 'E4'], ['E4']]);
  });

  it('marks keys by pressing them on the keyboard it shows', async () => {
    const { last, user } = showBlock({
      ...block('keyboard'),
      low: 'C4',
      high: 'B4',
      highlight: ['E4'],
    } as DraftBlock);
    const keys = within(screen.getByRole('group', { name: 'Highlighted keys' }));
    expect(keys.getByRole('button', { name: 'E4' })).toHaveAttribute('aria-pressed', 'true');
    await user.click(keys.getByRole('button', { name: 'C4' }));
    expect((last() as { highlight: string[] }).highlight).toEqual(['C4', 'E4']);
    await user.click(keys.getByRole('button', { name: 'E4' }));
    expect((last() as { highlight: string[] }).highlight).toEqual(['C4']);

    // The range is two notes; the keyboard follows it.
    const high = within(screen.getByRole('group', { name: 'Highest key' }));
    await choose(user, high.getByRole('combobox', { name: 'Octave' }), '5');
    expect((last() as { high: string }).high).toBe('B5');
    expect(keys.getByRole('button', { name: 'C5' })).toBeInTheDocument();
  });
});
