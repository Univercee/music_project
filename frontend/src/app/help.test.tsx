/** The documentation inside the application: reading it, and editing it. */
import { screen, waitFor, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Provider } from 'react-redux';
import { createMemoryRouter, RouterProvider } from 'react-router';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';

import { HelpArticlePage, HelpEditPage, HelpIndexPage } from '@/pages/HelpPages';
import type { HelpArticle, HelpIndex } from '@/shared/api/types';
import { renderWithMusic } from '@/test/harness';

import { createStore } from './store';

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
        return Response.json({ error: { code: 'help_not_found', message: '' } }, { status: 404 });
      }
      const answer =
        typeof route === 'function' ? (route as (b: unknown, u: URL) => unknown)(body, url) : route;
      if (answer instanceof Response) return answer;
      return answer === null ? new Response(null, { status: 204 }) : Response.json(answer);
    }),
  );
  return calls;
}

const refuse = (status: number, code: string) =>
  Response.json({ error: { code, message: code } }, { status });

function show(path: string, routes: Record<string, Route>) {
  const calls = serve(routes);
  const router = createMemoryRouter(
    [
      { path: '/help', element: <HelpIndexPage /> },
      { path: '/help/new', element: <HelpEditPage /> },
      { path: '/help/:slug', element: <HelpArticlePage /> },
      { path: '/help/:slug/edit', element: <HelpEditPage /> },
    ],
    { initialEntries: [path] },
  );
  renderWithMusic(
    <Provider store={createStore(undefined)}>
      <RouterProvider router={router} />
    </Provider>,
  );
  return { calls, router, user: userEvent.setup() };
}

const where = (router: { state: { location: { pathname: string; search: string } } }) =>
  router.state.location.pathname + router.state.location.search;

const index: HelpIndex = {
  canEdit: false,
  articles: [
    { slug: 'hub', audience: 'student', position: 1, title: 'Getting started', locale: 'en' },
    { slug: 'tests', audience: 'student', position: 2, title: 'Lessons and tests', locale: 'en' },
    { slug: 'studio', audience: 'teacher', position: 1, title: 'The studio', locale: 'en' },
  ],
};

const article: HelpArticle = {
  slug: 'hub',
  audience: 'student',
  position: 1,
  title: 'Getting started',
  body: 'The **hub** lists every course.\n\n## Signs\n\nA sharp raises a note.',
  locale: 'en',
  locales: ['en', 'ru'],
  version: 3,
  updatedAt: '2026-03-01T10:00:00Z',
  canEdit: false,
};

beforeEach(() => vi.spyOn(window, 'confirm').mockReturnValue(true));
afterEach(() => vi.unstubAllGlobals());

describe('the table of contents', () => {
  it('lists the articles by whom they are for', async () => {
    const { calls } = show('/help', { 'GET /help': index });
    const students = within(await screen.findByRole('region', { name: 'For students' }));
    expect(students.getAllByRole('link').map((link) => link.textContent)).toEqual([
      'Getting started',
      'Lessons and tests',
    ]);
    expect(students.getByRole('link', { name: 'Getting started' })).toHaveAttribute(
      'href',
      '/help/hub',
    );
    expect(
      within(screen.getByRole('region', { name: 'For teachers' })).getByRole('link'),
    ).toHaveTextContent('The studio');
    expect(calls.map((call) => call.key)).toContain('GET /help?lang=en');
    // A reader is not offered to write.
    expect(screen.queryByRole('link', { name: 'New article' })).not.toBeInTheDocument();
  });

  it('shows a student no section for teachers', async () => {
    show('/help', { 'GET /help': { ...index, articles: index.articles.slice(0, 2) } });
    await screen.findByRole('region', { name: 'For students' });
    expect(screen.queryByRole('region', { name: 'For teachers' })).not.toBeInTheDocument();
  });

  it('offers an editor to write a new article', async () => {
    show('/help', { 'GET /help': { ...index, canEdit: true } });
    expect(await screen.findByRole('link', { name: 'New article' })).toHaveAttribute(
      'href',
      '/help/new',
    );
  });

  it('says so when there is nothing, or when it could not be loaded', async () => {
    show('/help', { 'GET /help': { canEdit: false, articles: [] } });
    expect(await screen.findByText('There are no articles yet.')).toBeVisible();
  });

  it('reports a failure to load', async () => {
    show('/help', { 'GET /help': refuse(500, 'internal') });
    expect(await screen.findByText(/Could not load this page/)).toBeVisible();
  });
});

describe('an article', () => {
  it('is its title and its text, with the terms of the glossary explained', async () => {
    const { user } = show('/help/hub', { 'GET /help/hub': article });
    expect(await screen.findByRole('heading', { level: 1, name: 'Getting started' })).toBeVisible();
    expect(screen.getByText('hub').closest('strong')).not.toBeNull();
    expect(screen.getByRole('heading', { level: 2, name: 'Signs' })).toBeVisible();
    await user.hover(screen.getByText('sharp'));
    expect(screen.getByRole('tooltip')).toHaveTextContent(/raises a note by one semitone/);
    expect(screen.getByRole('link', { name: /Help/ })).toHaveAttribute('href', '/help');
    expect(screen.queryByRole('link', { name: 'Edit the article' })).not.toBeInTheDocument();
    expect(screen.queryByText(/not translated/)).not.toBeInTheDocument();
  });

  it('says when it is shown in another language than the reader’s', async () => {
    show('/help/hub', {
      'GET /help/hub': { ...article, locale: 'ru', title: 'С чего начать', body: 'Текст.' },
    });
    expect(
      await screen.findByText(/not translated into your language yet. Shown in: Русский/),
    ).toBeVisible();
    expect(screen.getByRole('article')).toHaveAttribute('lang', 'ru');
  });

  it('leads an editor to its editor', async () => {
    show('/help/hub', { 'GET /help/hub': { ...article, canEdit: true } });
    expect(await screen.findByRole('link', { name: 'Edit the article' })).toHaveAttribute(
      'href',
      '/help/hub/edit?lang=en',
    );
  });

  it('that is missing, or not for this reader, is simply not there', async () => {
    show('/help/studio', {});
    expect(await screen.findByText('There is no such article.')).toBeVisible();
  });
});

describe('the editor', () => {
  const editable = { ...article, canEdit: true };
  const routes = (extra: Record<string, Route> = {}) => ({
    'GET /help/hub': (_: unknown, url: URL) =>
      url.searchParams.get('exact') === 'true' && url.searchParams.get('lang') === 'zh'
        ? refuse(404, 'help_not_found')
        : url.searchParams.get('lang') === 'ru'
          ? { ...editable, locale: 'ru', title: 'С чего начать', body: 'Текст.', version: 1 }
          : editable,
    ...extra,
  });

  it('starts from the saved text and shows the result beside it', async () => {
    const { user } = show('/help/hub/edit?lang=en', routes());
    const title = await screen.findByRole('textbox', { name: 'Title' });
    expect(title).toHaveValue('Getting started');
    expect(screen.getByRole('textbox', { name: 'Text' })).toHaveValue(article.body);
    expect(screen.getByRole('combobox', { name: 'Who it is for' })).toHaveValue('student');
    expect(screen.getByRole('spinbutton', { name: 'Place in the list' })).toHaveValue(1);

    const preview = within(screen.getByRole('region', { name: 'How readers see it' }));
    expect(preview.getByRole('heading', { level: 1 })).toHaveTextContent('Getting started');
    await user.clear(screen.getByRole('textbox', { name: 'Text' }));
    await user.type(screen.getByRole('textbox', { name: 'Text' }), 'A new *line* about the staff.');
    expect(preview.getByText('line').tagName).toBe('EM');
    expect(preview.getByText('staff')).toHaveClass('music-term');
  });

  it('saves an edit with the version it started from', async () => {
    const { calls, user } = show(
      '/help/hub/edit?lang=en',
      routes({ 'PUT /help/hub/en': { ...editable, title: 'Start here', version: 4 } }),
    );
    const title = await screen.findByRole('textbox', { name: 'Title' });
    await user.clear(title);
    await user.type(title, 'Start here');
    await user.selectOptions(screen.getByRole('combobox', { name: 'Who it is for' }), 'teacher');
    await user.click(screen.getByRole('button', { name: 'Save' }));
    await waitFor(() =>
      expect(calls.find((call) => call.key === 'PUT /help/hub/en')?.body).toEqual({
        title: 'Start here',
        body: article.body,
        audience: 'teacher',
        position: 1,
        baseVersion: 3,
      }),
    );
  });

  it('tells an editor that somebody else changed the article meanwhile', async () => {
    const { user } = show(
      '/help/hub/edit?lang=en',
      routes({ 'PUT /help/hub/en': refuse(409, 'help_conflict') }),
    );
    await user.click(await screen.findByRole('button', { name: 'Save' }));
    expect(await screen.findByText(/Someone else changed this article meanwhile/)).toBeVisible();
    // What was typed is still there to be copied.
    expect(screen.getByRole('textbox', { name: 'Text' })).toHaveValue(article.body);
  });

  it('switches to another language of the article', async () => {
    const { router, user } = show('/help/hub/edit?lang=en', routes());
    await screen.findByRole('textbox', { name: 'Title' });
    await user.selectOptions(screen.getByRole('combobox', { name: 'Language of the text' }), 'ru');
    await waitFor(() =>
      expect(screen.getByRole('textbox', { name: 'Title' })).toHaveValue('С чего начать'),
    );
    expect(where(router)).toBe('/help/hub/edit?lang=ru');
  });

  it('starts a translation in a language the article lacks, in the same place', async () => {
    const { calls, user } = show(
      '/help/hub/edit?lang=zh',
      routes({ 'PUT /help/hub/zh': { ...editable, locale: 'zh', version: 1 } }),
    );
    expect(await screen.findByText(/no text in this language yet/)).toBeVisible();
    expect(screen.getByRole('option', { name: '中文 — not written yet' })).toBeInTheDocument();
    expect(screen.getByRole('textbox', { name: 'Title' })).toHaveValue('');
    expect(screen.getByRole('spinbutton', { name: 'Place in the list' })).toHaveValue(1);
    // Nothing to save until there is a title and a text.
    expect(screen.getByRole('button', { name: 'Create' })).toBeDisabled();
    await user.type(screen.getByRole('textbox', { name: 'Title' }), '从哪里开始');
    await user.type(screen.getByRole('textbox', { name: 'Text' }), '正文。');
    await user.click(screen.getByRole('button', { name: 'Create' }));
    await waitFor(() =>
      expect(calls.find((call) => call.key === 'PUT /help/hub/zh')?.body).toMatchObject({
        title: '从哪里开始',
        baseVersion: null,
        audience: 'student',
      }),
    );
  });

  it('names a new article and then goes on editing it at its own address', async () => {
    const { calls, router, user } = show('/help/new', {
      'PUT /help/sharing-lessons/en': { ...editable, slug: 'sharing-lessons', version: 1 },
    });
    const address = await screen.findByRole('textbox', { name: 'Address of the article' });
    await user.type(screen.getByRole('textbox', { name: 'Title' }), 'Sharing');
    await user.type(screen.getByRole('textbox', { name: 'Text' }), 'How to share.');
    // An address that is not a slug cannot be saved.
    await user.type(address, 'Sharing Lessons');
    expect(screen.getByRole('button', { name: 'Create' })).toBeDisabled();
    await user.clear(address);
    await user.type(address, 'sharing-lessons');
    await user.click(screen.getByRole('button', { name: 'Create' }));
    await waitFor(() => expect(where(router)).toBe('/help/sharing-lessons/edit?lang=en'));
    expect(calls.find((call) => call.key.startsWith('PUT'))?.body).toMatchObject({
      baseVersion: null,
      position: 0,
    });
    // A new article has nothing to delete yet.
    expect(calls.some((call) => call.key.startsWith('DELETE'))).toBe(false);
  });

  it('deletes one translation or the whole article, after asking', async () => {
    const { calls, router, user } = show(
      '/help/hub/edit?lang=en',
      routes({ 'DELETE /help/hub/en': null, 'DELETE /help/hub': null }),
    );
    await user.click(await screen.findByRole('button', { name: 'Delete this translation' }));
    expect(window.confirm).toHaveBeenCalledWith(expect.stringContaining('other languages stay'));
    await waitFor(() => expect(where(router)).toBe('/help/hub'));
    expect(calls.map((call) => call.key)).toContain('DELETE /help/hub/en');
  });

  it('deletes nothing when the editor thinks again', async () => {
    vi.mocked(window.confirm).mockReturnValue(false);
    const { calls, user } = show('/help/hub/edit?lang=en', routes({ 'DELETE /help/hub': null }));
    await user.click(await screen.findByRole('button', { name: 'Delete the article' }));
    expect(calls.some((call) => call.key.startsWith('DELETE'))).toBe(false);
  });

  it('removes the whole article and returns to the list', async () => {
    const { calls, router, user } = show(
      '/help/hub/edit?lang=en',
      routes({ 'DELETE /help/hub': null }),
    );
    await user.click(await screen.findByRole('button', { name: 'Delete the article' }));
    await waitFor(() => expect(where(router)).toBe('/help'));
    expect(calls.map((call) => call.key)).toContain('DELETE /help/hub');
  });

  it('does not open an article that is not there', async () => {
    show('/help/nothing/edit?lang=en', {});
    expect(await screen.findByText('There is no such article.')).toBeVisible();
    expect(screen.queryByRole('textbox', { name: 'Title' })).not.toBeInTheDocument();
  });

  it('says why the server refused someone without the right', async () => {
    const { user } = show(
      '/help/hub/edit?lang=en',
      routes({ 'PUT /help/hub/en': refuse(403, 'permission_required') }),
    );
    await user.click(await screen.findByRole('button', { name: 'Save' }));
    expect(await screen.findByText('You do not have the permission this needs.')).toBeVisible();
  });
});
