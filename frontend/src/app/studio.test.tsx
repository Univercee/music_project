/** The studio: a teacher's own courses and lessons, creating them and deciding who sees them. */
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Provider } from 'react-redux';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { PublicationPanel } from '@/features/studio/PublicationPanel';
import {
  CourseLayout,
  CoursePage,
  NewStandaloneLessonPage,
  StandaloneLessonPage,
  StudioPage,
} from '@/pages/StudioPages';
import { sessionStarted } from '@/shared/api/sessionSlice';
import type {
  ContentTree,
  EditorTemplates,
  Publication,
  StandaloneLessonOut,
  StudioItem,
  StudioOut,
} from '@/shared/api/types';
import fixture from '@/test/fixtures/editor.json';
import { refuse, serve } from '@/test/server';
import { choose } from '@/test/select';

import { createStore } from './store';

const PRIVATE: Publication = { visibility: 'private', archived: false, moderationState: 'ok' };
const PUBLIC: Publication = { ...PRIVATE, visibility: 'public' };
const templates = fixture.templates as unknown as EditorTemplates;

const item = (overrides: Partial<StudioItem>): StudioItem => ({
  kind: 'course',
  // An address: the teacher's handle, and a name the server made from the title.
  id: 'teacher/my-course',
  title: { en: 'My course', ru: 'Мой курс' },
  locales: ['en', 'ru'],
  defaultLocale: 'en',
  publication: PRIVATE,
  topicCount: 2,
  lessonCount: 5,
  updatedAt: '2026-01-01T00:00:00Z',
  ...overrides,
});

const studio = (overrides: Partial<StudioOut> = {}): StudioOut => ({
  courses: [],
  lessons: [],
  languages: ['en', 'ru', 'zh'],
  maxCourses: 50,
  maxLessons: 1000,
  ...overrides,
});

function show(path: string) {
  const store = createStore(undefined);
  store.dispatch(
    sessionStarted({
      accessToken: 't',
      expiresIn: 900,
      user: {
        id: 'u',
        email: 'a@b.c',
        displayName: 'A',
        handle: 'teacher',
        locale: 'en',
        role: 'teacher',
        permissions: [],
        settings: {},
        secondFactor: false,
        secondFactorRequired: false,
      },
    }),
  );
  const router = createMemoryRouter(
    [
      { path: '/studio', element: <StudioPage /> },
      { path: '/studio/new-lesson', element: <NewStandaloneLessonPage /> },
      { path: '/studio/:author/-/:lesson', element: <StandaloneLessonPage /> },
      {
        path: '/studio/:author/:course',
        element: <CourseLayout />,
        children: [
          { index: true, element: <CoursePage /> },
          { path: 'lessons/:lesson', element: <p>The lesson editor</p> },
        ],
      },
    ],
    { initialEntries: [path] },
  );
  render(
    <Provider store={store}>
      <RouterProvider router={router} />
    </Provider>,
  );
  return { router, user: userEvent.setup() };
}

afterEach(() => {
  vi.unstubAllGlobals();
  localStorage.clear(); // folded topics are remembered
});

/** A course of two topics: the first shown with a hidden lesson, the second hidden. */
const TOPICS: ContentTree['topics'] = [
  {
    id: 'basics',
    title: { en: 'Basics' },
    retired: false,
    lessons: [
      { id: 'staff', title: { en: 'The staff' }, retired: false },
      { id: 'clefs', title: { en: 'Clefs' }, retired: true },
    ],
  },
  {
    id: 'rhythm',
    title: { en: 'Rhythm' },
    retired: true,
    lessons: [{ id: 'beat', title: { en: 'The beat' }, retired: true }],
  },
];

function serveCourse(publication: Publication = PRIVATE, more: Parameters<typeof serve>[0] = {}) {
  let current = publication;
  const calls = serve({
    'GET /authoring/teacher/c1': () => ({
      id: 'teacher/c1',
      publication: current,
      contentVersion: 'v',
      locales: fixture.locales,
      defaultLocale: fixture.defaultLocale,
      topics: TOPICS,
    }),
    'GET /authoring/templates': templates,
    'GET /authoring/teacher/c1/course': { revision: 'r', course: fixture.course },
    'PUT /authoring/teacher/c1/publication': (body: unknown) => {
      current = { ...current, ...(body as Partial<Publication>) };
      return current;
    },
    'GET /teaching/students': [],
    'GET /teaching/grants/teacher/c1': { studentIds: [] },
    ...more,
  });
  return () => calls.filter((call) => call.key.startsWith('PUT')).map((call) => call.body);
}

describe('the studio', () => {
  it('lists what the teacher has made, with who can see each thing', async () => {
    serve({
      'GET /authoring': studio({
        courses: [item({}), item({ id: 'teacher/open', title: { en: 'Open course' }, publication: PUBLIC })],
        lessons: [
          item({
            kind: 'lesson',
            id: 'teacher/-/chords',
            title: { ru: 'Аккорды' },
            locales: ['ru'],
            defaultLocale: 'ru',
            publication: { ...PUBLIC, archived: true, moderationState: 'blocked' },
            topicCount: null,
            lessonCount: null,
          }),
        ],
      }),
    });
    show('/studio');

    const course = await screen.findByRole('link', { name: /My course/ });
    expect(course).toHaveAttribute('href', '/studio/teacher/my-course');
    expect(course).toHaveTextContent('my-course · English, Русский · 2 topics · 5 lessons');
    expect(within(course).getByText('Private')).toBeVisible();
    expect(within(screen.getByRole('link', { name: /Open course/ })).getByText('Public')).toBeVisible();

    // A lesson written in another language is shown by the title it has.
    const lesson = screen.getByRole('link', { name: /Аккорды/ });
    expect(lesson).toHaveAttribute('href', '/studio/teacher/-/chords');
    expect(within(lesson).getByText('Archived')).toBeVisible();
    expect(within(lesson).getByText('Blocked by a moderator')).toBeVisible();
  });

  it('says so when there is nothing yet', async () => {
    serve({ 'GET /authoring': studio() });
    show('/studio');
    expect(await screen.findByText('You have no courses yet.')).toBeVisible();
    expect(screen.getByText('You have no standalone lessons yet.')).toBeVisible();
    expect(screen.getByRole('link', { name: 'New lesson' })).toHaveAttribute(
      'href',
      '/studio/new-lesson',
    );
  });

  it('creates a course in the chosen languages and opens it', async () => {
    const tree: ContentTree = {
      id: 'teacher/garmoniya',
      publication: PRIVATE,
      contentVersion: 'v',
      locales: ['en', 'ru'],
      defaultLocale: 'ru',
      topics: [],
    };
    const calls = serve({
      'GET /authoring': studio(),
      // Named by the server, after the title in the main language of the course.
      'POST /authoring/courses': { id: 'teacher/garmoniya' },
      'GET /authoring/teacher/garmoniya': tree,
      'GET /authoring/templates': templates,
      'GET /authoring/teacher/garmoniya/course': { revision: 'r', course: fixture.course },
    });
    const { router, user } = show('/studio');
    await user.click(await screen.findByRole('button', { name: 'New course' }));

    const create = screen.getByRole('button', { name: 'Create' });
    expect(create).toBeDisabled(); // no title yet
    // Nobody types an identifier: there is no field for one.
    expect(screen.queryByLabelText('Id')).not.toBeInTheDocument();
    expect(screen.getByText(/Its address is made from the title/)).toBeVisible();
    // English is offered first, being the language of the interface.
    expect(screen.getByRole('checkbox', { name: 'English' })).toBeChecked();
    await user.click(screen.getByRole('checkbox', { name: 'Русский' }));
    await choose(user, screen.getByLabelText(/Main language/), 'Русский');
    await user.type(screen.getByLabelText('Title (EN)'), 'Harmony');
    expect(create).toBeDisabled(); // the main language still lacks its title
    await user.type(screen.getByLabelText('Title (RU)'), 'Гармония');
    await user.click(create);

    await waitFor(() => expect(router.state.location.pathname).toBe('/studio/teacher/garmoniya'));
    expect(calls.find((call) => call.key === 'POST /authoring/courses')?.body).toEqual({
      locales: ['en', 'ru'],
      defaultLocale: 'ru',
      title: { en: 'Harmony', ru: 'Гармония' },
    });
  });

  it('reports why a course was not created', async () => {
    serve({
      'GET /authoring': studio(),
      'POST /authoring/courses': refuse(409, 'try_again'),
    });
    const { user } = show('/studio');
    await user.click(await screen.findByRole('button', { name: 'New course' }));
    await user.type(screen.getByLabelText('Title (EN)'), 'Mine');
    await user.click(screen.getByRole('button', { name: 'Create' }));
    expect(await screen.findByText(/of the same name was created a moment ago/)).toBeVisible();
    // The form stays, with what was typed, for another try.
    expect(screen.getByLabelText('Title (EN)')).toHaveValue('Mine');
  });

  it('does not let the only language be unticked', async () => {
    serve({ 'GET /authoring': studio() });
    const { user } = show('/studio');
    await user.click(await screen.findByRole('button', { name: 'New course' }));
    expect(screen.getByRole('checkbox', { name: 'English' })).toBeDisabled();
    await user.click(screen.getByRole('checkbox', { name: '中文' }));
    expect(screen.getByRole('checkbox', { name: 'English' })).toBeEnabled();
    // Unticking the main language hands that part to one that is left.
    await user.click(screen.getByRole('checkbox', { name: 'English' }));
    expect(screen.getByLabelText(/Main language/)).toHaveTextContent('中文');
  });
});

describe('who can see it', () => {
  function panel(publication: Publication) {
    const onChange = vi.fn();
    render(
      <PublicationPanel
        publication={publication}
        value={{ visibility: publication.visibility, archived: publication.archived }}
        onChange={onChange}
      />,
    );
    return { onChange, user: userEvent.setup() };
  }

  it('starts private and offers to make it public', async () => {
    const { onChange, user } = panel(PRIVATE);
    expect(screen.getByTestId('visibility')).toHaveTextContent('Private');
    expect(screen.getByRole('radio', { name: /Private/ })).toBeChecked();
    expect(screen.getByText(/Only you and the students you give access to/)).toBeVisible();
    await user.click(screen.getByRole('radio', { name: /Public/ }));
    expect(onChange).toHaveBeenCalledWith({ visibility: 'public', archived: false });
  });

  it('can be made private again, or withdrawn', async () => {
    const { onChange, user } = panel(PUBLIC);
    expect(screen.getByText(/Listed in the hub/)).toBeVisible();
    await user.click(screen.getByRole('radio', { name: /Private/ }));
    await user.click(screen.getByRole('checkbox', { name: /Archive/ }));
    expect(onChange.mock.calls).toEqual([
      [{ visibility: 'private', archived: false }],
      [{ visibility: 'public', archived: true }],
    ]);
  });

  it('says what an archive and a block mean', async () => {
    const { onChange, user } = panel({ ...PUBLIC, archived: true, moderationState: 'blocked' });
    expect(screen.getByText(/Withdrawn: nobody but you sees it/)).toBeVisible();
    expect(screen.getByText('Blocked by a moderator')).toBeVisible();
    expect(screen.getByText(/You can still edit it/)).toBeVisible();
    await user.click(screen.getByRole('checkbox', { name: /Archive/ }));
    expect(onChange).toHaveBeenCalledWith({ visibility: 'public', archived: false });
  });

  it('is changed on the course page when saved, and shown as the server has it', async () => {
    const tree = (publication: Publication): ContentTree => ({
      id: 'teacher/c1',
      publication,
      contentVersion: 'v',
      locales: fixture.locales,
      defaultLocale: fixture.defaultLocale,
      topics: [],
    });
    let current = PRIVATE;
    const calls = serve({
      'GET /authoring/teacher/c1': () => tree(current),
      'GET /authoring/templates': templates,
      'GET /authoring/teacher/c1/course': { revision: 'r', course: fixture.course },
      'PUT /authoring/teacher/c1/publication': (body: unknown) => {
        current = { ...current, ...(body as Partial<Publication>) };
        return current;
      },
      'GET /teaching/students': [],
      'GET /teaching/grants/teacher/c1': { studentIds: [] },
    });
    const { user } = show('/studio/teacher/c1');

    await user.click(await screen.findByRole('radio', { name: /Public/ }));
    // Chosen, not done: the server has heard nothing yet.
    expect(screen.getByTestId('visibility')).toHaveTextContent('Private');
    expect(calls.some((call) => call.key.startsWith('PUT'))).toBe(false);
    await user.click(screen.getByRole('button', { name: 'Save access' }));
    await waitFor(() => expect(screen.getByTestId('visibility')).toHaveTextContent('Public'));
    expect(calls.find((call) => call.key.startsWith('PUT'))).toEqual({
      key: 'PUT /authoring/teacher/c1/publication',
      body: { visibility: 'public' },
    });
    // Templates are asked for in the languages of this course.
    expect(calls.map((call) => call.key)).toContain(
      `GET /authoring/templates?${fixture.locales.map((locale) => `locales=${locale}`).join('&')}`,
    );
    expect(screen.getByRole('link', { name: '← Studio' })).toHaveAttribute('href', '/studio');
    expect(screen.getByRole('link', { name: 'Open the course' })).toHaveAttribute('href', '/teacher/c1');
  });
});

describe('the tree of a course', () => {
  const tree = () => within(screen.getByRole('navigation', { name: 'Course structure' }));
  const toggle = (name: string) => tree().getByRole('button', { name: `Lessons of “${name}”` });

  it('leads to the course settings by a link that stands out, with an icon', async () => {
    serveCourse();
    show('/studio/teacher/c1');
    const settings = await waitFor(() => tree().getByRole('link', { name: 'Course settings' }));
    expect(settings).toHaveAttribute('aria-current', 'page');
    expect(settings).toHaveClass('bg-brand');
    expect(settings.querySelector('[data-icon="tune"]')).not.toBeNull();
  });

  it('folds topics, says what is in a folded one, and remembers', async () => {
    serveCourse();
    const { user } = show('/studio/teacher/c1');
    await waitFor(() => expect(toggle('Basics')).toHaveAttribute('aria-expanded', 'false'));
    expect(tree().queryByRole('link', { name: 'The staff' })).not.toBeInTheDocument();
    expect(tree().getByText('lessons: 2 · hidden: 1')).toBeVisible();

    await user.click(toggle('Basics'));
    expect(toggle('Basics')).toHaveAttribute('aria-expanded', 'true');
    expect(tree().getByRole('link', { name: 'The staff' })).toBeVisible();
    expect(tree().getByRole('link', { name: '+ Add a lesson' })).toBeVisible();

    await user.click(tree().getByRole('button', { name: 'Unfold all' }));
    expect(toggle('Rhythm')).toHaveAttribute('aria-expanded', 'true');
    await user.click(tree().getByRole('button', { name: 'Fold all' }));
    expect(toggle('Basics')).toHaveAttribute('aria-expanded', 'false');
    await user.click(toggle('Rhythm'));
    // The next visit finds the tree as it was left.
    expect(JSON.parse(localStorage.getItem('studio.tree:/studio/teacher/c1')!)).toEqual(['rhythm']);
  });

  it('unfolds the topic of the lesson being edited', async () => {
    serveCourse();
    show('/studio/teacher/c1/lessons/clefs');
    expect(await screen.findByText('The lesson editor')).toBeVisible();
    expect(toggle('Basics')).toHaveAttribute('aria-expanded', 'true');
    expect(tree().getByRole('link', { name: /^Clefs/ })).toHaveAttribute('aria-current', 'page');
    expect(toggle('Rhythm')).toHaveAttribute('aria-expanded', 'false');
  });
});

describe('a lesson that stands alone', () => {
  const draft: StandaloneLessonOut = {
    id: 'teacher/-/solo',
    revision: 'r1',
    locales: fixture.locales,
    defaultLocale: fixture.defaultLocale,
    publication: PRIVATE,
    lesson: fixture.lesson as unknown as StandaloneLessonOut['lesson'],
  };

  it('is edited with its own publication and without a hide switch', async () => {
    const calls = serve({
      'GET /authoring/teacher/-/lessons/solo': draft,
      'GET /authoring/templates': templates,
      'PUT /authoring/teacher/-/lessons/solo': {
        id: 'teacher/-/solo',
        saved: true,
        revision: 'r2',
        contentVersion: 'v',
        problems: [],
      },
    });
    const { user } = show('/studio/teacher/-/solo');

    expect(await screen.findByLabelText('Title (EN)')).toHaveValue('Notes on the staff');
    expect(screen.getByTestId('visibility')).toHaveTextContent('Private');
    // Outside a course there is nothing to hide a lesson from: publication decides.
    expect(screen.queryByLabelText(/Hide from learners/)).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open the lesson' })).toHaveAttribute('href', '/teacher/-/solo');

    await user.clear(screen.getByLabelText('Title (EN)'));
    await user.type(screen.getByLabelText('Title (EN)'), 'Triads');
    await user.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(calls.some((call) => call.key.startsWith('PUT'))).toBe(true));
    const saved = calls.find((call) => call.key.startsWith('PUT'))!;
    expect(saved.key).toBe('PUT /authoring/teacher/-/lessons/solo?dryRun=false');
    expect(saved.body).toMatchObject({ baseRevision: 'r1' });
    // An edit does not send languages: they were fixed when the lesson was created.
    expect(saved.body).not.toHaveProperty('locales');
  });

  it('is created after its languages are chosen', async () => {
    const calls = serve({
      'GET /authoring': studio({ languages: ['en', 'ru'] }),
      'GET /authoring/templates': templates,
      // Posted without a name: the server answers with the address it gave the lesson.
      'POST /authoring/lessons': {
        id: 'teacher/-/triads',
        saved: true,
        revision: 'r1',
        contentVersion: 'v',
        problems: [],
      },
      'GET /authoring/teacher/-/lessons/triads': { ...draft, id: 'teacher/-/triads' },
    });
    const { router, user } = show('/studio/new-lesson');

    await screen.findByText('Choose the languages of the lesson');
    await user.click(screen.getByRole('checkbox', { name: 'Русский' }));
    await user.click(screen.getByRole('button', { name: 'Continue' }));
    // The editor opens on a template with a field per chosen language.
    await user.type(await screen.findByLabelText('Title (EN)'), 'Triads');
    expect(screen.queryByLabelText('Id')).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Save' }));

    // It goes on being edited where the server put it.
    await waitFor(() =>
      expect(router.state.location.pathname).toBe('/studio/teacher/-/triads'),
    );
    expect(calls.map((call) => call.key)).toContain(
      'GET /authoring/templates?locales=en&locales=ru',
    );
    const created = calls.find((call) => call.key.startsWith('POST /authoring/lessons'))!;
    expect(created.key).toBe('POST /authoring/lessons?dryRun=false');
    expect(created.body).toMatchObject({ locales: ['en', 'ru'], defaultLocale: 'en' });
    expect(created.body).not.toHaveProperty('baseRevision');
  });
});
