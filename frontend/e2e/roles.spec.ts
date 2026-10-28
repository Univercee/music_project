import { expect, test, type Page } from '@playwright/test';

import { API, AUTHOR, registerViaApi, ROOT, setRoleOnServer, signIn, uniqueEmail } from './helpers';

/** The sections the bar shows, in order. */
const sections = (page: Page) =>
  page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link');

test('a student gets the interface for learning, and lands on the hub', async ({ page, request }) => {
  const email = uniqueEmail();
  await registerViaApi(request, email);
  await signIn(page, email);

  await expect(page).toHaveURL(/\/$/);
  await expect(sections(page)).toHaveText(['Hub', 'History', 'Glossary', 'Help']);
  await expect(page.getByRole('complementary')).toHaveCount(0);
  // No label in the bar: this is the interface everybody knows.
  await expect(page.getByRole('banner').getByText('Student')).toHaveCount(0);

  // The pages of the other interfaces are not part of this one.
  for (const path of ['/studio', '/teaching', '/moderation', '/access']) {
    await page.goto(path);
    await expect(page).toHaveURL(/\/$/);
  }
});

test('a teacher gets the studio first, and learns as well', async ({ page }) => {
  await signIn(page, AUTHOR.email, AUTHOR.password);

  await expect(page).toHaveURL(/\/studio$/);
  await expect(sections(page)).toHaveText(['Studio', 'Students', 'Hub', 'History', 'Glossary', 'Help']);
  await expect(page.getByRole('banner').getByText('Teacher')).toBeVisible();

  for (const path of ['/moderation', '/access']) {
    await page.goto(path);
    await expect(page).toHaveURL(/\/studio$/);
  }
});

test('an admin gets moderation, and neither a studio nor a history', async ({ page, request }) => {
  const email = uniqueEmail();
  const headers = await registerViaApi(request, email, 'teacher');
  setRoleOnServer(email, 'admin');
  // One role: the teacher this account was is gone, in the API as in the interface.
  expect((await request.get(`${API}/authoring`, { headers })).status()).toBe(403);

  await signIn(page, email);
  await expect(page).toHaveURL(/\/moderation$/);
  await expect(sections(page)).toHaveText(['Moderation', 'Feedback', 'Hub', 'Glossary', 'Help']);
  await expect(page.getByRole('banner').getByText('Administrator')).toBeVisible();
  // Those who work in tables have their sections down the side of the page, not in the bar.
  await expect(page.getByRole('complementary').getByRole('link')).toHaveCount(5);
  // The bar's only link is the logo, which leads to the front page.
  await expect(page.getByRole('banner').getByRole('link')).toHaveCount(1);
  await expect(page.getByRole('banner').getByRole('link')).toHaveAccessibleName(/front page/);

  for (const path of ['/studio', '/history', '/access']) {
    await page.goto(path);
    await expect(page).toHaveURL(/\/moderation$/);
  }
  // What is published stays in view: that is what an admin hands over for moderation.
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1, name: 'Hub' })).toBeVisible();
});

test('root gets the accounts and moderation', async ({ page }) => {
  await signIn(page, ROOT.email, ROOT.password);

  await expect(page).toHaveURL(/\/access$/);
  // Root goes everywhere: the tools of the developers are among its sections.
  await expect(sections(page)).toHaveText(['Access', 'Moderation', 'Feedback', 'Hub', 'Help', 'SEO', 'Tools']);
  await expect(page.getByRole('banner').getByText('Root')).toBeVisible();
  await expect(page.getByRole('complementary').getByRole('link')).toHaveCount(7);
  await expect(page.getByRole('banner').getByRole('link')).toHaveCount(1);
  await expect(
    page.getByRole('complementary').getByRole('link', { name: 'Access' }),
  ).toHaveAttribute('aria-current', 'page');

  await page.goto('/studio');
  await expect(page).toHaveURL(/\/access$/);
  await page.getByRole('link', { name: 'Moderation' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Moderation' })).toBeVisible();
});

test('a developer gets the tools, and no part of the product', async ({ page, request }) => {
  const email = uniqueEmail();
  const headers = await registerViaApi(request, email);
  setRoleOnServer(email, 'developer');
  // Nothing of the product is a developer's, in the API as in the interface.
  expect((await request.get(`${API}/authoring`, { headers })).status()).toBe(403);
  expect((await request.get(`${API}/moderation/cases`, { headers })).status()).toBe(403);

  await signIn(page, email);
  await expect(page).toHaveURL(/\/portal$/);
  await expect(sections(page)).toHaveText(['Tools']);
  await expect(page.getByRole('banner').getByText('Developer')).toBeVisible();
  // At one address the tools have no gateway in front of them: the page says so, and
  // offers what the application itself serves.
  await expect(page.getByText(/This installation is at one address/)).toBeVisible();
  await expect(page.getByRole('link', { name: /API reference/ })).toBeVisible();

  for (const path of ['/', '/studio', '/history', '/moderation', '/access']) {
    await page.goto(path);
    await expect(page).toHaveURL(/\/portal$/);
  }
});
