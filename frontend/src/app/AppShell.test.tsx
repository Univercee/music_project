/** The frame: sections in the bar, the left-over ones in a menu, the account in a menu of its own. */
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import i18n from 'i18next';
import { Provider } from 'react-redux';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { sessionStarted } from '@/shared/api/sessionSlice';
import type { Role } from '@/shared/api/types';
import { APP_NAME } from '@/shared/lib/brand';
import { browser } from '@/shared/lib/site';

import { AppShell } from './AppShell';
import { createStore } from './store';

const width = (value: number) => {
  Object.defineProperty(window, 'innerWidth', { configurable: true, value });
  window.dispatchEvent(new Event('resize'));
};

function renderShell(role: Role | null, path = '/') {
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
          { path: '/:author/:course', element: <p>A course</p> },
        ],
      },
    ],
    { initialEntries: [path] },
  );
  const store = createStore(undefined);
  if (role) {
    const user = { id: 'u', email: 'anna@example.com', displayName: 'Anna', handle: 'anna', locale: 'en', role, permissions: [], settings: {}, secondFactor: false, secondFactorRequired: false };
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

afterEach(async () => {
  vi.unstubAllGlobals();
  width(1024);
  localStorage.clear();
  await i18n.changeLanguage('en');
});

describe('the bar', () => {
  it('lists the sections of the account and marks the one the page is in', async () => {
    width(1440);
    renderShell('teacher', '/anna/solfeggio');
    const nav = within(screen.getByRole('navigation', { name: 'Main navigation' }));
    expect(names(nav.getAllByRole('link'))).toEqual(['Studio', 'Students', 'Hub', 'History', 'Glossary', 'Help']);
    expect(nav.getByRole('link', { name: 'Hub' })).toHaveAttribute('aria-current', 'page');
    expect(nav.getByRole('link', { name: 'History' })).toHaveAttribute('href', '/history');

    await userEvent.click(nav.getByRole('link', { name: 'History' }));
    expect(await screen.findByText('The history')).toBeInTheDocument();
    expect(nav.getByRole('link', { name: 'History' })).toHaveAttribute('aria-current', 'page');
  });

  it('holds only sections: the language, the settings and the way out are the account\'s', () => {
    width(1440);
    renderShell('teacher');
    expect(screen.queryByRole('link', { name: 'Settings' })).not.toBeInTheDocument();
    expect(screen.queryByRole('combobox', { name: 'Language' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Sign out' })).not.toBeInTheDocument();
  });

  it('offers no "more" menu on a desktop, which shows every section', () => {
    width(1440);
    renderShell('teacher');
    expect(screen.queryByRole('button', { name: 'More' })).not.toBeInTheDocument();
  });
});

describe('the "more" menu', () => {
  it('holds exactly the sections the tablet\'s bar leaves out', async () => {
    width(1024);
    renderShell('teacher');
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
    renderShell('student');
    expect(screen.queryByRole('button', { name: 'More' })).not.toBeInTheDocument();
  });

  it('on a phone holds what the five tabs leave out', async () => {
    width(390);
    renderShell('teacher');
    await waitFor(() => expect(screen.getAllByRole('navigation', { name: 'Main navigation' })).toHaveLength(2));
    const tabs = within(screen.getAllByRole('navigation', { name: 'Main navigation' })[1]!);
    expect(names(tabs.getAllByRole('link'))).toEqual(['Studio', 'Students', 'Hub', 'History', 'Glossary']);

    await userEvent.click(screen.getByRole('button', { name: 'More' }));
    expect(names(within(screen.getByRole('dialog', { name: 'More' })).getAllByRole('link'))).toEqual(['Help']);
    await userEvent.click(tabs.getByRole('link', { name: 'History' }));
    expect(await screen.findByText('The history')).toBeInTheDocument();
  });
});

describe('the account menu', () => {
  it('says whose account it is, and holds its settings, the language and the way out', async () => {
    const fetch = renderShell('teacher');
    await userEvent.click(screen.getByRole('button', { name: 'Account' }));
    const dialog = screen.getByRole('dialog', { name: 'Account' });
    const menu = within(dialog);
    expect(dialog).toHaveTextContent('Anna');
    expect(dialog).toHaveTextContent('anna@example.com · Teacher');
    // No section of the bar is repeated here.
    expect(names(menu.getAllByRole('link'))).toEqual(['Settings']);
    expect(menu.getByRole('combobox', { name: 'Language' })).toHaveTextContent('English');

    await userEvent.click(menu.getByRole('button', { name: 'Sign out' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(fetch.mock.calls.some(([request]) => (request instanceof Request ? request.url : String(request)).includes('/auth/logout'))).toBe(true);
  });

  it('leads to the settings and closes', async () => {
    renderShell('student');
    await userEvent.click(screen.getByRole('button', { name: 'Account' }));
    await userEvent.click(within(screen.getByRole('dialog')).getByRole('link', { name: 'Settings' }));
    expect(await screen.findByText('The settings')).toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
  });

  it.each<[string, Role | null]>([
    ['a visitor', null],
    ['a guest', 'guest'],
  ])('is not there for %s: the bar holds what is public, the way in and the language', async (_, role) => {
    renderShell(role);
    const bar = within(screen.getByRole('banner'));
    expect(bar.queryByRole('button', { name: 'Account' })).not.toBeInTheDocument();
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    // What anybody may read: the courses, the terms, the help.
    const nav = within(screen.getByRole('navigation', { name: 'Main navigation' }));
    expect(nav.getAllByRole('link').map((link) => link.textContent)).toEqual(['Hub', 'Glossary', 'Help']);
    expect(bar.getByRole('link', { name: 'Sign in' })).toHaveAttribute('href', '/login');

    // The language is right there, on every device.
    const language = bar.getByRole('combobox', { name: 'Language' });
    await userEvent.click(language);
    await userEvent.click(screen.getByRole('option', { name: 'Русский' }));
    await waitFor(() => expect(i18n.language).toBe('ru'));
    // (These tests load English only, so the page itself does not change here.)
  });

  it('does not offer the way in on the pages that are it', () => {
    renderShell(null, '/login');
    expect(within(screen.getByRole('banner')).queryByRole('link', { name: 'Sign in' })).not.toBeInTheDocument();
  });

  it('keeps the language out of the bar once signed in: it is in the account menu', () => {
    renderShell('student');
    expect(within(screen.getByRole('banner')).queryByRole('combobox')).not.toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Account' })).toBeInTheDocument();
  });

  it('shows the name of the product in the bar', () => {
    renderShell('student');
    expect(within(screen.getByRole('banner')).getAllByText(APP_NAME).length).toBeGreaterThan(0);
    expect(APP_NAME).toBe('EasyMusic');
  });

  it('closes on Escape, on a press outside, and on its own button', async () => {
    renderShell('student');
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
    renderShell('student');
    await userEvent.click(screen.getByRole('button', { name: 'Account' }));
    await userEvent.click(screen.getByRole('combobox', { name: 'Language' }));
    expect(screen.getByRole('listbox')).toBeInTheDocument();
    await userEvent.keyboard('{Escape}');
    expect(screen.queryByRole('listbox')).not.toBeInTheDocument();
    expect(screen.getByRole('dialog', { name: 'Account' })).toBeInTheDocument();
  });

  it('gives way to the other menu: one is open at a time', async () => {
    width(1024);
    renderShell('teacher');
    await userEvent.click(screen.getByRole('button', { name: 'More' }));
    await userEvent.click(screen.getByRole('button', { name: 'Account' }));
    expect(screen.getAllByRole('dialog')).toHaveLength(1);
    expect(screen.getByRole('dialog', { name: 'Account' })).toBeInTheDocument();
  });
});

describe('the interface of each role', () => {
  it.each<[Role, string[]]>([
    ['student', ['Hub', 'History', 'Glossary', 'Help']],
    ['teacher', ['Studio', 'Students', 'Hub', 'History', 'Glossary', 'Help']],
    ['admin', ['Moderation', 'Feedback', 'Hub', 'Glossary', 'Help']],
    ['root', ['Access', 'Moderation', 'Feedback', 'Hub', 'Help', 'SEO', 'Tools']],
  ])('gives a %s its own sections and nobody else\'s', (role, sections) => {
    width(1440);
    renderShell(role);
    expect(names(within(screen.getByRole('navigation', { name: 'Main navigation' })).getAllByRole('link'))).toEqual(sections);
  });

  it.each<[Role, string]>([
    ['teacher', 'Teacher'],
    ['admin', 'Administrator'],
    ['root', 'Root'],
  ])('says in the bar that this is the interface of a %s', (role, label) => {
    width(1440);
    renderShell(role);
    expect(within(screen.getByRole('banner')).getByText(label)).toBeInTheDocument();
  });

  it('does not label the interface of a student, which is the one everybody knows', () => {
    width(1440);
    renderShell('student');
    expect(within(screen.getByRole('banner')).queryByText('Student')).not.toBeInTheDocument();
  });
});

describe('a phone', () => {
  it('gives a visitor the tabs of what is public', () => {
    width(390);
    renderShell(null);
    // The bar's links are in the page too (hidden on a phone): the tabs come after them.
    const tabs = within(screen.getAllByRole('navigation', { name: 'Main navigation' }).at(-1)!);
    expect(tabs.getAllByRole('link').map((link) => link.textContent)).toEqual(['Hub', 'Glossary', 'Help']);
  });
});

describe('the interface of those who work in tables', () => {
  const bar = () => within(screen.getByRole('banner'));
  const side = () => within(screen.getByRole('navigation', { name: 'Main navigation' }));

  it.each<[Role, string[]]>([
    ['admin', ['Moderation', 'Feedback', 'Hub', 'Glossary', 'Help']],
    ['root', ['Access', 'Moderation', 'Feedback', 'Hub', 'Help', 'SEO', 'Tools']],
  ])('lists the sections of %s down the side of the page, not in the bar', (role, sections) => {
    width(1440);
    renderShell(role, '/help');
    expect(names(side().getAllByRole('link'))).toEqual(sections);
    expect(side().getByRole('link', { name: 'Help' })).toHaveAttribute('aria-current', 'page');
    // The bar keeps the product, the role and the account, and no links of its own:
    // only the logo (and on a phone the section in its place), which leads to the front page.
    expect(bar().queryByRole('navigation')).not.toBeInTheDocument();
    expect(bar().getAllByRole('link').map((link) => link.getAttribute('href'))).toEqual(['/en/', '/en/']);
    expect(bar().getByRole('button', { name: 'Account' })).toBeInTheDocument();
    expect(screen.getByRole('complementary')).toContainElement(
      screen.getByRole('navigation', { name: 'Main navigation' }),
    );
  });

  it('takes the reader where a section is', async () => {
    width(1440);
    renderShell('admin', '/help');
    await userEvent.click(side().getByRole('link', { name: 'Hub' }));
    expect(await screen.findByText('The hub')).toBeInTheDocument();
    expect(side().getByRole('link', { name: 'Hub' })).toHaveAttribute('aria-current', 'page');
  });

  it('has room for every section on a tablet too: nothing is left for a menu', () => {
    width(800);
    renderShell('root');
    expect(side().getAllByRole('link')).toHaveLength(7);
    expect(screen.queryByRole('button', { name: 'More' })).not.toBeInTheDocument();
  });

  it('gives way to the tabs at the bottom on a phone', () => {
    width(390);
    renderShell('admin');
    expect(screen.queryByRole('complementary')).not.toBeInTheDocument();
    // As for everybody on a phone: the bar's own (unseen) links, and the tabs under the thumb.
    const tabs = within(screen.getAllByRole('navigation', { name: 'Main navigation' }).at(-1)!);
    expect(names(tabs.getAllByRole('link'))).toEqual(['Moderation', 'Feedback', 'Hub', 'Glossary', 'Help']);
  });

  it.each<Role>(['student', 'teacher'])('is not the interface of a %s', (role) => {
    width(1440);
    renderShell(role);
    expect(screen.queryByRole('complementary')).not.toBeInTheDocument();
    expect(bar().getByRole('navigation', { name: 'Main navigation' })).toBeInTheDocument();
  });
});

describe('the foot of the page', () => {
  const foot = () => within(screen.getByRole('contentinfo'));

  it.each<Role | null>([null, 'student', 'admin'])('is under every page, for %s too', (role) => {
    width(1440);
    renderShell(role, '/help');
    expect(foot().getByText(`© ${new Date().getFullYear()} ${APP_NAME}`)).toBeInTheDocument();
    const pages = within(foot().getByRole('navigation', { name: 'Footer' }));
    expect(names(pages.getAllByRole('link'))).toEqual(['Front page', 'Privacy']);
    expect(foot().getByRole('link', { name: 'Report a problem' })).toHaveAttribute('href', expect.stringMatching(/^\/feedback\?from=/));
  });

  it('leads to the front page, which is no page of the application', async () => {
    width(1440);
    const leave = vi.spyOn(browser, 'leave').mockImplementation(() => undefined);
    renderShell('student', '/history');
    // The logo and the link: the static page in the reader's language.
    expect(foot().getByRole('link', { name: `${APP_NAME}, the front page` })).toHaveAttribute('href', '/en/');
    await userEvent.click(foot().getByRole('link', { name: 'Front page' }));
    expect(leave).toHaveBeenCalledWith('/en/');
    leave.mockRestore();
  });

  it('keeps clear of the tabs on a phone', () => {
    width(390);
    renderShell('student');
    expect(screen.getByTestId('foot')).toContainElement(screen.getByRole('contentinfo'));
    expect(screen.getByTestId('foot').className).toMatch(/pb-24/);
  });
});
