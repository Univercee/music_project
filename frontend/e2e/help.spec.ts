import { expect, test } from '@playwright/test';

import {
  API,
  choose,
  registerViaApi,
  ROOT,
  signIn,
  signInViaApi,
  switchLanguage,
  uniqueEmail,
} from './helpers';

test('a student reads the help written for students, in their language', async ({
  page,
  request,
}) => {
  const email = uniqueEmail();
  await registerViaApi(request, email);
  await signIn(page, email);
  await page.getByRole('link', { name: 'Help' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Help' })).toBeVisible();

  const forStudents = page.getByRole('region', { name: 'For students' });
  await expect(forStudents.getByRole('link').first()).toHaveText('Getting started');
  // What is written for teachers is not shown to a student, nor served to one.
  await expect(page.getByRole('region', { name: 'For teachers' })).toHaveCount(0);
  await expect(page.getByRole('link', { name: 'New article' })).toHaveCount(0);

  await forStudents.getByRole('link', { name: 'Getting started' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Getting started' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Edit the article' })).toHaveCount(0);

  await switchLanguage(page, 'Русский');
  await expect(page.getByRole('heading', { level: 1, name: 'С чего начать' })).toBeVisible();

  await page.goto('/help/studio');
  await expect(page.getByText('Такой статьи нет.')).toBeVisible();
});

test('a teacher is shown the help for teachers as well', async ({ page, request }) => {
  const email = uniqueEmail();
  await registerViaApi(request, email, 'teacher');
  await signIn(page, email);
  await page.goto('/help');
  const forTeachers = page.getByRole('region', { name: 'For teachers' });
  await forTeachers.getByRole('link', { name: 'The studio: courses and lessons' }).click();
  await expect(page.getByRole('heading', { level: 1 })).toHaveText('The studio: courses and lessons');
  // An article explains its terms like a lesson does.
  const term = page.locator('.prose-lesson [data-term]').first();
  await term.hover();
  await expect(page.getByRole('tooltip')).toBeVisible();
});

test('an editor writes an article; readers see it at once; nobody else can write', async ({
  page,
  browser,
  request,
}) => {
  const slug = `e2e-${crypto.randomUUID().slice(0, 8)}`;
  const title = `Article ${slug}`;
  const studentEmail = uniqueEmail();
  const student = await registerViaApi(request, studentEmail);

  // Without the right, the API refuses, whatever the page would let one type.
  const refused = await request.put(`${API}/help/${slug}/en`, {
    headers: student,
    data: { title, body: 'x', audience: 'student', position: 0, baseVersion: null },
  });
  expect(refused.status()).toBe(403);

  // --- root, who holds every right, writes it
  await signIn(page, ROOT.email, ROOT.password);
  await page.goto('/help');
  await page.getByRole('link', { name: 'New article' }).click();
  await page.getByLabel('Address of the article').fill(slug);
  await page.getByLabel('Title').fill(title);
  await page.getByLabel('Text', { exact: true }).fill('Count the **beat** with the metronome.');
  await page.getByLabel('Place in the list').fill('99');
  const preview = page.getByRole('region', { name: 'How readers see it' });
  await expect(preview.getByText('metronome')).toHaveClass(/music-term/);
  await page.getByRole('button', { name: 'Create' }).click();
  await expect(page).toHaveURL(new RegExp(`/help/${slug}/edit\\?lang=en$`));
  await expect(page.getByRole('button', { name: 'Save' })).toBeVisible();

  // --- a student finds it, last in the list, and reads it
  const context = await browser.newContext();
  const reader = await context.newPage();
  await signIn(reader, studentEmail);
  await reader.goto('/help');
  const mine = reader.getByRole('region', { name: 'For students' });
  await expect(mine.getByRole('link').last()).toHaveText(title);
  await mine.getByRole('link', { name: title }).click();
  await expect(reader.getByText('Count the beat with the metronome.')).toBeVisible();

  // --- the editor moves it to the teachers: the student loses it
  await choose(page.getByLabel('Who it is for'), 'For teachers');
  await page.getByRole('button', { name: 'Save' }).click();
  await expect(page.getByText('Saved.')).toBeVisible();
  await reader.reload();
  await expect(reader.getByText('There is no such article.')).toBeVisible();
  await context.close();

  // --- and removes it
  await page.getByRole('button', { name: 'Delete the article' }).click();
  await page
    .getByRole('alertdialog', { name: /Delete the article in every language/ })
    .getByRole('button', { name: 'Delete the article' })
    .click();
  await expect(page).toHaveURL(/\/help$/);
  await expect(page.getByRole('link', { name: title })).toHaveCount(0);
  const root = await signInViaApi(request, ROOT.email, ROOT.password);
  expect((await request.get(`${API}/help/${slug}`, { headers: root })).status()).toBe(404);
});
