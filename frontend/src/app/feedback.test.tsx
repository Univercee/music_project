/** Feedback: anybody writes to the team from the foot of a page; admins read the inbox. */
import { screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Provider } from 'react-redux';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { FeedbackInboxPage, FeedbackPage } from '@/pages/FeedbackPages';
import type { FeedbackItem, FeedbackPage as FeedbackPageOut } from '@/shared/api/types';
import { renderWithMusic } from '@/test/harness';
import { type Route, serve } from '@/test/server';
import { choose } from '@/test/select';
import { signedIn } from '@/test/session';

import { createStore } from './store';

const FROM = `${window.location.origin}/anna/solfeggio/intervals`;

function show(path: string, routes: Record<string, Route>, store = createStore(undefined)) {
  const calls = serve(routes);
  const router = createMemoryRouter(
    [
      { path: '/feedback', element: <FeedbackPage /> },
      { path: '/feedback/inbox', element: <FeedbackInboxPage /> },
    ],
    { initialEntries: [path] },
  );
  renderWithMusic(
    <Provider store={store}>
      <RouterProvider router={router} />
    </Provider>,
  );
  return { calls, user: userEvent.setup() };
}

const sent = { id: 'f1', createdAt: '2026-10-17T10:00:00Z' };

afterEach(() => vi.unstubAllGlobals());

describe('writing to the team', () => {
  it('sends what a visitor wrote, with the page they came from and an address to answer at', async () => {
    const { calls, user } = show(`/feedback?from=${encodeURIComponent(FROM)}`, { 'POST /feedback': sent });
    expect(await screen.findByText(new RegExp(`page you came from: ${FROM}`))).toBeVisible();
    await choose(user, screen.getByRole('combobox', { name: 'What it is about' }), 'An idea or a wish');
    const send = screen.getByRole('button', { name: 'Send' });
    expect(send).toBeDisabled(); // nothing written yet
    await user.type(screen.getByRole('textbox', { name: 'Message' }), '  More dictations, please.  ');
    await user.type(screen.getByRole('textbox', { name: /E-mail for an answer/ }), 'anna@example.com');
    await user.click(send);

    expect(await screen.findByText('Thank you! Your message has been sent.')).toBeVisible();
    expect(calls.find((call) => call.key === 'POST /feedback')?.body).toEqual({
      kind: 'idea',
      message: 'More dictations, please.',
      page: FROM,
      locale: 'en',
      contact: 'anna@example.com',
    });
    expect(screen.getByRole('link', { name: 'Back to the page' })).toHaveAttribute('href', FROM);
    await user.click(screen.getByRole('button', { name: 'Write another' }));
    expect(screen.getByRole('textbox', { name: 'Message' })).toHaveValue('');
  });

  it('asks an account for no address: it is answered at its own', async () => {
    const { calls, user } = show('/feedback', { 'POST /feedback': sent }, signedIn('student'));
    await user.type(await screen.findByRole('textbox', { name: 'Message' }), 'The piano is silent.');
    expect(screen.queryByRole('textbox', { name: /E-mail for an answer/ })).not.toBeInTheDocument();
    await user.click(screen.getByRole('button', { name: 'Send' }));
    await screen.findByText('Thank you! Your message has been sent.');
    expect(calls.at(-1)?.body).toMatchObject({ kind: 'bug', page: '' });
    expect(calls.at(-1)?.body).not.toHaveProperty('contact');
  });

  it('takes no page from elsewhere as the one to go back to', async () => {
    show(`/feedback?from=${encodeURIComponent('https://evil.example/phish')}`, {});
    await screen.findByRole('textbox', { name: 'Message' });
    expect(screen.queryByText(/page you came from/)).not.toBeInTheDocument();
    expect(screen.queryByRole('link', { name: 'Back to the page' })).not.toBeInTheDocument();
  });
});

const item = (patch: Partial<FeedbackItem>): FeedbackItem => ({
  id: 'f1',
  createdAt: '2026-10-17T10:00:00Z',
  kind: 'bug',
  message: 'The piano is silent.',
  page: FROM,
  contact: '',
  locale: 'en',
  author: { id: 'u1', displayName: 'Anna', email: 'anna@example.com' },
  role: 'student',
  notified: true,
  handledAt: null,
  ...patch,
});

describe('the inbox', () => {
  it('lists the messages with who wrote them, and marks one handled', async () => {
    const page: FeedbackPageOut = {
      items: [
        item({}),
        item({ id: 'f2', kind: 'other', message: 'Hello', author: null, role: null, contact: 'v@example.com', notified: false, page: '' }),
      ],
      nextCursor: null,
      open: 2,
    };
    const { calls, user } = show(
      '/feedback/inbox',
      {
        'GET /feedback/inbox': page,
        'PATCH /feedback/inbox/f1': item({ handledAt: '2026-10-17T11:00:00Z' }),
      },
      signedIn('admin'),
    );
    const table = within(await screen.findByRole('table', { name: 'Messages' }));
    expect(screen.getByText('2 not handled')).toBeVisible();
    expect(table.getByText('Anna')).toBeVisible();
    expect(table.getByText(/anna@example.com · Student/)).toBeVisible();
    expect(table.getByText('a visitor')).toBeVisible();
    expect(table.getByText('answer at v@example.com')).toBeVisible();
    expect(table.getByText('Not copied to the chat')).toBeVisible();
    expect(table.getByRole('link', { name: FROM })).toHaveAttribute('href', FROM);

    await user.click(table.getAllByRole('button', { name: 'Mark handled' })[0]!);
    expect(calls.find((call) => call.key === 'PATCH /feedback/inbox/f1')?.body).toEqual({ handled: true });

    await user.click(screen.getByRole('tab', { name: 'Handled' }));
    expect(calls.at(-1)?.key).toBe('GET /feedback/inbox?state=handled');
  });
});
