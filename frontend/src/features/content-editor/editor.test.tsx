/**
 * The content editor's forms, driven the way an author drives them, against what the
 * editor API really returns: `fixtures/editor.json` is exported by the backend
 * (python -m scripts.export_schemas) from the repository's own content.
 */
import { fireEvent, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { useState, type ReactNode } from 'react';
import { createMemoryRouter, Link, RouterProvider, useNavigate } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';

import type {
  DraftCourse,
  DraftLesson,
  DraftTopic,
  EditorTemplates,
  LocalizedText,
  SaveOut,
} from '@/shared/api/types';
import fixture from '@/test/fixtures/editor.json';
import { renderWithMusic as render } from '@/test/harness';
import { choose } from '@/test/select';

import { EditorEnvProvider, type EditorEnv } from './EditorContext';
import { EditorFrame, type SaveResult } from './EditorFrame';
import { JsonField, LanguageBar, LocalizedField } from './fields';
import { CourseForm, LessonForm, TopicForm } from './forms';

const env: EditorEnv = {
  locales: fixture.locales,
  defaultLocale: fixture.defaultLocale,
  templates: fixture.templates as unknown as EditorTemplates,
};
const lesson = fixture.lesson as unknown as DraftLesson;
const topic = fixture.topic as unknown as DraftTopic;
const course = fixture.course as unknown as DraftCourse;

const saved = (problems: SaveOut['problems'] = []): SaveResult => ({
  data: { id: 'teacher/c1/saved', saved: true, revision: 'r2', contentVersion: 'v2', problems },
});
const refused = (status: number, code: string, details?: unknown): SaveResult => ({
  error: { status, data: { error: { code, message: code, details } } },
});

/** The editor needs a data router (it guards navigation) and the course's environment. */
function renderEditor(ui: ReactNode) {
  const router = createMemoryRouter([
    {
      path: '/',
      element: (
        <EditorEnvProvider value={env}>
          {ui}
          <Link to="/elsewhere">Leave</Link>
        </EditorEnvProvider>
      ),
    },
    { path: '/elsewhere', element: <p>Elsewhere</p> },
  ]);
  return { ...render(<RouterProvider router={router} />), user: userEvent.setup() };
}

function editLesson(
  save = vi.fn<(draft: DraftLesson, dryRun: boolean) => Promise<SaveResult>>(() =>
    Promise.resolve(saved()),
  ),
  extra: { onReload?: () => void; source?: DraftLesson } = {},
) {
  const view = renderEditor(
    <EditorFrame
      heading="Lesson"
      source={extra.source ?? lesson}
      save={save}
      onReload={extra.onReload}
    >
      {(draft, change) => <LessonForm draft={draft} onChange={change} isNew={false} />}
    </EditorFrame>,
  );
  return { ...view, save, sent: () => save.mock.lastCall![0] };
}

const status = () => screen.getByTestId('draft-state');
const saveButton = () => screen.getByRole('button', { name: 'Save' });
const steps = () => [...document.querySelectorAll<HTMLElement>('[data-step]')];
/** Unfold a step (they start folded) and return queries scoped to it. */
async function openStep(user: ReturnType<typeof userEvent.setup>, number: number) {
  const step = steps()[number - 1]!;
  await user.click(within(step).getByRole('button', { name: new RegExp(`^Step ${number}\\.`) }));
  return within(step);
}
/** Write the texts in another language: one is edited at a time. */
async function writeIn(user: ReturnType<typeof userEvent.setup>, language: string) {
  await user.click(screen.getByRole('button', { name: new RegExp(`^${language}`) }));
}
/** Unfold a "More settings" of a part of the form (the last by default) and return its queries. */
async function more(user: ReturnType<typeof userEvent.setup>, scope = within(document.body), at = -1) {
  await user.click(scope.getAllByRole('button', { name: 'More settings' }).at(at)!);
  return scope;
}

afterEach(() => {
  vi.restoreAllMocks();
  localStorage.clear(); // the language written in is remembered
});

// ------------------------------------------------------------------------ fields

describe('LocalizedField', () => {
  function Harness({ initial }: { initial: LocalizedText | null }) {
    const [value, setValue] = useState(initial);
    return (
      <EditorEnvProvider value={env}>
        <LanguageBar draft={{ title: value }} />
        <LocalizedField label="Title" value={value} onChange={setValue} />
        <output>{JSON.stringify(value)}</output>
      </EditorEnvProvider>
    );
  }
  const value = () => JSON.parse(screen.getByRole('status').textContent!) as LocalizedText;

  it('shows the language being written in, and keeps the key of the text', async () => {
    const user = userEvent.setup();
    render(<Harness initial={{ $key: 'title', $t: { en: 'Staff', ru: 'Стан', zh: '谱' } }} />);
    // The main language first, and only it.
    expect(screen.getByLabelText('Title (EN)')).toHaveValue('Staff');
    expect(screen.queryByLabelText('Title (RU)')).not.toBeInTheDocument();

    await writeIn(user, 'Русский');
    const russian = screen.getByLabelText('Title (RU)');
    expect(screen.queryByLabelText('Title (EN)')).not.toBeInTheDocument();
    await user.clear(russian);
    await user.type(russian, 'Нотный стан');
    expect(value()).toEqual({ $key: 'title', $t: { en: 'Staff', ru: 'Нотный стан', zh: '谱' } });
  });

  it('counts what is left to write in each language, and compares them side by side', async () => {
    const user = userEvent.setup();
    render(<Harness initial={{ $t: { en: 'Staff', ru: '', zh: '' } }} />);
    expect(screen.getByRole('button', { name: 'English' })).toHaveAttribute('aria-pressed', 'true');
    expect(screen.getByRole('button', { name: 'Русский empty: 1' })).toBeVisible();

    await user.click(screen.getByRole('button', { name: 'All languages side by side' }));
    for (const code of ['EN', 'RU', 'ZH']) {
      expect(screen.getByLabelText(`Title (${code})`)).toBeVisible();
    }
  });

  it('starts a new text, with every language present, when there was none', async () => {
    const user = userEvent.setup();
    render(<Harness initial={null} />);
    await writeIn(user, 'Русский');
    await user.type(screen.getByLabelText('Title (RU)'), 'Да');
    expect(value()).toEqual({ $t: { en: '', ru: 'Да', zh: '' } });
  });
});

describe('JsonField', () => {
  function Harness({ initial, onChange }: { initial: unknown; onChange: (v: unknown) => void }) {
    const [value, setValue] = useState(initial);
    return (
      <EditorEnvProvider value={env}>
        <JsonField
          label="Score"
          value={value}
          onChange={(next) => {
            setValue(next);
            onChange(next);
          }}
        />
        <button type="button" onClick={() => setValue({ replaced: true })}>
          Replace
        </button>
      </EditorEnvProvider>
    );
  }

  it('passes on only text that parses, and says what is wrong otherwise', () => {
    const onChange = vi.fn();
    render(<Harness initial={{ clef: 'treble' }} onChange={onChange} />);
    const box = screen.getByLabelText('Score');
    expect(box).toHaveValue('{\n  "clef": "treble"\n}');

    fireEvent.change(box, { target: { value: '{"clef": "bass"}' } });
    expect(onChange).toHaveBeenLastCalledWith({ clef: 'bass' });
    expect(box).toHaveValue('{"clef": "bass"}'); // the author's formatting is kept while typing

    fireEvent.change(box, { target: { value: '{"clef": ' } });
    expect(onChange).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('alert')).toHaveTextContent('This is not valid JSON');
    expect(box).toBeInvalid();
  });

  it('shows a value that was replaced from outside', async () => {
    render(<Harness initial={{ clef: 'treble' }} onChange={vi.fn()} />);
    await userEvent.click(screen.getByRole('button', { name: 'Replace' }));
    expect(screen.getByLabelText('Score')).toHaveValue('{\n  "replaced": true\n}');
  });
});

// ------------------------------------------------------------- editing a lesson

describe('editing a lesson', () => {
  it('starts clean and saves an edit with the text key intact', async () => {
    const { user, save, sent } = editLesson();
    expect(status()).toHaveTextContent('No unsaved changes');
    expect(saveButton()).toBeDisabled();
    // Nobody types an identifier, and the address the lesson has is not a field.
    expect(screen.queryByLabelText('Id')).not.toBeInTheDocument();
    // Nor is it talked about: it is said once, before the first save.
    expect(screen.queryByText(/address/i)).not.toBeInTheDocument();
    // Nor how long the lesson takes: nothing shows it any more.
    expect(screen.queryByLabelText('Duration, minutes')).not.toBeInTheDocument();

    await writeIn(user, 'Русский');
    const title = screen.getByLabelText('Title (RU)'); // steps are folded: only the lesson's own
    expect(title).toHaveValue('Ноты на нотном стане');
    await user.clear(title);
    await user.type(title, 'Ноты и стан');
    expect(status()).toHaveTextContent('There are unsaved changes');

    await user.click(saveButton());
    expect(save).toHaveBeenCalledWith(expect.anything(), false);
    expect(sent().title).toEqual({
      $key: 'title',
      $t: { en: 'Notes on the staff', ru: 'Ноты и стан', zh: '五线谱上的音符' },
    });
    expect(sent().steps).toEqual(lesson.steps); // nothing else changed
    expect(await screen.findByText('Saved. Learners see the new version now.')).toBeVisible();
  });

  it('checks a draft without saving it', async () => {
    const { user, save } = editLesson();
    await user.click(screen.getByRole('button', { name: 'Check without saving' }));
    expect(save).toHaveBeenCalledWith(lesson, true);
    expect(await screen.findByText('No errors found. Nothing was saved.')).toBeVisible();
  });

  it('lists what the server found wrong, with the place of each fault', async () => {
    const problems = [
      { severity: 'error', where: 'lesson:notes-on-the-staff [en]', message: 'missing translation' },
      { severity: 'warning', where: 'lesson:notes-on-the-staff [zh]', message: 'missing translation' },
    ];
    const { user } = editLesson(
      vi.fn(() => Promise.resolve(refused(422, 'content_invalid', { problems }))),
    );
    await user.type(screen.getByLabelText('Title (EN)'), '!');
    await user.click(saveButton());

    expect(await screen.findByText('Not saved: the content has errors.')).toBeVisible();
    const listed = screen.getAllByRole('listitem').filter((item) => item.querySelector('code'));
    expect(listed.map((item) => item.textContent)).toEqual([
      'Errorlesson:notes-on-the-staff [en]: missing translation',
      'Warninglesson:notes-on-the-staff [zh]: missing translation',
    ]);
    expect(status()).toHaveTextContent('There are unsaved changes'); // the work is still there
  });

  it('shows warnings of a successful save', async () => {
    const warning = { severity: 'warning' as const, where: 'lesson:x [zh]', message: 'missing' };
    const { user } = editLesson(vi.fn(() => Promise.resolve(saved([warning]))));
    await user.type(screen.getByLabelText('Title (EN)'), '!');
    await user.click(saveButton());
    expect(await screen.findByText(/lesson:x \[zh\]/)).toBeVisible();
    expect(screen.getByText('Saved. Learners see the new version now.')).toBeVisible();
  });

  it('drops the last report while the next answer is on its way', async () => {
    let answer!: (result: SaveResult) => void;
    const save = vi
      .fn<(draft: DraftLesson, dryRun: boolean) => Promise<SaveResult>>()
      .mockResolvedValueOnce(saved())
      .mockReturnValueOnce(new Promise((resolve) => (answer = resolve)));
    const { user } = editLesson(save);
    await user.type(screen.getByLabelText('Title (EN)'), '!');
    await user.click(saveButton());
    expect(await screen.findByText('Saved. Learners see the new version now.')).toBeVisible();

    await user.type(screen.getByLabelText('Title (EN)'), '?');
    await user.click(saveButton());
    // Otherwise "Saved" would be on screen before this change has been saved.
    expect(screen.queryByText('Saved. Learners see the new version now.')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Saving…' })).toBeDisabled();

    answer(refused(409, 'content_changed'));
    expect(await screen.findByText(/someone else changed this/)).toBeVisible();
  });

  it('offers to reload when someone else saved first', async () => {
    const onReload = vi.fn();
    const { user } = editLesson(
      vi.fn(() => Promise.resolve(refused(409, 'content_changed'))),
      { onReload },
    );
    await user.type(screen.getByLabelText('Title (EN)'), '!');
    await user.click(saveButton());
    expect(await screen.findByText(/someone else changed this/)).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Reload the latest version' }));
    expect(onReload).toHaveBeenCalled();
  });

  it('reports a failure it knows nothing about', async () => {
    const { user } = editLesson(vi.fn(() => Promise.resolve({ error: { status: 'FETCH_ERROR' } })));
    await user.click(screen.getByRole('button', { name: 'Check without saving' }));
    expect(await screen.findByText(/Could not save/)).toBeVisible();
  });

  it('takes over the version the server sends after a save', async () => {
    const { user, rerender } = editLesson();
    await user.type(screen.getByLabelText('Title (EN)'), ' (draft)');
    expect(status()).toHaveTextContent('unsaved');

    const fromServer: DraftLesson = {
      ...lesson,
      title: { $key: 'title', $t: { ...lesson.title.$t, en: 'New' } },
    };
    const router = createMemoryRouter([
      {
        path: '/',
        element: (
          <EditorEnvProvider value={env}>
            <EditorFrame heading="Lesson" source={fromServer} save={vi.fn()}>
              {(draft, change) => <LessonForm draft={draft} onChange={change} isNew={false} />}
            </EditorFrame>
          </EditorEnvProvider>
        ),
      },
    ]);
    rerender(<RouterProvider router={router} />);
    expect(screen.getByLabelText('Title (EN)')).toHaveValue('New');
    expect(status()).toHaveTextContent('No unsaved changes');
  });
});

describe('the steps of a lesson', () => {
  it('lists every step with its kind, folded until asked for', async () => {
    const { user } = editLesson();
    expect(steps()).toHaveLength(lesson.steps.length);
    expect(steps()[0]).toHaveTextContent('Step 1. The staff (theory)');
    // A theory step, then the practice on it.
    expect(steps()[1]).toHaveTextContent('Step 2. The lines of the staff (practice)');
    expect(steps()[4]).toHaveTextContent('Step 5. Read the notes (practice)');
    expect(screen.queryByLabelText('Step id')).not.toBeInTheDocument();

    const first = await openStep(user, 1);
    expect(first.getByRole('button', { name: /^Step 1\./ })).toHaveAttribute('aria-expanded', 'true');
    // Its id is a detail most authors never touch: it waits under "More settings".
    expect(first.queryByLabelText('Step id')).not.toBeInTheDocument();
    await more(user, first);
    expect(first.getByLabelText('Step id')).toHaveValue('staff');
  });

  it('adds a step from the server template, with an id of its own', async () => {
    const { user, sent } = editLesson();
    await user.click(screen.getByRole('button', { name: 'Theory' }));
    expect(steps()).toHaveLength(lesson.steps.length + 1);
    // The new step is unfolded, ready to be written.
    const fresh = within(steps().at(-1)!);
    expect(fresh.getByLabelText('Text (EN)')).toBeVisible();
    await more(user, fresh);
    expect(fresh.getByLabelText('Step id')).toHaveValue('step-10');

    await user.click(saveButton());
    const added = sent().steps.at(-1)!;
    expect(added).toMatchObject({ id: 'step-10', kind: 'theory' });
    expect(added.kind === 'theory' && added.blocks).toEqual([
      { type: 'markdown', text: { $t: { en: '', ru: '', zh: '' } } },
    ]);

    // A second one must not share anything with the first, not even its id.
    await user.click(screen.getByRole('button', { name: 'Practice' }));
    await user.click(saveButton());
    expect(sent().steps.at(-1)).toMatchObject({ id: 'step-11', kind: 'practice' });
  });

  it('reorders and removes steps', async () => {
    const { user, sent } = editLesson();
    await user.click(screen.getByRole('button', { name: 'Move down: Step 1' }));
    await user.click(screen.getByRole('button', { name: 'Remove: Step 3' }));
    await user.click(saveButton());
    const ids = lesson.steps.map((step) => step.id);
    expect(sent().steps.map((step) => step.id)).toEqual([ids[1], ids[0], ...ids.slice(3)]);
    expect(screen.getByRole('button', { name: 'Move up: Step 1' })).toBeDisabled();
  });

  it('edits, adds and removes the blocks of a theory step', async () => {
    const { user, sent } = editLesson();
    const first = await openStep(user, 1);

    await user.click(first.getByRole('button', { name: 'Remove: Block 4: note' }));
    await user.click(first.getByRole('button', { name: 'sound' })); // add a sound example
    await writeIn(user, '中文');
    await user.type(first.getByLabelText('Text (ZH)'), '。');
    // Music data has a picker; the same data can be opened as JSON, block by block,
    // under "More settings": the new sound's is the one before the step's own.
    await more(user, first, -2);
    await user.click(first.getByRole('button', { name: 'JSON' }));
    fireEvent.change(first.getByLabelText('Notes (JSON)'), { target: { value: '[["G4"]]' } });
    await user.click(saveButton());

    const step = sent().steps[0]!;
    if (step.kind !== 'theory') throw new Error('expected a theory step');
    expect(step.blocks.map((block) => block.type)).toEqual([
      'markdown',
      'notation',
      'notation',
      'audio',
    ]);
    expect(step.blocks[3]).toMatchObject({ type: 'audio', sequence: [['G4']] });
    const text = step.blocks[0]!;
    expect(text.type === 'markdown' && text.text.$t.zh!.endsWith('。')).toBe(true);
    expect(text.type === 'markdown' && text.text.$key).toBe('staff.intro');
  });

  it('switches what a practice step gives, starting from a valid template', async () => {
    const { user, sent } = editLesson();
    const practice = await openStep(user, 5); // "Read the notes": a note-identify generator
    expect(practice.getByRole('radio', { name: /^Trainer/ })).toBeChecked();
    expect(practice.getByRole('radio', { name: /^Name the note/ })).toBeChecked();
    expect(practice.getByLabelText('How many exercises')).toHaveValue(6);

    await user.click(practice.getByRole('radio', { name: /^Interval by ear/ }));
    await user.click(saveButton());
    let step = sent().steps[4]!;
    expect(step).toMatchObject({ id: 'read-notes', kind: 'practice' }); // the step itself is kept
    expect(step.kind === 'practice' && step.generator).toEqual(env.templates.generators['interval-ear']);

    // Written by hand, it is a question with options, whatever the trainer was.
    await user.click(practice.getByRole('radio', { name: /^A question with options/ }));
    // There is no type to choose for it: that part is folded and cannot be opened.
    const which = practice.getByRole('button', { name: 'Which exercise' });
    expect(which).toBeDisabled();
    expect(which).toHaveAttribute('aria-expanded', 'false');
    expect(practice.queryByRole('radio', { name: /^Interval by ear/ })).not.toBeInTheDocument();
    const question = practice.getByLabelText('Question (EN)');
    await user.clear(question);
    await user.type(question, 'Which interval?');
    await user.click(saveButton());
    step = sent().steps[4]!;
    if (step.kind !== 'practice') throw new Error('expected a practice step');
    expect(step.generator).toBeUndefined();
    expect(step.exercise).toMatchObject({
      ...env.templates.exercises['theory-choice'],
      prompt: { $t: { en: 'Which interval?', ru: '', zh: '' } },
    });
  });

  it('holds back saving while a JSON field does not parse', async () => {
    const { user, save } = editLesson();
    const practice = await openStep(user, 5);
    const settings = practice.getByLabelText('Generator settings (JSON)');

    fireEvent.change(settings, { target: { value: '{"range": ["C4", ' } });
    expect(status()).toHaveTextContent('Fix the JSON marked in red to continue');
    expect(saveButton()).toBeDisabled();
    expect(screen.getByRole('button', { name: 'Check without saving' })).toBeDisabled();

    fireEvent.change(settings, { target: { value: '{"range": ["C4", "G5"]}' } });
    await user.click(saveButton());
    const step = save.mock.lastCall![0].steps[4]!;
    expect(step.kind === 'practice' && step.generator).toMatchObject({
      type: 'note-identify',
      params: { range: ['C4', 'G5'] },
    });
  });
});

describe('the lesson test', () => {
  it('can take in the exercises of the lesson, and then needs no items of its own', async () => {
    const { user, sent } = editLesson();
    const test = within(screen.getByRole('heading', { name: 'Lesson test' }).parentElement!);
    const include = test.getByRole('switch', { name: 'Use the exercises of the lesson' });
    expect(include).toHaveAttribute('aria-checked', 'false');
    await user.click(include);
    expect(include).toHaveAttribute('aria-checked', 'true');
    // With the lesson's exercises in it, every item of its own may go.
    for (let left = (lesson.test.items ?? []).length; left > 0; left -= 1) {
      await user.click(test.getByRole('button', { name: 'Remove: Item 1' }));
    }
    expect(test.getByText(/No items of its own/)).toBeVisible();
    await user.click(saveButton());
    expect(sent().test).toMatchObject({ includePractice: true, items: [] });
  });

  it('folds its parts under headings of their own', async () => {
    const { user } = editLesson();
    const test = within(screen.getByRole('heading', { name: 'Lesson test' }).parentElement!);
    const gets = test.getByRole('button', { name: 'What the learner gets' });
    expect(gets).toHaveAttribute('aria-expanded', 'true');
    await user.click(gets);
    expect(gets).toHaveAttribute('aria-expanded', 'false');
    expect(gets).toHaveTextContent('Trainer'); // folded, it says what is chosen
    expect(test.queryByRole('radio', { name: /^Trainer/ })).not.toBeInTheDocument();
  });

  it('folds every item but the first, each saying in a line what it is', async () => {
    const { user } = editLesson();
    const test = within(screen.getByRole('heading', { name: 'Lesson test' }).parentElement!);
    const items = () => test.getAllByRole('button', { name: /^Item \d/ });
    expect(items().map((item) => item.getAttribute('aria-expanded'))).toEqual([
      'true',
      'false',
      'false',
      'false',
      'false',
    ]);
    expect(items()[1]).toHaveTextContent('trainer: Write the note');
    expect(items()[2]).toHaveTextContent(/Item 3Which of these notes is written on a ledger line/);
    expect(test.getAllByRole('radio', { name: /^A question with options/ })).toHaveLength(1);

    await user.click(items()[2]!);
    expect(items()[2]).toHaveAttribute('aria-expanded', 'true');
    // A new item is unfolded, ready to be written; the others fold.
    await user.click(test.getByRole('button', { name: '+ Add an item' }));
    expect(items().map((item) => item.getAttribute('aria-expanded'))).toEqual([
      'false',
      'false',
      'false',
      'false',
      'false',
      'true',
    ]);
  });

  it('edits the pass mark and the items', async () => {
    const { user, sent } = editLesson();
    const test = within(screen.getByRole('heading', { name: 'Lesson test' }).parentElement!);
    // Folded, the settings of the test are said in a line.
    expect(test.getByText(/pass from 80%/)).toBeVisible();
    await more(user, test, 0);
    const passMark = test.getByLabelText('Pass mark, %');
    expect(passMark).toHaveValue(80);
    fireEvent.change(passMark, { target: { value: '65' } });
    await user.click(test.getByRole('button', { name: 'Remove: Item 1' }));
    await user.click(test.getByRole('button', { name: '+ Add an item' }));
    await user.click(saveButton());

    expect(sent().test.passScore).toBe(0.65);
    expect(sent().test.items).toEqual([...(lesson.test.items ?? []).slice(1), env.templates.item]);
  });
});

// ------------------------------------------------------------------ new documents

describe('a new lesson', () => {
  function create(onSaved = vi.fn()) {
    const save = vi.fn<(draft: DraftLesson, dryRun: boolean) => Promise<SaveResult>>(() =>
      Promise.resolve(saved()),
    );
    const view = renderEditor(
      <EditorFrame<DraftLesson>
        heading="New lesson"
        source={env.templates.lesson}
        save={save}
        onSaved={onSaved}
      >
        {(draft, change) => <LessonForm draft={draft} onChange={change} isNew />}
      </EditorFrame>,
    );
    return { ...view, save, onSaved };
  }

  it('asks for a title and for no identifier: the server names it', async () => {
    const { user, save, onSaved } = create();
    expect(screen.queryByLabelText('Id')).not.toBeInTheDocument();
    expect(screen.getByText(/Its address is made from the title when you first save/)).toBeVisible();

    await user.type(screen.getByLabelText('Title (EN)'), 'Minor scales');
    await user.click(saveButton());
    // The draft goes as it is: whatever its template has in place of an id is not a name.
    expect(save.mock.lastCall![0]).toMatchObject({ id: '' });
    // Nothing is hidden one by one: who sees it is said for the course.
    expect(save.mock.lastCall![0]).not.toHaveProperty('retired');
    expect(screen.queryByRole('checkbox', { name: /Hidden from learners/ })).not.toBeInTheDocument();
    await waitFor(() => expect(onSaved).toHaveBeenCalledTimes(1));
    // What follows the save is told where the lesson now is.
    expect(onSaved.mock.lastCall![1]).toMatchObject({ id: 'teacher/c1/saved' });
  });

  it('moves on to the saved lesson without asking about unsaved changes', async () => {
    // The template never becomes the saved lesson, so the draft still differs from it.
    function NewLesson() {
      const navigate = useNavigate();
      return (
        <EditorFrame<DraftLesson>
          heading="New lesson"
          source={env.templates.lesson}
          save={() => Promise.resolve(saved())}
          onSaved={() => void navigate('/elsewhere')}
        >
          {(draft, change) => <LessonForm draft={draft} onChange={change} isNew />}
        </EditorFrame>
      );
    }
    const { user } = renderEditor(<NewLesson />);
    await user.type(screen.getByLabelText('Title (EN)'), 'Minor scales');
    await user.click(saveButton());
    expect(await screen.findByText('Elsewhere')).toBeVisible();
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
  });

  it('is reported as saved on the page that goes on editing it', () => {
    const created: SaveOut = {
      id: 'teacher/c1/saved',
      saved: true,
      revision: 'r2',
      contentVersion: 'v2',
      problems: [
        {
          where: 'lesson:minor-scales [zh]',
          message: "missing translation for 'title'",
          severity: 'warning',
        },
      ],
    };
    renderEditor(
      <EditorFrame heading="Lesson" source={lesson} save={vi.fn()} created={created}>
        {(draft, change) => <LessonForm draft={draft} onChange={change} isNew={false} />}
      </EditorFrame>,
    );
    expect(screen.getByText('Saved. Learners see the new version now.')).toBeVisible();
    expect(screen.getByText(/missing translation for 'title'/)).toBeVisible();
    expect(status()).toHaveTextContent('No unsaved changes');
  });
});

// ---------------------------------------------------------------- topic and course

describe('topic and course', () => {
  it('reorders the lessons of a topic by name', async () => {
    const save = vi.fn<(draft: DraftTopic, dryRun: boolean) => Promise<SaveResult>>(() =>
      Promise.resolve(saved()),
    );
    const titles = { 'notes-on-the-staff': 'Notes on the staff', 'rhythm-and-intervals': 'Rhythm' };
    const { user } = renderEditor(
      <EditorFrame heading="Topic" source={topic} save={save}>
        {(draft, change) => (
          <TopicForm draft={draft} onChange={change} isNew={false} lessonTitles={titles} />
        )}
      </EditorFrame>,
    );
    await writeIn(user, 'Русский');
    expect(screen.getByLabelText('Title (RU)')).toHaveValue('Основы нотной записи');
    await user.click(screen.getByRole('button', { name: 'Move down: Notes on the staff' }));
    expect(screen.queryByRole('checkbox', { name: /Hidden from learners/ })).not.toBeInTheDocument();
    await user.click(saveButton());
    expect(save.mock.lastCall![0]).toMatchObject({
      id: 'notation-basics',
      lessons: ['rhythm-and-intervals', 'notes-on-the-staff'],
    });
  });

  it('offers to add a lesson where its lessons are ordered', () => {
    renderEditor(
      <EditorFrame heading="Topic" source={topic} save={vi.fn()}>
        {(draft, change) => (
          <TopicForm
            draft={draft}
            onChange={change}
            isNew={false}
            lessonTitles={{}}
            addLesson="/studio/teacher/c1/new-lesson?topic=notation-basics"
          />
        )}
      </EditorFrame>,
    );
    const order = within(screen.getByRole('heading', { name: 'Order of lessons' }).parentElement!);
    expect(order.getByRole('link', { name: '+ Add a lesson' })).toHaveAttribute(
      'href',
      '/studio/teacher/c1/new-lesson?topic=notation-basics',
    );
  });

  it('says so when a topic has no lessons to order', () => {
    renderEditor(
      <EditorFrame heading="Topic" source={env.templates.topic} save={vi.fn()}>
        {(draft, change) => <TopicForm draft={draft} onChange={change} isNew lessonTitles={{}} />}
      </EditorFrame>,
    );
    expect(screen.getByText(/This topic has no lessons yet/)).toBeVisible();
  });

  it('changes how the course unlocks', async () => {
    const save = vi.fn<(draft: DraftCourse, dryRun: boolean) => Promise<SaveResult>>(() =>
      Promise.resolve(saved()),
    );
    const { user } = renderEditor(
      <EditorFrame heading="Course" source={course} save={save}>
        {(draft, change) => (
          <CourseForm
            draft={draft}
            onChange={change}
            topicTitles={{ 'notation-basics': 'Basics' }}
          />
        )}
      </EditorFrame>,
    );
    await choose(user, screen.getByLabelText('How lessons open'), 'Everything is open at once');
    await user.click(saveButton());
    // The order of the course's topics is kept, whatever the course has grown to.
    expect(save.mock.lastCall![0]).toMatchObject({ unlock: 'free' });
    expect(save.mock.lastCall![0].topics?.[0]).toBe('notation-basics');
    expect(screen.getByText('Basics')).toBeVisible();
  });
});

// --------------------------------------------------------------- unsaved changes

describe('leaving with unsaved changes', () => {
  it('asks first, and stays when the answer is no', async () => {
    const { user } = editLesson();
    await user.type(screen.getByLabelText('Title (EN)'), '!');
    await user.click(screen.getByRole('link', { name: 'Leave' }));
    const question = await screen.findByRole('alertdialog', { name: /unsaved changes/ });
    await user.click(within(question).getByRole('button', { name: 'Cancel' }));
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
    expect(screen.queryByText('Elsewhere')).not.toBeInTheDocument();
    // What was typed is still there to be saved.
    expect((screen.getByLabelText('Title (EN)') as HTMLInputElement).value).toMatch(/!$/);

    await user.click(screen.getByRole('link', { name: 'Leave' }));
    await user.click(
      within(await screen.findByRole('alertdialog')).getByRole('button', {
        name: 'Leave without saving',
      }),
    );
    expect(await screen.findByText('Elsewhere')).toBeVisible();
  });

  it('does not ask when nothing was changed, or once it has been saved', async () => {
    const { user } = editLesson();
    await user.type(screen.getByLabelText('Title (EN)'), '!');
    await user.click(saveButton());
    await screen.findByText('Saved. Learners see the new version now.');
    await user.click(screen.getByRole('link', { name: 'Leave' }));
    expect(await screen.findByText('Elsewhere')).toBeVisible();
    expect(screen.queryByRole('alertdialog')).not.toBeInTheDocument();
  });
});
