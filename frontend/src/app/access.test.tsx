/** What each kind of account is offered, how an account is created, and what root manages. */
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Provider } from 'react-redux';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { AccountsPanel } from '@/features/access-control/AccountsPanel';
import { AuthForm } from '@/features/auth/AuthForm';
import { RequireRole } from '@/features/auth/RequireAuth';
import { LessonPlayer } from '@/features/lesson-player/LessonPlayer';
import { AudioProvider } from '@/music/audio/AudioProvider';
import { VerifyEmailPage } from '@/pages/AuthPages';
import { SettingsPage } from '@/pages/SettingsPage';
import { contentApi } from '@/shared/api/endpoints';
import { selectCan, selectHasRole, sessionStarted } from '@/shared/api/sessionSlice';
import type { AccountOut, LessonOut, Permission, Role, UserOut } from '@/shared/api/types';
import { renderWithMusic } from '@/test/harness';

import { AppShell } from './AppShell';
import { createStore } from './store';

const ALL: Permission[] = ['moderation.users.decide', 'moderation.content.decide', 'help.edit'];

const account = (roles: Role[], overrides: Partial<UserOut> = {}): UserOut => ({
  id: 'u',
  email: 'a@b.c',
  displayName: 'A',
  locale: 'en',
  roles,
  permissions: [],
  settings: {},
  ...overrides,
});

const ACCOUNTS = {
  student: account(['student']),
  teacher: account(['student', 'teacher']),
  admin: account(['student', 'admin']),
  root: account(['admin', 'root'], { permissions: ALL }),
};
type Who = keyof typeof ACCOUNTS;

function signedIn(who: Who) {
  const store = createStore(undefined);
  store.dispatch(sessionStarted({ accessToken: 't', expiresIn: 900, user: ACCOUNTS[who] }));
  return store;
}

function renderApp(who: Who, path: string) {
  const store = signedIn(who);
  const router = createMemoryRouter(
    [
      {
        element: <AppShell />,
        children: [
          { path: '/', element: <p>The course</p> },
          {
            element: <RequireRole role="teacher" />,
            children: [
              { path: '/studio', element: <p>The studio</p> },
              { path: '/studio/courses/:id', element: <p>The editor</p>, handle: { wide: true } },
            ],
          },
          {
            element: <RequireRole role="root" />,
            children: [{ path: '/access', element: <p>The accounts</p> }],
          },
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
  return { store, user: userEvent.setup() };
}

/** Answers every request from a table of `METHOD path` to a response body or a function. */
function serve(routes: Record<string, unknown>) {
  const calls: { key: string; body: unknown }[] = [];
  vi.stubGlobal(
    'fetch',
    vi.fn(async (request: Request) => {
      const url = new URL(request.url);
      const key = `${request.method} ${url.pathname.replace('/api/v1', '')}`;
      const body = request.method === 'GET' ? null : await request.clone().json().catch(() => null);
      calls.push({ key: key + url.search, body });
      const route = routes[key];
      if (route === undefined) return Response.json({ error: { code: 'not_found' } }, { status: 404 });
      const answer =
        typeof route === 'function' ? await (route as (body: unknown) => unknown)(body) : route;
      if (answer instanceof Response) return answer;
      return answer === null ? new Response(null, { status: 204 }) : Response.json(answer);
    }),
  );
  return calls;
}

const refuse = (status: number, code: string) =>
  Response.json({ error: { code, message: code } }, { status });

afterEach(() => vi.unstubAllGlobals());

describe('roles and permissions of the signed-in account', () => {
  it('are a set: an account may hold several roles', () => {
    const state = signedIn('teacher').getState();
    expect(selectHasRole('student')(state)).toBe(true);
    expect(selectHasRole('teacher')(state)).toBe(true);
    expect(selectHasRole('admin')(state)).toBe(false);
  });

  it('give an ordinary admin no permissions, and root all of them', () => {
    const admin = signedIn('admin').getState();
    const root = signedIn('root').getState();
    for (const permission of ALL) {
      expect(selectCan(permission)(admin)).toBe(false);
      expect(selectCan(permission)(root)).toBe(true);
    }
  });

  it('are unknown for a visitor who is not signed in', () => {
    const state = createStore(undefined).getState();
    expect(selectHasRole('student')(state)).toBe(false);
    expect(selectCan('help.edit')(state)).toBe(false);
  });
});

describe('the studio', () => {
  it('is offered to teachers', async () => {
    const { user } = renderApp('teacher', '/');
    await user.click(screen.getByRole('link', { name: 'Studio' }));
    expect(screen.getByText('The studio')).toBeVisible();
    expect(screen.getByRole('main')).toHaveClass('max-w-4xl');
  });

  it('gives the course editor a wider page than the rest of the app', () => {
    renderApp('teacher', '/studio/courses/c1');
    expect(screen.getByText('The editor')).toBeVisible();
    expect(screen.getByRole('main')).toHaveClass('max-w-7xl');
  });

  // Root runs the installation and admins moderate it; neither of them authors.
  it.each<Who>(['student', 'admin', 'root'])(
    'is neither offered to nor reachable by a %s who is not a teacher',
    (who) => {
      renderApp(who, '/studio');
      expect(screen.queryByRole('link', { name: 'Studio' })).not.toBeInTheDocument();
      expect(screen.getByText('The course')).toBeVisible();
      expect(screen.queryByText('The studio')).not.toBeInTheDocument();
    },
  );
});

describe('the access page', () => {
  it('is offered to root', async () => {
    const { user } = renderApp('root', '/');
    await user.click(screen.getByRole('link', { name: 'Access' }));
    expect(screen.getByText('The accounts')).toBeVisible();
  });

  it.each<Who>(['student', 'teacher', 'admin'])('is not part of the app of a %s', (who) => {
    renderApp(who, '/access');
    expect(screen.queryByRole('link', { name: 'Access' })).not.toBeInTheDocument();
    expect(screen.queryByText('The accounts')).not.toBeInTheDocument();
    expect(screen.getByText('The course')).toBeVisible();
  });
});

describe('moving through a lesson', () => {
  const lesson: LessonOut = {
    id: 'l1',
    courseId: 'c1',
    topicId: 't1',
    canEdit: false,
    title: 'Lesson',
    description: null,
    estimatedMinutes: 50,
    test: { itemCount: 1, passScore: 0.8 },
    steps: [
      { id: 'read', kind: 'practice', title: 'Practice first', itemCount: 3 },
      { id: 'more', kind: 'theory', title: 'Then theory', blocks: [{ type: 'markdown', text: 'Hi' }] },
    ],
  };

  function open(unrestricted: boolean) {
    const router = createMemoryRouter([
      {
        path: '/',
        element: <LessonPlayer lesson={lesson} initialStep={0} unrestricted={unrestricted} />,
      },
    ]);
    render(
      <Provider store={signedIn(unrestricted ? 'teacher' : 'student')}>
        <AudioProvider volume={1} latencyOffsetMs={0}>
          <RouterProvider router={router} />
        </AudioProvider>
      </Provider>,
    );
    return userEvent.setup();
  }

  beforeEach(() => {
    // The practice step asks the server for exercises; here they simply never arrive.
    vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>(() => undefined)));
    window.scrollTo = vi.fn();
  });

  it('makes a learner finish the practice before going on', () => {
    open(false);
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Practice first');
    expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled();
    expect(screen.getByText('Answer every exercise to continue.')).toBeVisible();
  });

  it('lets the author walk through freely', async () => {
    const user = open(true);
    const next = screen.getByRole('button', { name: 'Next' });
    expect(next).toBeEnabled();
    expect(screen.queryByText('Answer every exercise to continue.')).not.toBeInTheDocument();
    await user.click(next);
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Then theory');
    expect(screen.getByRole('link', { name: 'Take the lesson test' })).toBeVisible();
  });
});

describe('a session', () => {
  it.each(['account_disabled', 'account_blocked', 'email_not_verified'])(
    'ends as soon as the server answers %s',
    async (code) => {
      serve({ 'GET /content/courses/c1': refuse(403, code) });
      const store = signedIn('root');
      await store.dispatch(contentApi.endpoints.getCourse.initiate({ id: 'c1', lang: 'en' }));
      expect(store.getState().session).toMatchObject({ status: 'anonymous', accessToken: null });
    },
  );

  it('survives an ordinary refusal', async () => {
    serve({ 'GET /content/courses/c1': refuse(403, 'locked') });
    const store = signedIn('student');
    await store.dispatch(contentApi.endpoints.getCourse.initiate({ id: 'c1', lang: 'en' }));
    expect(store.getState().session.status).toBe('authenticated');
  });
});

describe('creating an account', () => {
  function open(mode: 'login' | 'register', routes: Record<string, unknown>) {
    const calls = serve(routes);
    const store = createStore(undefined);
    const router = createMemoryRouter([
      { path: '/', element: <AuthForm mode={mode} /> },
      { path: '/login', element: <p>Sign-in page</p> },
    ]);
    render(
      <Provider store={store}>
        <RouterProvider router={router} />
      </Provider>,
    );
    return { calls, store, user: userEvent.setup() };
  }

  async function fill(user: ReturnType<typeof userEvent.setup>, withName: boolean) {
    if (withName) await user.type(screen.getByLabelText('Your name'), 'Anna');
    await user.type(screen.getByLabelText('E-mail'), 'anna@example.com');
    await user.type(screen.getByLabelText('Password'), 'long enough');
  }

  it('asks for a role, student unless chosen otherwise', async () => {
    const { calls, user } = open('register', {
      'POST /auth/register': { email: 'anna@example.com', verificationRequired: true },
    });
    expect(screen.getByRole('radio', { name: /Student/ })).toBeChecked();
    await fill(user, true);
    await user.click(screen.getByRole('radio', { name: /Teacher/ }));
    await user.click(screen.getByRole('button', { name: 'Create account' }));

    await screen.findByRole('heading', { name: 'Check your mail' });
    expect(calls[0]).toMatchObject({
      key: 'POST /auth/register',
      body: { email: 'anna@example.com', displayName: 'Anna', role: 'teacher' },
    });
  });

  it('does not sign in: the e-mail has to be confirmed first', async () => {
    const { calls, store, user } = open('register', {
      'POST /auth/register': { email: 'anna@example.com', verificationRequired: true },
      'POST /auth/resend-verification': null,
    });
    await fill(user, true);
    await user.click(screen.getByRole('button', { name: 'Create account' }));

    expect(await screen.findByText(/confirmation link to anna@example.com/)).toBeVisible();
    expect(store.getState().session.status).not.toBe('authenticated');

    await user.click(screen.getByRole('button', { name: 'Send the mail again' }));
    expect(await screen.findByText(/a new mail is on its way/)).toBeVisible();
    expect(calls.at(-1)).toMatchObject({
      key: 'POST /auth/resend-verification',
      body: { email: 'anna@example.com' },
    });
  });

  it('says why an unconfirmed account cannot sign in, and offers the mail again', async () => {
    const { calls, user } = open('login', {
      'POST /auth/login': refuse(403, 'email_not_verified'),
      'POST /auth/resend-verification': null,
    });
    await fill(user, false);
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByText(/Confirm your e-mail first/)).toBeVisible();

    await user.click(screen.getByRole('button', { name: 'Send the mail again' }));
    await waitFor(() => expect(calls.at(-1)!.key).toBe('POST /auth/resend-verification'));
  });

  it('offers nothing of the kind for a wrong password', async () => {
    const { user } = open('login', { 'POST /auth/login': refuse(401, 'invalid_credentials') });
    await fill(user, false);
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByText('Wrong e-mail or password.')).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Send the mail again' })).not.toBeInTheDocument();
  });
});

describe('the link in the confirmation mail', () => {
  function open(path: string, routes: Record<string, unknown>) {
    const calls = serve(routes);
    const router = createMemoryRouter([{ path: '/verify-email', element: <VerifyEmailPage /> }], {
      initialEntries: [path],
    });
    render(
      <Provider store={createStore(undefined)}>
        <RouterProvider router={router} />
      </Provider>,
    );
    return calls;
  }

  it('confirms the address, once', async () => {
    const calls = open('/verify-email?token=abc-123', { 'POST /auth/verify-email': null });
    expect(await screen.findByText(/Your e-mail is confirmed/)).toBeVisible();
    expect(calls).toEqual([{ key: 'POST /auth/verify-email', body: { token: 'abc-123' } }]);
    expect(screen.getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', '/login');
  });

  it('says so when the link no longer works', async () => {
    open('/verify-email?token=old', {
      'POST /auth/verify-email': refuse(400, 'invalid_verification_token'),
    });
    expect(await screen.findByText(/invalid, already used or expired/)).toBeVisible();
  });

  it('does not call the server without a token', () => {
    const calls = open('/verify-email', {});
    expect(screen.getByText(/invalid, already used or expired/)).toBeVisible();
    expect(calls).toHaveLength(0);
  });
});

describe('becoming a teacher later', () => {
  function open(who: Who) {
    const store = signedIn(who);
    renderWithMusic(
      <Provider store={store}>
        <SettingsPage />
      </Provider>,
    );
    return { store, user: userEvent.setup() };
  }

  it('is one button for a student, and adds the role', async () => {
    serve({ 'POST /users/me/teacher': ACCOUNTS.teacher });
    const { store, user } = open('student');
    expect(screen.getByText('Your roles: Student')).toBeVisible();

    await user.click(screen.getByRole('button', { name: 'Become a teacher' }));
    expect(await screen.findByText('Your roles: Student, Teacher')).toBeVisible();
    expect(selectHasRole('teacher')(store.getState())).toBe(true);
    expect(screen.queryByRole('button', { name: 'Become a teacher' })).not.toBeInTheDocument();
  });

  it('is not offered to someone who already is one', () => {
    open('teacher');
    expect(screen.queryByRole('button', { name: 'Become a teacher' })).not.toBeInTheDocument();
  });
});

describe('managing accounts', () => {
  const row = (overrides: Partial<AccountOut>): AccountOut => ({
    id: 'id',
    email: 'x@example.com',
    displayName: 'X',
    roles: ['student'],
    permissions: [],
    createdAt: '2026-01-01T00:00:00Z',
    emailVerified: true,
    disabled: false,
    blocked: false,
    ...overrides,
  });
  const anna = row({ id: 'anna', email: 'anna@example.com', displayName: 'Anna' });
  const boris = row({
    id: 'boris',
    email: 'boris@example.com',
    displayName: 'Boris',
    roles: ['student', 'admin'],
    permissions: ['help.edit'],
    emailVerified: false,
  });
  const root = row({
    id: 'root',
    email: 'root@example.com',
    displayName: 'Root',
    roles: ['admin', 'root'],
    permissions: ALL,
  });

  function open(routes: Record<string, unknown> = {}) {
    const calls = serve({
      'GET /access/users': { items: [anna, boris, root], nextCursor: null },
      ...routes,
    });
    render(
      <Provider store={signedIn('root')}>
        <AccountsPanel />
      </Provider>,
    );
    return { calls, user: userEvent.setup() };
  }

  const card = async (name: string) =>
    within((await screen.findByRole('heading', { name })).closest('li')!);

  it('shows every account with its roles and state', async () => {
    open();
    const annaCard = await card('Anna');
    expect(annaCard.getByRole('checkbox', { name: 'Student' })).toBeChecked();
    expect(annaCard.getByRole('checkbox', { name: 'Administrator' })).not.toBeChecked();
    expect((await card('Boris')).getByText('e-mail not confirmed')).toBeVisible();
  });

  it('sends the whole new set of roles when one is given', async () => {
    const { calls, user } = open({ 'PUT /access/users/anna/roles': { ...anna, roles: ['student', 'admin'] } });
    await user.click((await card('Anna')).getByRole('checkbox', { name: 'Administrator' }));
    await waitFor(() =>
      expect(calls).toContainEqual({
        key: 'PUT /access/users/anna/roles',
        body: { roles: ['student', 'admin'] },
      }),
    );
  });

  it('shows a change at once, before the server has answered', async () => {
    const { user } = open({ 'PUT /access/users/anna/roles': () => new Promise(() => undefined) });
    const annaCard = await card('Anna');
    await user.click(annaCard.getByRole('checkbox', { name: 'Administrator' }));
    await waitFor(() =>
      expect(annaCard.getByRole('checkbox', { name: 'Administrator' })).toBeChecked(),
    );
    // Becoming an admin brings the permissions into view, none of them granted.
    expect(annaCard.getByRole('checkbox', { name: 'Edit the documentation' })).not.toBeChecked();
  });

  it('does not let the last role be taken away', async () => {
    open();
    expect((await card('Anna')).getByRole('checkbox', { name: 'Student' })).toBeDisabled();
    expect((await card('Boris')).getByRole('checkbox', { name: 'Student' })).toBeEnabled();
  });

  it('offers permissions for admins only', async () => {
    const { calls, user } = open({ 'PUT /access/users/boris/permissions': boris });
    expect((await card('Anna')).queryByText('What this administrator may decide')).not.toBeInTheDocument();

    const borisCard = await card('Boris');
    expect(borisCard.getByRole('checkbox', { name: 'Edit the documentation' })).toBeChecked();
    await user.click(borisCard.getByRole('checkbox', { name: 'Block and unblock users' }));
    await waitFor(() =>
      expect(calls).toContainEqual({
        key: 'PUT /access/users/boris/permissions',
        body: { permissions: ['help.edit', 'moderation.users.decide'] },
      }),
    );
  });

  it('shows the root account as it is, with nothing to change', async () => {
    open();
    const rootCard = await card('Root');
    expect(rootCard.getByText(/holds every permission and cannot be changed/)).toBeVisible();
    expect(rootCard.queryByRole('checkbox')).not.toBeInTheDocument();
  });

  it('searches and filters on the server', async () => {
    const { calls, user } = open();
    await card('Anna');
    await user.type(screen.getByLabelText('Name or e-mail'), 'bo');
    await user.selectOptions(screen.getByLabelText('Role'), 'admin');
    await waitFor(() => expect(calls.at(-1)!.key).toBe('GET /access/users?q=bo&role=admin'));
  });

  it('reports a refusal', async () => {
    const { user } = open({ 'PUT /access/users/anna/roles': refuse(403, 'root_required') });
    await user.click((await card('Anna')).getByRole('checkbox', { name: 'Teacher' }));
    expect(await screen.findByText('Only the root account can do this.')).toBeVisible();
    // The change was shown at once and is taken back.
    expect((await card('Anna')).getByRole('checkbox', { name: 'Teacher' })).not.toBeChecked();
  });
});
