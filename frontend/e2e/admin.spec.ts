import { expect, test, type Page } from '@playwright/test';

import { ADMIN, API, register, signIn } from './helpers';

/** A lesson id of this run's own, so that repeated runs do not collide. */
const lessonId = () => `e2e-${crypto.randomUUID().slice(0, 8)}`;

async function openEditor(page: Page) {
  await signIn(page, ADMIN);
  await page.getByRole('link', { name: 'Editor' }).click();
  await expect(page.getByRole('navigation', { name: 'Course structure' })).toBeVisible();
}

test('an admin finds everything unlocked and moves through a lesson freely', async ({ page }) => {
  await signIn(page, ADMIN);

  // This account passes no test, yet the second lesson and the topic check are open.
  const second = page.getByRole('link', { name: /Note values/ });
  await expect(second).toBeVisible();
  await expect(page.getByRole('link', { name: /Topic check/ })).toBeVisible();
  await expect(page.getByText('Locked')).toHaveCount(0);

  await second.click();
  const next = page.getByRole('button', { name: 'Next', exact: true });
  // The lesson opens where this account stopped, which an earlier run may have moved.
  await expect(page.getByText(/^Step \d+ of 12$/)).toBeVisible();
  const back = page.getByRole('button', { name: 'Back', exact: true });
  while (await back.isEnabled()) await back.click();
  await expect(page.getByRole('heading', { level: 1, name: 'Note values' })).toBeVisible();
  await next.click();
  // A practice step: a learner would have to answer before going on.
  await expect(page.getByRole('heading', { level: 1, name: 'Name the value' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Check' })).toBeVisible();
  await expect(next).toBeEnabled();
  await next.click();
  await expect(page.getByRole('heading', { level: 1, name: 'Tapping a rhythm' })).toBeVisible();

  // Tests are open too.
  await page.goto('/topics/notation-basics/check');
  await expect(page.getByRole('navigation', { name: 'Exercises of the test' })).toBeVisible();
});

test('an admin writes a lesson; learners do not see it while it is hidden', async ({
  page,
  browser,
}) => {
  const id = lessonId();
  const title = `Chords ${id}`;
  await openEditor(page);

  // The tree lists the course; a new lesson is started from its topic.
  const tree = page.getByRole('navigation', { name: 'Course structure' });
  await expect(tree.getByRole('link', { name: 'Notes on the staff' })).toBeVisible();
  await tree.getByRole('link', { name: '+ Add a lesson' }).first().click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('New lesson in');

  const save = page.getByRole('button', { name: 'Save' });
  const state = page.getByTestId('draft-state');
  await expect(state).toHaveText(/Enter an id/);
  await expect(save).toBeDisabled();
  await page.getByLabel('Id', { exact: true }).fill(id);
  await expect(page.getByLabel('Hidden from learners')).toBeChecked(); // new lessons start hidden

  // Saved too early: the server says what is missing, and where.
  await save.click();
  await expect(page.getByText('Not saved: the content has errors.')).toBeVisible();
  await expect(page.getByText(/lesson\.json/).first()).toBeVisible();

  // Write it: a title in two languages, and the text of the first step in one.
  await page.getByLabel('Title (EN)').fill(title);
  await page.getByLabel('Title (RU)').fill(`Аккорды ${id}`);
  await page.getByRole('button', { name: /^Step 1\./ }).click();
  await page.getByLabel('Text (EN)').fill('A **chord** is three or more notes: {{note:C4}} and friends.');
  await save.click();

  await expect(page.getByText('Saved. Learners see the new version now.')).toBeVisible();
  await expect(page).toHaveURL(new RegExp(`/admin/lessons/${id}$`));
  // Languages left empty are allowed, and pointed out.
  await expect(page.getByText(/\[zh\]/).first()).toBeVisible();
  const entry = tree.getByRole('link', { name: new RegExp(title) });
  await expect(entry).toContainText('hidden');
  await expect(state).toHaveText('No unsaved changes');
  await expect(page.getByLabel('Id', { exact: true })).toBeDisabled(); // permanent from now on

  // Edit it again: a second step, added from a template and reordered.
  await page.getByRole('button', { name: '+ Practice step' }).click();
  const added = page.locator('[data-step]').nth(1);
  await expect(added.getByLabel('Exercise type')).toHaveValue('note-identify');
  await added.getByLabel('Title (EN)').fill('Read a note');
  await page.getByRole('button', { name: 'Move up: Step 2' }).click();
  await expect(state).toHaveText('There are unsaved changes');
  await save.click();
  await expect(page.getByText('Saved. Learners see the new version now.')).toBeVisible();
  await expect(state).toHaveText('No unsaved changes');
  await expect(page.getByRole('button', { name: /^Step 1\. Read a note \(practice\)/ })).toBeVisible();

  // The admin can open the hidden lesson as a learner would see it.
  await page.goto(`/lessons/${id}`);
  await expect(page.getByText(title)).toBeVisible();
  await expect(page.getByRole('heading', { level: 1, name: 'Read a note' })).toBeVisible();
  await expect(page.getByText('Exercise 1 of 4')).toBeVisible();
  await page.getByRole('button', { name: 'Next', exact: true }).click();
  // The music token in the text is rendered as a note name.
  await expect(page.getByText('is three or more notes: C4 and friends.')).toBeVisible();

  // A learner, in another browser, sees neither the lesson nor the editor.
  const context = await browser.newContext();
  const learner = await context.newPage();
  await register(learner);
  await expect(learner.getByRole('link', { name: /Notes on the staff/ })).toBeVisible();
  await expect(learner.getByText(title)).toHaveCount(0);
  await expect(learner.getByRole('link', { name: 'Editor' })).toHaveCount(0);
  await learner.goto('/admin');
  await expect(learner).toHaveURL(/\/$/);
  await learner.goto(`/lessons/${id}`);
  await expect(learner.getByText(/still locked/)).toBeVisible();
  const refused = await context.request.get(`${API}/admin/content`);
  expect(refused.status()).toBe(401); // no token at all: the API does not rely on the pages
  await context.close();
});

test('the editor warns before unsaved changes are lost', async ({ page }) => {
  await openEditor(page);
  await page.getByRole('link', { name: 'Notes on the staff' }).click();
  await expect(page.getByLabel('Title (EN)')).toHaveValue('Notes on the staff');

  // Checking a draft finds nothing wrong and saves nothing.
  await page.getByRole('button', { name: 'Check' }).click();
  await expect(page.getByText('No errors found. Nothing was saved.')).toBeVisible();

  await page.getByLabel('Title (EN)').fill('Notes on the staff, reworded');
  await expect(page.getByTestId('draft-state')).toHaveText('There are unsaved changes');

  let asked = 0;
  page.on('dialog', (dialog) => {
    asked += 1;
    void (asked === 1 ? dialog.dismiss() : dialog.accept());
  });
  await page.getByRole('link', { name: 'Course settings' }).click();
  await expect(page.getByLabel('Title (EN)')).toHaveValue('Notes on the staff, reworded'); // stayed
  await page.getByRole('link', { name: 'Course settings' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Course settings' })).toBeVisible();
  expect(asked).toBe(2);

  // Nothing was saved: the lesson still has its title.
  await page.getByRole('link', { name: 'Notes on the staff' }).click();
  await expect(page.getByLabel('Title (EN)')).toHaveValue('Notes on the staff');
});
