/** The hub, a course by its id, and lessons whether they belong to a course or stand alone. */
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Provider } from 'react-redux';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { positionQueued, selectQueuedStep } from '@/features/outbox/outboxSlice';
import { CourseMapPage } from '@/pages/CourseMapPage';
import { HubPage } from '@/pages/HubPage';
import { LessonPage, LessonTestPage, TopicCheckPage } from '@/pages/LessonPages';
import { contentApi } from '@/shared/api/endpoints';
import { sessionStarted } from '@/shared/api/sessionSlice';
import type {
  CatalogItem,
  CourseOut,
  LessonOut,
  LessonProgress,
  ProgressOut,
} from '@/shared/api/types';
import { renderWithMusic } from '@/test/harness';

import { createStore } from './store';

const AUTHOR = { id: 'a1', name: 'Anna', handle: 'anna', official: false };
// What Anna publishes is at addresses that start with her handle: author/course/lesson.
const C1 = 'anna/c1';
const T1 = `${C1}/t1`;
const L1 = `${C1}/l1`;
const L2 = `${C1}/l2`;
// Lessons that stand alone have "-" where a course would be.
const SOLO = 'anna/-/solo';
const CHORDS = 'anna/-/chords';
const OFFICIAL = { id: 'o1', name: 'ProjectMusic', handle: 'projectmusic', official: true };

const course: CourseOut = {
  id: C1,
  title: 'Solfeggio',
  author: OFFICIAL,
  visibility: 'public',
  canEdit: false,
  contentVersion: 'v',
  locale: 'en',
  locales: ['en'],
  unlock: 'sequential',
  topics: [
    {
      id: T1,
      title: 'Notation',
      description: null,
      check: { itemCount: 5, passScore: 0.8 },
      lessons: [
        { id: L1, title: 'Staff', description: null, estimatedMinutes: 50, stepCount: 2 },
        { id: L2, title: 'Rhythm', description: null, estimatedMinutes: 40, stepCount: 2 },
      ],
    },
  ],
};

const lesson = (overrides: Partial<LessonOut>): LessonOut => ({
  id: L1,
  courseId: C1,
  topicId: T1,
  canEdit: false,
  title: 'Staff',
  description: null,
  estimatedMinutes: 50,
  test: { itemCount: 1, passScore: 0.8 },
  steps: [
    { id: 'read', kind: 'theory', title: 'Read', blocks: [{ type: 'markdown', text: 'Hello' }] },
    { id: 'more', kind: 'theory', title: 'More', blocks: [{ type: 'markdown', text: 'Again' }] },
  ],
  ...overrides,
});

const open: LessonProgress = { status: 'not_started', unlocked: true, lastStep: 0, bestScore: null };
const progress: ProgressOut = {
  lessons: { [L1]: open, [L2]: { ...open, unlocked: false } },
  topics: { [T1]: { status: 'not_started', unlocked: true, checkUnlocked: false, bestScore: null } },
};

type Route = unknown | ((url: URL) => unknown);

function serve(routes: Record<string, Route>) {
  const calls: string[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      const key = `${request.method} ${url.pathname.replace('/api/v1', '')}`;
      calls.push(key + url.search);
      const route = routes[key];
      if (route === undefined) {
        return Response.json({ error: { code: 'not_found', message: '' } }, { status: 404 });
      }
      const answer = typeof route === 'function' ? (route as (url: URL) => unknown)(url) : route;
      if (answer instanceof Promise) return (await answer) as Response;
      return answer instanceof Response ? answer : Response.json(answer);
    }),
  );
  return calls;
}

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
        handle: 'a-account',
        locale: 'en',
        role: 'student',
        permissions: [],
        settings: {},
      },
    }),
  );
  const router = createMemoryRouter(
    [
      { path: '/', element: <HubPage /> },
      { path: '/:author/:course', element: <CourseMapPage /> },
      { path: '/:author/:course/topics/:topic/check', element: <TopicCheckPage /> },
      { path: '/:author/:course/:lesson', element: <LessonPage /> },
      { path: '/:author/:course/:lesson/test', element: <LessonTestPage /> },
    ],
    { initialEntries: [path] },
  );
  renderWithMusic(
    <Provider store={store}>
      <RouterProvider router={router} />
    </Provider>,
  );
  return { store, router, user: userEvent.setup() };
}

beforeEach(() => {
  window.scrollTo = vi.fn();
});
afterEach(() => vi.unstubAllGlobals());

describe('the hub', () => {
  const entry = (overrides: Partial<CatalogItem>): CatalogItem => ({
    kind: 'course',
    id: C1,
    title: 'Solfeggio',
    description: null,
    author: OFFICIAL,
    locales: ['en'],
    topicCount: 1,
    lessonCount: 2,
    estimatedMinutes: null,
    updatedAt: '2026-01-01T00:00:00Z',
    ...overrides,
  });
  const standalone = entry({
    kind: 'lesson',
    id: CHORDS,
    title: 'Chords',
    description: 'Triads and their inversions',
    author: AUTHOR,
    topicCount: null,
    lessonCount: null,
    estimatedMinutes: 25,
  });

  it('shows a course as one card and a standalone lesson as another', async () => {
    serve({ 'GET /catalog': { items: [entry({}), standalone], nextCursor: null } });
    show('/');

    const courseCard = await screen.findByRole('link', { name: /Solfeggio/ });
    // The whole course is one entry that leads to its map.
    expect(courseCard).toHaveAttribute('href', `/${C1}`);
    expect(within(courseCard).getByText('Course')).toBeVisible();
    expect(within(courseCard).getByText('Official')).toBeVisible();
    expect(courseCard).toHaveTextContent('1 topic · 2 lessons · by ProjectMusic');

    const lessonCard = screen.getByRole('link', { name: /Chords/ });
    expect(lessonCard).toHaveAttribute('href', `/${CHORDS}`);
    expect(within(lessonCard).getByText('Lesson')).toBeVisible();
    expect(within(lessonCard).queryByText('Official')).not.toBeInTheDocument();
    expect(lessonCard).toHaveTextContent('Triads and their inversions');
    expect(lessonCard).toHaveTextContent('25 minutes · by Anna');
    expect(screen.getAllByRole('listitem')).toHaveLength(2);
  });

  it('searches on the server, in the language of the content', async () => {
    const calls = serve({
      'GET /catalog': (url: URL) => ({
        items: url.searchParams.get('q') ? [standalone] : [entry({}), standalone],
        nextCursor: null,
      }),
    });
    const { user } = show('/');
    await screen.findByRole('link', { name: /Solfeggio/ });

    await user.type(screen.getByLabelText('Search by title'), 'cho');
    await waitFor(() => expect(calls.at(-1)).toBe('GET /catalog?lang=en&q=cho'));
    await waitFor(() =>
      expect(screen.queryByRole('link', { name: /Solfeggio/ })).not.toBeInTheDocument(),
    );
    expect(screen.getByRole('link', { name: /Chords/ })).toBeVisible();
  });

  it('says so when nothing is published, or nothing matches', async () => {
    serve({ 'GET /catalog': { items: [], nextCursor: null } });
    const { user } = show('/');
    expect(await screen.findByText('Nothing here yet.')).toBeVisible();
    await user.type(screen.getByLabelText('Search by title'), 'x');
    expect(await screen.findByText('Nothing matches your search.')).toBeVisible();
  });

  it('pages forwards and back', async () => {
    const calls = serve({
      'GET /catalog': (url: URL) =>
        url.searchParams.get('cursor')
          ? { items: [standalone], nextCursor: null }
          : { items: [entry({})], nextCursor: '1' },
    });
    const { user } = show('/');
    await screen.findByRole('link', { name: /Solfeggio/ });
    expect(screen.getByRole('button', { name: 'Previous' })).toBeDisabled();

    await user.click(screen.getByRole('button', { name: 'Next' }));
    expect(await screen.findByRole('link', { name: /Chords/ })).toBeVisible();
    expect(calls.at(-1)).toBe('GET /catalog?lang=en&cursor=1');
    expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled();

    await user.click(screen.getByRole('button', { name: 'Previous' }));
    expect(await screen.findByRole('link', { name: /Solfeggio/ })).toBeVisible();
  });

  it('reports a failure to load', async () => {
    serve({ 'GET /catalog': new Response(null, { status: 500 }) });
    show('/');
    expect(await screen.findByText(/Could not load this page/)).toBeVisible();
  });
});

describe('a course', () => {
  it('is opened by its id, with its own progress', async () => {
    const calls = serve({
      [`GET /content/${C1}`]: course,
      [`GET /progress/${C1}`]: progress,
    });
    show(`/${C1}`);

    expect(await screen.findByRole('heading', { level: 1, name: 'Solfeggio' })).toBeVisible();
    expect(screen.getByText('by ProjectMusic')).toBeVisible();
    expect(calls).toEqual(
      expect.arrayContaining([`GET /content/${C1}?lang=en`, `GET /progress/${C1}`]),
    );
    // The first lesson is open; the second and the check wait for it.
    expect(screen.getByRole('link', { name: /Staff/ })).toHaveAttribute('href', `/${L1}`);
    expect(screen.queryByRole('link', { name: /Rhythm/ })).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: /Topic check/ })).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: '← Hub' })).toHaveAttribute('href', '/');
  });

  it('links its topic check under the course', async () => {
    serve({
      [`GET /content/${C1}`]: course,
      [`GET /progress/${C1}`]: {
        ...progress,
        topics: { [T1]: { ...progress.topics[T1]!, checkUnlocked: true } },
      },
    });
    show(`/${C1}`);
    expect(await screen.findByRole('link', { name: /Topic check/ })).toHaveAttribute(
      'href',
      `/${C1}/topics/t1/check`,
    );
  });

  it('that is private or unknown looks the same: it is not there', async () => {
    serve({});
    show('/anna/secret');
    expect(await screen.findByText('There is no such course.')).toBeVisible();
    expect(screen.getByRole('link', { name: '← Hub' })).toBeVisible();
  });
});

describe('a lesson', () => {
  it('of a course leads back to that course', async () => {
    serve({ [`GET /content/${L1}`]: lesson({}), [`GET /progress/${L1}`]: open });
    show(`/${L1}`);
    expect(await screen.findByRole('heading', { level: 1, name: 'Read' })).toBeVisible();
    expect(screen.getByRole('link', { name: '← Course' })).toHaveAttribute('href', `/${C1}`);
  });

  it('that stands alone leads back to the hub', async () => {
    serve({
      [`GET /content/${SOLO}`]: lesson({ id: SOLO, courseId: null, topicId: null }),
      [`GET /progress/${SOLO}`]: open,
    });
    show(`/${SOLO}`);
    expect(await screen.findByRole('heading', { level: 1, name: 'Read' })).toBeVisible();
    expect(screen.getByRole('link', { name: '← Hub' })).toHaveAttribute('href', '/');
  });

  it('resumes where the learner stopped', async () => {
    serve({
      [`GET /content/${L1}`]: lesson({}),
      [`GET /progress/${L1}`]: { ...open, status: 'in_progress', lastStep: 1 },
    });
    show(`/${L1}`);
    expect(await screen.findByRole('heading', { level: 1, name: 'More' })).toBeVisible();
  });

  it('counts a step that is still on its way to the server', async () => {
    serve({
      [`GET /content/${L1}`]: lesson({}),
      [`GET /progress/${L1}`]: open,
      // The server is unreachable for writes: the position stays queued.
      [`PUT /progress/${L1}/position`]: new Response(null, { status: 503 }),
    });
    const { store } = show(`/${L1}`);
    // Queued before the page was reloaded, and restored from this device.
    store.dispatch(positionQueued({ lessonId: L1, stepIndex: 1 }));
    expect(await screen.findByRole('heading', { level: 1, name: 'More' })).toBeVisible();
  });

  it('that is still locked in its course says so instead of opening', async () => {
    serve({
      [`GET /content/${L2}`]: lesson({ id: L2 }),
      [`GET /progress/${L2}`]: { ...open, unlocked: false },
    });
    show(`/${L2}`);
    expect(await screen.findByText(/This lesson is still locked/)).toBeVisible();
    expect(screen.queryByRole('heading', { level: 1 })).not.toBeInTheDocument();
  });

  it('shows its progress in the course map as soon as a step is opened', async () => {
    serve({
      [`GET /content/${L1}`]: lesson({}),
      [`GET /progress/${L1}`]: open,
      [`GET /progress/${C1}`]: progress,
      [`PUT /progress/${L1}/position`]: new Response(null, { status: 204 }),
    });
    const { store, user } = show(`/${L1}`);
    // The course map was on screen before: its progress is in the cache.
    await store.dispatch(contentApi.endpoints.getCourseProgress.initiate(C1));
    await user.click(await screen.findByRole('button', { name: 'Next' }));

    const inCourse = contentApi.endpoints.getCourseProgress.select(C1)(store.getState()).data;
    expect(inCourse?.lessons[L1]).toMatchObject({ status: 'in_progress', lastStep: 1 });
    const alone = contentApi.endpoints.getLessonProgress.select(L1)(store.getState()).data;
    expect(alone).toMatchObject({ status: 'in_progress', lastStep: 1 });
  });

  it('lets its author walk through without doing the practice', async () => {
    const practice: LessonOut['steps'][number] = {
      id: 'do',
      kind: 'practice',
      title: 'Practice',
      itemCount: 3,
    };
    const routes = {
      [`GET /progress/${L1}`]: open,
      'POST /attempts': () => new Promise(() => undefined),
    };
    serve({ ...routes, [`GET /content/${L1}`]: lesson({ steps: [practice], canEdit: true }) });
    show(`/${L1}`);
    await screen.findByRole('heading', { level: 1, name: 'Practice' });
    expect(screen.queryByText('Answer every exercise to continue.')).not.toBeInTheDocument();
  });

  it('that one may not see is reported as missing', async () => {
    serve({});
    show('/anna/c1/secret');
    expect(await screen.findByText('There is no such lesson.')).toBeVisible();
  });
});

describe('the queued position of a lesson', () => {
  it('is the furthest one waiting, and nothing for other lessons', () => {
    const store = createStore(undefined);
    expect(selectQueuedStep(store.getState(), L1)).toBeUndefined();
    store.dispatch(positionQueued({ lessonId: L1, stepIndex: 2 }));
    store.dispatch(positionQueued({ lessonId: 'l2', stepIndex: 5 }));
    expect(selectQueuedStep(store.getState(), L1)).toBe(2);
    expect(selectQueuedStep(store.getState(), 'l3')).toBeUndefined();
  });
});

describe('a test or a check', () => {
  const pending = { 'POST /attempts': () => new Promise(() => undefined) };

  it('of a course lesson leads back to the course', async () => {
    serve({
      ...pending,
      [`GET /content/${L1}`]: lesson({}),
      [`GET /content/${C1}`]: course,
    });
    show(`/${L1}/test`);
    expect(await screen.findByRole('link', { name: '← Course' })).toHaveAttribute(
      'href',
      `/${C1}`,
    );
    expect(screen.getByText('Staff')).toBeVisible();
  });

  it('of a standalone lesson asks for no course', async () => {
    const calls = serve({
      ...pending,
      [`GET /content/${SOLO}`]: lesson({ id: SOLO, courseId: null, topicId: null }),
    });
    show(`/${SOLO}/test`);
    expect(await screen.findByRole('link', { name: '← Hub' })).toBeVisible();
    // The lesson itself, and nothing else of the content.
    expect(calls.filter((call) => call.includes('/content/'))).toEqual([
      `GET /content/${SOLO}?lang=en`,
    ]);
  });

  it('of a topic shows the topic and leads back to its course', async () => {
    serve({ ...pending, [`GET /content/${C1}`]: course });
    show(`/${C1}/topics/t1/check`);
    expect(await screen.findByText('Notation')).toBeVisible();
    expect(screen.getByRole('link', { name: '← Course' })).toHaveAttribute('href', `/${C1}`);
  });

  it('deals the check of the topic the address names', async () => {
    const calls = serve({ ...pending, [`GET /content/${C1}`]: course });
    show(`/${C1}/topics/t1/check`);
    expect(screen.getByRole('heading', { level: 1, name: 'Topic check' })).toBeVisible();
    await waitFor(() => expect(calls).toContain('POST /attempts?lang=en'));
  });
});
