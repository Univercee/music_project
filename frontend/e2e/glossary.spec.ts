import { expect, test } from '@playwright/test';

import {
  registerViaApi,
  signIn,
  switchLanguage,
  uniqueEmail,
} from './helpers';

test('a term in a lesson explains itself and leads to the glossary', async ({ page, request }) => {
  const email = uniqueEmail();
  await registerViaApi(request, email);
  await signIn(page, email);
  await page.goto('/lessons/notes-on-the-staff');

  // The theory marks the word; pointing at it says what it means.
  const staff = page.locator('.prose-lesson [data-term="term:staff"]').first();
  await expect(staff).toHaveText('staff');
  await expect(page.getByRole('tooltip')).toHaveCount(0);
  await staff.hover();
  const hint = page.getByRole('tooltip');
  await expect(hint).toContainText('Five parallel lines on which music is written.');

  // The keyboard gets the same hint, and Escape puts it away.
  await page.mouse.move(0, 0);
  await expect(hint).toHaveCount(0);
  await staff.focus();
  await expect(hint).toBeVisible();
  await page.keyboard.press('Escape');
  await expect(hint).toHaveCount(0);

  // From the hint to the entry itself.
  await staff.hover();
  await hint.getByRole('link', { name: /Open in the glossary/ }).click();
  await expect(page).toHaveURL(/\/glossary#term-staff$/);
  await expect(page.getByRole('heading', { level: 1, name: 'Glossary' })).toBeVisible();
  const entry = page.locator('#term-staff');
  await expect(entry).toBeInViewport();
  await expect(entry).toContainText('Five parallel lines');

  // The glossary is searched by any form of a word.
  await page.getByRole('searchbox', { name: 'Search the glossary' }).fill('tritone');
  await expect(page.getByRole('term')).toHaveText(['augmented fourthA4']);

  // In another language it is that language's glossary.
  await page.getByRole('searchbox').fill('');
  await switchLanguage(page, 'Русский');
  await expect(page.locator('#term-sharp')).toContainText('диез');
  await expect(page.locator('#term-sharp')).toContainText('Знак ♯ повышает ноту на полутон');
});

test('a question marks its terms without explaining them', async ({ page, request }) => {
  const email = uniqueEmail();
  await registerViaApi(request, email);
  await signIn(page, email);
  await page.goto('/lessons/notes-on-the-staff/test');

  const prompt = page.getByRole('heading', { level: 2 });
  await expect(prompt).toBeVisible();
  // Whatever the first exercise is, nothing in it opens a hint: that would be a crib.
  const terms = page.locator('main [data-term]');
  for (let index = 0; index < (await terms.count()); index += 1) {
    await terms.nth(index).hover();
    await expect(page.getByRole('tooltip')).toHaveCount(0);
  }
  await expect(page.locator('main [tabindex="0"][data-term]')).toHaveCount(0);
});
