/** Teaching in the app: invitations, students and teachers, and sharing private content. */
import { render, screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Provider } from 'react-redux';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { SharingForm } from '@/features/studio/SharingForm';
import { AccessPanel } from '@/features/teaching/AccessPanel';
import { MyTeachers } from '@/features/teaching/MyTeachers';
import { inviteLink } from '@/features/teaching/StudentsPanel';
import { HubPage } from '@/pages/HubPage';
import { JoinPage, TeachingPage } from '@/pages/TeachingPages';
import { sessionStarted } from '@/shared/api/sessionSlice';
import type {
  CatalogItem,
  Invite,
  Publication,
  PublicationIn,
  Role,
  Student,
  Teacher,
} from '@/shared/api/types';
import { renderWithMusic } from '@/test/harness';

import { createStore } from './store';

function signedIn(role: Role = 'teacher') {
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
        permissions: [],
        settings: {},
      },
    }),
  );
  return store;
}

type Route = unknown | ((body: unknown) => unknown);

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
      const answer = typeof route === 'function' ? (route as (b: unknown) => unknown)(body) : route;
      if (answer instanceof Response) return answer;
      return answer === null ? new Response(null, { status: 204 }) : Response.json(answer);
    }),
  );
  return calls;
}

const refuse = (status: number, code: string) =>
  Response.json({ error: { code, message: code } }, { status });

const invite: Invite = {
  code: 'abcdefgh2345',
  createdAt: '2026-01-01T00:00:00Z',
  expiresAt: '2026-01-08T12:00:00Z',
};
const anna: Student = {
  id: 's1',
  name: 'Anna',
  email: 'anna@example.com',
  since: '2026-01-05T00:00:00Z',
};
const boris: Student = { ...anna, id: 's2', name: 'Boris', email: 'boris@example.com' };

beforeEach(() => vi.spyOn(window, 'confirm').mockReturnValue(true));
afterEach(() => vi.unstubAllGlobals());

describe('the students page', () => {
  function show(routes: Record<string, Route> = {}) {
    const calls = serve({
      'GET /teaching/invites': [invite],
      'GET /teaching/students': [anna, boris],
      ...routes,
    });
    // The page has tabs, which are links: it lives in a router.
    const router = createMemoryRouter([{ path: '/', element: <TeachingPage /> }]);
    render(
      <Provider store={signedIn()}>
        <RouterProvider router={router} />
      </Provider>,
    );
    return { calls, user: userEvent.setup() };
  }

  it('shows each invitation as a link to send to one student, with its last day', async () => {
    show();
    const invitations = within(await screen.findByRole('region', { name: 'Invitations' }));
    expect(invitations.getByRole('textbox')).toHaveValue(inviteLink(invite.code));
    expect(invitations.getByRole('textbox')).toHaveValue('http://localhost:3000/join/abcdefgh2345');
    expect(invitations.getByText(/for one student · works until Jan 8, 2026/)).toBeVisible();
    expect(screen.getByText(/It works once/)).toBeVisible();
  });

  it('makes a new invitation and revokes one', async () => {
    const { calls, user } = show({
      'POST /teaching/invites': { ...invite, code: 'newcode23456' },
      'DELETE /teaching/invites/abcdefgh2345': null,
    });
    await user.click(await screen.findByRole('button', { name: 'New invitation' }));
    await waitFor(() => expect(calls.map((call) => call.key)).toContain('POST /teaching/invites'));
    await user.click(screen.getByRole('button', { name: 'Revoke' }));
    await waitFor(() =>
      expect(calls.map((call) => call.key)).toContain('DELETE /teaching/invites/abcdefgh2345'),
    );
  });

  it('copies the link', async () => {
    const { user } = show();
    const written: string[] = [];
    vi.spyOn(navigator.clipboard, 'writeText').mockImplementation((text) => {
      written.push(text);
      return Promise.resolve();
    });
    await user.click(await screen.findByRole('button', { name: 'Copy the link' }));
    expect(await screen.findByRole('button', { name: 'Copied' })).toBeVisible();
    expect(written).toEqual([inviteLink(invite.code)]);
  });

  it('lists the students and removes one after asking', async () => {
    const { calls, user } = show({ 'DELETE /teaching/students/s2': null });
    const students = within(await screen.findByRole('region', { name: 'Your students' }));
    expect(students.getByText('Anna')).toBeVisible();
    expect(students.getByText(/boris@example.com · since/)).toBeVisible();

    await user.click(students.getAllByRole('button', { name: 'Remove' })[1]!);
    expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining('Boris'));
    await waitFor(() =>
      expect(calls.map((call) => call.key)).toContain('DELETE /teaching/students/s2'),
    );
  });

  it('does not remove a student when the teacher thinks again', async () => {
    vi.mocked(window.confirm).mockReturnValue(false);
    const { calls, user } = show();
    await user.click((await screen.findAllByRole('button', { name: 'Remove' }))[0]!);
    expect(calls.some((call) => call.key.startsWith('DELETE'))).toBe(false);
  });

  it('says so when there is nobody and nothing yet', async () => {
    show({ 'GET /teaching/invites': [], 'GET /teaching/students': [] });
    expect(await screen.findByText('No invitation is active.')).toBeVisible();
    expect(screen.getByText('Nobody has joined yet.')).toBeVisible();
  });

  it('reports why an invitation was not made', async () => {
    const { user } = show({ 'POST /teaching/invites': refuse(409, 'too_many_invites') });
    await user.click(await screen.findByRole('button', { name: 'New invitation' }));
    expect(await screen.findByText('Revoke an invitation before making another.')).toBeVisible();
  });
});

describe('an invitation link', () => {
  function open(routes: Record<string, Route>) {
    const calls = serve(routes);
    const router = createMemoryRouter(
      [
        { path: '/join/:code', element: <JoinPage /> },
        { path: '/', element: <p>The hub</p> },
      ],
      { initialEntries: ['/join/abcdefgh2345'] },
    );
    render(
      <Provider store={signedIn('student')}>
        <RouterProvider router={router} />
      </Provider>,
    );
    return { calls, user: userEvent.setup() };
  }
  const teacher = { id: 't1', name: 'Vera' };

  it('says whose it is and joins on request', async () => {
    const { calls, user } = open({
      'GET /invites/abcdefgh2345': { teacher, joined: false },
      'POST /invites/abcdefgh2345/accept': { ...teacher, since: '2026-01-01T00:00:00Z' },
    });
    expect(await screen.findByText('Vera invites you to become their student.')).toBeVisible();
    // Nothing happens by merely opening the link.
    expect(calls.some((call) => call.key.startsWith('POST'))).toBe(false);

    await user.click(screen.getByRole('button', { name: 'Join' }));
    expect(await screen.findByText('You are a student of Vera.')).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Join' })).not.toBeInTheDocument();
    // The invitation is spent now: the page does not ask about it again.
    expect(calls.filter((call) => call.key === 'GET /invites/abcdefgh2345')).toHaveLength(1);
    expect(screen.queryByText(/This invitation does not work/)).not.toBeInTheDocument();
  });

  it('has nothing to do for someone who has already joined', async () => {
    open({ 'GET /invites/abcdefgh2345': { teacher, joined: true } });
    expect(await screen.findByText('You are a student of Vera.')).toBeVisible();
    expect(screen.queryByRole('button', { name: 'Join' })).not.toBeInTheDocument();
  });

  it('says that it does not work when it was used, revoked or has expired', async () => {
    open({ 'GET /invites/abcdefgh2345': refuse(404, 'invite_not_found') });
    expect(await screen.findByText(/This invitation does not work/)).toBeVisible();
    expect(screen.getByRole('link', { name: 'To the hub' })).toHaveAttribute('href', '/');
  });
});

describe('my teachers', () => {
  const vera: Teacher = { id: 't1', name: 'Vera', since: '2026-01-01T00:00:00Z' };

  function show(teachers: Teacher[], routes: Record<string, Route> = {}) {
    const calls = serve({ 'GET /me/teachers': teachers, ...routes });
    render(
      <Provider store={signedIn('student')}>
        <MyTeachers />
      </Provider>,
    );
    return { calls, user: userEvent.setup() };
  }

  it('are listed, and can be left after asking', async () => {
    const { calls, user } = show([vera], { 'DELETE /me/teachers/t1': null });
    expect(await screen.findByText('Vera')).toBeVisible();
    await user.click(screen.getByRole('button', { name: 'Leave' }));
    // Leaving takes shared lessons away: it is said before it is done.
    expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining('lose access'));
    await waitFor(() => expect(calls.map((call) => call.key)).toContain('DELETE /me/teachers/t1'));
  });

  it('explains how one gets a teacher when there is none', async () => {
    show([]);
    expect(await screen.findByText(/A teacher sends you an invitation link/)).toBeVisible();
  });
});

describe('the students with access', () => {
  it('are ticked on screen, and the ticks are handed to whoever saves them', async () => {
    const onChange = vi.fn();
    render(<AccessPanel students={[anna, boris]} value={['s2']} onChange={onChange} />);
    const user = userEvent.setup();
    expect(screen.getByRole('checkbox', { name: /Anna/ })).not.toBeChecked();
    expect(screen.getByRole('checkbox', { name: /Boris/ })).toBeChecked();
    await user.click(screen.getByRole('checkbox', { name: /Anna/ }));
    await user.click(screen.getByRole('checkbox', { name: /Boris/ }));
    expect(onChange.mock.calls).toEqual([[['s2', 's1']], [[]]]);
  });

  it('points to the students page when there is nobody to share with', () => {
    render(<AccessPanel students={[]} value={[]} onChange={() => undefined} />);
    expect(screen.getByText(/You have no students yet/)).toBeVisible();
  });
});

describe('sharing a private lesson', () => {
  const PRIVATE: Publication = { visibility: 'private', archived: false, moderationState: 'ok' };

  /** The form over a server that keeps what it is sent, as the page around it does. */
  function show(granted: string[], routes: Record<string, Route> = {}, start = PRIVATE) {
    let publication = start;
    const order: string[] = [];
    let access = { studentIds: granted };
    const calls = serve({
      'GET /teaching/students': [anna, boris],
      'GET /teaching/grants/me/-/solo': () => access,
      'PUT /teaching/grants/me/-/solo': (body: unknown) => {
        order.push('access');
        access = body as typeof access;
        return access;
      },
      ...routes,
    });
    const publish = vi.fn((change: PublicationIn) => {
      order.push('publication');
      publication = { ...publication, ...(change as Partial<Publication>) };
      view.rerender(form());
      return Promise.resolve({ data: publication });
    });
    const form = () => (
      <Provider store={store}>
        <SharingForm kind="lesson" id="me/-/solo" publication={publication} publish={publish} />
      </Provider>
    );
    const store = signedIn();
    const view = render(form());
    const sent = () => calls.filter((call) => call.key.startsWith('PUT'));
    return { order, sent, publish, user: userEvent.setup() };
  }
  const save = () => screen.getByRole('button', { name: 'Save access' });

  it('shows which students have access, with nothing to save', async () => {
    show(['s2']);
    expect(await screen.findByRole('checkbox', { name: /Anna/ })).not.toBeChecked();
    expect(screen.getByRole('checkbox', { name: /Boris/ })).toBeChecked();
    expect(save()).toBeDisabled();
    expect(screen.queryByRole('button', { name: 'Cancel' })).not.toBeInTheDocument();
  });

  it('sends nothing when a box is ticked, and the whole set on saving', async () => {
    const { sent, publish, user } = show(['s2']);
    await user.click(await screen.findByRole('checkbox', { name: /Anna/ }));
    expect(screen.getByText('There are unsaved changes.')).toBeVisible();
    expect(sent()).toEqual([]);

    await user.click(save());
    expect(await screen.findByText('Saved.')).toBeVisible();
    expect(sent()).toEqual([
      { key: 'PUT /teaching/grants/me/-/solo', body: { studentIds: ['s2', 's1'] } },
    ]);
    // Who sees it was not touched, so it was not sent.
    expect(publish).not.toHaveBeenCalled();
    expect(save()).toBeDisabled();
  });

  it('takes access away by unticking and saving', async () => {
    const { sent, user } = show(['s1', 's2']);
    await user.click(await screen.findByRole('checkbox', { name: /Boris/ }));
    await user.click(save());
    await waitFor(() =>
      expect(sent()).toEqual([
        { key: 'PUT /teaching/grants/me/-/solo', body: { studentIds: ['s1'] } },
      ]),
    );
  });

  it('drops what was not saved', async () => {
    const { sent, publish, user } = show(['s2']);
    await user.click(await screen.findByRole('checkbox', { name: /Anna/ }));
    await user.click(screen.getByRole('radio', { name: /Public/ }));
    await user.click(screen.getByRole('button', { name: 'Cancel' }));

    expect(screen.getByRole('radio', { name: /Private/ })).toBeChecked();
    expect(screen.getByRole('checkbox', { name: /Anna/ })).not.toBeChecked();
    expect(save()).toBeDisabled();
    expect(sent()).toEqual([]);
    expect(publish).not.toHaveBeenCalled();
  });

  it('has nothing to save when a change is undone by hand', async () => {
    const { user } = show(['s2']);
    await user.click(await screen.findByRole('checkbox', { name: /Anna/ }));
    expect(save()).toBeEnabled();
    await user.click(screen.getByRole('checkbox', { name: /Anna/ }));
    expect(save()).toBeDisabled();
  });

  it('saves who sees it and who has access together, in that order', async () => {
    const { order, sent, publish, user } = show([], {}, { ...PRIVATE, visibility: 'public' });
    expect(screen.getByTestId('visibility')).toHaveTextContent('Public');
    // What is public is open to everyone: there is nobody to choose.
    expect(screen.queryByRole('region', { name: 'Students with access' })).not.toBeInTheDocument();

    await user.click(screen.getByRole('radio', { name: /Private/ }));
    await user.click(await screen.findByRole('checkbox', { name: /Anna/ }));
    // Still public for everybody else.
    expect(screen.getByTestId('visibility')).toHaveTextContent('Public');
    expect(publish).not.toHaveBeenCalled();

    await user.click(save());
    await waitFor(() => expect(sent()).toHaveLength(1));
    expect(publish.mock.calls).toEqual([[{ visibility: 'private' }]]);
    expect(sent()[0]).toEqual({
      key: 'PUT /teaching/grants/me/-/solo',
      body: { studentIds: ['s1'] },
    });
    // Private first: access is given to what is private.
    expect(order).toEqual(['publication', 'access']);
    expect(screen.getByTestId('visibility')).toHaveTextContent('Private');
  });

  it('makes it public without sending the ticks that no longer matter', async () => {
    const { sent, publish, user } = show(['s2']);
    await user.click(await screen.findByRole('checkbox', { name: /Anna/ }));
    await user.click(screen.getByRole('radio', { name: /Public/ }));
    await user.click(screen.getByRole('checkbox', { name: /Archive/ }));
    await user.click(save());
    await waitFor(() =>
      expect(publish.mock.calls).toEqual([[{ visibility: 'public', archived: true }]]),
    );
    expect(sent()).toEqual([]);
  });

  it('reports a refusal and keeps what was set', async () => {
    const { user } = show([], {
      'PUT /teaching/grants/me/-/solo': refuse(422, 'not_your_student'),
    });
    await user.click(await screen.findByRole('checkbox', { name: /Anna/ }));
    await user.click(save());
    expect(await screen.findByText('Access can be given to your own students only.')).toBeVisible();
    expect(screen.getByRole('checkbox', { name: /Anna/ })).toBeChecked();
    expect(save()).toBeEnabled();
  });

  it('does not touch access when who sees it could not be changed', async () => {
    const { sent, publish, user } = show(['s2']);
    publish.mockImplementationOnce(() => Promise.resolve({ error: { status: 409 } }) as never);
    await user.click(await screen.findByRole('checkbox', { name: /Anna/ }));
    await user.click(screen.getByRole('checkbox', { name: /Archive/ }));
    await user.click(save());
    expect(await screen.findByText('Could not change this. Try again.')).toBeVisible();
    expect(sent()).toEqual([]);
  });
});

describe('the hub of a student', () => {
  const shared: CatalogItem = {
    kind: 'lesson',
    id: 'vera/-/solo',
    title: 'Private triads',
    description: null,
    author: { id: 't1', name: 'Vera', handle: 'vera', official: false },
    locales: ['en'],
    topicCount: null,
    lessonCount: null,
    estimatedMinutes: 20,
    updatedAt: '2026-01-01T00:00:00Z',
  };

  function show(items: CatalogItem[]) {
    serve({ 'GET /catalog': { items: [], nextCursor: null }, 'GET /catalog/shared': items });
    const router = createMemoryRouter([{ path: '/', element: <HubPage /> }]);
    renderWithMusic(
      <Provider store={signedIn('student')}>
        <RouterProvider router={router} />
      </Provider>,
    );
  }

  it('lists what teachers shared, apart from what is public', async () => {
    show([shared]);
    const section = within(await screen.findByRole('region', { name: 'Shared with you' }));
    expect(section.getByRole('link', { name: /Private triads/ })).toHaveAttribute(
      'href',
      '/vera/-/solo',
    );
    expect(section.getByText(/by Vera/)).toBeVisible();
  });

  it('has no such section when nothing was shared', async () => {
    show([]);
    expect(await screen.findByText('Nothing here yet.')).toBeVisible();
    expect(screen.queryByRole('region', { name: 'Shared with you' })).not.toBeInTheDocument();
  });
});
