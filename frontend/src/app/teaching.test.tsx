/** Teaching in the app: invitations, students and teachers, and sharing private content. */
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Provider } from 'react-redux';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { AccessPanel } from '@/features/teaching/AccessPanel';
import { MyTeachers } from '@/features/teaching/MyTeachers';
import { inviteLink } from '@/features/teaching/StudentsPanel';
import { HubPage } from '@/pages/HubPage';
import { JoinPage, TeachingPage } from '@/pages/TeachingPages';
import { sessionStarted } from '@/shared/api/sessionSlice';
import type { CatalogItem, Invite, Role, Student, Teacher } from '@/shared/api/types';
import { renderWithMusic } from '@/test/harness';

import { createStore } from './store';

function signedIn(role: Role = 'teacher') {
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
  return store;
}

type Route = unknown | ((body: unknown) => unknown);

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
      const answer = typeof route === 'function' ? (route as (b: unknown) => unknown)(body) : route;
      if (answer instanceof Response) return answer;
      return answer === null ? new Response(null, { status: 204 }) : Response.json(answer);
    }),
  );
  return calls;
}

const refuse = (status: number, code: string) =>
  Response.json({ error: { code, message: code } }, { status });

const invite: Invite = {
  code: 'abcdefgh2345',
  createdAt: '2026-01-01T00:00:00Z',
  expiresAt: '2026-01-31T00:00:00Z',
  uses: 2,
};
const anna: Student = {
  id: 's1',
  name: 'Anna',
  email: 'anna@example.com',
  since: '2026-01-05T00:00:00Z',
};
const boris: Student = { ...anna, id: 's2', name: 'Boris', email: 'boris@example.com' };

beforeEach(() => vi.spyOn(window, 'confirm').mockReturnValue(true));
afterEach(() => vi.unstubAllGlobals());

describe('the students page', () => {
  function show(routes: Record<string, Route> = {}) {
    const calls = serve({
      'GET /teaching/invites': [invite],
      'GET /teaching/students': [anna, boris],
      ...routes,
    });
    // The page has tabs, which are links: it lives in a router.
    const router = createMemoryRouter([{ path: '/', element: <TeachingPage /> }]);
    render(
      <Provider store={signedIn()}>
        <RouterProvider router={router} />
      </Provider>,
    );
    return { calls, user: userEvent.setup() };
  }

  it('shows each invitation as a link to send, with how it has been used', async () => {
    show();
    const invitations = within(await screen.findByRole('region', { name: 'Invitations' }));
    expect(invitations.getByRole('textbox')).toHaveValue(inviteLink(invite.code));
    expect(invitations.getByRole('textbox')).toHaveValue('http://localhost:3000/join/abcdefgh2345');
    expect(invitations.getByText(/used by 2 people · works until/)).toBeVisible();
  });

  it('makes a new invitation and revokes one', async () => {
    const { calls, user } = show({
      'POST /teaching/invites': { ...invite, code: 'newcode23456' },
      'DELETE /teaching/invites/abcdefgh2345': null,
    });
    await user.click(await screen.findByRole('button', { name: 'New invitation' }));
    await waitFor(() => expect(calls.map((call) => call.key)).toContain('POST /teaching/invites'));
    await user.click(screen.getByRole('button', { name: 'Revoke' }));
    await waitFor(() =>
      expect(calls.map((call) => call.key)).toContain('DELETE /teaching/invites/abcdefgh2345'),
    );
  });

  it('copies the link', async () => {
    const { user } = show();
    const written: string[] = [];
    vi.spyOn(navigator.clipboard, 'writeText').mockImplementation((text) => {
      written.push(text);
      return Promise.resolve();
    });
    await user.click(await screen.findByRole('button', { name: 'Copy the link' }));
    expect(await screen.findByRole('button', { name: 'Copied' })).toBeVisible();
    expect(written).toEqual([inviteLink(invite.code)]);
  });

  it('lists the students and removes one after asking', async () => {
    const { calls, user } = show({ 'DELETE /teaching/students/s2': null });
    const students = within(await screen.findByRole('region', { name: 'Your students' }));
    expect(students.getByText('Anna')).toBeVisible();
    expect(students.getByText(/boris@example.com · since/)).toBeVisible();

    await user.click(students.getAllByRole('button', { name: 'Remove' })[1]!);
    expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining('Boris'));
    await waitFor(() =>
      expect(calls.map((call) => call.key)).toContain('DELETE /teaching/students/s2'),
    );
  });

  it('does not remove a student when the teacher thinks again', async () => {
    vi.mocked(window.confirm).mockReturnValue(false);
    const { calls, user } = show();
    await user.click((await screen.findAllByRole('button', { name: 'Remove' }))[0]!);
    expect(calls.some((call) => call.key.startsWith('DELETE'))).toBe(false);
  });

  it('says so when there is nobody and nothing yet', async () => {
    show({ 'GET /teaching/invites': [], 'GET /teaching/students': [] });
    expect(await screen.findByText('No invitation is active.')).toBeVisible();
    expect(screen.getByText('Nobody has joined yet.')).toBeVisible();
  });

  it('reports why an invitation was not made', async () => {
    const { user } = show({ 'POST /teaching/invites': refuse(409, 'too_many_invites') });
    await user.click(await screen.findByRole('button', { name: 'New invitation' }));
    expect(await screen.findByText('Revoke an invitation before making another.')).toBeVisible();
  });
});

describe('an invitation link', () => {
  function open(routes: Record<string, Route>) {
    const calls = serve(routes);
    const router = createMemoryRouter(
      [
        { path: '/join/:code', element: <JoinPage /> },
        { path: '/', element: <p>The hub</p> },
      ],
      { initialEntries: ['/join/abcdefgh2345'] },
    );
    render(
      <Provider store={signedIn('student')}>
        <RouterProvider router={router} />
      </Provider>,
    );
    return { calls, user: userEvent.setup() };
  }
  const teacher = { id: 't1', name: 'Vera' };

  it('says whose it is and joins on request', async () => {
    const { calls, user } = open({
      'GET /invites/abcdefgh2345': { teacher, own: false, joined: false },
      'POST /invites/abcdefgh2345/accept': { ...teacher, since: '2026-01-01T00:00:00Z' },
    });
    expect(await screen.findByText('Vera invites you to become their student.')).toBeVisible();
    // Nothing happens by merely opening the link.
    expect(calls.some((call) => call.key.startsWith('POST'))).toBe(false);

    await user.click(screen.getByRole('button', { name: 'Join' }));
    expect(await screen.findByText('You are a student of Vera.')).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Join' })).not.toBeInTheDocument();
  });

  it('has nothing to do for someone who has already joined', async () => {
    open({ 'GET /invites/abcdefgh2345': { teacher, own: false, joined: true } });
    expect(await screen.findByText('You are a student of Vera.')).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Join' })).not.toBeInTheDocument();
  });

  it('tells a teacher that the invitation is their own', async () => {
    open({ 'GET /invites/abcdefgh2345': { teacher, own: true, joined: false } });
    expect(await screen.findByText(/This is your own invitation/)).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Join' })).not.toBeInTheDocument();
  });

  it('says that it does not work when it was revoked or has expired', async () => {
    open({ 'GET /invites/abcdefgh2345': refuse(404, 'invite_not_found') });
    expect(await screen.findByText(/This invitation does not work/)).toBeVisible();
    expect(screen.getByRole('link', { name: 'To the hub' })).toHaveAttribute('href', '/');
  });
});

describe('my teachers', () => {
  const vera: Teacher = { id: 't1', name: 'Vera', since: '2026-01-01T00:00:00Z' };

  function show(teachers: Teacher[], routes: Record<string, Route> = {}) {
    const calls = serve({ 'GET /me/teachers': teachers, ...routes });
    render(
      <Provider store={signedIn('student')}>
        <MyTeachers />
      </Provider>,
    );
    return { calls, user: userEvent.setup() };
  }

  it('are listed, and can be left after asking', async () => {
    const { calls, user } = show([vera], { 'DELETE /me/teachers/t1': null });
    expect(await screen.findByText('Vera')).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Leave' }));
    // Leaving takes shared lessons away: it is said before it is done.
    expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining('lose access'));
    await waitFor(() => expect(calls.map((call) => call.key)).toContain('DELETE /me/teachers/t1'));
  });

  it('explains how one gets a teacher when there is none', async () => {
    show([]);
    expect(await screen.findByText(/A teacher sends you an invitation link/)).toBeVisible();
  });
});

describe('sharing a private lesson', () => {
  function show(granted: string[], routes: Record<string, Route> = {}, students = [anna, boris]) {
    const calls = serve({
      'GET /teaching/students': students,
      'GET /teaching/grants/me/-/solo': { studentIds: granted },
      ...routes,
    });
    render(
      <Provider store={signedIn()}>
        <AccessPanel kind="lesson" id="me/-/solo" />
      </Provider>,
    );
    return { calls, user: userEvent.setup() };
  }

  it('shows which students have access', async () => {
    show(['s2']);
    expect(await screen.findByRole('checkbox', { name: /Anna/ })).not.toBeChecked();
    expect(screen.getByRole('checkbox', { name: /Boris/ })).toBeChecked();
  });

  it('sends the whole new set when a box is ticked', async () => {
    const { calls, user } = show(['s2'], {
      'PUT /teaching/grants/me/-/solo': (body: unknown) => body,
    });
    await user.click(await screen.findByRole('checkbox', { name: /Anna/ }));
    await waitFor(() =>
      expect(calls).toContainEqual({
        key: 'PUT /teaching/grants/me/-/solo',
        body: { studentIds: ['s2', 's1'] },
      }),
    );
  });

  it('takes access away by unticking', async () => {
    const { calls, user } = show(['s1', 's2'], {
      'PUT /teaching/grants/me/-/solo': (body: unknown) => body,
    });
    await user.click(await screen.findByRole('checkbox', { name: /Boris/ }));
    await waitFor(() =>
      expect(calls).toContainEqual({
        key: 'PUT /teaching/grants/me/-/solo',
        body: { studentIds: ['s1'] },
      }),
    );
  });

  it('points to the students page when there is nobody to share with', async () => {
    show([], {}, []);
    expect(await screen.findByText(/You have no students yet/)).toBeVisible();
  });

  it('reports a refusal', async () => {
    const { user } = show([], {
      'PUT /teaching/grants/me/-/solo': refuse(422, 'not_your_student'),
    });
    await user.click(await screen.findByRole('checkbox', { name: /Anna/ }));
    expect(await screen.findByText('Access can be given to your own students only.')).toBeVisible();
  });
});

describe('the hub of a student', () => {
  const shared: CatalogItem = {
    kind: 'lesson',
    id: 'vera/-/solo',
    title: 'Private triads',
    description: null,
    author: { id: 't1', name: 'Vera', handle: 'vera', official: false },
    locales: ['en'],
    topicCount: null,
    lessonCount: null,
    estimatedMinutes: 20,
    updatedAt: '2026-01-01T00:00:00Z',
  };

  function show(items: CatalogItem[]) {
    serve({ 'GET /catalog': { items: [], nextCursor: null }, 'GET /catalog/shared': items });
    const router = createMemoryRouter([{ path: '/', element: <HubPage /> }]);
    renderWithMusic(
      <Provider store={signedIn('student')}>
        <RouterProvider router={router} />
      </Provider>,
    );
  }

  it('lists what teachers shared, apart from what is public', async () => {
    show([shared]);
    const section = within(await screen.findByRole('region', { name: 'Shared with you' }));
    expect(section.getByRole('link', { name: /Private triads/ })).toHaveAttribute(
      'href',
      '/vera/-/solo',
    );
    expect(section.getByText(/by Vera/)).toBeVisible();
  });

  it('has no such section when nothing was shared', async () => {
    show([]);
    expect(await screen.findByText('Nothing here yet.')).toBeVisible();
    expect(screen.queryByRole('region', { name: 'Shared with you' })).not.toBeInTheDocument();
  });
});
