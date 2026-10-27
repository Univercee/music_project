import { expect, test, type Page } from '@playwright/test';

import {
  API,
  authoringOf,
  AUTHOR,
  COURSE,
  openCourse,
  register,
  registerViaApi,
  signIn,
  uniqueEmail,
} from './helpers';

/** A lesson id of this run's own, so that repeated runs do not collide. */
const lessonId = () => `e2e-${crypto.randomUUID().slice(0, 8)}`;

/** As the author of the official course, open it in the studio. */
async function openEditor(page: Page) {
  await signIn(page, AUTHOR.email, AUTHOR.password);
  await page.getByRole('link', { name: 'Studio' }).click();
  // The hub has a card of the same course: wait until it is the studio that lists it.
  await expect(page.getByRole('heading', { level: 1, name: 'Studio' })).toBeVisible();
  await page.getByRole('link', { name: new RegExp(COURSE.title) }).click();
  await expect(page.getByRole('navigation', { name: 'Course structure' })).toBeVisible();
}

test('the author finds everything unlocked and moves through a lesson freely', async ({ page }) => {
  await signIn(page, AUTHOR.email, AUTHOR.password);
  await openCourse(page);

  // This account passes no test, yet the second lesson and the topic check are open.
  const second = page.getByRole('link', { name: /Note values/ });
  await expect(second).toBeVisible();
  // Every topic has a check; the first one's is open.
  await expect(page.getByRole('link', { name: /Topic check/ }).first()).toBeVisible();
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
  await page.goto(`/${COURSE.id}/topics/notation-basics/check`);
  await expect(page.getByRole('navigation', { name: 'Exercises of the test' })).toBeVisible();
});

test('the author writes a lesson; learners find it in the course, locked until its turn', async ({
  page,
  browser,
}) => {
  const id = lessonId();
  const title = `Chords ${id}`;
  await openEditor(page);

  // The tree lists the course; a new lesson is started from its topic.
  const tree = page.getByRole('navigation', { name: 'Course structure' });
  // Topics start folded: unfolded, the tree lists their lessons.
  await tree.getByRole('button', { name: 'Unfold all' }).click();
  await expect(tree.getByRole('link', { name: 'Notes on the staff' })).toBeVisible();
  await tree.getByRole('link', { name: '+ Add a lesson' }).first().click();
  await expect(page.getByRole('heading', { level: 1 })).toContainText('New lesson in');

  const save = page.getByRole('button', { name: 'Save', exact: true });
  const state = page.getByTestId('draft-state');
  // Nobody types an identifier: the lesson will be named after its title.
  await expect(page.getByLabel('Id', { exact: true })).toHaveCount(0);
  await expect(page.getByText(/Its address is made from the title/)).toBeVisible();
  // Who sees it is said for the course: a lesson is not hidden on its own.
  await expect(page.getByLabel('Hidden from learners')).toHaveCount(0);

  // Saved too early, with a title in one language only: the server says what is
  // missing, and where. Texts are written one language at a time.
  await page.getByRole('button', { name: /^Русский/ }).click();
  await page.getByLabel('Title (RU)').fill(`Аккорды ${id}`);
  await save.click();
  await expect(page.getByText('Not saved: the content has errors.')).toBeVisible();
  await expect(page.getByText(/lesson\.json/).first()).toBeVisible();

  // Write it: a title in two languages, and the text of the first step in one.
  await page.getByRole('button', { name: /^English/ }).click();
  await page.getByLabel('Title (EN)').fill(title);
  await page.getByRole('button', { name: /^Step 1\./ }).click();
  await page.getByLabel('Text (EN)').fill('A **chord** is three or more notes: {{note:C4}} and friends.');
  await save.click();

  await expect(page.getByText('Saved. Learners see the new version now.')).toBeVisible();
  // It is edited from now on where the server put it: named after its English title.
  const name = `chords-${id}`;
  await expect(page).toHaveURL(new RegExp(`/studio/${COURSE.id}/lessons/${name}$`));
  // Languages left empty are allowed, and pointed out.
  await expect(page.getByText(/\[zh\]/).first()).toBeVisible();
  const entry = tree.getByRole('link', { name: new RegExp(title) });
  await expect(entry).not.toContainText('hidden');
  await expect(state).toHaveText('No unsaved changes');
  // Its address is not talked about once it has one.
  await expect(page.getByText(/Its address/)).toHaveCount(0);

  // Edit it again: a second step, added from a template and reordered.
  await page.getByRole('button', { name: 'Practice', exact: true }).click();
  const added = page.locator('[data-step]').nth(1);
  await expect(added.getByRole('radio', { name: /^Name the note/ })).toBeChecked();
  await added.getByLabel('Title (EN)').fill('Read a note');
  await page.getByRole('button', { name: 'Move up: Step 2' }).click();
  await expect(state).toHaveText('There are unsaved changes');
  await save.click();
  await expect(page.getByText('Saved. Learners see the new version now.')).toBeVisible();
  await expect(state).toHaveText('No unsaved changes');
  await expect(page.getByRole('button', { name: /^Step 1\. Read a note \(practice\)/ })).toBeVisible();

  // The author can open the lesson as a learner would see it: at its address,
  // which is that of the course and then its own name.
  const lesson = `${COURSE.id}/${name}`;
  await page.goto(`/${lesson}`);
  await expect(page.getByText(title)).toBeVisible();
  await expect(page.getByRole('heading', { level: 1, name: 'Read a note' })).toBeVisible();
  await expect(page.getByText('Exercise 1 of 4')).toBeVisible();
  await page.getByRole('button', { name: 'Next', exact: true }).click();
  // The music token in the text is rendered as a note name.
  await expect(page.getByText('is three or more notes: C4 and friends.')).toBeVisible();

  // A learner, in another browser, finds the lesson at the end of its topic, locked
  // behind the lessons before it, and does not see the editor.
  const context = await browser.newContext();
  const learner = await context.newPage();
  await register(learner);
  await openCourse(learner);
  await expect(learner.getByRole('link', { name: /Notes on the staff/ })).toBeVisible();
  await expect(learner.getByText(title)).toBeVisible();
  await expect(learner.getByRole('link', { name: 'Studio' })).toHaveCount(0);
  await learner.goto(`/studio/${COURSE.id}`);
  await expect(learner).toHaveURL(/\/$/);
  await learner.goto(`/${lesson}`);
  await expect(learner.getByText(/still locked/)).toBeVisible();
  const refused = await context.request.get(`${API}/authoring/${COURSE.id}`);
  expect(refused.status()).toBe(401); // no token at all: the API does not rely on the pages
  await context.close();
});

test('the editor warns before unsaved changes are lost', async ({ page }) => {
  await openEditor(page);
  await page.getByRole('button', { name: 'Unfold all' }).click();
  await page.getByRole('link', { name: 'Notes on the staff' }).click();
  await expect(page.getByLabel('Title (EN)')).toHaveValue('Notes on the staff');

  // Checking a draft finds nothing wrong and saves nothing.
  await page.getByRole('button', { name: 'Check without saving' }).click();
  await expect(page.getByText('No errors found. Nothing was saved.')).toBeVisible();

  await page.getByLabel('Title (EN)').fill('Notes on the staff, reworded');
  await expect(page.getByTestId('draft-state')).toHaveText('There are unsaved changes');

  // Leaving is asked about, in the page itself: first the answer is no...
  const question = page.getByRole('alertdialog', { name: /unsaved changes/ });
  await page.getByRole('link', { name: 'Course settings' }).click();
  await question.getByRole('button', { name: 'Cancel' }).click();
  await expect(question).toHaveCount(0);
  await expect(page.getByLabel('Title (EN)')).toHaveValue('Notes on the staff, reworded'); // stayed
  // ...then yes.
  await page.getByRole('link', { name: 'Course settings' }).click();
  await question.getByRole('button', { name: 'Leave without saving' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Course settings' })).toBeVisible();

  // Nothing was saved: the lesson still has its title.
  await page.getByRole('link', { name: 'Notes on the staff' }).click();
  await expect(page.getByLabel('Title (EN)')).toHaveValue('Notes on the staff');
});

test('a teacher publishes a lesson of their own and a learner takes it from the hub', async ({
  page,
  browser,
  request,
}) => {
  const id = lessonId();
  const title = `Triads ${id}`;
  const email = uniqueEmail();
  await registerViaApi(request, email, 'teacher');
  await signIn(page, email);

  // A new teacher starts with an empty studio and writes a lesson that stands alone.
  await page.getByRole('link', { name: 'Studio' }).click();
  await expect(page.getByText('You have no courses yet.')).toBeVisible();
  await page.getByRole('link', { name: 'New lesson' }).click();
  await expect(page.getByRole('checkbox', { name: 'English' })).toBeChecked();
  await page.getByRole('button', { name: 'Continue' }).click();

  await page.getByLabel('Title (EN)').fill(title);
  // Written in one language, so there is one field per text.
  await expect(page.getByLabel('Title (RU)')).toHaveCount(0);
  await page.getByRole('button', { name: /^Step 1\./ }).click();
  await page.getByLabel('Text (EN)').fill('A **triad** has three notes.');
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(page.getByText('Saved. Learners see the new version now.')).toBeVisible();
  // Its address: the teacher's handle, "-" where a course would be, and a name made
  // from the title. The handle was made from the teacher's name when they registered.
  await expect(page).toHaveURL(new RegExp(`/studio/test-learner(-\\d+)?/-/triads-${id}$`));
  const lesson = new URL(page.url()).pathname.replace('/studio/', '');

  // It is private until its author decides otherwise.
  await expect(page.getByTestId('visibility')).toHaveText('Private');
  const context = await browser.newContext();
  const learner = await context.newPage();
  await register(learner);
  await expect(learner.getByRole('link', { name: new RegExp(title) })).toHaveCount(0);
  await learner.goto(`/${lesson}`);
  await expect(learner.getByText('There is no such lesson.')).toBeVisible();

  // Choosing is not publishing: nothing changes for anybody until it is saved.
  const sharing = page.getByRole('region', { name: 'Who can see it' });
  await sharing.getByRole('radio', { name: /Public/ }).check();
  await expect(sharing.getByText('There are unsaved changes.')).toBeVisible();
  await expect(page.getByTestId('visibility')).toHaveText('Private');
  await learner.reload();
  await expect(learner.getByText('There is no such lesson.')).toBeVisible();
  await sharing.getByRole('button', { name: 'Save access' }).click();
  await expect(page.getByTestId('visibility')).toHaveText('Public');
  await expect(sharing.getByText('Saved.', { exact: true })).toBeVisible();

  // Now it is a card of its own in the hub, and opens at once: no course order to wait for.
  await learner.goto('/');
  const card = learner.getByRole('link', { name: new RegExp(title) });
  await expect(card).toContainText('Lesson');
  await expect(card).toContainText('by Test Learner');
  await card.click();
  await expect(learner.getByText('A triad has three notes.')).toBeVisible();
  await expect(learner.getByRole('link', { name: '← Hub' })).toBeVisible();
  await expect(learner.getByRole('link', { name: 'Take the lesson test' })).toBeVisible();

  // Nobody but its author edits it: the learner has no studio, and another teacher's is their own.
  await learner.goto(`/studio/${lesson}`);
  await expect(learner).toHaveURL(/\/$/);
  const other = await registerViaApi(request, uniqueEmail(), 'teacher');
  const foreign = await request.get(authoringOf(lesson), { headers: other });
  expect(foreign.status()).toBe(403);

  // Withdrawn by its author, it disappears from the hub again.
  await sharing.getByRole('checkbox', { name: /Archive/ }).check();
  await sharing.getByRole('button', { name: 'Save access' }).click();
  await expect(page.getByText(/Withdrawn: nobody but you sees it/)).toBeVisible();
  await learner.goto('/');
  await expect(learner.getByRole('heading', { level: 1, name: 'Hub' })).toBeVisible();
  await expect(learner.getByRole('link', { name: new RegExp(title) })).toHaveCount(0);
  await context.close();
});

test('a teacher starts a course of their own', async ({ page, request }) => {
  const id = `course-${crypto.randomUUID().slice(0, 8)}`;
  const email = uniqueEmail();
  await registerViaApi(request, email, 'teacher');
  await signIn(page, email);
  await page.getByRole('link', { name: 'Studio' }).click();

  await page.getByRole('button', { name: 'New course' }).click();
  await expect(page.getByLabel('Id', { exact: true })).toHaveCount(0);
  await page.getByRole('checkbox', { name: 'Русский' }).check();
  await page.getByLabel('Title (EN)').fill(`Harmony ${id}`);
  await page.getByLabel('Title (RU)').fill(`Гармония ${id}`);
  await page.getByRole('button', { name: 'Create' }).click();

  // The editor of the new course: empty, private, in the two languages chosen.
  await expect(page).toHaveURL(new RegExp(`/studio/test-learner(-\\d+)?/harmony-${id}$`));
  await expect(page.getByTestId('visibility')).toHaveText('Private');
  // Written one language at a time, among the two chosen.
  await expect(page.getByLabel('Title (EN)')).toHaveValue(`Harmony ${id}`);
  await page.getByRole('button', { name: /^Русский/ }).click();
  await expect(page.getByLabel('Title (RU)')).toHaveValue(`Гармония ${id}`);
  await expect(page.getByRole('button', { name: /^中文/ })).toHaveCount(0);
  await page.getByRole('button', { name: /^English/ }).click();
  await expect(page.getByText('This course has no topics yet.')).toBeVisible();

  // A topic is added from the course structure.
  await page.getByRole('link', { name: '+ Add a topic' }).click();
  // The course's own form has a "Title (EN)" and a "Save" too: wait for the topic's.
  await expect(page.getByRole('heading', { level: 1, name: 'New topic' })).toBeVisible();
  await page.getByLabel('Title (EN)').fill('First topic');
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(page.getByText('Saved. Learners see the new version now.')).toBeVisible();
  await expect(page).toHaveURL(/\/harmony-[^/]+\/topics\/first-topic$/);
  const tree = page.getByRole('navigation', { name: 'Course structure' });
  await expect(tree.getByRole('link', { name: /First topic/ })).toBeVisible();

  // Back in the studio it is listed, with who can see it.
  await page.getByRole('link', { name: '← Studio' }).click();
  const row = page.getByRole('link', { name: new RegExp(`Harmony ${id}`) });
  await expect(row).toContainText('Private');
  await expect(row).toContainText('English, Русский');
});
