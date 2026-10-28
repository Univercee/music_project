import { expect, test } from '@playwright/test';

import {
  API,
  authenticatorCode,
  choose,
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

test('root manages the accounts: each change asked again with the password, and kept in the journal', async ({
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
    'Role',
    'State',
    'Permissions',
    'Actions',
  ]);
  const row = accounts.getByRole('row').filter({ hasText: email });
  await expect(row).toContainText('none: the role holds no permissions');

  // The role is changed here now; the password is asked for first, once for a while.
  await choose(row.getByLabel(/^Role of/), 'Administrator');
  const dialog = page.getByRole('alertdialog', { name: 'Confirm it is you' });
  await dialog.getByLabel('Your password').fill(ROOT.password);
  await dialog.getByRole('button', { name: 'Confirm' }).click();
  await expect.poll(async () => (await me()).role).toBe('admin');

  // What the admin may decide takes effect at once, without asking again.
  await row.getByRole('checkbox', { name: 'Block and unblock users' }).click();
  await expect.poll(async () => (await me()).permissions).toEqual(['moderation.users.decide']);
  await expect(dialog).toHaveCount(0);

  // Each change is in the journal, with who made it.
  const journal = page.getByRole('table', { name: 'Journal' });
  await expect(journal.getByRole('row').filter({ hasText: email }).first()).toContainText(
    'changed the permissions',
  );
  await expect(journal.getByRole('row').filter({ hasText: email }).first()).toContainText(ROOT.email);

  // Over the API, a change without the password again is refused, whoever asks.
  const root = await signInViaApi(request, ROOT.email, ROOT.password);
  const bare = await request.put(`${API}/access/users/${(await me()).id}/role`, {
    headers: root,
    data: { role: 'student' },
  });
  expect(bare.status()).toBe(403);
  expect((await me()).role).toBe('admin');

  // Taking the role away takes the permission with it, from the server as from here.
  setRoleOnServer(email, 'student');
  expect((await me()).permissions).toEqual([]);
});

test('root creates an admin, who chooses the password from the mail', async ({ page }) => {
  const email = uniqueEmail();
  await signIn(page, ROOT.email, ROOT.password);
  await page.getByRole('link', { name: 'Access' }).click();
  await page.getByLabel('E-mail', { exact: true }).fill(email);
  await page.getByLabel('Name', { exact: true }).fill('New Admin');
  await page.getByRole('button', { name: 'Create' }).click();
  const dialog = page.getByRole('alertdialog', { name: 'Confirm it is you' });
  await dialog.getByLabel('Your password').fill(ROOT.password);
  await dialog.getByRole('button', { name: 'Confirm' }).click();
  await expect(page.getByText(`Created; the mail went to ${email}.`)).toBeVisible();
  await signOut(page);

  const token = await confirmationToken(page.request, email);
  await page.goto(`/verify-email?token=${token}`);
  await choosePassword(page, email, 'a long admin password', `admin-${crypto.randomUUID().slice(0, 8)}`);
  await expect(page.getByRole('heading', { level: 1, name: 'Moderation' })).toBeVisible();
});

test('nobody but root, and whom it lets, reaches the accounts, in the app or over the API', async ({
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
  expect(account.permissions).toHaveLength(6);
});

test('a forgotten password is chosen anew through the mail', async ({ page, request }) => {
  const email = uniqueEmail();
  await registerViaApi(request, email);
  await page.goto('/login');
  await page.getByRole('link', { name: 'Forgot the password?' }).click();
  await page.getByLabel('E-mail').fill(email);
  await page.getByRole('button', { name: 'Send the link' }).click();
  await expect(page.getByText(`If ${email} has an account, the link is in its mailbox.`)).toBeVisible();

  const token = await confirmationToken(request, email);
  await page.goto(`/reset-password?token=${token}`);
  await page.getByLabel('New password').fill('a brand new password');
  await page.getByRole('button', { name: 'Save the password' }).click();
  await expect(page.getByText('The password is changed. Sign in with it.')).toBeVisible();
  await signIn(page, email, 'a brand new password');
});

test('with a second factor, the password alone does not sign in', async ({ page, request }) => {
  const email = uniqueEmail();
  await registerViaApi(request, email);
  setRoleOnServer(email, 'developer');
  await signIn(page, email);
  await openSettings(page);
  await page.getByRole('button', { name: 'Set it up' }).click();
  const secret = (await page.getByText(/^[A-Z2-7]{32}$/).textContent())!;
  await page.getByLabel('Code from the app').fill(authenticatorCode(secret));
  await page.getByRole('button', { name: 'Confirm and switch on' }).click();
  await expect(page.getByText('The second factor is on.')).toBeVisible();
  const recovery = (await page.getByRole('listitem').allTextContents()).filter((text) => /^\w{4}-\w{4}$/.test(text));
  expect(recovery).toHaveLength(10);
  await signOut(page);

  await page.goto('/login');
  await page.getByLabel('E-mail').fill(email);
  await page.getByLabel('Password', { exact: true }).fill(PASSWORD);
  await page.getByRole('button', { name: 'Sign in' }).click();
  // The code of the next period: the one shown a moment ago was used to switch it on.
  await page.getByLabel('Code from the app').fill(authenticatorCode(secret, 1));
  await page.getByRole('button', { name: 'Sign in' }).click();
  // Signed in, back to where the account was (its settings) or where a developer starts.
  await expect(page).not.toHaveURL(/\/login/);
  await expect(page.getByRole('banner').getByText('Developer')).toBeVisible();
  await expect(page.getByRole('heading', { level: 1, name: /^(Tools|Settings)$/ })).toBeVisible();
});
