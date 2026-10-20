import { expect, test, type APIRequestContext } from '@playwright/test';

import {
  API,
  authoringOf,
  createLessonViaApi,
  registerViaApi,
  ROOT,
  ROOT_CONFIRMED,
  setRoleOnServer,
  signIn,
  signInViaApi,
  uniqueEmail,
} from './helpers';

type Headers = Record<string, string>;


/**
 * A teacher's own public lesson, made over the API: something to moderate that no
 * other test uses. Returns its address.
 */
async function publishLesson(request: APIRequestContext, teacher: Headers, title: string) {
  const lesson = await createLessonViaApi(request, teacher, title);
  const published = await request.put(`${authoringOf(lesson)}/publication`, {
    headers: teacher,
    data: { visibility: 'public' },
  });
  expect(published.ok()).toBe(true);
  return lesson;
}

/** An admin made on the server, with exactly the permissions root then gives it. */
async function makeAdmin(request: APIRequestContext, permissions: string[]): Promise<string> {
  const email = uniqueEmail();
  const headers = await registerViaApi(request, email);
  const me = (await (await request.get(`${API}/users/me`, { headers })).json()) as { id: string };
  setRoleOnServer(email, 'admin');
  if (permissions.length > 0) {
    const root = await signInViaApi(request, ROOT.email, ROOT.password);
    const granted = await request.put(`${API}/access/users/${me.id}/permissions`, {
      headers: { ...root, ...ROOT_CONFIRMED },
      data: { permissions },
    });
    expect(granted.ok()).toBe(true);
  }
  return email;
}

test('an admin reports a lesson, a moderator blocks it, and the block is lifted', async ({
  page,
  browser,
  request,
}) => {
  const id = `mod-${crypto.randomUUID().slice(0, 8)}`;
  const title = `Reported ${id}`;
  const teacherEmail = uniqueEmail();
  const teacher = await registerViaApi(request, teacherEmail, 'teacher');
  const lesson = await publishLesson(request, teacher, title);
  const adminEmail = await makeAdmin(request, []);
  const moderatorEmail = await makeAdmin(request, ['moderation.content.decide']);
  const learner = await registerViaApi(request, uniqueEmail());
  const visible = async () =>
    (await request.get(`${API}/content/${lesson}`, { headers: learner })).status();

  // --- an ordinary admin can send it to moderation, and nothing more
  await signIn(page, adminEmail);
  await page.goto(`/${lesson}`);
  await page.getByRole('button', { name: 'Send to moderation' }).click();
  await page.getByLabel('Why it should be looked at').fill('Looks copied');
  await page.getByRole('button', { name: 'Send', exact: true }).click();
  await expect(page.getByText('Sent to moderation.')).toBeVisible();

  await page.getByRole('link', { name: 'Moderation' }).click();
  // The cases are a table; a case is its row, with what can be done about it under it.
  const waiting = page.getByRole('table', { name: 'Cases' });
  await expect(waiting.getByRole('columnheader')).toHaveText([
    'What it is about',
    'Reason',
    'Reported',
    'Decision',
  ]);
  const card = waiting.getByRole('row').filter({ hasText: title });
  await expect(card).toContainText('Looks copied');
  await expect(waiting.getByText(/deciding cases of this kind takes a permission/)).toBeVisible();
  await expect(waiting.getByRole('button', { name: 'Block' })).toHaveCount(0);
  // Reported is not decided: learners still have the lesson.
  expect(await visible()).toBe(200);

  // --- an admin with the permission decides
  const context = await browser.newContext();
  const moderator = await context.newPage();
  await signIn(moderator, moderatorEmail);
  await moderator.getByRole('link', { name: 'Moderation' }).click();
  const cases = moderator.getByRole('table', { name: 'Cases' });
  // The decision is in the row right under the case it is about.
  const open = cases.locator('tr', { hasText: title }).locator('+ tr');
  await open.getByLabel('Note for the user or author').fill('Remove the copied part');
  await open.getByRole('button', { name: 'Block' }).click();
  // Decided cases leave the list of those waiting.
  await expect(cases.getByRole('row').filter({ hasText: title })).toHaveCount(0);
  await moderator.getByRole('tab', { name: 'Decided' }).click();
  const decided = cases.getByRole('row').filter({ hasText: title });
  await expect(decided).toContainText('Blocked');
  await expect(decided).toContainText('Remove the copied part');

  // Blocked: gone for learners, in the hub and by its address.
  expect(await visible()).toBe(404);
  const hub = (await (await request.get(`${API}/catalog?q=${id}`, { headers: learner })).json()) as {
    items: unknown[];
  };
  expect(hub.items).toHaveLength(0);

  // --- its author still has it and is told why
  const authorContext = await browser.newContext();
  const author = await authorContext.newPage();
  await signIn(author, teacherEmail);
  await author.goto(`/studio/${lesson}`);
  await expect(author.getByText('Blocked by a moderator')).toBeVisible();
  await expect(author.getByText('Reason: Remove the copied part')).toBeVisible();
  await expect(author.getByLabel('Title (EN)')).toHaveValue(title); // and can still edit it

  // --- an ordinary admin cannot lift the block; the moderator can
  const adminHeaders = await signInViaApi(request, adminEmail);
  const refused = await request.post(`${API}/moderation/blocks/lesson/${lesson}/lift`, {
    headers: adminHeaders,
    data: {},
  });
  expect(refused.status()).toBe(403);
  const moderatorHeaders = await signInViaApi(request, moderatorEmail);
  const lifted = await request.post(`${API}/moderation/blocks/lesson/${lesson}/lift`, {
    headers: moderatorHeaders,
    data: { note: 'Fixed' },
  });
  expect(lifted.ok()).toBe(true);
  expect(await visible()).toBe(200);

  await context.close();
  await authorContext.close();
});

test('a blocked user is signed out and cannot come back until the block is lifted', async ({
  page,
  browser,
  request,
}) => {
  const email = uniqueEmail();
  await registerViaApi(request, email);
  const adminEmail = await makeAdmin(request, ['moderation.users.decide']);

  const context = await browser.newContext();
  const victim = await context.newPage();
  await signIn(victim, email);

  // The admin finds the account, reports it and, holding the permission, blocks it.
  await signIn(page, adminEmail);
  await page.getByRole('link', { name: 'Moderation' }).click();
  await page.getByLabel('Name or e-mail').fill(email);
  const row = page.getByRole('table', { name: 'Users' }).getByRole('row').filter({ hasText: email });
  await row.getByRole('button', { name: 'Send to moderation' }).click();
  await row.getByLabel('Why it should be looked at').fill('Abusive messages');
  await row.getByRole('button', { name: 'Send', exact: true }).click();
  await expect(row.getByText('Under review')).toBeVisible();

  const card = page
    .getByRole('table', { name: 'Cases' })
    .locator('tr', { hasText: 'Abusive messages' })
    .locator('+ tr');
  await card.getByRole('button', { name: 'Block' }).click();
  await expect(row.getByText('Blocked', { exact: true })).toBeVisible();

  // Their open session ends with the next thing they ask the server for: the public hub
  // they were on stays, as a visitor sees it, and signing in says why it does not work.
  await victim.reload();
  await expect(victim.getByRole('banner').getByRole('link', { name: 'Sign in' })).toBeVisible();
  await expect(victim.getByRole('button', { name: 'Account' })).toHaveCount(0);
  await victim.goto('/login');
  await victim.getByLabel('E-mail').fill(email);
  await victim.getByLabel('Password', { exact: true }).fill('correct horse battery staple');
  await victim.getByRole('button', { name: 'Sign in' }).click();
  await expect(victim.getByText('This account is blocked.')).toBeVisible();

  // Lifted by the same admin: they can sign in again.
  await row.getByRole('button', { name: 'Lift the block' }).click();
  await expect(row.getByRole('button', { name: 'Send to moderation' })).toBeVisible();
  await victim.getByRole('button', { name: 'Sign in' }).click();
  await expect(victim.getByRole('heading', { level: 1, name: 'Hub' })).toBeVisible();
  await context.close();
});
