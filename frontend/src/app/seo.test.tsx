/** The page "SEO", the question about cookies, and the title of the tab. */
import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Provider } from 'react-redux';
import { Link, Outlet, RouterProvider, createMemoryRouter } from 'react-router';
import { afterEach, describe, expect, it, vi } from 'vitest';

import { ConsentBanner } from '@/features/analytics/ConsentBanner';
import { PageViews } from '@/features/analytics/PageViews';
import { SeoPage } from '@/pages/SeoPage';
import type { SeoSettings } from '@/shared/api/types';
import { analytics } from '@/shared/lib/analytics';
import { ANALYTICS_ELEMENT } from '@/shared/lib/analytics/config';
import { forgetConsent, readConsent } from '@/shared/lib/analytics/consent';
import { LANGUAGE_DETECTION, LOCALES } from '@/shared/lib/locale';
import { usePageTitle } from '@/shared/lib/usePageTitle';
import { refuse, serve } from '@/test/server';

import { createStore } from './store';

const SETTINGS: SeoSettings = {
  indexingEnabled: true,
  yandexMetrikaId: null,
  webvisor: false,
  yandexVerification: null,
  googleVerification: null,
  landingMeta: {},
  indexingAllowed: false,
  locales: ['en', 'ru', 'zh'],
  updatedAt: null,
};

const renderPage = () =>
  render(
    <Provider store={createStore(undefined)}>
      <SeoPage />
    </Provider>,
  );

afterEach(() => {
  document.head.innerHTML = '';
  forgetConsent();
});

describe('the page "SEO"', () => {
  it('says when the environment forbids indexing, and saves what is written', async () => {
    const calls = serve({
      'GET /seo/settings': SETTINGS,
      'PUT /seo/settings': (body: unknown) => ({ ...SETTINGS, ...(body as object), updatedAt: '2026-10-28T10:00:00Z' }),
    });
    const user = userEvent.setup();
    renderPage();
    expect(await screen.findByText(/forbids indexing/)).toBeInTheDocument();

    await user.type(screen.getByLabelText('Counter number'), '12345678');
    await user.type(screen.getByLabelText('Yandex Webmaster'), 'abc-123');
    await user.type(screen.getByLabelText('Title (Русский)'), 'Сольфеджио');
    await user.type(screen.getByLabelText('Description (Русский)'), 'Уроки');
    await user.click(screen.getByRole('button', { name: 'Save' }));

    await waitFor(() => expect(calls.some((call) => call.key === 'PUT /seo/settings')).toBe(true));
    expect(calls.find((call) => call.key === 'PUT /seo/settings')?.body).toEqual({
      indexingEnabled: true,
      yandexMetrikaId: 12345678,
      webvisor: false,
      yandexVerification: 'abc-123',
      googleVerification: null,
      landingMeta: { ru: { title: 'Сольфеджио', description: 'Уроки' } },
    });
    expect(await screen.findByText(/Saved\./)).toBeInTheDocument();
  });

  it('sends nothing that cannot be right', async () => {
    const calls = serve({ 'GET /seo/settings': SETTINGS });
    const user = userEvent.setup();
    renderPage();
    await user.type(await screen.findByLabelText('Counter number'), '12ab');
    expect(screen.getByText('A counter number is digits only.')).toBeInTheDocument();
    await user.clear(screen.getByLabelText('Counter number'));
    await user.type(screen.getByLabelText('Title (English)'), 'A title alone');
    expect(screen.getByText(/Write both the title and the description/)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Save' })).toBeDisabled();
    expect(calls.map((call) => call.key)).toEqual(['GET /seo/settings']);
  });

  it('shows what the server refuses', async () => {
    serve({ 'GET /seo/settings': refuse(403, 'permission_required') });
    renderPage();
    expect(await screen.findByText('You do not have the permission this needs.')).toBeInTheDocument();
  });
});

function counterInThePage() {
  const data = document.createElement('script');
  data.type = 'application/json';
  data.id = ANALYTICS_ELEMENT;
  data.textContent = '{"yandexMetrika":{"id":7,"webvisor":false}}';
  document.head.append(data);
}

describe('the question about cookies', () => {
  it('is not asked where the page has no counter', () => {
    render(<ConsentBanner />);
    expect(screen.queryByRole('region', { name: 'Cookies' })).toBeNull();
  });

  it('is asked once, and "only necessary" starts no counter', async () => {
    counterInThePage();
    const user = userEvent.setup();
    const { unmount } = render(<ConsentBanner />);
    await user.click(screen.getByRole('button', { name: 'Only necessary' }));
    expect(readConsent()).toBe('necessary');
    expect(screen.queryByRole('region', { name: 'Cookies' })).toBeNull();
    expect(document.querySelector('script[src*="mc.yandex.ru"]')).toBeNull();
    unmount();
    render(<ConsentBanner />);
    expect(screen.queryByRole('region', { name: 'Cookies' })).toBeNull();
  });

  it('"accept" starts the counter, and links to the policy', async () => {
    counterInThePage();
    const user = userEvent.setup();
    render(<ConsentBanner />);
    expect(screen.getByRole('link', { name: 'Privacy policy' })).toHaveAttribute('href', '/en/privacy/');
    await user.click(screen.getByRole('button', { name: 'Accept' }));
    expect(readConsent()).toBe('all');
    expect(document.querySelector('script[src*="mc.yandex.ru"]')).not.toBeNull();
  });
});

function Titled({ title }: { title: string | null }) {
  usePageTitle(title);
  return null;
}

describe('the title of the tab', () => {
  it('names the page, and the product alone once the page is left', () => {
    const { rerender, unmount } = render(<Titled title={null} />);
    const before = document.title;
    rerender(<Titled title="Notes on the staff" />);
    expect(document.title).toBe('Notes on the staff — EasyMusic');
    unmount();
    expect(document.title).toBe('EasyMusic');
    expect(before).not.toContain('Notes');
  });
});

describe('the language of the interface', () => {
  it('is the one the address names first: what search engines link to', () => {
    expect(LANGUAGE_DETECTION.order[0]).toBe('querystring');
    expect(LANGUAGE_DETECTION.lookupQuerystring).toBe('lang');
    // An address's language is for the visit: nothing is stored.
    expect(LANGUAGE_DETECTION.caches).toEqual([]);
  });
});

describe('the translations of the page "SEO" and the question about cookies', () => {
  type Words = { [key: string]: string | Words };
  const keys = (words: Words, prefix = ''): string[] =>
    Object.entries(words).flatMap(([key, value]) =>
      typeof value === 'string' ? [`${prefix}${key}`] : keys(value, `${prefix}${key}.`),
    );
  const seo = import.meta.glob<Words>('../../public/locales/*/seo.json', { eager: true, import: 'default' });
  const common = import.meta.glob<Words>('../../public/locales/*/common.json', { eager: true, import: 'default' });
  const of = (files: Record<string, Words>, locale: string) =>
    Object.entries(files).find(([path]) => path.includes(`/${locale}/`))![1];

  it('have every text in every language', () => {
    expect(Object.keys(seo)).toHaveLength(LOCALES.length);
    const english = keys(of(seo, 'en')).sort();
    const consent = keys(of(common, 'en').consent as Words).sort();
    for (const locale of LOCALES) {
      expect(keys(of(seo, locale)).sort(), locale).toEqual(english);
      expect(keys(of(common, locale).consent as Words).sort(), locale).toEqual(consent);
    }
  });
});

describe('the pages counted', () => {
  it('are each page the visitor moves to, inside the router', async () => {
    const page = vi.spyOn(analytics, 'page').mockImplementation(() => undefined);
    const router = createMemoryRouter(
      [
        {
          element: (
            <>
              <PageViews />
              <Outlet />
            </>
          ),
          children: [
            { path: '/', element: <Link to="/glossary?lang=ru">On</Link> },
            { path: '/glossary', element: <p>Glossary</p> },
          ],
        },
      ],
      { initialEntries: ['/'] },
    );
    render(<RouterProvider router={router} />);
    expect(page).toHaveBeenCalledTimes(1);
    await userEvent.setup().click(screen.getByRole('link', { name: 'On' }));
    expect(await screen.findByText('Glossary')).toBeInTheDocument();
    expect(page).toHaveBeenCalledTimes(2);
  });
});
