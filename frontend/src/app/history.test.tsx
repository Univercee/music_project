/** The history of finished tests, sending a result to teachers, and the teacher's inbox. */
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Provider } from 'react-redux';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { SubmissionPanel } from '@/features/submissions/SubmissionPanel';
import { HistoryAttemptPage, HistoryPage } from '@/pages/HistoryPages';
import { InboxPage, InboxResultPage, TeachingPage } from '@/pages/TeachingPages';
import { sessionStarted } from '@/shared/api/sessionSlice';
import type {
  AttemptOut,
  AttemptSubmissions,
  AttemptSummary,
  InboxItem,
  PublicExercise,
  Sent,
  Teacher,
} from '@/shared/api/types';
import { renderWithMusic } from '@/test/harness';

import { createStore } from './store';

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

const refuse = (status: number, code: string) =>
  Response.json({ error: { code, message: code } }, { status });

function show(
  path: string,
  routes: Record<string, Route>,
  // Results are sent by students and received by teachers.
  role: 'student' | 'teacher' = path.startsWith('/teaching') ? 'teacher' : 'student',
) {
  const calls = serve(routes);
  const store = createStore(undefined);
  store.dispatch(
    sessionStarted({
      accessToken: 't',
      expiresIn: 900,
      user: {
        id: 'me',
        email: 'me@example.com',
        displayName: 'Me',
        handle: 'me',
        locale: 'en',
        role,
        permissions: [],
        settings: {},
      },
    }),
  );
  const router = createMemoryRouter(
    [
      { path: '/history', element: <HistoryPage /> },
      { path: '/history/:attemptId', element: <HistoryAttemptPage /> },
      { path: '/teaching', element: <TeachingPage /> },
      { path: '/teaching/inbox', element: <InboxPage /> },
      { path: '/teaching/inbox/:submissionId', element: <InboxResultPage /> },
      { path: '/panel/:id', element: <SubmissionPanel attemptId="a1" /> },
      { path: '/:author/:course/:lesson', element: <p>the lesson</p> },
    ],
    { initialEntries: [path] },
  );
  renderWithMusic(
    <Provider store={store}>
      <RouterProvider router={router} />
    </Provider>,
  );
  return { calls, router, user: userEvent.setup() };
}

const keys = (calls: { key: string }[]) => calls.map((call) => call.key);

const summary: AttemptSummary = {
  id: 'a1',
  kind: 'lesson_test',
  targetId: 'anna/basics/notes',
  title: 'Notes on the staff',
  rootKind: 'course',
  rootId: 'anna/basics',
  score: 0.9,
  passed: true,
  passScore: 0.8,
  itemCount: 2,
  startedAt: '2026-03-01T10:00:00Z',
  finishedAt: '2026-03-01T10:05:00Z',
};
const failed: AttemptSummary = {
  ...summary,
  id: 'a0',
  kind: 'topic_check',
  targetId: 'anna/basics/topic',
  title: 'Basics of music notation',
  score: 0.5,
  passed: false,
};

const exercise: PublicExercise = {
  type: 'note-reading',
  prompt: { text: 'Which note is this?', params: {} },
  stimuli: [],
  response: { kind: 'choice', multiple: false, options: [{ id: 'a' }, { id: 'b' }] },
};
const attempt: AttemptOut = {
  id: 'a1',
  kind: 'lesson_test',
  targetId: 'anna/basics/notes',
  status: 'finished',
  feedback: 'on_finish',
  passScore: 0.8,
  score: 0.5,
  passed: false,
  startedAt: summary.startedAt,
  finishedAt: summary.finishedAt,
  items: [
    {
      index: 0,
      exercise,
      result: {
        revealed: true,
        correct: true,
        score: 1,
        answer: { kind: 'choice', selected: ['a'] },
        solution: { kind: 'choice', selected: ['a'] },
      } as AttemptOut['items'][number]['result'],
    },
    { index: 1, exercise, result: null },
  ],
};

const maria: Teacher = { id: 't1', name: 'Maria', since: '2026-01-01T00:00:00Z' } as Teacher;
const pavel: Teacher = { ...maria, id: 't2', name: 'Pavel' };
const sentTo = (teacher: Teacher, extra: Partial<Sent> = {}): Sent => ({
  id: `s-${teacher.id}`,
  teacher: { id: teacher.id, name: teacher.name },
  mode: 'manual',
  createdAt: '2026-03-01T10:06:00Z',
  reviewedAt: null,
  comment: null,
  ...extra,
});
const nowhere: AttemptSubmissions = { automatic: false, canSend: true, sent: [] };

afterEach(() => vi.unstubAllGlobals());

describe('the history page', () => {
  it('lists every finished run with its score and outcome', async () => {
    const { calls } = show('/history', {
      'GET /attempts': { items: [summary, failed], nextCursor: null },
    });
    const first = await screen.findByRole('link', { name: /Notes on the staff/ });
    expect(first).toHaveAttribute('href', '/history/a1');
    expect(within(first).getByText('90%')).toBeVisible();
    expect(within(first).getByText('Passed')).toBeVisible();
    expect(within(first).getByText(/^Lesson test · /)).toBeVisible();
    const second = screen.getByRole('link', { name: /Basics of music notation/ });
    expect(within(second).getByText('Not passed')).toBeVisible();
    expect(within(second).getByText(/^Topic check · /)).toBeVisible();
    expect(keys(calls)).toContain('GET /attempts?lang=en');
    // One page: nothing to page through.
    expect(screen.queryByRole('button', { name: 'Older' })).not.toBeInTheDocument();
  });

  it('says so when nothing was finished yet', async () => {
    show('/history', { 'GET /attempts': { items: [], nextCursor: null } });
    expect(await screen.findByText(/Nothing here yet/)).toBeVisible();
  });

  it('pages back in time and forward again', async () => {
    const { calls, user } = show('/history', {
      'GET /attempts': (_: unknown, url: URL) =>
        url.searchParams.get('cursor') === '2'
          ? { items: [failed], nextCursor: null }
          : { items: [summary], nextCursor: '2' },
    });
    await screen.findByRole('link', { name: /Notes on the staff/ });
    expect(screen.getByRole('button', { name: 'Newer' })).toBeDisabled();
    await user.click(screen.getByRole('button', { name: 'Older' }));
    expect(await screen.findByRole('link', { name: /Basics of music notation/ })).toBeVisible();
    expect(keys(calls)).toContain('GET /attempts?lang=en&cursor=2');
    expect(screen.getByRole('button', { name: 'Older' })).toBeDisabled();
    await user.click(screen.getByRole('button', { name: 'Newer' }));
    expect(await screen.findByRole('link', { name: /Notes on the staff/ })).toBeVisible();
  });

  it('reports a failure to load', async () => {
    show('/history', { 'GET /attempts': refuse(500, 'internal') });
    expect(await screen.findByText(/Could not load this page/)).toBeVisible();
  });
});

describe('a finished run opened from the history', () => {
  const routes = {
    'GET /attempts/a1': attempt,
    'GET /attempts/a1/submissions': nowhere,
    'GET /me/teachers': [maria],
  };

  it('shows the score and every answer, and nothing to answer', async () => {
    show('/history/a1', routes);
    expect(await screen.findByTestId('score')).toHaveTextContent('50%');
    expect(screen.getByText('Correct: 1 of 2')).toBeVisible();
    expect(screen.getByText('Not passed yet')).toBeVisible();
    const review = within(screen.getByRole('region', { name: 'Review of your answers' }));
    expect(review.getByText('Exercise 1')).toBeVisible();
    expect(review.getByText('No answer was given.')).toBeVisible();
    // Read only: there is no way to answer again.
    expect(review.queryByRole('button', { name: /Check|Answer|Submit/ })).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Open the lesson' })).toHaveAttribute(
      'href',
      '/anna/basics/notes',
    );
    expect(screen.getByRole('link', { name: /History/ })).toHaveAttribute('href', '/history');
  });

  it('does not show an attempt that is missing or still open', async () => {
    show('/history/a1', { ...routes, 'GET /attempts/a1': refuse(404, 'attempt_not_found') });
    expect(await screen.findByText('There is no such result.')).toBeVisible();
  });

  it('does not show a test that is not finished', async () => {
    show('/history/a1', { ...routes, 'GET /attempts/a1': { ...attempt, status: 'in_progress' } });
    expect(await screen.findByText('There is no such result.')).toBeVisible();
    expect(screen.queryByTestId('score')).not.toBeInTheDocument();
  });
});

describe('sending a result', () => {
  it('goes to the teachers the learner ticks', async () => {
    let state = nowhere;
    const { calls, user } = show('/panel/x', {
      'GET /attempts/a1/submissions': () => state,
      'GET /me/teachers': [maria, pavel],
      'POST /attempts/a1/submissions': () => {
        state = { ...nowhere, sent: [sentTo(pavel)] };
        return state;
      },
    });
    const panel = within(await screen.findByRole('region', { name: 'Send to a teacher' }));
    const send = await panel.findByRole('button', { name: 'Send' });
    // Nobody is chosen for the learner.
    expect(send).toBeDisabled();
    await user.click(panel.getByRole('checkbox', { name: 'Pavel' }));
    await user.click(send);

    await waitFor(() =>
      expect(calls.find((call) => call.key === 'POST /attempts/a1/submissions')?.body).toEqual({
        teacherIds: ['t2'],
      }),
    );
    expect(await panel.findByText('Sent to Pavel')).toBeVisible();
    expect(panel.getByText('not looked at yet')).toBeVisible();
    // Whoever has it is not offered again; the other still is.
    await waitFor(() =>
      expect(panel.queryByRole('checkbox', { name: 'Pavel' })).not.toBeInTheDocument(),
    );
    expect(panel.getByRole('checkbox', { name: 'Maria' })).not.toBeChecked();
  });

  it('shows what the teacher answered', async () => {
    show('/panel/x', {
      'GET /attempts/a1/submissions': {
        ...nowhere,
        sent: [sentTo(maria, { reviewedAt: '2026-03-02T09:00:00Z', comment: 'Well done' })],
      },
      'GET /me/teachers': [maria],
    });
    const panel = within(await screen.findByRole('region', { name: 'Send to a teacher' }));
    expect(panel.getByText('looked at')).toBeVisible();
    expect(panel.getByText(/Well done/)).toBeVisible();
    // Everyone has it: nothing is left to send.
    expect(panel.queryByRole('button', { name: 'Send' })).not.toBeInTheDocument();
  });

  it('is not offered for private content, which went to its author by itself', async () => {
    show('/panel/x', {
      'GET /attempts/a1/submissions': {
        automatic: true,
        canSend: false,
        sent: [sentTo(maria, { mode: 'auto' })],
      },
      'GET /me/teachers': [maria, pavel],
    });
    const panel = within(await screen.findByRole('region', { name: 'Send to a teacher' }));
    expect(panel.getByText(/went to its author by itself/)).toBeVisible();
    expect(panel.getByText('Sent to Maria')).toBeVisible();
    expect(panel.queryByRole('checkbox')).not.toBeInTheDocument();
  });

  it('explains how to get a teacher when there is none', async () => {
    show('/panel/x', { 'GET /attempts/a1/submissions': nowhere, 'GET /me/teachers': [] });
    expect(await screen.findByText(/You have no teachers yet/)).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Send' })).not.toBeInTheDocument();
  });

  it('is not shown to a teacher, who has no teachers to send anything to', async () => {
    const { calls } = show('/panel/x', {}, 'teacher');
    await Promise.resolve();
    expect(screen.queryByRole('region')).not.toBeInTheDocument();
    expect(calls).toEqual([]);
  });

  it('is absent when there is nothing to send and nothing was sent', async () => {
    const { calls } = show('/panel/x', {
      'GET /attempts/a1/submissions': { automatic: false, canSend: false, sent: [] },
      'GET /me/teachers': [maria],
    });
    await waitFor(() => expect(keys(calls)).toContain('GET /attempts/a1/submissions'));
    await waitFor(() => expect(keys(calls)).toContain('GET /me/teachers'));
    expect(screen.queryByRole('region', { name: 'Send to a teacher' })).not.toBeInTheDocument();
  });

  it('says why the server refused', async () => {
    const { user } = show('/panel/x', {
      'GET /attempts/a1/submissions': nowhere,
      'GET /me/teachers': [maria],
      'POST /attempts/a1/submissions': refuse(422, 'not_your_teacher'),
    });
    await user.click(await screen.findByRole('checkbox', { name: 'Maria' }));
    await user.click(screen.getByRole('button', { name: 'Send' }));
    expect(
      await screen.findByText('A result can be sent to your own teachers only.'),
    ).toBeVisible();
  });
});

describe('the inbox of a teacher', () => {
  const item: InboxItem = {
    id: 'i1',
    student: { id: 's1', name: 'Anna' },
    attempt: summary,
    mode: 'manual',
    createdAt: '2026-03-01T10:06:00Z',
    reviewedAt: null,
    comment: null,
  };
  const seen: InboxItem = {
    ...item,
    id: 'i2',
    student: { id: 's2', name: 'Boris' },
    attempt: failed,
    mode: 'auto',
    reviewedAt: '2026-03-02T09:00:00Z',
    comment: 'Try again',
  };

  it('lists what was received, the unread marked, with how it came', async () => {
    show('/teaching/inbox', {
      'GET /teaching/inbox': { items: [item, seen], nextCursor: null, unreviewed: 1 },
    });
    const list = within(await screen.findByRole('region', { name: 'Results' }));
    expect(list.getByText('1 result waits for you')).toBeVisible();
    const fresh = list.getByRole('link', { name: /Anna · Notes on the staff/ });
    expect(fresh).toHaveAttribute('href', '/teaching/inbox/i1');
    expect(within(fresh).getByText('new')).toBeVisible();
    expect(within(fresh).getByText(/sent by the student$/)).toBeVisible();
    expect(within(fresh).getByText('90%')).toBeVisible();
    const old = list.getByRole('link', { name: /Boris · Basics of music notation/ });
    expect(within(old).getByText('looked at')).toBeVisible();
    expect(within(old).getByText(/sent automatically$/)).toBeVisible();
    // The tab counts what waits.
    expect(screen.getByRole('link', { name: /Results/ })).toHaveTextContent('1');
  });

  it('can be narrowed to what still waits', async () => {
    const { calls, user } = show('/teaching/inbox', {
      'GET /teaching/inbox': (_: unknown, url: URL) =>
        url.searchParams.get('reviewed') === 'false'
          ? { items: [], nextCursor: null, unreviewed: 0 }
          : { items: [seen], nextCursor: null, unreviewed: 0 },
    });
    await screen.findByRole('link', { name: /Boris/ });
    await user.click(screen.getByRole('checkbox', { name: 'Only those not looked at' }));
    expect(await screen.findByText('You have looked at everything.')).toBeVisible();
    expect(keys(calls)).toContain('GET /teaching/inbox?lang=en&reviewed=false');
  });

  it('says so when nothing was ever sent', async () => {
    show('/teaching/inbox', {
      'GET /teaching/inbox': { items: [], nextCursor: null, unreviewed: 0 },
    });
    expect(await screen.findByText('Nothing has been sent to you yet.')).toBeVisible();
  });

  it('is one tab away from the students', async () => {
    show('/teaching', {
      'GET /teaching/invites': [],
      'GET /teaching/students': [],
      'GET /teaching/inbox': { items: [item], nextCursor: null, unreviewed: 3 },
    });
    const tabs = within(await screen.findByRole('navigation', { name: 'Teaching' }));
    expect(tabs.getByRole('link', { name: 'Students' })).toHaveAttribute('aria-current', 'page');
    const results = await tabs.findByRole('link', { name: /Results/ });
    expect(results).toHaveAttribute('href', '/teaching/inbox');
    await waitFor(() => expect(results).toHaveTextContent('3'));
  });

  it('opens a result with every answer, and saves the reply', async () => {
    let current = item;
    const { calls, user } = show('/teaching/inbox/i1', {
      'GET /teaching/inbox/i1': () => ({ item: current, attempt }),
      'PATCH /teaching/inbox/i1': (body: unknown) => {
        const sent = body as { reviewed?: boolean; comment?: string };
        current = {
          ...current,
          reviewedAt: sent.reviewed === false ? null : '2026-03-02T09:00:00Z',
          comment: sent.comment ?? current.comment,
        };
        return current;
      },
    });
    expect(await screen.findByRole('heading', { name: 'Notes on the staff' })).toBeVisible();
    expect(screen.getByText(/^Anna · Lesson test · .* · sent by the student$/)).toBeVisible();
    expect(screen.getByTestId('score')).toHaveTextContent('50%');
    expect(
      within(screen.getByRole('region', { name: "The student's answers" })).getByText('Exercise 2'),
    ).toBeVisible();

    const reply = within(screen.getByRole('region', { name: 'Your reply' }));
    await user.type(reply.getByRole('textbox', { name: 'Comment for the student' }), 'Good work');
    await user.click(reply.getByRole('button', { name: 'Mark as looked at' }));
    await waitFor(() =>
      expect(calls.find((call) => call.key.startsWith('PATCH'))?.body).toEqual({
        reviewed: true,
        comment: 'Good work',
      }),
    );
    // Once looked at, the reply can be edited or the mark taken back.
    const after = within(await screen.findByRole('region', { name: 'Your reply' }));
    expect(await after.findByRole('button', { name: 'Save' })).toBeVisible();
    expect(after.getByRole('textbox')).toHaveValue('Good work');
    await user.click(after.getByRole('button', { name: 'Mark as new' }));
    await waitFor(() =>
      expect(calls.filter((call) => call.key.startsWith('PATCH')).at(-1)?.body).toEqual({
        reviewed: false,
      }),
    );
    expect(await screen.findByRole('button', { name: 'Mark as looked at' })).toBeVisible();
  });

  it('does not open a result sent to somebody else', async () => {
    show('/teaching/inbox/i9', { 'GET /teaching/inbox/i9': refuse(404, 'submission_not_found') });
    expect(await screen.findByText('There is no such result.')).toBeVisible();
    expect(screen.getByRole('link', { name: /Results/ })).toHaveAttribute(
      'href',
      '/teaching/inbox',
    );
  });
});
