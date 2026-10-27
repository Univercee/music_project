import { expect, test } from '@playwright/test';

import {
  authoringOf,
  choose,
  createLessonViaApi,
  registerViaApi,
  signIn,
  uniqueEmail,
} from './helpers';


test('a teacher writes music on a staff and builds exercises in forms, with a preview', async ({
  page,
  request,
}) => {
  // Nothing in the editors may throw, in the page or in the notation engine.
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));

  const id = `editor-${crypto.randomUUID().slice(0, 8)}`;
  const email = uniqueEmail();
  const teacher = await registerViaApi(request, email, 'teacher');
  const lesson = await createLessonViaApi(request, teacher, `Lesson ${id}`);

  await signIn(page, email);
  await page.goto(`/studio/${lesson}`);

  // --- a notated example in the theory: written on a staff, not typed as JSON
  await page.getByRole('button', { name: /^Step 1\./ }).click();
  await page.getByRole('button', { name: 'score', exact: true }).click();
  const score = page.getByRole('group', { name: 'Score', exact: true });
  const notes = score.getByRole('list', { name: 'The notes, in order' });
  await expect(notes.getByRole('button', { name: '2. D4, quarter note' })).toBeVisible();
  await notes.getByRole('button', { name: '2. D4, quarter note' }).click();
  await score.getByRole('button', { name: /^▲/ }).click();
  await expect(notes.getByRole('button', { name: '2. E4, quarter note' })).toBeVisible();

  // The staff itself takes the pointer: a click on the empty place at its end adds a note.
  const staff = score.getByRole('group', { name: /Staff for writing music/ });
  await expect(staff.locator('xpath=preceding-sibling::*//*[name()="svg"]')).toBeVisible();
  const box = (await staff.boundingBox())!;
  await notes.getByRole('button', { name: '+ at the end' }).click();
  await expect(notes.getByRole('listitem')).toHaveCount(6);
  await staff.click({ position: { x: box.width - 6, y: box.height / 2 } });
  await expect(notes.getByRole('listitem')).toHaveCount(7);
  // And the keyboard: a half note, one step up.
  await staff.focus();
  await page.keyboard.press('ArrowLeft');
  await page.keyboard.press('2');
  await expect(notes.getByRole('listitem').nth(5)).toContainText('half note');

  // The same data is there as JSON for whoever wants it, under "More settings":
  // the score's are the ones before those of the step itself.
  const step = page.locator('[data-step]').first();
  await step.getByRole('button', { name: 'More settings' }).nth(-2).click();
  const asJson = step.getByRole('button', { name: 'JSON', exact: true });
  await asJson.click();
  await expect(page.getByLabel('Score (JSON)')).toHaveValue(/"E4"/);
  await expect(score).toHaveCount(0);
  await asJson.click();
  await expect(score).toBeVisible();

  // --- the test of the lesson: a generator, set up in a form
  const test_ = page.locator('div').filter({ has: page.getByRole('heading', { name: 'Lesson test' }) }).last();
  await expect(test_.getByRole('radio', { name: /^Name the note/ })).toBeChecked();
  await test_.getByRole('checkbox', { name: 'With sharps and flats' }).check();
  const range = test_.getByRole('group', { name: 'Range of notes' });
  await choose(range.getByRole('group', { name: 'To' }).getByRole('combobox', { name: 'Octave' }), '6');

  await test_.getByRole('button', { name: 'Preview', exact: true }).click();
  const preview = test_.getByRole('list', { name: 'Preview' });
  await expect(preview.getByText('Example 3 of 3')).toBeVisible();
  await expect(preview.getByRole('heading', { level: 2 }).first()).toBeVisible();
  await test_.getByRole('button', { name: 'Other examples' }).click();
  await expect(preview.getByText('Example 1 of 3')).toBeVisible();

  // --- and a question with options, written by hand
  await test_.getByRole('radio', { name: /^A question with options/ }).check();
  await test_.getByLabel('Question (EN)').fill('Which note value lasts one beat here?');
  const right = test_.getByRole('group', { name: 'Right options' });
  // Named by their place: the second option, the quarter note, is the right one.
  await expect(right.getByRole('radio', { name: /^2\. quarter note/ })).toBeChecked();
  await test_.getByRole('button', { name: 'Preview', exact: true }).click();
  await expect(
    preview.getByRole('heading', { name: 'Which note value lasts one beat here?' }),
  ).toBeVisible();
  await preview.getByRole('button', { name: 'Show the answer' }).click();
  await expect(preview.getByRole('radio', { name: /quarter note/ })).toBeChecked();

  // --- saved, it is what a learner gets
  await page.getByRole('button', { name: 'Save', exact: true }).click();
  await expect(page.getByText('Saved. Learners see the new version now.')).toBeVisible();
  const saved = (await (
    await request.get(authoringOf(lesson), { headers: teacher })
  ).json()) as {
    lesson: { steps: { blocks: { type: string; score?: { measures: { keys: string[] }[][] } }[] }[] };
  };
  const written = saved.lesson.steps[0]!.blocks.find((item) => item.type === 'notation')!;
  expect(written.score!.measures.flat()).toHaveLength(6);
  expect(written.score!.measures.flat()[1]!.keys).toEqual(['E4']);

  await page.goto(`/${lesson}/test`);
  await expect(
    page.getByRole('heading', { name: 'Which note value lasts one beat here?' }),
  ).toBeVisible();
  expect(errors).toEqual([]);
});

test('note values in the rhythm cells of an exercise are drawn, not blank', async ({
  page,
  request,
}) => {
  // The symbols are text in the notation font, which arrives with the notation
  // renderer. In this form nothing draws a staff, so nothing else asks for it: the
  // buttons were there, with names, and nothing visible on them.
  const email = uniqueEmail();
  const teacher = await registerViaApi(request, email, 'teacher');
  const lesson = await createLessonViaApi(request, teacher, `Rhythm ${crypto.randomUUID().slice(0, 8)}`);
  await signIn(page, email);
  await page.goto(`/studio/${lesson}`);

  const notationFont = () =>
    page.evaluate(() => {
      let loaded = false;
      document.fonts.forEach((face) => {
        if (face.family.replace(/["']/g, '') === 'Bravura' && face.status === 'loaded') loaded = true;
      });
      return loaded;
    });
  const test_ = page
    .locator('div')
    .filter({ has: page.getByRole('heading', { name: 'Lesson test' }) })
    .last();
  await expect(test_.getByRole('radio', { name: /^Name the note/ })).toBeChecked();

  for (const type of ['Rhythm dictation', 'Tap the rhythm', 'Melodic dictation']) {
    await test_.getByRole('radio', { name: new RegExp(`^${type}`) }).check();
    const cells = test_.getByRole('group', { name: 'Rhythm cells' });
    await expect(cells).toBeVisible();
    const quarter = cells.getByRole('button', { name: 'Add: quarter note' }).first();
    // Where the type starts without cells, add one: its palette is what is looked at.
    if ((await quarter.count()) === 0) await cells.getByRole('button', { name: '+ Add a cell' }).click();
    await expect(quarter).toBeVisible();
    await expect.poll(notationFont, { message: `the notation font, for ${type}` }).toBe(true);
    // Drawn in that font, and taking up room: a glyph, not an empty box.
    const glyph = quarter.locator('.music-glyph');
    await expect(glyph).toHaveCSS('font-family', /Bravura/);
    expect((await glyph.boundingBox())!.width).toBeGreaterThan(4);
  }
});
