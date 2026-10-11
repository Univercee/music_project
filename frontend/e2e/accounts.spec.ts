import { expect, test } from '@playwright/test';

import {
  API,
  confirmationToken,
  openSettings,
  PASSWORD,
  register,
  registerViaApi,
  ROOT,
  signIn,
  signInViaApi,
  uniqueEmail,
} from './helpers';

test('a new account signs in only after opening the link from its mail', async ({ page }) => {
  const email = uniqueEmail();
  await page.goto('/register');
  await page.getByLabel('Your name').fill('Test Teacher');
  await page.getByLabel('E-mail').fill(email);
  await page.getByLabel('Password').fill(PASSWORD);
  await page.getByRole('radio', { name: /Teacher/ }).check();
  await page.getByRole('button', { name: 'Create account' }).click();
  await expect(page.getByText(`We sent a confirmation link to ${email}.`)).toBeVisible();

  // Too early: the account exists, but its address is not confirmed.
  await page.goto('/login');
  await page.getByLabel('E-mail').fill(email);
  await page.getByLabel('Password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByText(/Confirm your e-mail first/)).toBeVisible();

  // The mail can be asked for again; the link from the latest one is the one that works.
  await page.getByRole('button', { name: 'Send the mail again' }).click();
  await expect(page.getByText(/a new mail is on its way/)).toBeVisible();

  // Open the link the way a person would: in the browser.
  await page.goto(`/verify-email?token=${await confirmationToken(page.request, email)}`);
  await expect(page.getByText('Your e-mail is confirmed. You can sign in now.')).toBeVisible();

  await page.getByRole('link', { name: 'Sign in' }).click();
  await page.getByLabel('E-mail').fill(email);
  await page.getByLabel('Password').fill(PASSWORD);
  await page.getByRole('button', { name: 'Sign in' }).click();
  // A teacher's interface opens with the studio.
  await expect(page.getByRole('heading', { level: 1, name: 'Studio' })).toBeVisible();

  // The role chosen at registration is the one the account has.
  await openSettings(page);
  await expect(page.getByText('Your role: Teacher')).toBeVisible();
});

test('a student can become a teacher later', async ({ page }) => {
  await register(page);
  await openSettings(page);
  await expect(page.getByText('Your role: Student', { exact: true })).toBeVisible();
  await page.getByRole('button', { name: 'Become a teacher' }).click();
  await expect(page.getByText('Your role: Teacher')).toBeVisible();
  await page.reload();
  await expect(page.getByText('Your role: Teacher')).toBeVisible();
});

test('root gives an account the admin role and decides what it may do', async ({
  page,
  request,
}) => {
  const email = uniqueEmail();
  const learner = await registerViaApi(request, email);
  const me = async () =>
    (await (await request.get(`${API}/users/me`, { headers: learner })).json()) as {
      role: string;
      permissions: string[];
    };

  await signIn(page, ROOT.email, ROOT.password);
  await page.getByRole('link', { name: 'Access' }).click();
  await page.getByLabel('Name or e-mail').fill(email);
  const card = page.getByRole('listitem').filter({ hasText: email });
  await expect(card.getByRole('radio', { name: 'Student' })).toBeChecked();

  // An ordinary admin: the role, and no permission to decide anything.
  // The boxes show what the server holds, so they change a moment after the click.
  await card.getByRole('radio', { name: 'Administrator' }).click();
  await expect(card.getByRole('radio', { name: 'Administrator' })).toBeChecked();
  // One role: the account is no longer a student.
  await expect(card.getByRole('radio', { name: 'Student' })).not.toBeChecked();
  await expect(card.getByText('What this administrator may decide')).toBeVisible();
  // The choice is shown at once; the server follows a moment later.
  await expect.poll(async () => (await me()).role).toBe('admin');
  expect((await me()).permissions).toEqual([]);

  await card.getByRole('checkbox', { name: 'Block and unblock users' }).click();
  await expect.poll(async () => (await me()).permissions).toEqual(['moderation.users.decide']);

  // Taking the role away takes the permission with it, without a new sign-in.
  await card.getByRole('radio', { name: 'Student' }).click();
  await expect.poll(async () => (await me()).role).toBe('student');
  expect((await me()).permissions).toEqual([]);
});

test('nobody but root reaches the accounts, in the app or over the API', async ({
  page,
  request,
}) => {
  const email = uniqueEmail();
  const teacher = await registerViaApi(request, email, 'teacher');
  const refused = await request.get(`${API}/access/users`, { headers: teacher });
  expect(refused.status()).toBe(403);
  expect(((await refused.json()) as { error: { code: string } }).error.code).toBe('root_required');

  await signIn(page, email);
  await expect(page.getByRole('link', { name: 'Access' })).toHaveCount(0);
  // A page of another role's interface sends a teacher back to their own.
  await page.goto('/access');
  await expect(page).toHaveURL(/\/studio$/);

  // Root holds every permission; its one role is root.
  const root = await signInViaApi(request, ROOT.email, ROOT.password);
  const account = (await (await request.get(`${API}/users/me`, { headers: root })).json()) as {
    role: string;
    permissions: string[];
  };
  expect(account.role).toBe('root');
  expect(account.permissions).toHaveLength(3);
});
