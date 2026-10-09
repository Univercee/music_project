/** Who becomes an admin, who gets to see the content editor, and what an admin may do in a lesson. */
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Provider } from 'react-redux';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { AuthForm } from '@/features/auth/AuthForm';
import { RequireAdmin } from '@/features/auth/RequireAuth';
import { LessonPlayer } from '@/features/lesson-player/LessonPlayer';
import { AudioProvider } from '@/music/audio/AudioProvider';
import { api } from '@/shared/api/endpoints';
import { selectIsAdmin, sessionStarted } from '@/shared/api/sessionSlice';
import type { LessonOut, UserOut } from '@/shared/api/types';

import { AppShell } from './AppShell';
import { createStore } from './store';

const account = (role: UserOut['role']): UserOut => ({
  id: 'u',
  email: 'a@b.c',
  displayName: 'A',
  locale: 'en',
  role,
  settings: {},
});

function signedIn(role: UserOut['role']) {
  const store = createStore(undefined);
  store.dispatch(sessionStarted({ accessToken: 't', expiresIn: 900, user: account(role) }));
  return store;
}

function renderApp(role: UserOut['role'], path: string) {
  const store = signedIn(role);
  const router = createMemoryRouter(
    [
      {
        element: <AppShell />,
        children: [
          { path: '/', element: <p>The course</p> },
          {
            element: <RequireAdmin />,
            children: [{ path: '/admin', element: <p>The editor</p>, handle: { wide: true } }],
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

describe('the content editor', () => {
  it('is offered to admins', async () => {
    const { store, user } = renderApp('admin', '/');
    expect(selectIsAdmin(store.getState())).toBe(true);
    await user.click(screen.getByRole('link', { name: 'Editor' }));
    expect(screen.getByText('The editor')).toBeVisible();
    // The editor asks for a wider page than the rest of the app.
    expect(screen.getByRole('main')).toHaveClass('max-w-7xl');
  });

  it('is neither offered to nor reachable by other accounts', () => {
    const { store } = renderApp('user', '/admin');
    expect(selectIsAdmin(store.getState())).toBe(false);
    expect(screen.queryByRole('link', { name: 'Editor' })).not.toBeInTheDocument();
    expect(screen.getByText('The course')).toBeVisible();
    expect(screen.queryByText('The editor')).not.toBeInTheDocument();
    expect(screen.getByRole('main')).toHaveClass('max-w-4xl');
  });

  it('is unknown to a visitor who is not signed in', () => {
    expect(selectIsAdmin(createStore(undefined).getState())).toBe(false);
  });
});

describe('moving through a lesson', () => {
  const lesson: LessonOut = {
    id: 'l1',
    topicId: 't1',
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
      <Provider store={signedIn(unrestricted ? 'admin' : 'user')}>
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
  afterEach(() => vi.unstubAllGlobals());

  it('makes a learner finish the practice before going on', () => {
    open(false);
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Practice first');
    expect(screen.getByRole('button', { name: 'Next' })).toBeDisabled();
    expect(screen.getByText('Answer every exercise to continue.')).toBeVisible();
  });

  it('lets an admin walk through freely', async () => {
    const user = open(true);
    const next = screen.getByRole('button', { name: 'Next' });
    expect(next).toBeEnabled();
    expect(screen.queryByText('Answer every exercise to continue.')).not.toBeInTheDocument();
    await user.click(next);
    expect(screen.getByRole('heading', { level: 1 })).toHaveTextContent('Then theory');
    expect(screen.getByRole('link', { name: 'Take the lesson test' })).toBeVisible();
  });
});

describe('requests for content', () => {
  afterEach(() => vi.unstubAllGlobals());

  /** What a course request of this account says about caching. */
  async function cacheControl(role: UserOut['role']): Promise<string | null> {
    const fetched = vi.fn((_request: Request) => Promise.resolve(Response.json({ topics: [] })));
    vi.stubGlobal('fetch', fetched);
    await signedIn(role).dispatch(api.endpoints.getCourse.initiate('en'));
    return fetched.mock.lastCall![0].headers.get('Cache-Control');
  }

  it('ask for the latest version when an admin makes them', async () => {
    // A replica that has not noticed an edit yet then looks for it before answering.
    expect(await cacheControl('admin')).toBe('no-cache');
  });

  it('leave it to the server for everyone else', async () => {
    expect(await cacheControl('user')).toBeNull();
  });
});

describe('the registration page', () => {
  afterEach(() => vi.unstubAllGlobals());

  function open(mode: 'login' | 'register', hasAccounts: boolean) {
    const fetched = vi.fn((_request: Request) => Promise.resolve(Response.json({ hasAccounts })));
    vi.stubGlobal('fetch', fetched);
    const store = createStore(undefined);
    const router = createMemoryRouter([{ path: '/', element: <AuthForm mode={mode} /> }]);
    render(
      <Provider store={store}>
        <RouterProvider router={router} />
      </Provider>,
    );
    return { fetched, answer: () => api.endpoints.getSetup.select()(store.getState()).data };
  }

  it('tells whoever registers first that the account will be the admin', async () => {
    open('register', false);
    expect(await screen.findByText(/so it will be the administrator/)).toBeVisible();
  });

  it('says nothing of the kind once the installation has accounts', async () => {
    const { answer } = open('register', true);
    await waitFor(() => expect(answer()).toEqual({ hasAccounts: true }));
    expect(screen.queryByText(/administrator/)).not.toBeInTheDocument();
  });

  it('does not ask on the sign-in page', () => {
    const { fetched } = open('login', false);
    expect(screen.getByRole('heading', { level: 1, name: 'Sign in' })).toBeVisible();
    expect(fetched).not.toHaveBeenCalled();
  });
});
