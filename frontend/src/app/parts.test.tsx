/** The installation on hosts of its own: which pages each host has, and the ways between them. */
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Provider } from 'react-redux';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { afterSignIn, signInUrl } from '@/features/auth/destination';
import { mayHaveSession, rememberSession } from '@/shared/api/sessionHint';
import { sessionEnded } from '@/shared/api/sessionSlice';
import type { Role } from '@/shared/api/types';
import { homeUrl, type RoleName } from '@/shared/lib/roles';
import { browser, isHere, isOwnUrl, loadSite, partHere, setSite, urlOf, type Part } from '@/shared/lib/site';
import { serve } from '@/test/server';
import { signedIn } from '@/test/session';

import { activeSection, hrefOf, sectionsFor } from './navigation';
import { routesFor } from './router';
import { createStore } from './store';

/** jsdom's page is at http://localhost:3000: these put one part of the site there. */
const HOSTS = { home: 'https://example.com', app: 'https://app.example.com', admin: 'https://admin.example.com', dev: 'https://dev.example.com' };
const HERE = globalThis.location.origin;
const at = (part: Part) => setSite({ subdomains: true, ...HOSTS, [part]: HERE });

let left: string[];
beforeEach(() => {
  left = [];
  vi.spyOn(browser, 'leave').mockImplementation((url) => void left.push(url));
});
afterEach(() => {
  setSite(null);
  vi.restoreAllMocks();
  vi.unstubAllGlobals();
});

describe('where the parts are', () => {
  it('is one address unless the server says otherwise', async () => {
    expect(partHere()).toBeNull();
    for (const part of ['home', 'app', 'admin', 'dev'] as const) {
      expect(isHere(part)).toBe(true);
      expect(urlOf(part, '/studio')).toBe('/studio');
    }
    serve({ 'GET /site': { subdomains: true, ...HOSTS, admin: HERE } });
    await loadSite();
    expect(partHere()).toBe('admin');
  });

  it('goes on as one address when the server cannot be asked', async () => {
    at('app');
    vi.stubGlobal('fetch', vi.fn(() => Promise.reject(new Error('offline'))));
    await loadSite();
    expect(partHere()).toBeNull();
  });

  it('links within a part by path, and to another part by its whole address', () => {
    at('app');
    expect(partHere()).toBe('app');
    expect(urlOf('app', '/studio')).toBe('/studio');
    expect(urlOf('admin', '/moderation')).toBe('https://admin.example.com/moderation');
    expect(urlOf('home')).toBe('https://example.com/');
    expect(isHere('admin')).toBe(false);
  });

  it('knows its own addresses from anybody else\'s', () => {
    at('home');
    expect(isOwnUrl('/studio')).toBe(true);
    expect(isOwnUrl('https://app.example.com/anna/solfeggio')).toBe(true);
    expect(isOwnUrl('https://example.com.evil.test/login')).toBe(false);
    expect(isOwnUrl('https://evil.test/?https://app.example.com')).toBe(false);
    expect(isOwnUrl('//evil.test/path')).toBe(false);
    expect(isOwnUrl('javascript:alert(1)')).toBe(false);
  });
});

describe('knowing that there may be a session', () => {
  afterEach(() => {
    rememberSession(null);
    document.cookie = 'easymusic_signed_in=; Max-Age=0; Path=/';
  });

  it('is remembered for this address alone when one address holds everything', () => {
    rememberSession('account');
    expect(mayHaveSession()).toBe(true);
    // A cookie of this address, which the static pages beside the application read
    // (site/session.ts); src/shared/api/sessionHint.test.ts shows it names no domain.
    expect(document.cookie).toContain('easymusic_signed_in=1');
    rememberSession(null);
    expect(document.cookie).not.toContain('easymusic_signed_in');
    expect(mayHaveSession()).toBe(false);
  });

  it('is known at every host when the parts have hosts: the sign-in was at another', () => {
    // The test page is at "localhost", so that is the domain here.
    setSite({ subdomains: true, ...HOSTS, home: HERE });
    rememberSession('account');
    // As a page of another host finds it: nothing of its own, and the cookie of the domain.
    localStorage.clear();
    expect(document.cookie).toContain('easymusic_signed_in=1');
    expect(mayHaveSession()).toBe(true);

    // Signed out, at whichever host: no host tries any more.
    rememberSession(null);
    expect(document.cookie).not.toContain('easymusic_signed_in');
    expect(mayHaveSession()).toBe(false);
  });

  it('says whose it is: a guest is kept too, but is not greeted as signed in', () => {
    setSite({ subdomains: true, ...HOSTS, home: HERE });
    rememberSession('guest');
    localStorage.clear();
    // The static pages of the front offer "continue" for `1` only.
    expect(document.cookie).toContain('easymusic_signed_in=guest');
    expect(document.cookie).not.toContain('easymusic_signed_in=1');
    expect(mayHaveSession()).toBe(true);
  });
});

describe('where each role works', () => {
  it('is a path at one address', () => {
    expect((['student', 'teacher', 'admin', 'developer', 'root'] as const).map(homeUrl)).toEqual([
      '/',
      '/studio',
      '/moderation',
      '/portal',
      '/access',
    ]);
    expect(homeUrl(undefined)).toBe('/');
  });

  it('is a host of its own when the parts have them', () => {
    at('home');
    expect(homeUrl('student')).toBe('https://app.example.com/');
    // The studio is part of learning: a teacher works where students learn.
    expect(homeUrl('teacher')).toBe('https://app.example.com/studio');
    expect(homeUrl('admin')).toBe('https://admin.example.com/moderation');
    expect(homeUrl('root')).toBe('https://admin.example.com/access');
    expect(homeUrl('developer')).toBe('https://dev.example.com/portal');
  });

  it('is where an account goes after signing in, unless it was on its way somewhere of ours', () => {
    at('home');
    expect(afterSignIn('teacher')).toBe('https://app.example.com/studio');
    expect(afterSignIn('student', 'https://app.example.com/anna/solfeggio')).toBe('https://app.example.com/anna/solfeggio');
    // A link through the sign-in form to somewhere else is not followed.
    expect(afterSignIn('student', 'https://evil.test/')).toBe('https://app.example.com/');
  });

  it('has one way in, at the front, which is told where to come back to', () => {
    expect(signInUrl({ pathname: '/history', search: '' })).toBe('/login');
    at('app');
    expect(signInUrl({ pathname: '/anna/solfeggio', search: '?lang=ru' })).toBe(
      `https://example.com/login?next=${encodeURIComponent(`${HERE}/anna/solfeggio?lang=ru`)}`,
    );
  });
});

describe('the sections across hosts', () => {
  const links = (role: RoleName) => Object.fromEntries(sectionsFor(role).map((section) => [section.id, hrefOf(section)]));

  it('lead to another host when their pages are there', () => {
    at('admin');
    expect(links('root')).toEqual({
      access: '/access',
      moderation: '/moderation',
      feedback: '/feedback/inbox',
      hub: 'https://app.example.com/',
      help: 'https://app.example.com/help',
      seo: '/seo',
      // Root goes into the tools with the account it has.
      tools: 'https://dev.example.com/portal',
    });
    at('app');
    expect(links('teacher').studio).toBe('/studio');
  });

  it('are current only on their own host', () => {
    at('admin');
    expect(activeSection(sectionsFor('admin'), '/moderation')).toBe('moderation');
    // An address of two words is a course at `app.`, and nothing here.
    expect(activeSection(sectionsFor('admin'), '/anna/solfeggio')).toBe('');
    at('app');
    expect(activeSection(sectionsFor('admin'), '/anna/solfeggio')).toBe('hub');
  });
});

describe('the pages of each host', () => {
  function open(part: Part | null, path: string, role: Role | null) {
    serve({
      'GET /catalog': { items: [], nextCursor: null },
      'GET /catalog/shared': [],
      'GET /access/users': { items: [], nextCursor: null },
      'POST /auth/dev-session': null,
    });
    const store = role ? signedIn(role) : createStore(undefined);
    if (!role) store.dispatch(sessionEnded());
    const router = createMemoryRouter(routesFor(part), { initialEntries: [path] });
    render(
      <Provider store={store}>
        <RouterProvider router={router} />
      </Provider>,
    );
    return { router, user: userEvent.setup() };
  }

  it('the front page is not one of the application: served there anyway, it points the way on', async () => {
    // The gateway serves the static site at the front (frontend/site). This application
    // shows its page only where it was loaded at `/` itself, so as not to reload for ever.
    at('home');
    open('home', '/', null);
    const main = within(await screen.findByRole('main'));
    expect(await main.findByRole('link', { name: 'Hub' })).toHaveAttribute('href', 'https://app.example.com/');
    expect(main.getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', '/login');
    expect(left).toEqual([]);
  });

  it('the application shows a visitor what is public, without asking to sign in', async () => {
    at('app');
    open('app', '/', null);
    expect(await screen.findByRole('heading', { level: 1, name: 'Hub' })).toBeVisible();
    expect(left).toEqual([]);
  });

  it('a guest is sent to sign in from a page that needs an account: that is what keeps its work', async () => {
    at('app');
    open('app', '/history', 'guest');
    await waitFor(() =>
      expect(left).toEqual([`https://example.com/login?next=${encodeURIComponent(`${HERE}/history`)}`]),
    );
  });

  it('a guest may still sign in and register', async () => {
    at('home');
    const { router } = open('home', '/register', 'guest');
    expect(await screen.findByRole('heading', { level: 1 })).toBeVisible();
    expect(router.state.location.pathname).toBe('/register');
    expect(left).toEqual([]);
  });

  it('an address of the application is not a page of the front', async () => {
    at('home');
    open('home', '/moderation', 'root');
    expect(await screen.findByText('Page not found')).toBeVisible();
  });

  it('a signed-in account at the sign-in form is sent on to its host', async () => {
    at('home');
    open('home', '/login', 'admin');
    await waitFor(() => expect(left).toEqual(['https://admin.example.com/moderation']));
  });

  it('a page of the application sends a visitor to the one sign-in form, to come back after', async () => {
    at('app');
    open('app', '/history', null);
    await waitFor(() =>
      expect(left).toEqual([`https://example.com/login?next=${encodeURIComponent(`${HERE}/history`)}`]),
    );
  });

  it('the application has no sign-in form of its own: old links to it lead to the front', async () => {
    at('app');
    open('app', '/verify-email?token=abc', null);
    await waitFor(() => expect(left).toEqual(['https://example.com/verify-email?token=abc']));
  });

  it('the application has the hub and no moderation', async () => {
    at('app');
    open('app', '/', 'student');
    expect(await screen.findByRole('heading', { level: 1, name: 'Hub' })).toBeVisible();
  });

  it('a page of the application that is not the role\'s leads to the role\'s host', async () => {
    at('app');
    open('app', '/studio', 'admin');
    await waitFor(() => expect(left).toEqual(['https://admin.example.com/moderation']));
  });

  it('the application is not for a developer: its pages lead them to the tools', async () => {
    at('app');
    open('app', '/', 'developer');
    await waitFor(() => expect(left).toEqual(['https://dev.example.com/portal']));
    expect(screen.queryByRole('heading', { level: 1, name: 'Hub' })).not.toBeInTheDocument();
  });

  it('at one address a developer is kept out of the product the same way', async () => {
    const { router } = open(null, '/', 'developer');
    await waitFor(() => expect(router.state.location.pathname).toBe('/portal'));
  });

  it('the host of the admins starts where the role does, and has no hub', async () => {
    at('admin');
    const { router } = open('admin', '/', 'root');
    await waitFor(() => expect(router.state.location.pathname).toBe('/access'));
    expect(await screen.findByRole('heading', { level: 1, name: 'Access' })).toBeVisible();
    expect(left).toEqual([]);
  });

  it('the host of the admins sends a student to learning', async () => {
    at('admin');
    open('admin', '/', 'student');
    await waitFor(() => expect(left).toEqual(['https://app.example.com/']));
  });

  it('the host of the developers opens the tools for a developer and for root', async () => {
    at('dev');
    const { router } = open('dev', '/', 'developer');
    await waitFor(() => expect(router.state.location.pathname).toBe('/portal'));
    expect(await screen.findByRole('link', { name: /Grafana/ })).toHaveAttribute('href', '/grafana/');
    expect(screen.getByRole('link', { name: /Storybook/ })).toHaveAttribute('href', '/storybook/');
    expect(screen.getByRole('link', { name: /Documentation/ })).toHaveAttribute('href', '/docs/');
  });

  it('the host of the developers is nobody else\'s', async () => {
    at('dev');
    open('dev', '/portal', 'teacher');
    await waitFor(() => expect(left).toEqual(['https://app.example.com/studio']));
    expect(screen.queryByRole('link', { name: /Grafana/ })).not.toBeInTheDocument();
  });

  it('one address has every page, and the tools that the application itself serves', async () => {
    open(null, '/portal', 'developer');
    expect(await screen.findByText(/This installation is at one address/)).toBeVisible();
    expect(screen.getByRole('link', { name: /API reference/ })).toHaveAttribute('href', '/api/docs');
    expect(screen.queryByRole('link', { name: /Grafana/ })).not.toBeInTheDocument();
  });
});
