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
import { selectCan, selectHasRole, selectRole, sessionStarted } from '@/shared/api/sessionSlice';
import type { AccountOut, LessonOut, Permission, Role, UserOut } from '@/shared/api/types';
import { renderWithMusic } from '@/test/harness';

import { AppShell } from './AppShell';
import { createStore } from './store';

const ALL: Permission[] = ['moderation.users.decide', 'moderation.content.decide', 'help.edit'];

const account = (role: Role, overrides: Partial<UserOut> = {}): UserOut => ({
  id: 'u',
  email: 'a@b.c',
  displayName: 'A',
  handle: 'a-account',
  locale: 'en',
  role,
  permissions: [],
  settings: {},
  ...overrides,
});

const ACCOUNTS = {
  student: account('student'),
  teacher: account('teacher'),
  admin: account('admin'),
  root: account('root', { permissions: ALL }),
};
type Who = keyof typeof ACCOUNTS;
/** What each role's interface opens with, in the routers of these tests. */
const HOME: Record<Who, string> = { student: 'The course', teacher: 'The studio', admin: 'The cases', root: 'The accounts' };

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
          { path: '/moderation', element: <p>The cases</p> },
          {
            element: <RequireRole roles={['teacher']} />,
            children: [
              { path: '/studio', element: <p>The studio</p> },
              { path: '/studio/:author/:course', element: <p>The editor</p>, handle: { wide: true } },
            ],
          },
          {
            element: <RequireRole roles={['root']} />,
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

/**
 * Answers every request from a table of `METHOD path` to a response body or a function
 * of what was sent: the body, and what the address asked.
 */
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
        typeof route === 'function'
          ? await (route as (body: unknown, query: Record<string, string>) => unknown)(
              body,
              Object.fromEntries(url.searchParams),
            )
          : route;
      if (answer instanceof Response) return answer;
      return answer === null ? new Response(null, { status: 204 }) : Response.json(answer);
    }),
  );
  return calls;
}

const refuse = (status: number, code: string) =>
  Response.json({ error: { code, message: code } }, { status });

afterEach(() => vi.unstubAllGlobals());

describe('the role and the permissions of the signed-in account', () => {
  it('is one: a teacher is not also a student, an admin is not also a teacher', () => {
    const teacher = signedIn('teacher').getState();
    expect(selectRole(teacher)).toBe('teacher');
    expect(selectHasRole('teacher')(teacher)).toBe(true);
    expect(selectHasRole('student')(teacher)).toBe(false);
    expect(selectHasRole('admin')(signedIn('root').getState())).toBe(false);
    // Asked about several roles, it answers whether the account's is one of them.
    expect(selectHasRole('admin', 'root')(signedIn('root').getState())).toBe(true);
    expect(selectHasRole('admin', 'root')(teacher)).toBe(false);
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
    expect(selectRole(state)).toBeUndefined();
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
    renderApp('teacher', '/studio/anna/c1');
    expect(screen.getByText('The editor')).toBeVisible();
    expect(screen.getByRole('main')).toHaveClass('max-w-7xl');
  });

  // Root runs the installation and admins moderate it; neither of them authors.
  it.each<Who>(['student', 'admin', 'root'])(
    'is neither offered to nor reachable by a %s who is not a teacher',
    (who) => {
      renderApp(who, '/studio');
      expect(screen.queryByRole('link', { name: 'Studio' })).not.toBeInTheDocument();
      // Sent to where their own interface starts.
      expect(screen.getByText(HOME[who])).toBeVisible();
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
    expect(screen.getByText(HOME[who])).toBeVisible();
  });
});

describe('moving through a lesson', () => {
  const lesson: LessonOut = {
    id: 'anna/c1/l1',
    courseId: 'anna/c1',
    topicId: 'anna/c1/t1',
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
      serve({ 'GET /content/anna/c1': refuse(403, code) });
      const store = signedIn('root');
      await store.dispatch(contentApi.endpoints.getCourse.initiate({ id: 'anna/c1', lang: 'en' }));
      expect(store.getState().session).toMatchObject({ status: 'anonymous', accessToken: null });
    },
  );

  it('survives an ordinary refusal', async () => {
    serve({ 'GET /content/anna/c1': refuse(403, 'locked') });
    const store = signedIn('student');
    await store.dispatch(contentApi.endpoints.getCourse.initiate({ id: 'anna/c1', lang: 'en' }));
    expect(store.getState().session.status).toBe('authenticated');
  });
});

describe('signing in', () => {
  function open(who: Who, from?: string) {
    serve({ 'POST /auth/login': { accessToken: 't', expiresIn: 900, user: ACCOUNTS[who] } });
    const router = createMemoryRouter(
      [
        { path: '/login', element: <AuthForm mode="login" /> },
        { path: '/', element: <p>The course</p> },
        { path: '/studio', element: <p>The studio</p> },
        { path: '/moderation', element: <p>The cases</p> },
        { path: '/access', element: <p>The accounts</p> },
        { path: '/glossary', element: <p>The glossary</p> },
      ],
      { initialEntries: [{ pathname: '/login', state: from ? { from } : null }] },
    );
    render(
      <Provider store={createStore(undefined)}>
        <RouterProvider router={router} />
      </Provider>,
    );
    return userEvent.setup();
  }

  const signIn = async (user: ReturnType<typeof userEvent.setup>) => {
    await user.type(screen.getByLabelText('E-mail'), 'anna@example.com');
    await user.type(screen.getByLabelText('Password'), 'long enough');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
  };

  it.each<Who>(['student', 'teacher', 'admin', 'root'])('takes a %s to where their interface starts', async (who) => {
    await signIn(open(who));
    expect(await screen.findByText(HOME[who])).toBeVisible();
  });

  it('takes anyone back to the page that asked for the sign-in', async () => {
    await signIn(open('teacher', '/glossary'));
    expect(await screen.findByText('The glossary')).toBeVisible();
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

  /** Registering asks for a name and no password; signing in, the other way round. */
  async function fill(user: ReturnType<typeof userEvent.setup>, registering: boolean) {
    if (registering) await user.type(screen.getByLabelText('Your name'), 'Anna');
    await user.type(screen.getByLabelText('E-mail'), 'anna@example.com');
    if (!registering) await user.type(screen.getByLabelText('Password'), 'long enough');
  }

  const REGISTER = {
    'POST /auth/register': { email: 'anna@example.com', verificationRequired: true },
  };
  const sent = (calls: { key: string; body: unknown }[]) =>
    calls.find((call) => call.key === 'POST /auth/register')!;

  it('asks for a role, student unless chosen otherwise', async () => {
    const { calls, user } = open('register', REGISTER);
    expect(screen.getByRole('radio', { name: /Student/ })).toBeChecked();
    await fill(user, true);
    await user.click(screen.getByRole('radio', { name: /Teacher/ }));
    await user.click(screen.getByRole('button', { name: 'Create account' }));

    await screen.findByRole('heading', { name: 'Check your mail' });
    expect(sent(calls)).toMatchObject({
      key: 'POST /auth/register',
      body: { email: 'anna@example.com', displayName: 'Anna', role: 'teacher' },
    });
  });

  it('asks for no password: that is chosen behind the mailed link', async () => {
    const { calls, user } = open('register', REGISTER);
    expect(screen.queryByLabelText('Password')).not.toBeInTheDocument();
    // Nor for a name in addresses: an address somebody typed here is nobody's account yet.
    expect(screen.queryByLabelText('Your name in addresses')).not.toBeInTheDocument();
    expect(
      screen.getByText(/choose a password and your name in addresses after opening the link/),
    ).toBeVisible();
    await fill(user, true);
    await user.click(screen.getByRole('button', { name: 'Create account' }));
    await screen.findByRole('heading', { name: 'Check your mail' });
    expect(calls.map((call) => call.key)).toEqual(['POST /auth/register']);
    expect(sent(calls).body).toEqual({
      email: 'anna@example.com',
      displayName: 'Anna',
      locale: 'en',
      role: 'student',
    });
  });

  it('does not sign in: the link has to be opened first', async () => {
    const { calls, store, user } = open('register', {
      ...REGISTER,
      'POST /auth/resend-verification': null,
    });
    await fill(user, true);
    await user.click(screen.getByRole('button', { name: 'Create account' }));

    // Worded so that it is true for an address that already has an account, too.
    expect(
      await screen.findByText('If anna@example.com has no account yet, we have mailed it a link.'),
    ).toBeVisible();
    expect(screen.getByText(/If you already have an account with this address, just sign in/)).toBeVisible();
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
    const store = createStore(undefined);
    const router = createMemoryRouter(
      [
        { path: '/verify-email', element: <VerifyEmailPage /> },
        { path: '/', element: <p>The course</p> },
        { path: '/studio', element: <p>The studio</p> },
      ],
      { initialEntries: [path] },
    );
    render(
      <Provider store={store}>
        <RouterProvider router={router} />
      </Provider>,
    );
    return { calls, store, user: userEvent.setup() };
  }

  const NEW = {
    email: 'anna@example.com',
    displayName: 'Anna',
    passwordRequired: true,
    // A free handle the server made from the name.
    handle: 'anna',
  };
  /** What the server says when asked whether a typed handle can be had. */
  const handles = (_body: unknown, request: { handle?: string }) =>
    request.handle === 'maestro'
      ? { handle: 'maestro', available: false, reason: 'taken' }
      : { handle: request.handle, available: true, reason: null };
  const session = (role: Role) => ({
    session: { accessToken: 't', expiresIn: 900, user: account(role, { email: NEW.email }) },
  });

  async function choose(user: ReturnType<typeof userEvent.setup>, password: string, again = password) {
    await user.type(await screen.findByLabelText('Password'), password);
    await user.type(screen.getByLabelText('Repeat the password'), again);
    await user.click(screen.getByRole('button', { name: 'Save and sign in' }));
  }

  it('is where a new account chooses its password, which signs it in', async () => {
    const { calls, store, user } = open('/verify-email?token=abc-123', {
      'POST /auth/verification': NEW,
      'POST /auth/verify-email': session('teacher'),
    });
    expect(await screen.findByRole('heading', { name: 'Choose a password' })).toBeVisible();
    // Whose password it is, in a field a password manager reads the name from.
    expect(screen.getByLabelText('E-mail')).toHaveValue('anna@example.com');
    expect(screen.getByLabelText('E-mail')).toHaveAttribute('readonly');
    // Nothing has been confirmed by merely opening the page.
    expect(calls).toEqual([{ key: 'POST /auth/verification', body: { token: 'abc-123' } }]);

    await choose(user, 'long enough');
    // Signed in, and taken to where the interface of the role starts.
    expect(await screen.findByText('The studio')).toBeVisible();
    expect(calls.at(-1)).toEqual({
      key: 'POST /auth/verify-email',
      body: { token: 'abc-123', password: 'long enough' },
    });
    expect(store.getState().session.status).toBe('authenticated');
    expect(selectRole(store.getState())).toBe('teacher');
  });

  it('shows the name the account will have in addresses, and lets it be', async () => {
    const { calls, user } = open('/verify-email?token=abc-123', {
      'POST /auth/verification': NEW,
      'POST /auth/verify-email': session('student'),
    });
    const handle = await screen.findByLabelText('Your name in addresses');
    expect(handle).toHaveValue('anna');
    // What it means, before anything is sent: it cannot be changed afterwards.
    expect(
      screen.getByText(/Your courses will be at .*\/anna\/… It cannot be changed later\./),
    ).toBeVisible();
    expect(handle).toBeValid();

    await choose(user, 'long enough');
    expect(await screen.findByText('The course')).toBeVisible();
    // Left as it was, it is not sent: the server gives the one it suggested, or the
    // next free one if somebody took that a moment ago.
    expect(calls.at(-1)!.body).toEqual({ token: 'abc-123', password: 'long enough' });
    expect(calls.some((call) => call.key.startsWith('GET /auth/handle'))).toBe(false);
  });

  it('lets another name be typed, if nobody has it', async () => {
    const { calls, user } = open('/verify-email?token=abc-123', {
      'POST /auth/verification': NEW,
      'GET /auth/handle': handles,
      'POST /auth/verify-email': session('student'),
    });
    const handle = await screen.findByLabelText('Your name in addresses');

    // Taken: said at once, and the form cannot be sent with it.
    await user.clear(handle);
    await user.type(handle, 'Maestro');
    expect(handle).toHaveValue('maestro'); // capitals are not part of a handle
    // While it is being checked it is not an error yet.
    expect(handle).toBeValid();
    expect(await screen.findByText('Somebody already has this name.')).toBeVisible();
    expect(handle).toBeInvalid();
    expect(screen.getByRole('button', { name: 'Save and sign in' })).toBeDisabled();
    // Asked once the typing paused, not for every letter.
    const asked = calls.filter((call) => call.key.startsWith('GET /auth/handle'));
    expect(asked.map((call) => call.key)).toEqual(['GET /auth/handle?handle=maestro']);

    // Free: it goes with the password.
    await user.clear(handle);
    await user.type(handle, 'anna-k');
    expect(await screen.findByText(/\/anna-k\/…/)).toBeVisible();
    await choose(user, 'long enough');
    expect(await screen.findByText('The course')).toBeVisible();
    expect(calls.at(-1)!.body).toEqual({
      token: 'abc-123',
      password: 'long enough',
      handle: 'anna-k',
    });
  });

  it('leaves the choice to the server when the field is emptied', async () => {
    const { calls, user } = open('/verify-email?token=abc-123', {
      'POST /auth/verification': NEW,
      'POST /auth/verify-email': session('student'),
    });
    const handle = await screen.findByLabelText('Your name in addresses');
    // Emptied, it stays empty: the suggestion does not come back under the cursor.
    await user.clear(handle);
    expect(handle).toHaveValue('');
    expect(screen.getByText(/Made from your name/)).toBeVisible();
    await choose(user, 'long enough');
    expect(await screen.findByText('The course')).toBeVisible();
    expect(calls.at(-1)!.body).not.toHaveProperty('handle');
  });

  it('says so when the name was taken while the form was being filled in', async () => {
    const { store, user } = open('/verify-email?token=abc-123', {
      'POST /auth/verification': NEW,
      'GET /auth/handle': handles,
      'POST /auth/verify-email': refuse(409, 'handle_taken'),
    });
    const handle = await screen.findByLabelText('Your name in addresses');
    await user.clear(handle);
    await user.type(handle, 'anna-k');
    await screen.findByText(/\/anna-k\/…/);
    await choose(user, 'long enough');
    expect(await screen.findByText(/already has this name in addresses/)).toBeVisible();
    // Nothing was lost: the link still works, and the form is there for another try.
    expect(screen.getByLabelText('Password')).toHaveValue('long enough');
    expect(store.getState().session.status).not.toBe('authenticated');
  });

  it('has the password typed twice, and sends nothing while the two differ', async () => {
    const { calls, user } = open('/verify-email?token=abc-123', {
      'POST /auth/verification': NEW,
      'POST /auth/verify-email': session('student'),
    });
    await choose(user, 'long enough', 'long enoguh');
    expect(await screen.findByText('The passwords do not match.')).toBeVisible();
    expect(calls).toHaveLength(1);

    await user.clear(screen.getByLabelText('Repeat the password'));
    await user.type(screen.getByLabelText('Repeat the password'), 'long enough');
    await user.click(screen.getByRole('button', { name: 'Save and sign in' }));
    expect(await screen.findByText('The course')).toBeVisible();
  });

  it('does not accept a password shorter than the server would', async () => {
    const { calls, user } = open('/verify-email?token=abc-123', { 'POST /auth/verification': NEW });
    await choose(user, 'short');
    // Said twice now: under the field as before, and as the reason nothing was sent.
    expect(await screen.findAllByText('At least 8 characters.')).toHaveLength(2);
    expect(calls).toHaveLength(1);
  });

  it('says so when the link stopped working while the password was being typed', async () => {
    const { store, user } = open('/verify-email?token=abc-123', {
      'POST /auth/verification': NEW,
      'POST /auth/verify-email': refuse(400, 'invalid_verification_token'),
    });
    await choose(user, 'long enough');
    expect(await screen.findByText(/invalid, already used or expired/)).toBeVisible();
    expect(store.getState().session.status).not.toBe('authenticated');
  });

  it('only confirms an account that has a password, once, and does not sign it in', async () => {
    const { calls, store } = open('/verify-email?token=abc-123', {
      'POST /auth/verification': {
        email: 'root@example.com',
        displayName: 'Root',
        passwordRequired: false,
        handle: 'root',
      },
      'POST /auth/verify-email': { session: null },
    });
    expect(await screen.findByText(/Your e-mail is confirmed/)).toBeVisible();
    expect(calls).toEqual([
      { key: 'POST /auth/verification', body: { token: 'abc-123' } },
      { key: 'POST /auth/verify-email', body: { token: 'abc-123' } },
    ]);
    expect(screen.queryByLabelText('Password')).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', '/login');
    expect(store.getState().session.status).not.toBe('authenticated');
  });

  it('says so when the link no longer works, and where to get another', async () => {
    const { calls } = open('/verify-email?token=old', {
      'POST /auth/verification': refuse(400, 'invalid_verification_token'),
    });
    expect(await screen.findByText(/invalid, already used or expired/)).toBeVisible();
    expect(screen.getByRole('link', { name: 'Register again' })).toHaveAttribute('href', '/register');
    expect(screen.getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', '/login');
    expect(calls).toHaveLength(1);
  });

  it('does not call the server without a token', () => {
    const { calls } = open('/verify-email', {});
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

  it('is one button for a student, and changes the role', async () => {
    serve({ 'POST /users/me/teacher': ACCOUNTS.teacher });
    const { store, user } = open('student');
    expect(screen.getByText('Your role: Student')).toBeVisible();

    await user.click(screen.getByRole('button', { name: 'Become a teacher' }));
    expect(await screen.findByText('Your role: Teacher')).toBeVisible();
    expect(selectRole(store.getState())).toBe('teacher');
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
    handle: 'x-account',
    role: 'student',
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
    role: 'admin',
    permissions: ['help.edit'],
    emailVerified: false,
  });
  const root = row({
    id: 'root',
    email: 'root@example.com',
    displayName: 'Root',
    role: 'root',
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

  it('shows every account with its one role and its state', async () => {
    open();
    const annaCard = await card('Anna');
    expect(annaCard.getAllByRole('radio').map((radio) => (radio as HTMLInputElement).checked)).toEqual([true, false, false]);
    expect(annaCard.getByRole('radio', { name: 'Student' })).toBeChecked();
    const borisCard = await card('Boris');
    expect(borisCard.getByRole('radio', { name: 'Administrator' })).toBeChecked();
    expect(borisCard.getByRole('radio', { name: 'Student' })).not.toBeChecked();
    expect(borisCard.getByText('e-mail not confirmed')).toBeVisible();
  });

  it('sends the one new role when another is chosen', async () => {
    const { calls, user } = open({ 'PUT /access/users/anna/role': { ...anna, role: 'admin' } });
    await user.click((await card('Anna')).getByRole('radio', { name: 'Administrator' }));
    await waitFor(() =>
      expect(calls).toContainEqual({ key: 'PUT /access/users/anna/role', body: { role: 'admin' } }),
    );
  });

  it('shows a change at once, before the server has answered', async () => {
    const { user } = open({ 'PUT /access/users/anna/role': () => new Promise(() => undefined) });
    const annaCard = await card('Anna');
    await user.click(annaCard.getByRole('radio', { name: 'Administrator' }));
    await waitFor(() => expect(annaCard.getByRole('radio', { name: 'Administrator' })).toBeChecked());
    // The role it had is no longer its role: there is one.
    expect(annaCard.getByRole('radio', { name: 'Student' })).not.toBeChecked();
    // Becoming an admin brings the permissions into view, none of them granted.
    expect(annaCard.getByRole('checkbox', { name: 'Edit the documentation' })).not.toBeChecked();
  });

  it('takes the permissions out of sight with the admin role', async () => {
    const { user } = open({ 'PUT /access/users/boris/role': () => new Promise(() => undefined) });
    const borisCard = await card('Boris');
    expect(borisCard.getByRole('checkbox', { name: 'Edit the documentation' })).toBeChecked();
    await user.click(borisCard.getByRole('radio', { name: 'Teacher' }));
    await waitFor(() => expect(borisCard.queryByRole('checkbox')).not.toBeInTheDocument());
  });

  it('offers the roles an account can be given, and root is not one of them', async () => {
    open();
    const annaCard = await card('Anna');
    expect(annaCard.getAllByRole('radio').map((radio) => radio.parentElement?.textContent)).toEqual(['Student', 'Teacher', 'Administrator']);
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
    expect(rootCard.queryByRole('radio')).not.toBeInTheDocument();
  });

  it('searches and filters on the server', async () => {
    const { calls, user } = open();
    await card('Anna');
    await user.type(screen.getByLabelText('Name or e-mail'), 'bo');
    await user.selectOptions(screen.getByLabelText('Role'), 'admin');
    await waitFor(() => expect(calls.at(-1)!.key).toBe('GET /access/users?q=bo&role=admin'));
  });

  it('reports a refusal', async () => {
    const { user } = open({ 'PUT /access/users/anna/role': refuse(403, 'root_required') });
    await user.click((await card('Anna')).getByRole('radio', { name: 'Teacher' }));
    expect(await screen.findByText('Only the root account can do this.')).toBeVisible();
    // The change was shown at once and is taken back.
    expect((await card('Anna')).getByRole('radio', { name: 'Teacher' })).not.toBeChecked();
    expect((await card('Anna')).getByRole('radio', { name: 'Student' })).toBeChecked();
  });
});
