import { expect, test } from '@playwright/test';

import {
  API,
  choosePassword,
  confirmationToken,
  MAIL,
  openSettings,
  PASSWORD,
  register,
  registerViaApi,
  setRoleOnServer,
  requestAccount,
  ROOT,
  signIn,
  signInViaApi,
  signOut,
  uniqueEmail,
} from './helpers';

test('a new account chooses its password behind the link from its mail', async ({ page }) => {
  const email = uniqueEmail();
  // The form asks for an address, a name and a role, and for no password.
  await page.goto('/register');
  await expect(page.getByLabel('Password', { exact: true })).toHaveCount(0);
  await expect(page.getByLabel('Your name in addresses')).toHaveCount(0);
  await requestAccount(page, email, 'Teacher', 'Test Teacher');
  await expect(page.getByText(`If ${email} has no account yet, we have mailed it a link.`)).toBeVisible();

  // Too early: there is no password to sign in with, whatever is typed.
  await page.goto('/login');
  await page.getByLabel('E-mail').fill(email);
  await page.getByLabel('Password', { exact: true }).fill(PASSWORD);
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByText('Wrong e-mail or password.')).toBeVisible();

  // Open the link the way a person would: in the browser. Choosing the password there
  // signs in, and a teacher's interface opens with the studio.
  const token = await confirmationToken(page.request, email);
  // A name somebody else has cannot be taken: the official account's, here.
  await page.goto(`/verify-email?token=${token}`);
  const name = page.getByLabel('Your name in addresses');
  await expect(name).toHaveValue(/^test-teacher(-\d+)?$/); // made from "Test Teacher"
  await name.fill('easymusic');
  await expect(page.getByText('Somebody already has this name.')).toBeVisible();
  await expect(page.getByRole('button', { name: 'Save and sign in' })).toBeDisabled();
  // One of their own, chosen with the password.
  const handle = `maestro-${crypto.randomUUID().slice(0, 8)}`;
  await choosePassword(page, email, PASSWORD, handle);
  await expect(page.getByRole('heading', { level: 1, name: 'Studio' })).toBeVisible();

  // The role chosen at registration is the one the account has, and the name chosen
  // behind the link is the one in its addresses.
  await openSettings(page);
  await expect(page.getByText('Your role: Teacher')).toBeVisible();
  await expect(page.getByText(`Your name in addresses: ${handle}.`)).toBeVisible();

  // The session survives a reload, and the password works on its own afterwards.
  await page.reload();
  await expect(page.getByText('Your role: Teacher')).toBeVisible();
  await signOut(page);
  await expect(page.getByRole('heading', { name: 'Sign in' })).toBeVisible();
  await page.getByLabel('E-mail').fill(email);
  await page.getByLabel('Password', { exact: true }).fill(PASSWORD);
  await page.getByRole('button', { name: 'Sign in' }).click();
  // Back on the page the sign-out happened on.
  await expect(page.getByText('Your role: Teacher')).toBeVisible();

  // The link worked once.
  await page.goto(`/verify-email?token=${token}`);
  await expect(page.getByText(/invalid, already used or expired/)).toBeVisible();
});

test('registering an address again neither tells that it is taken nor changes its account', async ({
  page,
  request,
}) => {
  const email = uniqueEmail();
  await registerViaApi(request, email);
  const mails = async () => {
    const query = encodeURIComponent(`to:"${email}"`);
    const found = await request.get(`${MAIL}/api/v1/search?query=${query}`);
    return ((await found.json()) as { messages: unknown[] }).messages.length;
  };
  const before = await mails();

  // The same screen as for a new address...
  await requestAccount(page, email, 'Teacher', 'Somebody Else');
  await expect(page.getByText(`If ${email} has no account yet, we have mailed it a link.`)).toBeVisible();
  // ...no mail, and the account is what it was, with the password its owner chose.
  expect(await mails()).toBe(before);
  const owner = await signInViaApi(request, email);
  const me = (await (await request.get(`${API}/users/me`, { headers: owner })).json()) as {
    role: string;
    displayName: string;
  };
  expect([me.role, me.displayName]).toEqual(['student', 'Test Learner']);
});

test('a student stays a student: the role is chosen once, at registration', async ({
  page,
  request,
}) => {
  const email = uniqueEmail();
  await register(page, email);
  await openSettings(page);
  await expect(page.getByText('Your role: Student', { exact: true })).toBeVisible();
  await expect(page.getByRole('button', { name: /teacher/i })).toHaveCount(0);
  await expect(page.getByRole('region', { name: 'My teachers' })).toBeVisible();
  // Not through the API either.
  const student = await signInViaApi(request, email);
  const asked = await request.post(`${API}/users/me/teacher`, { headers: student });
  expect([404, 405]).toContain(asked.status());
  await page.goto('/studio');
  await expect(page).toHaveURL(/\/$/);
});

test('root reads the accounts in a table and decides what an admin may do, not who is one', async ({
  page,
  request,
}) => {
  const email = uniqueEmail();
  const learner = await registerViaApi(request, email);
  const me = async () =>
    (await (await request.get(`${API}/users/me`, { headers: learner })).json()) as {
      id: string;
      role: string;
      permissions: string[];
    };

  await signIn(page, ROOT.email, ROOT.password);
  await page.getByRole('link', { name: 'Access' }).click();
  await page.getByLabel('Name or e-mail').fill(email);
  const accounts = page.getByRole('table', { name: 'Accounts' });
  await expect(accounts.getByRole('columnheader')).toHaveText([
    'Account',
    'E-mail',
    'Role',
    'State',
    'May decide',
  ]);
  const row = accounts.getByRole('row').filter({ hasText: email });
  await expect(row).toContainText('Student');
  await expect(row).toContainText('nothing: not an administrator');
  // A role is read here, not set: there is nothing to choose it with...
  await expect(page.getByRole('radio')).toHaveCount(0);
  await expect(row.getByRole('checkbox')).toHaveCount(0);
  // ...and nothing behind the page either.
  const root = await signInViaApi(request, ROOT.email, ROOT.password);
  const asked = await request.put(`${API}/access/users/${(await me()).id}/role`, {
    headers: root,
    data: { role: 'admin' },
  });
  expect([404, 405]).toContain(asked.status());
  expect((await me()).role).toBe('student');

  // Whoever operates the installation makes the account an admin, from the server.
  setRoleOnServer(email, 'admin');
  await page.reload();
  await page.getByLabel('Name or e-mail').fill(email);
  await expect(row).toContainText('Administrator');
  expect((await me()).permissions).toEqual([]);

  // What the admin may decide is root's to say, and takes effect at once.
  await row.getByRole('checkbox', { name: 'Block and unblock users' }).click();
  await expect.poll(async () => (await me()).permissions).toEqual(['moderation.users.decide']);

  // Taking the role away, on the server again, takes the permission with it.
  setRoleOnServer(email, 'student');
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
