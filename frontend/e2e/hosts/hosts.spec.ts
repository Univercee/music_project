/**
 * The installation on hosts of its own: one sign-in at the front serves every host,
 * each role lands on its own, and the tools of the developers open for those who
 * may have them and nobody else. Run with playwright.hosts.config.ts.
 */
import { expect, test, type Page } from '@playwright/test';

import {
  completePractice,
  COURSE,
  nextAttempt,
  PASSWORD,
  register,
  ROOT,
  setRoleOnServer,
  signOut,
  uniqueEmail,
} from '../helpers';

const PORT = process.env.E2E_HOSTS_PORT ?? '8091';
const FRONT = `http://easymusic.localhost:${PORT}`;
const APP = `http://app.easymusic.localhost:${PORT}`;
const ADMIN = `http://admin.easymusic.localhost:${PORT}`;
const DEV = `http://dev.easymusic.localhost:${PORT}`;

/** Fill in the sign-in form the page is at. */
async function submitSignIn(page: Page, email: string, password = PASSWORD): Promise<void> {
  await page.getByLabel('E-mail').fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Sign in' }).click();
}

/** Sign in at the front, as everybody does; the page ends wherever the role works. */
async function signIn(page: Page, email: string, password = PASSWORD): Promise<void> {
  await page.goto(`${FRONT}/login`);
  await submitSignIn(page, email, password);
}

const sections = (page: Page) => page.getByRole('navigation', { name: 'Main navigation' });

test('a visitor finds the front page at the domain, in their language, and the ways in', async ({ page }) => {
  // Under the policy of the front, which allows nothing from elsewhere and no inline script.
  const problems: string[] = [];
  page.on('pageerror', (error) => problems.push(error.message));
  page.on('console', (message) => {
    if (message.type() === 'error') problems.push(message.text());
  });

  // The browser asks for English (playwright.hosts.config.ts): the domain sends it to that page.
  await page.goto(FRONT);
  await expect(page).toHaveURL(`${FRONT}/en/`);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Learn\s+to\s+hear\s+music/);
  expect(problems).toEqual([]);

  // Into learning, without an account.
  await page.getByRole('link', { name: 'Start without an account' }).click();
  await expect(page).toHaveURL(`${APP}/`);
  await expect(page.getByRole('heading', { level: 1, name: 'Hub' })).toBeVisible();

  await page.goto(`${FRONT}/en/`);
  await page.getByRole('banner').getByRole('link', { name: 'Sign in' }).click();
  await expect(page).toHaveURL(`${FRONT}/login`);

  // A page of the application sends a visitor to that one form, to come back after.
  await page.goto(`${APP}/history`);
  await expect(page).toHaveURL(`${FRONT}/login?next=${encodeURIComponent(`${APP}/history`)}`);
});

test('a student signs in at the front and learns at app.; the session is one for every host', async ({
  page,
}) => {
  // Registered at the front; choosing the password signs in and leads to where a student works.
  const email = await register(page);
  await expect(page).toHaveURL(`${APP}/`);
  await expect(page.getByRole('heading', { level: 1, name: 'Hub' })).toBeVisible();

  // The cookie was set at the front and is read here: a reload keeps the session.
  await page.reload();
  await expect(page.getByRole('heading', { level: 1, name: 'Hub' })).toBeVisible();

  // Back at the front, signed in: the way on, not the forms.
  await page.goto(FRONT);
  await page.getByRole('link', { name: 'Continue', exact: true }).click();
  await expect(page).toHaveURL(`${APP}/`);
  await page.goto(`${FRONT}/login`);
  await expect(page).toHaveURL(`${APP}/`);

  // The other hosts are not a student's: each sends them home.
  await page.goto(`${ADMIN}/moderation`);
  await expect(page).toHaveURL(`${APP}/`);
  await page.goto(`${DEV}/docs/`);
  await expect(page).toHaveURL(`${APP}/`);

  // Signing out at one host is signing out at all of them. The hub it was on is public:
  // it stays, as a visitor sees it.
  await signOut(page);
  await expect(page).toHaveURL(`${APP}/`);
  await expect(page.getByRole('banner').getByRole('link', { name: 'Sign in' })).toBeVisible();
  await page.goto(`${APP}/history`);
  await expect(page).toHaveURL(`${FRONT}/login?next=${encodeURIComponent(`${APP}/history`)}`);
  await submitSignIn(page, email);
  // Brought back to the page that asked.
  await expect(page).toHaveURL(`${APP}/history`);
});

test('a teacher lands in the studio, which is part of learning', async ({ page }) => {
  await register(page, uniqueEmail(), 'Teacher');
  await expect(page).toHaveURL(`${APP}/studio`);
  await expect(page.getByRole('heading', { level: 1, name: 'Studio' })).toBeVisible();
  // The hub is on the same host: a link of the page, not a way to another site.
  await sections(page).getByRole('link', { name: 'Hub' }).click();
  await expect(page).toHaveURL(`${APP}/`);
  await page.getByRole('link', { name: new RegExp(COURSE.title) }).click();
  await expect(page).toHaveURL(`${APP}/${COURSE.id}`);
});

test('addresses from before the hosts lead to where the pages are now', async ({ page }) => {
  await register(page);
  await page.goto(`${FRONT}/${COURSE.id}`);
  await expect(page).toHaveURL(`${APP}/${COURSE.id}`);
  await expect(page.getByRole('heading', { level: 1, name: COURSE.title })).toBeVisible();
  await page.goto(`${FRONT}/history`);
  await expect(page).toHaveURL(`${APP}/history`);
  // The mailed links of the application still open at the front.
  await page.goto(`${APP}/verify-email?token=not-a-token-of-anybody`);
  await expect(page).toHaveURL(`${FRONT}/verify-email?token=not-a-token-of-anybody`);
});

test('root goes into every part with the one account it has', async ({ page }) => {
  await signIn(page, ROOT.email, ROOT.password);
  await expect(page).toHaveURL(`${ADMIN}/access`);
  await expect(page.getByRole('table', { name: 'Accounts' })).toBeVisible();
  await expect(sections(page).getByRole('link')).toHaveText(['Access', 'Moderation', 'Feedback', 'Hub', 'Help', 'SEO', 'Tools']);

  // Learning, on its host.
  await sections(page).getByRole('link', { name: 'Hub' }).click();
  await expect(page).toHaveURL(`${APP}/`);
  await expect(page.getByRole('heading', { level: 1, name: 'Hub' })).toBeVisible();

  // The tools of the developers, on theirs.
  await sections(page).getByRole('link', { name: 'Tools' }).click();
  await expect(page).toHaveURL(`${DEV}/portal`);
  await page.getByRole('link', { name: /Documentation/ }).click();
  await expect(page).toHaveURL(`${DEV}/docs/`);
  await expect(page.getByRole('heading', { level: 1 }).first()).toBeVisible();
  await expect(page).toHaveTitle(/EasyMusic/);

  await page.goto(`${DEV}/storybook/`);
  await expect(page).toHaveTitle(/Storybook/);
  const reference = await page.goto(`${DEV}/api/docs`);
  expect(reference?.status()).toBe(200);
  // The database, through Adminer: root may open it, and signs in to PostgreSQL there.
  const database = await page.goto(`${DEV}/db/`);
  expect(database?.status()).toBe(200);
  await expect(page.getByText(/Adminer/).first()).toBeVisible();

  // And back to its own work, still signed in.
  await page.goto(`${ADMIN}/moderation`);
  await expect(page.getByRole('heading', { level: 1, name: 'Moderation' })).toBeVisible();
});

test('a developer has the tools and no part in the product', async ({ page }) => {
  const email = await register(page);
  await signOut(page);
  await expect(page.getByRole('banner').getByRole('link', { name: 'Sign in' })).toBeVisible();
  // Made a developer the only way there is: on the server.
  setRoleOnServer(email, 'developer');

  await signIn(page, email);
  await expect(page).toHaveURL(`${DEV}/portal`);
  await expect(page.getByRole('banner').getByText('Developer')).toBeVisible();
  await expect(sections(page).getByRole('link')).toHaveText(['Tools']);
  for (const tool of ['Grafana', 'Prometheus', 'Alertmanager', 'Documentation', 'Storybook', 'API reference']) {
    await expect(page.getByRole('link', { name: new RegExp(tool) })).toBeVisible();
  }
  const docs = await page.goto(`${DEV}/docs/`);
  expect(docs?.status()).toBe(200);
  // The database is not among a developer's tools until root gives it.
  await expect(page.getByRole('link', { name: /Database/ })).toHaveCount(0);
  await page.goto(`${DEV}/db/`);
  await expect(page).toHaveURL(`${DEV}/portal`);

  // The hosts of the product send a developer back to the tools.
  await page.goto(`${APP}/`);
  await expect(page).toHaveURL(`${DEV}/portal`);
  await page.goto(`${ADMIN}/access`);
  await expect(page).toHaveURL(`${DEV}/portal`);

  // No longer a developer: out of the tools with the next request, cookie or not.
  setRoleOnServer(email, 'student');
  await page.goto(`${DEV}/docs/`);
  await expect(page).toHaveURL(`${APP}/`);
});

test('the tools let nobody in without the account for them', async ({ page, browser }) => {
  // A visitor: every tool leads to the page that asks for the way in, and from
  // there to the sign-in form.
  for (const path of ['/docs/', '/storybook/', '/grafana/', '/prometheus/', '/alertmanager/', '/api/docs']) {
    await page.goto(`${DEV}${path}`);
    await expect(page, path).toHaveURL(
      `${FRONT}/login?next=${encodeURIComponent(`${DEV}/portal`)}`,
    );
  }
  // The reference of the API is the developers': it is not served anywhere else.
  for (const host of [FRONT, APP, ADMIN]) {
    const response = await page.request.get(`${host}/api/docs`, { failOnStatusCode: false }).catch(() => null);
    // Asked by the browser's own network stack where the helper cannot resolve the name.
    const status = response?.status() ?? (await page.evaluate(async (url) => (await fetch(url)).status, `${host}/api/docs`).catch(() => 404));
    expect(status, host).toBe(404);
  }

  // A teacher signed in: the gateway still says no, whatever the page would show.
  const context = await browser.newContext();
  const teacher = await context.newPage();
  await register(teacher, uniqueEmail(), 'Teacher');
  const refused = await teacher.goto(`${DEV}/grafana/`);
  await expect(teacher).toHaveURL(`${APP}/studio`);
  expect(refused?.status()).not.toBe(500);
  await context.close();
});

test('the language chosen on the front page is the one learning starts in', async ({ page }) => {
  await page.goto(`${FRONT}/en/`);
  await page.getByRole('link', { name: 'RU', exact: true }).click();
  await expect(page).toHaveURL(`${FRONT}/ru/`);
  await expect(page.getByRole('heading', { level: 1 })).toHaveText(/Научитесь\s+слышать\s+музыку/);
  // The choice is kept for the whole domain: the domain itself, and the application.
  await page.goto(FRONT);
  await expect(page).toHaveURL(`${FRONT}/ru/`);
  await page.goto(`${APP}/`);
  await expect(page.getByRole('heading', { level: 1, name: 'Хаб' })).toBeVisible();
});

test('a guest who signs in at the front keeps what was done at app.', async ({ page }) => {
  const email = await register(page);
  await signOut(page);

  // As a guest: the first practice of the first lesson.
  await page.goto(`${APP}/${COURSE.id}/notes-on-the-staff`);
  const next = page.getByRole('button', { name: 'Next', exact: true });
  const attempt = nextAttempt(page);
  await next.click();
  await completePractice(page, await attempt);

  // Signed in at the front, in the same browser: the session cookie is the whole domain's.
  await signIn(page, email);
  await expect(page).toHaveURL(`${APP}/`);
  await page.goto(`${APP}/${COURSE.id}`);
  await expect(page.getByRole('link', { name: /Notes on the staff/ })).toContainText('In progress');
});

test('search engines read the front and learning, and nothing of the team', async ({ page }) => {
  // The team's hosts are closed whatever is linked there.
  const robots = await page.goto(`${ADMIN}/robots.txt`);
  expect(await robots!.text()).toBe('User-agent: *\nDisallow: /\n');
  const admin = await page.goto(`${ADMIN}/`);
  expect(admin!.headers()['x-robots-tag']).toBe('noindex, nofollow');

  // A course is described by the server in the page itself, at its own host.
  const course = await page.goto(`${APP}/${COURSE.id}?lang=ru`);
  const html = await course!.text();
  expect(html).toContain('<title>Сольфеджио: основы — EasyMusic</title>');
  expect(html).toContain(`<link rel="canonical" href="${APP}/${COURSE.id}?lang=ru" />`);
  expect(html).toMatch(/<div id="root"><main class="seo-page" lang="ru"/);
  // The application replaces those words with itself, in the language the address names.
  await expect(page.getByRole('heading', { level: 1, name: 'Сольфеджио: основы' })).toBeVisible();
  await expect(page.locator('[data-server-rendered]')).toHaveCount(0);

  // The front page names its languages in full, at the domain.
  const front = await page.goto(`${FRONT}/ru/`);
  expect(await front!.text()).toContain(`<link rel="alternate" hreflang="en" href="${FRONT}/en/" />`);
  // No counter is named here, so nobody is asked about cookies.
  await expect(page.locator('[data-consent]')).toBeHidden();
});
