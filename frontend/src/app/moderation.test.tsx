/** Moderation in the app: who sees it, sending things over, and deciding with a permission. */
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Provider } from 'react-redux';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { RequireRole } from '@/features/auth/RequireAuth';
import { MODERATORS } from '@/shared/lib/roles';
import { ReportButton } from '@/features/moderation/ReportButton';
import { PublicationPanel } from '@/features/studio/PublicationPanel';
import { ModerationPage } from '@/pages/ModerationPage';
import { sessionStarted } from '@/shared/api/sessionSlice';
import type { ModeratedUser, ModerationCase, Permission, Role } from '@/shared/api/types';

import { AppShell } from './AppShell';
import { createStore } from './store';

function signedIn(role: Role, permissions: Permission[] = []) {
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
        permissions,
        settings: {},
      },
    }),
  );
  return store;
}

type Route = unknown | ((body: unknown, url: URL) => unknown);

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
      const answer =
        typeof route === 'function' ? (route as (b: unknown, u: URL) => unknown)(body, url) : route;
      return answer instanceof Response ? answer : Response.json(answer);
    }),
  );
  return calls;
}

const refuse = (status: number, code: string) =>
  Response.json({ error: { code, message: code } }, { status });

const aCase = (overrides: Partial<ModerationCase> = {}): ModerationCase => ({
  id: 'case-1',
  target: {
    kind: 'course',
    id: 'anna/c1',
    label: 'Harmony',
    owner: { id: 'a1', name: 'Anna' },
    email: null,
    blocked: false,
    exists: true,
  },
  reason: 'Copied material',
  status: 'open',
  submittedBy: { id: 'b1', name: 'Boris' },
  createdAt: '2026-01-02T10:00:00Z',
  decision: null,
  decidedBy: null,
  decidedAt: null,
  note: null,
  canDecide: true,
  ...overrides,
});

const aUser = (overrides: Partial<ModeratedUser> = {}): ModeratedUser => ({
  id: 'u1',
  displayName: 'Carl',
  email: 'carl@example.com',
  role: 'student',
  blocked: false,
  blockedReason: null,
  openCase: null,
  ...overrides,
});

afterEach(() => vi.unstubAllGlobals());

describe('the moderation page', () => {
  function renderApp(role: Role, path: string) {
    serve({});
    const router = createMemoryRouter(
      [
        {
          element: <AppShell />,
          children: [
            { path: '/', element: <p>The hub</p> },
            { path: '/studio', element: <p>The studio</p> },
            {
              element: <RequireRole roles={MODERATORS} />,
              children: [{ path: '/moderation', element: <p>The cases</p> }],
            },
          ],
        },
      ],
      { initialEntries: [path] },
    );
    render(
      <Provider store={signedIn(role)}>
        <RouterProvider router={router} />
      </Provider>,
    );
    return userEvent.setup();
  }

  it.each<[string, Role]>([
    ['an ordinary admin', 'admin'],
    ['root', 'root'],
  ])('is offered to %s', async (_, role) => {
    const user = renderApp(role, '/');
    await user.click(screen.getByRole('link', { name: 'Moderation' }));
    expect(screen.getByText('The cases')).toBeVisible();
  });

  it.each<[string, Role, string]>([
    ['a student', 'student', 'The hub'],
    ['a teacher', 'teacher', 'The studio'],
  ])('is not part of the app of %s, who is sent to where their own starts', (_, role, home) => {
    renderApp(role, '/moderation');
    expect(screen.queryByRole('link', { name: 'Moderation' })).not.toBeInTheDocument();
    expect(screen.queryByText('The cases')).not.toBeInTheDocument();
    expect(screen.getByText(home)).toBeVisible();
  });
});

describe('sending something to moderation', () => {
  function show(role: Role, routes: Record<string, Route> = {}) {
    const calls = serve(routes);
    render(
      <Provider store={signedIn(role)}>
        <ReportButton kind="course" id="anna/c1" />
      </Provider>,
    );
    return { calls, user: userEvent.setup() };
  }

  it('is not offered to those who are not admins', () => {
    show('teacher');
    expect(screen.queryByRole('button')).not.toBeInTheDocument();
  });

  it('asks for a reason and sends it', async () => {
    const { calls, user } = show('admin', { 'POST /moderation/cases': aCase() });
    await user.click(screen.getByRole('button', { name: 'Send to moderation' }));
    const send = screen.getByRole('button', { name: 'Send' });
    expect(send).toBeDisabled(); // a reason is required
    await user.type(screen.getByLabelText('Why it should be looked at'), '  Copied material ');
    await user.click(send);

    expect(await screen.findByText('Sent to moderation.')).toBeVisible();
    expect(calls).toEqual([
      {
        key: 'POST /moderation/cases',
        body: { targetKind: 'course', targetId: 'anna/c1', reason: 'Copied material' },
      },
    ]);
    // The form is put away: there is nothing more to do here.
    expect(screen.queryByLabelText('Why it should be looked at')).not.toBeInTheDocument();
  });

  it('can be cancelled, and says why it was refused', async () => {
    const { user } = show('admin', {
      'POST /moderation/cases': refuse(409, 'already_blocked'),
    });
    await user.click(screen.getByRole('button', { name: 'Send to moderation' }));
    await user.click(screen.getByRole('button', { name: 'Cancel' }));
    expect(screen.queryByLabelText('Why it should be looked at')).not.toBeInTheDocument();

    await user.click(screen.getByRole('button', { name: 'Send to moderation' }));
    await user.type(screen.getByLabelText('Why it should be looked at'), 'Again');
    await user.click(screen.getByRole('button', { name: 'Send' }));
    expect(await screen.findByText('This is blocked already.')).toBeVisible();
  });
});

describe('deciding cases', () => {
  function show(
    routes: Record<string, Route>,
    role: Role = 'admin',
    permissions: Permission[] = [],
  ) {
    const calls = serve({ 'GET /moderation/users': { items: [], nextCursor: null }, ...routes });
    const router = createMemoryRouter([
      { path: '/', element: <ModerationPage /> },
      { path: '/:author/:course', element: <p>The course</p> },
    ]);
    render(
      <Provider store={signedIn(role, permissions)}>
        <RouterProvider router={router} />
      </Provider>,
    );
    return { calls, user: userEvent.setup() };
  }

  const cases = (...items: ModerationCase[]) => ({ items, nextCursor: null });

  it('shows what a case is about, who reported it and why', async () => {
    show({ 'GET /moderation/cases': cases(aCase()) });
    // One row of the table of cases, named by what the case is about.
    const card = within((await screen.findByRole('rowheader', { name: /Harmony/ })).closest('tr')!);
    expect(
      within(screen.getByRole('table', { name: 'Cases' }))
        .getAllByRole('columnheader')
        .map((header) => header.textContent),
    ).toEqual(['What it is about', 'Reason', 'Reported', 'Decision']);
    expect(card.getByText('Waiting')).toBeVisible();
    expect(card.getByText('Course')).toBeVisible();
    expect(card.getByText('by Anna')).toBeVisible();
    expect(card.getByText('Copied material')).toBeVisible();
    expect(card.getByText(/Reported by Boris/)).toBeVisible();
    // The content under review can be opened to look at it.
    expect(card.getByRole('link', { name: 'Open it' })).toHaveAttribute('href', '/anna/c1');
  });

  it('lets an admin with the permission block, with a note for the author', async () => {
    const { calls, user } = show({
      'GET /moderation/cases': cases(aCase()),
      'POST /moderation/cases/case-1/decision': aCase({ status: 'resolved', decision: 'block' }),
    });
    await user.type(await screen.findByLabelText('Note for the user or author'), 'Remove chapter 2');
    await user.click(screen.getByRole('button', { name: 'Block' }));
    await waitFor(() =>
      expect(calls).toContainEqual({
        key: 'POST /moderation/cases/case-1/decision',
        body: { decision: 'block', note: 'Remove chapter 2' },
      }),
    );
  });

  it('lets them dismiss a case without a note', async () => {
    const { calls, user } = show({
      'GET /moderation/cases': cases(aCase()),
      'POST /moderation/cases/case-1/decision': aCase({ status: 'resolved', decision: 'dismiss' }),
    });
    await user.click(await screen.findByRole('button', { name: 'Dismiss' }));
    await waitFor(() =>
      expect(calls).toContainEqual({
        key: 'POST /moderation/cases/case-1/decision',
        body: { decision: 'dismiss' },
      }),
    );
  });

  it('offers no decision to an admin without the permission, and says why', async () => {
    show({ 'GET /moderation/cases': cases(aCase({ canDecide: false })) });
    expect(await screen.findByText(/deciding cases of this kind takes a permission/)).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Block' })).not.toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Dismiss' })).not.toBeInTheDocument();
  });

  it('shows how a decided case ended', async () => {
    const calls = show({
      'GET /moderation/cases': (_: unknown, url: URL) =>
        url.searchParams.get('status') === 'resolved'
          ? cases(
              aCase({
                status: 'resolved',
                decision: 'block',
                note: 'Remove chapter 2',
                decidedBy: { id: 'r', name: 'Root' },
                decidedAt: '2026-01-03T10:00:00Z',
                target: { ...aCase().target, blocked: true },
              }),
            )
          : cases(),
    });
    expect(await screen.findByText('No cases here.')).toBeVisible();
    await calls.user.click(screen.getByRole('tab', { name: 'Decided' }));

    expect(await screen.findByText('Blocked')).toBeVisible();
    expect(screen.getByText('Remove chapter 2')).toBeVisible();
    expect(screen.getByText(/Decided by Root/)).toBeVisible();
    expect(screen.getByText('blocked')).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Block' })).not.toBeInTheDocument();
    expect(calls.calls.at(-1)!.key).toBe('GET /moderation/cases?status=resolved');
  });

  it('names a user by e-mail and has no page to open for them', async () => {
    show({
      'GET /moderation/cases': cases(
        aCase({
          target: {
            kind: 'user',
            id: 'u1',
            label: 'Carl',
            owner: null,
            email: 'carl@example.com',
            blocked: false,
            exists: true,
          },
        }),
      ),
    });
    const card = within((await screen.findByRole('rowheader', { name: /Carl/ })).closest('tr')!);
    expect(card.getByText('carl@example.com')).toBeVisible();
    expect(card.queryByRole('link', { name: 'Open it' })).not.toBeInTheDocument();
  });

  it('reports a refusal', async () => {
    const { user } = show({
      'GET /moderation/cases': cases(aCase()),
      'POST /moderation/cases/case-1/decision': refuse(409, 'case_closed'),
    });
    await user.click(await screen.findByRole('button', { name: 'Dismiss' }));
    expect(await screen.findByText('This case is decided already.')).toBeVisible();
  });
});

describe('users in moderation', () => {
  function show(users: ModeratedUser[], permissions: Permission[] = []) {
    const calls = serve({
      'GET /moderation/cases': { items: [], nextCursor: null },
      'GET /moderation/users': { items: users, nextCursor: null },
      'POST /moderation/cases': aCase(),
      'POST /moderation/blocks/user/u1/lift': aCase({ status: 'resolved', decision: 'lift' }),
    });
    const router = createMemoryRouter([{ path: '/', element: <ModerationPage /> }]);
    render(
      <Provider store={signedIn('admin', permissions)}>
        <RouterProvider router={router} />
      </Provider>,
    );
    return { calls, user: userEvent.setup() };
  }

  const row = async (name: string) =>
    within((await screen.findByRole('rowheader', { name })).closest('tr')!);

  it('are listed in a table: who they are, their role and what holds them back', async () => {
    show([aUser()]);
    const table = within(await screen.findByRole('table', { name: 'Users' }));
    expect(table.getAllByRole('columnheader').map((header) => header.textContent)).toEqual([
      'Account',
      'E-mail',
      'Role',
      'State',
      'Action',
    ]);
    const carl = await row('Carl');
    expect(carl.getByText('no restrictions')).toBeVisible();
  });

  it('can be reported by any admin', async () => {
    const { calls, user } = show([aUser()]);
    const carl = await row('Carl');
    await user.click(carl.getByRole('button', { name: 'Send to moderation' }));
    await user.type(carl.getByLabelText('Why it should be looked at'), 'Spam');
    await user.click(carl.getByRole('button', { name: 'Send' }));
    await waitFor(() =>
      expect(calls).toContainEqual({
        key: 'POST /moderation/cases',
        body: { targetKind: 'user', targetId: 'u1', reason: 'Spam' },
      }),
    );
  });

  it('are not reported twice while a case is open', async () => {
    show([aUser({ openCase: 'case-9' })]);
    const carl = await row('Carl');
    expect(carl.getByText('Under review')).toBeVisible();
    expect(carl.queryByRole('button', { name: 'Send to moderation' })).not.toBeInTheDocument();
  });

  it('show a block and its reason; lifting it takes the permission', async () => {
    show([aUser({ blocked: true, blockedReason: 'Abuse' })]);
    const carl = await row('Carl');
    expect(carl.getByText('Blocked')).toBeVisible();
    expect(carl.getByText('Abuse')).toBeVisible();
    expect(carl.queryByRole('button', { name: 'Lift the block' })).not.toBeInTheDocument();
  });

  it('can be unblocked by an admin who decides user cases', async () => {
    const { calls, user } = show(
      [aUser({ blocked: true, blockedReason: 'Abuse' })],
      ['moderation.users.decide'],
    );
    await user.click((await row('Carl')).getByRole('button', { name: 'Lift the block' }));
    await waitFor(() =>
      expect(calls.map((call) => call.key)).toContain('POST /moderation/blocks/user/u1/lift'),
    );
  });

  it('are searched on the server', async () => {
    const { calls, user } = show([aUser()]);
    await row('Carl');
    await user.type(screen.getByLabelText('Name or e-mail'), 'ca');
    await waitFor(() => expect(calls.at(-1)!.key).toBe('GET /moderation/users?q=ca'));
  });
});

describe('a blocked course in its author\'s studio', () => {
  it('says what the moderator wrote', () => {
    render(
      <PublicationPanel
        publication={{
          visibility: 'public',
          archived: false,
          moderationState: 'blocked',
          moderationNote: 'Remove chapter 2',
        }}
        value={{ visibility: 'public', archived: false }}
        onChange={() => undefined}
      />,
    );
    expect(screen.getByText('Reason: Remove chapter 2')).toBeVisible();
    expect(screen.getByText(/You can still edit it/)).toBeVisible();
  });
});
