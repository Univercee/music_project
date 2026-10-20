/** What each kind of account is offered, how an account is created, and what root manages. */
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Provider } from 'react-redux';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { AccountsPanel } from '@/features/access-control/AccountsPanel';
import { forgetConfirmation } from '@/features/access-control/confirmation';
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
import { refuse, serve } from '@/test/server';
import { choose } from '@/test/select';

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
  secondFactor: false,
  secondFactorRequired: false,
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
  const handles = (_body: unknown, url: URL) => {
    const handle = url.searchParams.get('handle');
    return handle === 'maestro'
      ? { handle, available: false, reason: 'taken' }
      : { handle, available: true, reason: null };
  };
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

describe('the role in the settings', () => {
  function open(who: Who) {
    const calls = serve({ 'GET /me/teachers': [] });
    renderWithMusic(
      <Provider store={signedIn(who)}>
        <SettingsPage />
      </Provider>,
    );
    return calls;
  }

  it('is said, and is not the account\'s to change', async () => {
    open('student');
    expect(screen.getByText('Your role: Student')).toBeVisible();
    expect(screen.queryByRole('button', { name: /teacher/i })).not.toBeInTheDocument();
    // A student has teachers of their own.
    expect(await screen.findByRole('region', { name: 'My teachers' })).toBeVisible();
  });

  it('gives a teacher no teachers of their own', () => {
    const calls = open('teacher');
    expect(screen.getByText('Your role: Teacher')).toBeVisible();
    expect(screen.queryByRole('region', { name: 'My teachers' })).not.toBeInTheDocument();
    expect(calls.map((call) => call.key)).not.toContain('GET /me/teachers');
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
    secondFactor: false,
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
  const confirmed = { token: 'confirmed-token', expiresIn: 300 };

  afterEach(() => forgetConfirmation());

  function open(routes: Record<string, unknown> = {}) {
    const calls = serve({
      'GET /access/users': { items: [anna, boris, root], nextCursor: null },
      'POST /auth/confirm': confirmed,
      ...routes,
    });
    render(
      <Provider store={signedIn('root')}>
        <AccountsPanel />
      </Provider>,
    );
    return { calls, user: userEvent.setup() };
  }

  const rowOf = async (name: string) =>
    within((await screen.findByRole('rowheader', { name: new RegExp(name) })).closest('tr')!);

  /** The dialog asks for the password before the change goes. */
  const confirmWith = async (user: ReturnType<typeof userEvent.setup>, password = 'my password') => {
    const dialog = within(await screen.findByRole('alertdialog', { name: 'Confirm it is you' }));
    await user.type(dialog.getByLabelText('Your password'), password);
    await user.click(dialog.getByRole('button', { name: 'Confirm' }));
  };

  it('lists every account in a table, with its role and its state', async () => {
    open();
    const table = within(await screen.findByRole('table', { name: 'Accounts' }));
    expect(table.getAllByRole('columnheader').map((header) => header.textContent)).toEqual([
      'Account',
      'Role',
      'State',
      'Permissions',
      'Actions',
    ]);
    expect(table.getAllByRole('rowheader')).toHaveLength(3);
    const annaRow = await rowOf('Anna');
    expect(annaRow.getByText('anna@example.com')).toBeVisible();
    expect(annaRow.getByText('active')).toBeVisible();
    const borisRow = await rowOf('Boris');
    expect(borisRow.getByText('e-mail not confirmed')).toBeVisible();
  });

  it('changes a role after the password is typed again, and only then', async () => {
    const { calls, user } = open({ 'PUT /access/users/anna/role': { ...anna, role: 'teacher' } });
    const annaRow = await rowOf('Anna');
    await choose(user, annaRow.getByLabelText('Role of Anna'), 'Teacher');
    expect(calls.some((call) => call.key.includes('/role'))).toBe(false);
    await confirmWith(user);
    await waitFor(() =>
      expect(calls).toContainEqual({
        key: 'PUT /access/users/anna/role',
        body: { role: 'teacher' },
        confirm: 'confirmed-token',
      }),
    );
    expect(calls).toContainEqual({ key: 'POST /auth/confirm', body: { password: 'my password', code: null } });
  });

  it('asks once for several changes in a row', async () => {
    const { calls, user } = open({
      'PUT /access/users/anna/role': anna,
      'POST /access/users/anna/disable': { ...anna, disabled: true },
    });
    const annaRow = await rowOf('Anna');
    await choose(user, annaRow.getByLabelText('Role of Anna'), 'Teacher');
    await confirmWith(user);
    await user.click(annaRow.getByRole('button', { name: 'Switch off' }));
    await waitFor(() =>
      expect(calls).toContainEqual({ key: 'POST /access/users/anna/disable', body: null, confirm: 'confirmed-token' }),
    );
    expect(calls.filter((call) => call.key === 'POST /auth/confirm')).toHaveLength(1);
  });

  it('says what is wrong with the password, and changes nothing', async () => {
    const { calls, user } = open({ 'POST /auth/confirm': refuse(403, 'wrong_password') });
    await user.click((await rowOf('Anna')).getByRole('button', { name: 'Switch off' }));
    await confirmWith(user, 'not it');
    expect(await screen.findByText('The password is wrong.')).toBeVisible();
    expect(calls.some((call) => call.key.includes('/disable'))).toBe(false);
  });

  it('shows the root account as it is, with nothing to change', async () => {
    open();
    const rootRow = await rowOf('Root');
    expect(rootRow.getByText(/this is the root account/)).toBeVisible();
    expect(rootRow.queryByRole('checkbox')).not.toBeInTheDocument();
    expect(rootRow.queryByRole('button')).not.toBeInTheDocument();
    expect(rootRow.queryByLabelText(/Role of/)).not.toBeInTheDocument();
  });

  it('offers the permissions each role can hold', async () => {
    const { calls, user } = open({ 'PUT /access/users/boris/permissions': boris });
    const annaRow = await rowOf('Anna');
    expect(annaRow.queryByRole('checkbox')).not.toBeInTheDocument();
    expect(annaRow.getByText('none: the role holds no permissions')).toBeVisible();

    const borisRow = await rowOf('Boris');
    expect(borisRow.getByRole('checkbox', { name: 'Edit the documentation' })).toBeChecked();
    expect(borisRow.getByRole('checkbox', { name: /Manage the accounts/ })).toBeEnabled();
    await user.click(borisRow.getByRole('checkbox', { name: 'Block and unblock users' }));
    await confirmWith(user);
    await waitFor(() =>
      expect(calls).toContainEqual({
        key: 'PUT /access/users/boris/permissions',
        body: { permissions: ['help.edit', 'moderation.users.decide'] },
        confirm: 'confirmed-token',
      }),
    );
  });

  it('reports a refusal and takes the change back', async () => {
    const { user } = open({
      'PUT /access/users/boris/permissions': refuse(403, 'root_required'),
    });
    await user.click(
      (await rowOf('Boris')).getByRole('checkbox', { name: 'Block and unblock users' }),
    );
    await confirmWith(user);
    expect(await screen.findByText('Only the root account can do this.')).toBeVisible();
    expect(
      (await rowOf('Boris')).getByRole('checkbox', { name: 'Block and unblock users' }),
    ).not.toBeChecked();
  });

  it('asks before a new password and before removing, and removes admins and developers only', async () => {
    const { calls, user } = open({ 'DELETE /access/users/boris': null });
    expect((await rowOf('Anna')).queryByRole('button', { name: 'Remove' })).not.toBeInTheDocument();
    await user.click((await rowOf('Boris')).getByRole('button', { name: 'Remove' }));
    await user.click(
      within(await screen.findByRole('alertdialog', { name: 'Remove the account of Boris?' })).getByRole(
        'button',
        { name: 'Remove' },
      ),
    );
    await confirmWith(user);
    await waitFor(() =>
      expect(calls).toContainEqual({ key: 'DELETE /access/users/boris', body: null, confirm: 'confirmed-token' }),
    );
  });

  it('creates an account whose owner chooses the password from the mail', async () => {
    const { calls, user } = open({
      'POST /access/users': row({ id: 'new', email: 'new@example.com', role: 'admin' }),
    });
    await user.type(await screen.findByLabelText('E-mail'), 'new@example.com');
    await user.type(screen.getByLabelText('Name'), 'New');
    await user.click(screen.getByRole('button', { name: 'Create' }));
    await confirmWith(user);
    expect(await screen.findByText('Created; the mail went to new@example.com.')).toBeVisible();
    expect(calls).toContainEqual({
      key: 'POST /access/users',
      body: { email: 'new@example.com', displayName: 'New', role: 'admin', locale: 'en' },
      confirm: 'confirmed-token',
    });
  });

  it('says so when no account matches', async () => {
    open({ 'GET /access/users': { items: [], nextCursor: null } });
    expect(await screen.findByRole('cell', { name: 'No accounts match.' })).toBeVisible();
  });

  it('searches and filters on the server', async () => {
    const { calls, user } = open();
    await rowOf('Anna');
    await user.type(screen.getByLabelText('Name or e-mail'), 'bo');
    await choose(user, screen.getAllByLabelText('Role').at(-1)!, 'Administrator');
    await waitFor(() => expect(calls.at(-1)!.key).toBe('GET /access/users?q=bo&role=admin'));
  });
});
