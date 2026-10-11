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

import { createStore } from './store';

const PRIVATE: Publication = { visibility: 'private', archived: false, moderationState: 'ok' };
const PUBLIC: Publication = { ...PRIVATE, visibility: 'public' };
const templates = fixture.templates as unknown as EditorTemplates;

const item = (overrides: Partial<StudioItem>): StudioItem => ({
  kind: 'course',
  id: 'my-course',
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

type Route = unknown | ((body: unknown, url: URL) => unknown);

function serve(routes: Record<string, Route>) {
  const calls: { key: string; body: unknown }[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      const key = `${request.method} ${url.pathname.replace('/api/v1', '')}`;
      const body = request.method === 'GET' ? null : await request.clone().json().catch(() => null);
      calls.push({ key: key + url.search, body });
      const route = routes[key];
      if (route === undefined) {
        return Response.json({ error: { code: 'not_found', message: '' } }, { status: 404 });
      }
      const answer =
        typeof route === 'function' ? (route as (b: unknown, u: URL) => unknown)(body, url) : route;
      return answer instanceof Response ? answer : Response.json(answer);
    }),
  );
  return calls;
}

const refuse = (status: number, code: string, details?: unknown) =>
  Response.json({ error: { code, message: code, details } }, { status });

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
        locale: 'en',
        roles: ['student', 'teacher'],
        permissions: [],
        settings: {},
      },
    }),
  );
  const router = createMemoryRouter(
    [
      { path: '/studio', element: <StudioPage /> },
      { path: '/studio/new-lesson', element: <NewStandaloneLessonPage /> },
      { path: '/studio/lessons/:lessonId', element: <StandaloneLessonPage /> },
      {
        path: '/studio/courses/:courseId',
        element: <CourseLayout />,
        children: [{ index: true, element: <CoursePage /> }],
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

afterEach(() => vi.unstubAllGlobals());

describe('the studio', () => {
  it('lists what the teacher has made, with who can see each thing', async () => {
    serve({
      'GET /authoring': studio({
        courses: [item({}), item({ id: 'open', title: { en: 'Open course' }, publication: PUBLIC })],
        lessons: [
          item({
            kind: 'lesson',
            id: 'chords',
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
    expect(course).toHaveAttribute('href', '/studio/courses/my-course');
    expect(course).toHaveTextContent('my-course · English, Русский · 2 topics · 5 lessons');
    expect(within(course).getByText('Private')).toBeVisible();
    expect(within(screen.getByRole('link', { name: /Open course/ })).getByText('Public')).toBeVisible();

    // A lesson written in another language is shown by the title it has.
    const lesson = screen.getByRole('link', { name: /Аккорды/ });
    expect(lesson).toHaveAttribute('href', '/studio/lessons/chords');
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
      id: 'harmony',
      publication: PRIVATE,
      contentVersion: 'v',
      locales: ['en', 'ru'],
      defaultLocale: 'ru',
      topics: [],
    };
    const calls = serve({
      'GET /authoring': studio(),
      'POST /authoring/courses': { id: 'harmony' },
      'GET /authoring/courses/harmony': tree,
      'GET /authoring/templates': templates,
      'GET /authoring/courses/harmony/course': { revision: 'r', course: fixture.course },
    });
    const { router, user } = show('/studio');
    await user.click(await screen.findByRole('button', { name: 'New course' }));

    const create = screen.getByRole('button', { name: 'Create' });
    expect(create).toBeDisabled(); // no id and no title yet
    await user.type(screen.getByLabelText('Id'), 'harmony');
    // English is offered first, being the language of the interface.
    expect(screen.getByRole('checkbox', { name: 'English' })).toBeChecked();
    await user.click(screen.getByRole('checkbox', { name: 'Русский' }));
    await user.selectOptions(screen.getByLabelText(/Main language/), 'ru');
    await user.type(screen.getByLabelText('Title (EN)'), 'Harmony');
    expect(create).toBeDisabled(); // the main language still lacks its title
    await user.type(screen.getByLabelText('Title (RU)'), 'Гармония');
    await user.click(create);

    await waitFor(() => expect(router.state.location.pathname).toBe('/studio/courses/harmony'));
    expect(calls.find((call) => call.key === 'POST /authoring/courses')?.body).toEqual({
      id: 'harmony',
      locales: ['en', 'ru'],
      defaultLocale: 'ru',
      title: { en: 'Harmony', ru: 'Гармония' },
    });
  });

  it('reports why a course was not created', async () => {
    serve({ 'GET /authoring': studio(), 'POST /authoring/courses': refuse(409, 'id_taken') });
    const { user } = show('/studio');
    await user.click(await screen.findByRole('button', { name: 'New course' }));
    await user.type(screen.getByLabelText('Id'), 'taken');
    await user.type(screen.getByLabelText('Title (EN)'), 'Mine');
    await user.click(screen.getByRole('button', { name: 'Create' }));
    expect(await screen.findByText('This id is already in use.')).toBeVisible();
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
    expect(screen.getByLabelText(/Main language/)).toHaveValue('zh');
  });
});

describe('who can see it', () => {
  function panel(publication: Publication) {
    const onChange = vi.fn(() => Promise.resolve({}));
    render(<PublicationPanel publication={publication} onChange={onChange} busy={false} failed={false} />);
    return { onChange, user: userEvent.setup() };
  }

  it('starts private and can be made public', async () => {
    const { onChange, user } = panel(PRIVATE);
    expect(screen.getByTestId('visibility')).toHaveTextContent('Private');
    expect(screen.getByText(/Only you and the students you give access to/)).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Make public' }));
    expect(onChange).toHaveBeenCalledWith({ visibility: 'public' });
  });

  it('can be made private again, or withdrawn', async () => {
    const { onChange, user } = panel(PUBLIC);
    expect(screen.getByText(/Listed in the hub/)).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Make private' }));
    await user.click(screen.getByRole('button', { name: 'Archive' }));
    expect(onChange.mock.calls).toEqual([[{ visibility: 'private' }], [{ archived: true }]]);
  });

  it('says what an archive and a block mean', async () => {
    const { onChange, user } = panel({ ...PUBLIC, archived: true, moderationState: 'blocked' });
    expect(screen.getByText(/Withdrawn: nobody but you sees it/)).toBeVisible();
    expect(screen.getByText('Blocked by a moderator')).toBeVisible();
    expect(screen.getByText(/You can still edit it/)).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Bring back' }));
    expect(onChange).toHaveBeenCalledWith({ archived: false });
  });

  it('is changed on the course page and shown as the server has it', async () => {
    const tree = (publication: Publication): ContentTree => ({
      id: 'c1',
      publication,
      contentVersion: 'v',
      locales: fixture.locales,
      defaultLocale: fixture.defaultLocale,
      topics: [],
    });
    let current = PRIVATE;
    const calls = serve({
      'GET /authoring/courses/c1': () => tree(current),
      'GET /authoring/templates': templates,
      'GET /authoring/courses/c1/course': { revision: 'r', course: fixture.course },
      'PUT /authoring/courses/c1/publication': (body: unknown) => {
        current = { ...current, ...(body as Partial<Publication>) };
        return current;
      },
    });
    const { user } = show('/studio/courses/c1');

    await user.click(await screen.findByRole('button', { name: 'Make public' }));
    await waitFor(() => expect(screen.getByTestId('visibility')).toHaveTextContent('Public'));
    expect(calls.find((call) => call.key.startsWith('PUT'))).toEqual({
      key: 'PUT /authoring/courses/c1/publication',
      body: { visibility: 'public' },
    });
    // Templates are asked for in the languages of this course.
    expect(calls.map((call) => call.key)).toContain(
      `GET /authoring/templates?${fixture.locales.map((locale) => `locales=${locale}`).join('&')}`,
    );
    expect(screen.getByRole('link', { name: '← Studio' })).toHaveAttribute('href', '/studio');
    expect(screen.getByRole('link', { name: 'Open the course' })).toHaveAttribute('href', '/courses/c1');
  });
});

describe('a lesson that stands alone', () => {
  const draft: StandaloneLessonOut = {
    revision: 'r1',
    locales: fixture.locales,
    defaultLocale: fixture.defaultLocale,
    publication: PRIVATE,
    lesson: fixture.lesson as unknown as StandaloneLessonOut['lesson'],
  };

  it('is edited with its own publication and without a hide switch', async () => {
    const calls = serve({
      'GET /authoring/lessons/solo': draft,
      'GET /authoring/templates': templates,
      'PUT /authoring/lessons/solo': {
        saved: true,
        revision: 'r2',
        contentVersion: 'v',
        problems: [],
      },
    });
    const { user } = show('/studio/lessons/solo');

    expect(await screen.findByLabelText('Title (EN)')).toHaveValue('Notes on the staff');
    expect(screen.getByTestId('visibility')).toHaveTextContent('Private');
    // Outside a course there is nothing to hide a lesson from: publication decides.
    expect(screen.queryByLabelText(/Hide from learners/)).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open the lesson' })).toHaveAttribute('href', '/lessons/solo');

    await user.clear(screen.getByLabelText('Title (EN)'));
    await user.type(screen.getByLabelText('Title (EN)'), 'Triads');
    await user.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() => expect(calls.some((call) => call.key.startsWith('PUT'))).toBe(true));
    const saved = calls.find((call) => call.key.startsWith('PUT'))!;
    expect(saved.key).toBe('PUT /authoring/lessons/solo?dryRun=false');
    expect(saved.body).toMatchObject({ baseRevision: 'r1' });
    // An edit does not send languages: they were fixed when the lesson was created.
    expect(saved.body).not.toHaveProperty('locales');
  });

  it('is created after its languages are chosen', async () => {
    const calls = serve({
      'GET /authoring': studio({ languages: ['en', 'ru'] }),
      'GET /authoring/templates': templates,
      'PUT /authoring/lessons/triads': {
        saved: true,
        revision: 'r1',
        contentVersion: 'v',
        problems: [],
      },
      'GET /authoring/lessons/triads': draft,
    });
    const { router, user } = show('/studio/new-lesson');

    await screen.findByText('Choose the languages of the lesson');
    await user.click(screen.getByRole('checkbox', { name: 'Русский' }));
    await user.click(screen.getByRole('button', { name: 'Continue' }));
    // The editor opens on a template with a field per chosen language.
    await user.type(await screen.findByLabelText('Id'), 'triads');
    await user.click(screen.getByRole('button', { name: 'Save' }));

    await waitFor(() => expect(router.state.location.pathname).toBe('/studio/lessons/triads'));
    expect(calls.map((call) => call.key)).toContain(
      'GET /authoring/templates?locales=en&locales=ru',
    );
    const created = calls.find((call) => call.key.startsWith('PUT'))!;
    expect(created.body).toMatchObject({
      baseRevision: null,
      locales: ['en', 'ru'],
      defaultLocale: 'en',
      lesson: { id: 'triads' },
    });
  });
});
