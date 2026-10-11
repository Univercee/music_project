/** The frame: sections in the bar, the left-over ones in a menu, the account in a menu of its own. */
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Provider } from 'react-redux';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { sessionStarted } from '@/shared/api/sessionSlice';
import type { Role } from '@/shared/api/types';

import { AppShell } from './AppShell';
import { createStore } from './store';

const width = (value: number) => {
  Object.defineProperty(window, 'innerWidth', { configurable: true, value });
  window.dispatchEvent(new Event('resize'));
};

function renderShell(roles: Role[] | null, path = '/') {
  const fetch = vi.fn(async (_request: RequestInfo | URL) => Response.json({}));
  vi.stubGlobal('fetch', fetch);
  const router = createMemoryRouter(
    [
      {
        element: <AppShell />,
        children: [
          { path: '/', element: <p>The hub</p> },
          { path: '/history', element: <p>The history</p> },
          { path: '/help', element: <p>The help</p> },
          { path: '/settings', element: <p>The settings</p> },
          { path: '/login', element: <p>The sign-in form</p> },
          { path: '/courses/:id', element: <p>A course</p> },
        ],
      },
    ],
    { initialEntries: [path] },
  );
  const store = createStore(undefined);
  if (roles) {
    const user = { id: 'u', email: 'anna@example.com', displayName: 'Anna', locale: 'en', roles, permissions: [], settings: {} };
    store.dispatch(sessionStarted({ accessToken: 't', expiresIn: 900, user }));
  }
  render(
    <Provider store={store}>
      <RouterProvider router={router} />
    </Provider>,
  );
  return fetch;
}

const names = (links: HTMLElement[]) => links.map((link) => link.textContent);
const TEACHER: Role[] = ['student', 'teacher'];

afterEach(() => {
  vi.unstubAllGlobals();
  width(1024);
});

describe('the bar', () => {
  it('lists the sections of the account and marks the one the page is in', async () => {
    width(1440);
    renderShell(TEACHER, '/courses/c1');
    const nav = within(screen.getByRole('navigation', { name: 'Main navigation' }));
    expect(names(nav.getAllByRole('link'))).toEqual(['Hub', 'History', 'Studio', 'Students', 'Glossary', 'Help']);
    expect(nav.getByRole('link', { name: 'Hub' })).toHaveAttribute('aria-current', 'page');
    expect(nav.getByRole('link', { name: 'History' })).toHaveAttribute('href', '/history');

    await userEvent.click(nav.getByRole('link', { name: 'History' }));
    expect(await screen.findByText('The history')).toBeInTheDocument();
    expect(nav.getByRole('link', { name: 'History' })).toHaveAttribute('aria-current', 'page');
  });

  it('holds only sections: the language, the settings and the way out are the account\'s', () => {
    width(1440);
    renderShell(TEACHER);
    expect(screen.queryByRole('link', { name: 'Settings' })).not.toBeInTheDocument();
    expect(screen.queryByRole('combobox', { name: 'Language' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Sign out' })).not.toBeInTheDocument();
  });

  it('offers no "more" menu on a desktop, which shows every section', () => {
    width(1440);
    renderShell(['student', 'teacher', 'admin']);
    expect(screen.queryByRole('button', { name: 'More' })).not.toBeInTheDocument();
  });
});

describe('the "more" menu', () => {
  it('holds exactly the sections the tablet\'s bar leaves out', async () => {
    width(1024);
    renderShell(TEACHER);
    const button = screen.getByRole('button', { name: 'More' });
    expect(button).toHaveAttribute('aria-expanded', 'false');
    await userEvent.click(button);
    expect(button).toHaveAttribute('aria-expanded', 'true');
    const menu = within(screen.getByRole('dialog', { name: 'More' }));
    // The first four are in the bar; none of them is repeated here.
    expect(names(menu.getAllByRole('link'))).toEqual(['Glossary', 'Help']);
    expect(menu.queryByRole('combobox')).not.toBeInTheDocument();
    expect(menu.queryByRole('button', { name: 'Sign out' })).not.toBeInTheDocument();

    await userEvent.click(menu.getByRole('link', { name: 'Help' }));
    expect(await screen.findByText('The help')).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('is not offered when the device shows every section the account has', () => {
    width(1024);
    renderShell(['student']);
    expect(screen.queryByRole('button', { name: 'More' })).not.toBeInTheDocument();
  });

  it('on a phone holds what the five tabs leave out', async () => {
    width(390);
    renderShell(['student', 'teacher', 'admin']);
    await waitFor(() => expect(screen.getAllByRole('navigation', { name: 'Main navigation' })).toHaveLength(2));
    const tabs = within(screen.getAllByRole('navigation', { name: 'Main navigation' })[1]!);
    expect(names(tabs.getAllByRole('link'))).toEqual(['Hub', 'History', 'Studio', 'Students', 'Moderation']);

    await userEvent.click(screen.getByRole('button', { name: 'More' }));
    expect(names(within(screen.getByRole('dialog', { name: 'More' })).getAllByRole('link'))).toEqual(['Glossary', 'Help']);
    await userEvent.click(tabs.getByRole('link', { name: 'History' }));
    expect(await screen.findByText('The history')).toBeInTheDocument();
  });
});

describe('the account menu', () => {
  it('says whose account it is, and holds its settings, the language and the way out', async () => {
    const fetch = renderShell(TEACHER);
    await userEvent.click(screen.getByRole('button', { name: 'Account' }));
    const dialog = screen.getByRole('dialog', { name: 'Account' });
    const menu = within(dialog);
    expect(dialog).toHaveTextContent('Anna');
    expect(dialog).toHaveTextContent('anna@example.com');
    // No section of the bar is repeated here.
    expect(names(menu.getAllByRole('link'))).toEqual(['Settings']);
    expect(menu.getByRole('combobox', { name: 'Language' })).toHaveTextContent('English');

    await userEvent.click(menu.getByRole('button', { name: 'Sign out' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(fetch.mock.calls.some(([request]) => (request instanceof Request ? request.url : String(request)).includes('/auth/logout'))).toBe(true);
  });

  it('leads to the settings and closes', async () => {
    renderShell(['student']);
    await userEvent.click(screen.getByRole('button', { name: 'Account' }));
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('link', { name: 'Settings' }));
    expect(await screen.findByText('The settings')).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('offers a visitor the language and the way in, and nothing else', async () => {
    renderShell(null);
    expect(screen.queryByRole('navigation')).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Account' }));
    const menu = within(screen.getByRole('dialog', { name: 'Account' }));
    expect(names(menu.getAllByRole('link'))).toEqual(['Sign in']);
    expect(menu.getByRole('combobox', { name: 'Language' })).toBeInTheDocument();
    expect(menu.queryByRole('button', { name: 'Sign out' })).not.toBeInTheDocument();
    await userEvent.click(menu.getByRole('link', { name: 'Sign in' }));
    expect(await screen.findByText('The sign-in form')).toBeInTheDocument();
  });

  it('closes on Escape, on a press outside, and on its own button', async () => {
    renderShell(['student']);
    const button = screen.getByRole('button', { name: 'Account' });
    await userEvent.click(button);
    await userEvent.keyboard('{Escape}');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    await userEvent.click(button);
    await userEvent.click(screen.getByText('The hub'));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    await userEvent.click(button);
    expect(screen.getByRole('dialog')).toBeInTheDocument();
    await userEvent.click(button);
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it('stays open while the list of languages is closed with Escape', async () => {
    renderShell(['student']);
    await userEvent.click(screen.getByRole('button', { name: 'Account' }));
    await userEvent.click(screen.getByRole('combobox', { name: 'Language' }));
    expect(screen.getByRole('listbox')).toBeInTheDocument();
    await userEvent.keyboard('{Escape}');
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument();
    expect(screen.getByRole('dialog', { name: 'Account' })).toBeInTheDocument();
  });

  it('gives way to the other menu: one is open at a time', async () => {
    width(1024);
    renderShell(TEACHER);
    await userEvent.click(screen.getByRole('button', { name: 'More' }));
    await userEvent.click(screen.getByRole('button', { name: 'Account' }));
    expect(screen.getAllByRole('dialog')).toHaveLength(1);
    expect(screen.getByRole('dialog', { name: 'Account' })).toBeInTheDocument();
  });
});

describe('a phone', () => {
  it('has no tab bar for a visitor', () => {
    width(390);
    renderShell(null);
    expect(screen.queryAllByRole('navigation')).toHaveLength(0);
  });
});
