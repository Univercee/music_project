/**
 * The account's own safety: the second factor at sign-in and in the settings, a
 * forgotten password chosen anew, and the managers who must set a factor up first.
 */
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Provider } from 'react-redux';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { AuthForm } from '@/features/auth/AuthForm';
import { RequireAuth } from '@/features/auth/RequireAuth';
import { Security } from '@/features/settings/Security';
import { ForgotPasswordPage, ResetPasswordPage } from '@/pages/AuthPages';
import { toolsFor } from '@/pages/PortalPage';
import { sessionStarted } from '@/shared/api/sessionSlice';
import type { Permission, Role, UserOut } from '@/shared/api/types';
import { refuse, serve } from '@/test/server';

import { sectionsFor } from './navigation';
import { createStore } from './store';

afterEach(() => vi.unstubAllGlobals());

const account = (role: Role, overrides: Partial<UserOut> = {}): UserOut => ({
  id: 'u',
  email: 'anna@example.com',
  displayName: 'Anna',
  handle: 'anna',
  locale: 'en',
  role,
  permissions: [],
  settings: {},
  secondFactor: false,
  secondFactorRequired: false,
  ...overrides,
});

function storeOf(user?: UserOut) {
  const store = createStore(undefined);
  if (user) store.dispatch(sessionStarted({ accessToken: 't', expiresIn: 900, user }));
  return store;
}

function at(path: string, routes: Parameters<typeof createMemoryRouter>[0], user?: UserOut) {
  const router = createMemoryRouter(routes, { initialEntries: [path] });
  render(
    <Provider store={storeOf(user)}>
      <RouterProvider router={router} />
    </Provider>,
  );
  return userEvent.setup();
}

describe('signing in with a second factor', () => {
  const routes = [
    { path: '/login', element: <AuthForm mode="login" /> },
    { path: '/', element: <p>The course</p> },
  ];

  it('asks for the code once the server says the account has one', async () => {
    let asked = 0;
    const calls = serve({
      'POST /auth/login': (body: unknown) => {
        asked += 1;
        return (body as { code: string | null }).code
          ? { accessToken: 't', expiresIn: 900, user: account('student') }
          : refuse(401, 'second_factor_required');
      },
    });
    const user = at('/login', routes);
    await user.type(screen.getByLabelText('E-mail'), 'anna@example.com');
    await user.type(screen.getByLabelText('Password'), 'long enough');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    const code = await screen.findByLabelText('Code from the app');
    await user.type(code, '123456');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByText('The course')).toBeVisible();
    expect(asked).toBe(2);
    expect(calls.at(-1)!.body).toEqual({ email: 'anna@example.com', password: 'long enough', code: '123456' });
  });

  it('says how long to wait after too many wrong passwords', async () => {
    serve({ 'POST /auth/login': refuse(429, 'too_many_attempts', { retry_after_seconds: 150 }) });
    const user = at('/login', routes);
    await user.type(screen.getByLabelText('E-mail'), 'anna@example.com');
    await user.type(screen.getByLabelText('Password'), 'long enough');
    await user.click(screen.getByRole('button', { name: 'Sign in' }));
    expect(await screen.findByText('Too many wrong attempts. Try again in 3 min.')).toBeVisible();
  });

  it('leads to choosing a new password', () => {
    serve({});
    at('/login', routes);
    expect(screen.getByRole('link', { name: 'Forgot the password?' })).toHaveAttribute('href', '/forgot-password');
  });
});

describe('a forgotten password', () => {
  it('is asked for by address, with the same answer whatever the address', async () => {
    const calls = serve({ 'POST /auth/password-reset': null });
    const user = at('/forgot-password', [{ path: '/forgot-password', element: <ForgotPasswordPage /> }]);
    await user.type(screen.getByLabelText('E-mail'), 'anna@example.com');
    await user.click(screen.getByRole('button', { name: 'Send the link' }));
    expect(await screen.findByText('If anna@example.com has an account, the link is in its mailbox.')).toBeVisible();
    expect(calls).toContainEqual({ key: 'POST /auth/password-reset', body: { email: 'anna@example.com' } });
  });

  it('is chosen anew on the page the mail leads to', async () => {
    const calls = serve({
      'POST /auth/password-reset/verification': {
        email: 'anna@example.com',
        displayName: 'Anna',
        passwordRequired: true,
        handle: null,
      },
      'POST /auth/password-reset/confirm': null,
    });
    const user = at('/reset-password?token=abcdefghijklmnop', [
      { path: '/reset-password', element: <ResetPasswordPage /> },
    ]);
    expect(await screen.findByText('For the account anna@example.com.')).toBeVisible();
    await user.type(screen.getByLabelText('New password'), 'a brand new one');
    await user.click(screen.getByRole('button', { name: 'Save the password' }));
    expect(await screen.findByText('The password is changed. Sign in with it.')).toBeVisible();
    expect(calls).toContainEqual({
      key: 'POST /auth/password-reset/confirm',
      body: { token: 'abcdefghijklmnop', password: 'a brand new one' },
    });
  });

  it('says so when the link does not work any more', async () => {
    serve({ 'POST /auth/password-reset/verification': refuse(400, 'invalid_verification_token') });
    at('/reset-password?token=abcdefghijklmnop', [{ path: '/reset-password', element: <ResetPasswordPage /> }]);
    expect(await screen.findByText('The link is invalid, used or expired.')).toBeVisible();
    expect(screen.getByRole('link', { name: 'Send a new one' })).toBeVisible();
  });
});

describe('the second factor in the settings', () => {
  function open(user: UserOut, routes: Record<string, unknown> = {}) {
    const calls = serve(routes);
    render(
      <Provider store={storeOf(user)}>
        <Security />
      </Provider>,
    );
    return { calls, user: userEvent.setup() };
  }

  it('is set up with a code of the new secret, and shows the recovery codes once', async () => {
    const codes = ['aaaa-bbbb', 'cccc-dddd'];
    const { calls, user } = open(account('admin', { secondFactorRequired: true }), {
      'POST /auth/second-factor/setup': { secret: 'JBSWY3DPEHPK3PXP', uri: 'otpauth://totp/x' },
      'POST /auth/second-factor/enable': { recoveryCodes: codes },
      'GET /users/me': account('admin', { secondFactor: true }),
    });
    expect(screen.getByText(/need a second factor/)).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Set it up' }));
    expect(await screen.findByText('JBSWY3DPEHPK3PXP')).toBeVisible();
    expect(screen.getByRole('link', { name: 'Open in the app on this device' })).toHaveAttribute(
      'href',
      'otpauth://totp/x',
    );
    await user.type(screen.getByLabelText('Code from the app'), '123456');
    await user.click(screen.getByRole('button', { name: 'Confirm and switch on' }));
    expect(await screen.findByText('The second factor is on.')).toBeVisible();
    for (const code of codes) expect(screen.getByText(code)).toBeVisible();
    expect(calls).toContainEqual({ key: 'POST /auth/second-factor/enable', body: { code: '123456' } });
  });

  it('changes the password knowing the current one', async () => {
    const { calls, user } = open(account('student'), {
      'POST /auth/password': { accessToken: 't2', expiresIn: 900, user: account('student') },
    });
    await user.type(screen.getByLabelText('Current password'), 'the old one');
    await user.type(screen.getByLabelText('New password'), 'the new one!');
    await user.click(screen.getByRole('button', { name: 'Change the password' }));
    expect(await screen.findByText('The password is changed.')).toBeVisible();
    expect(calls).toContainEqual({
      key: 'POST /auth/password',
      body: { currentPassword: 'the old one', newPassword: 'the new one!' },
    });
  });

  it('signs out everywhere after asking', async () => {
    const { calls, user } = open(account('student'), { 'POST /auth/logout-everywhere': null });
    await user.click(screen.getByRole('button', { name: 'Sign out everywhere' }));
    await user.click(
      within(await screen.findByRole('alertdialog', { name: 'Sign out on every device?' })).getByRole('button', {
        name: 'Sign out everywhere',
      }),
    );
    await waitFor(() => expect(calls.map((call) => call.key)).toContain('POST /auth/logout-everywhere'));
  });
});

describe('a manager without a second factor', () => {
  it('is taken to the settings from any other page', async () => {
    serve({});
    at(
      '/access',
      [
        {
          element: <RequireAuth />,
          children: [
            { path: '/access', element: <p>The accounts</p> },
            { path: '/settings', element: <p>The settings</p> },
          ],
        },
      ],
      account('root', { secondFactorRequired: true }),
    );
    expect(await screen.findByText('The settings')).toBeVisible();
  });
});

describe('what a permission adds to an interface', () => {
  const ids = (role: 'admin' | 'developer', permissions: Permission[]) =>
    sectionsFor(role, permissions).map((section) => section.id);

  it('gives the accounts to an admin or a developer only with accounts.manage', () => {
    expect(ids('admin', [])).not.toContain('access');
    expect(ids('admin', ['accounts.manage'])).toContain('access');
    expect(ids('developer', [])).toEqual(['tools']);
    expect(ids('developer', ['accounts.manage'])).toEqual(['tools', 'access']);
    // Root holds every permission without being given one.
    expect(sectionsFor('root', []).map((section) => section.id)).toContain('access');
  });

  it('shows the database to developers given it, and to root', () => {
    const ids = (user: UserOut) => toolsFor(true, user).map((tool) => tool.id);
    expect(ids(account('developer'))).not.toContain('database');
    expect(ids(account('developer', { permissions: ['tools.database'] }))).toContain('database');
    expect(ids(account('root'))).toContain('database');
    // At one address there is no gateway, and no database behind it.
    expect(toolsFor(false, account('root')).map((tool) => tool.id)).toEqual(['api']);
  });
});
