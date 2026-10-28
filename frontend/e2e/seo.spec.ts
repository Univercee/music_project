/**
 * What search engines read at one address (docs/seo.md). The stack of these tests may not
 * be indexed (APP_SEO_INDEXING is off), which is what it says; the pages are described
 * all the same.
 */
import { expect, test } from '@playwright/test';

import { COURSE, lessonOf } from './helpers';

test('an installation that may not be indexed says so, and has no sitemap', async ({ request }) => {
  const robots = await request.get('/robots.txt');
  expect(robots.headers()['content-type']).toContain('text/plain');
  expect(await robots.text()).toBe('User-agent: *\nDisallow: /\n');
  expect((await request.get('/sitemap.xml')).status()).toBe(404);
  // The parts of the page come only through the gateway's own requests.
  expect((await request.get('/_seo/head')).status()).toBe(404);
});

test('a lesson is described in the page the gateway serves', async ({ request, page }) => {
  const html = await (await request.get(`/${lessonOf('notes-on-the-staff')}?lang=en`)).text();
  expect(html).toContain('<title>Notes on the staff · Solfeggio: the basics — EasyMusic</title>');
  expect(html).toContain('<meta name="robots" content="noindex, nofollow" />');
  expect(html).toContain('"@type":"LearningResource"');
  expect(html).toContain('<h1>Notes on the staff</h1>');
  expect(html).not.toContain('{{note:');

  // The application starts over it and names the tab itself.
  await page.goto(`/${COURSE.id}`);
  await expect(page.getByRole('heading', { level: 1, name: COURSE.title })).toBeVisible();
  await expect(page).toHaveTitle(`${COURSE.title} — EasyMusic`);
});

test('the privacy policy is a page of the static site, in every language', async ({ page }) => {
  await page.goto('/ru/privacy/');
  await expect(page.getByRole('heading', { level: 1, name: 'Политика конфиденциальности' })).toBeVisible();
  await page.getByRole('link', { name: 'EN' }).click();
  await expect(page).toHaveURL(/\/en\/privacy\/$/);
  await expect(page.getByRole('heading', { level: 1, name: 'Privacy policy' })).toBeVisible();
});
