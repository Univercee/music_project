/**
 * Public lessons without an account: anybody reads them, a guest does them, and what the
 * guest did is the account's once the same browser registers. And the static front page
 * beside the application, at one address: /<language>/.
 */
import { expect, test } from '@playwright/test';

import { API, completePractice, COURSE, nextAttempt, register } from './helpers';

test('a visitor learns without an account, and registering keeps what was done', async ({ page }) => {
  // The hub is the first page, and it asks nobody to sign in.
  await page.goto('/');
  await expect(page.getByRole('heading', { level: 1, name: 'Hub' })).toBeVisible();
  await expect(page.getByRole('banner').getByRole('link', { name: 'Sign in' })).toBeVisible();
  await page.getByRole('link', { name: new RegExp(COURSE.title) }).click();
  await expect(page.getByRole('heading', { level: 1, name: COURSE.title })).toBeVisible();
  // It says that this can be done without an account, and how to keep it.
  await expect(page.getByText(/Public lessons and tests need no account/)).toBeVisible();

  const first = page.getByRole('link', { name: /Notes on the staff/ });
  await expect(first).toContainText('Not started');
  await first.click();
  const next = page.getByRole('button', { name: 'Next', exact: true });
  await expect(page.getByRole('heading', { level: 1, name: 'The staff' })).toBeVisible();
  await next.click();

  // The first answer makes a guest: one, before the attempt.
  const guest = page.waitForResponse((response) => new URL(response.url()).pathname === `${API}/auth/guest`);
  const attempt = nextAttempt(page);
  await next.click();
  expect((await guest).ok()).toBe(true);
  await completePractice(page, await attempt);

  // Pages that need an account send a guest to sign in, which is what keeps its work.
  await page.goto('/history');
  await expect(page).toHaveURL(/\/login/);

  // Registering in this same browser: the guest's work becomes the account's.
  await register(page);
  await page.goto(`/${COURSE.id}`);
  await expect(page.getByRole('link', { name: /Notes on the staff/ })).toContainText('In progress');
  await expect(page.getByText(/Public lessons and tests need no account/)).toHaveCount(0);
});

test('the static front page is beside the application, a page per language', async ({ page, baseURL }) => {
  const own = new URL(baseURL!).host;
  const problems: string[] = [];
  page.on('pageerror', (error) => problems.push(error.message));
  page.on('console', (message) => {
    if (message.type() === 'error') problems.push(message.text());
  });
  page.on('request', (request) => {
    const url = new URL(request.url());
    if (url.protocol.startsWith('http') && url.host !== own) problems.push(`elsewhere: ${request.url()}`);
  });

  for (const [language, title] of [
    ['en', /Learn\s+to\s+hear\s+music/],
    ['ru', /Научитесь\s+слышать\s+музыку/],
    ['zh', /学会/],
  ] as const) {
    await page.goto(`/${language}/`);
    await expect(page.locator('html')).toHaveAttribute('lang', language);
    await expect(page.getByRole('heading', { level: 1 })).toHaveText(title);
  }
  // Into the application: the hub, at one address.
  await page.goto('/en/');
  await page.getByRole('link', { name: 'Start without an account' }).click();
  await expect(page).toHaveURL(/\/$/);
  await expect(page.getByRole('heading', { level: 1, name: 'Hub' })).toBeVisible();
  // Everything came from this installation (the policy allows nothing else), and nothing failed.
  expect(problems).toEqual([]);
});
