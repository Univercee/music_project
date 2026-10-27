import { expect, test } from '@playwright/test';

import {
  completePractice,
  COURSE,
  enterAnswer,
  lessonOf,
  nextAttempt,
  onsetsOf,
  openCourse,
  passFirstLessonViaApi,
  register,
  registerViaApi,
  signIn,
  signOut,
  switchLanguage,
  type Attempt,
  uniqueEmail,
} from './helpers';

test('a new learner completes the first lesson and unlocks the second', async ({ page }) => {
  // Nothing in the whole journey may throw, in the page or in the audio and notation engines.
  const errors: string[] = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => {
    if (message.type() === 'error') errors.push(message.text());
  });

  await register(page);

  // The hub lists the official course as one card; its lessons are inside, not beside it.
  await expect(page.getByRole('link', { name: new RegExp(COURSE.title) })).toHaveCount(1);
  await expect(page.getByRole('link', { name: /Notes on the staff/ })).toHaveCount(0);
  await openCourse(page);
  // The page of a course is at its address: author, then course.
  await expect(page).toHaveURL(new RegExp(`/${COURSE.id}$`));

  // Course map: only the first lesson is open.
  const first = page.getByRole('link', { name: /Notes on the staff/ });
  await expect(first).toContainText('Not started');
  await expect(page.getByText('Note values, rhythm and first intervals')).toBeVisible();
  await expect(page.getByRole('link', { name: /Note values/ })).toHaveCount(0);
  await expect(page.getByRole('link', { name: /Topic check/ })).toHaveCount(0);

  // --- the lesson: theory, then every kind of practice it contains
  await first.click();
  const next = page.getByRole('button', { name: 'Next', exact: true });
  await expect(page.getByRole('heading', { level: 1, name: 'The staff' })).toBeVisible();
  await expect(page.getByText('Step 1 of 9')).toBeVisible();
  // Notation is engraved, and its notes are named in the reader's language.
  await expect(page.getByRole('img', { name: /Treble clef; E4, quarter note/ })).toBeVisible();
  await expect(page.locator('svg').first()).toBeVisible();

  // A notated example can be played: the audio engine starts, plays to the end and stops.
  const listen = page.getByRole('button', { name: 'Listen' }).first();
  await listen.click();
  await expect(page.getByRole('button', { name: 'Stop' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Stop' })).toHaveCount(0, { timeout: 20_000 });
  // By now the piano samples, if installed, have loaded: a second play uses them.
  await listen.click();
  await expect(page.getByRole('button', { name: 'Stop' })).toBeVisible();
  await page.getByRole('button', { name: 'Stop' }).click();
  await expect(listen).toBeVisible();

  // Each theory step is followed by the practice on it.
  const lines = nextAttempt(page);
  await next.click();
  await expect(page.getByRole('heading', { level: 1, name: 'The lines of the staff' })).toBeVisible();
  await expect(next).toBeDisabled(); // practice must be done before moving on
  await completePractice(page, await lines); // a fixed multiple-choice question
  await next.click();

  await expect(page.getByRole('heading', { level: 1, name: 'The treble clef' })).toBeVisible();
  await expect(page.getByText('a note on that line is G4')).toBeVisible(); // a rendered music token
  await expect(page.getByRole('group', { name: 'Piano keyboard' })).toBeVisible();

  for (const title of [
    'A quick question', // a fixed multiple-choice question
    'Read the notes', // choose the name of a note shown on the staff
    'Find the note on the keyboard', // press a piano key
    'Write the notes', // place a note on the staff
  ]) {
    const attempt = nextAttempt(page);
    await next.click();
    await expect(page.getByRole('heading', { level: 1, name: title })).toBeVisible();
    await expect(next).toBeDisabled(); // practice must be done before moving on
    await completePractice(page, await attempt);
  }

  await next.click();
  await expect(page.getByRole('heading', { level: 1, name: /direction of a melody/ })).toBeVisible();
  const dictation = nextAttempt(page);
  await next.click();
  await expect(page.getByRole('heading', { level: 1, name: 'Melodic dictation' })).toBeVisible();
  await completePractice(page, await dictation); // write a heard melody, the first note given

  // --- the lesson test: answers are saved, results appear only after finishing
  const opened = nextAttempt(page);
  await page.getByRole('link', { name: 'Take the lesson test' }).click();
  const attempt: Attempt = await opened;
  expect(attempt.items).toHaveLength(10);
  for (const [position, item] of attempt.items.entries()) {
    await enterAnswer(page, item.exercise);
    await page.getByRole('button', { name: 'Save answer' }).click();
    await expect(page.getByText(/Your answer is saved/)).toBeVisible();
    await expect(page.getByText('Correct!')).toHaveCount(0);
    if (position < attempt.items.length - 1) {
      await page.getByRole('button', { name: 'Next', exact: true }).click();
    }
  }
  await page.getByRole('button', { name: 'Finish' }).click();

  await expect(page.getByTestId('score')).toHaveText('100%');
  await expect(page.getByText('Passed. Well done!')).toBeVisible();
  await expect(page.getByText('Correct!')).toHaveCount(10); // the review reveals every grade

  // --- passing unlocked the next lesson
  await page.getByRole('link', { name: 'Next lesson' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Note values' })).toBeVisible();

  await page.getByRole('link', { name: '← Course' }).click();
  await expect(page.getByRole('link', { name: /Notes on the staff/ })).toContainText('Completed');
  await expect(page.getByRole('link', { name: /Notes on the staff/ })).toContainText('best result 100%');
  await expect(page.getByRole('link', { name: /Note values/ })).toContainText('In progress');

  expect(errors).toEqual([]);
});

test('language and progress survive a reload', async ({ page, request }) => {
  const email = uniqueEmail();
  await passFirstLessonViaApi(request, await registerViaApi(request, email));
  await signIn(page, email);
  await openCourse(page);

  await switchLanguage(page, 'Русский');
  await expect(page.getByRole('heading', { level: 1, name: 'Сольфеджио: основы' })).toBeVisible();
  await expect(page.getByRole('link', { name: /Ноты на нотном стане/ })).toContainText('Пройден');

  // Lesson text follows the language, and so do the musical terms in it.
  await page.getByRole('link', { name: /Ноты на нотном стане/ }).click();
  // The step being left is saved too: wait for the one that is being opened.
  const positionSaved = page.waitForResponse(
    (response) =>
      response.url().endsWith('/position') &&
      response.ok() &&
      (response.request().postDataJSON() as { stepIndex: number }).stepIndex === 2,
  );
  // Past the practice on the staff, answered again, to the treble clef.
  await page.getByRole('button', { name: 'Далее', exact: true }).click();
  await page.getByRole('radio', { name: 'Пять' }).check();
  await page.getByRole('button', { name: 'Проверить' }).click();
  await expect(page.getByText('Верно!')).toBeVisible();
  await page.getByRole('button', { name: 'Завершить тренировку' }).click();
  await page.getByRole('button', { name: 'Далее', exact: true }).click();
  await expect(page.getByText('нота на этой линейке — соль первой октавы')).toBeVisible();
  await positionSaved;

  await page.reload();
  // The lesson reopens on the step that was reached (the third one), not at the start.
  // The session is restored from the refresh cookie, the language from this device.
  await expect(page.getByText('нота на этой линейке — соль первой октавы')).toBeVisible();
  await expect(page.locator('html')).toHaveAttribute('lang', 'ru');

  await switchLanguage(page, '中文');
  await expect(page.getByText('记在这条线上的音就是 小字一组G')).toBeVisible();
});

test('signing out ends the session', async ({ page }) => {
  const email = await register(page);
  await signOut(page);
  // The hub is public: it stays, now as a visitor sees it, with the way back in.
  await expect(page.getByRole('heading', { level: 1, name: 'Hub' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Account' })).toHaveCount(0);
  await expect(page.getByRole('banner').getByRole('link', { name: 'Sign in' })).toBeVisible();

  await page.goto('/settings');
  await expect(page).toHaveURL(/\/login$/); // protected pages send visitors to sign in

  await page.getByLabel('E-mail').fill(email);
  await page.getByLabel('Password', { exact: true }).fill('not the password');
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByText('Wrong e-mail or password.')).toBeVisible();
});

test('a rhythm tapped in time with the metronome is graded as correct', async ({ page, request }) => {
  const email = uniqueEmail();
  await passFirstLessonViaApi(request, await registerViaApi(request, email));
  await signIn(page, email);
  await openCourse(page);

  // Walk to the fourth step of the second lesson, "Tap the rhythm".
  await page.getByRole('link', { name: /Note values/ }).click();
  const next = page.getByRole('button', { name: 'Next', exact: true });
  await expect(page.getByRole('heading', { level: 1, name: 'Note values' })).toBeVisible();
  const quiz = nextAttempt(page);
  await next.click();
  await completePractice(page, await quiz);
  await next.click();
  await expect(page.getByRole('heading', { level: 1, name: 'Tapping a rhythm' })).toBeVisible();
  const tapping = nextAttempt(page);
  await next.click();
  const attempt = await tapping;
  await expect(page.getByRole('heading', { level: 1, name: 'Tap the rhythm' })).toBeVisible();

  const exercise = attempt.items[0]!.exercise;
  const onsets = onsetsOf(exercise, 72);

  // Tap from inside the page, where timers are precise: on every written onset,
  // counted from the moment the widget asks to tap (a quarter second before beat one).
  await page.getByRole('button', { name: 'Start' }).click();
  await page.evaluate(async (times) => {
    const lead = 250;
    await new Promise<void>((resolve) => {
      const check = () =>
        document.body.textContent?.includes('Tap!') ? resolve() : requestAnimationFrame(check);
      check();
    });
    const began = performance.now();
    await Promise.all(
      times.map(
        (time) =>
          new Promise<void>((resolve) =>
            setTimeout(
              () => {
                window.dispatchEvent(new KeyboardEvent('keydown', { code: 'Space' }));
                resolve();
              },
              Math.max(0, began + lead + time - performance.now()),
            ),
          ),
      ),
    );
  }, onsets);

  await expect(page.getByText(new RegExp(`${onsets.length} taps? recorded`))).toBeVisible();
  await page.getByRole('button', { name: 'Check' }).click();
  await expect(page.getByText('Correct!')).toBeVisible();
  await expect(page.getByText(`On time: ${onsets.length} of ${onsets.length}.`)).toBeVisible();
});

test('the listens left in a dictation survive switching exercises and a reload', async ({
  page,
  request,
}) => {
  const email = uniqueEmail();
  await registerViaApi(request, email);
  await signIn(page, email);

  const opened = nextAttempt(page);
  await page.goto(`/${lessonOf('notes-on-the-staff')}/test`);
  const attempt: Attempt = await opened;
  const dictation = attempt.items.find((item) => item.exercise.type === 'melodic-dictation')!;
  const other = attempt.items.find((item) => item.index !== dictation.index)!;
  const allowed = dictation.exercise.stimuli.find((s) => s.kind === 'audio')!.maxPlays!;
  const item = (index: number) => page.getByRole('button', { name: `Exercise ${index + 1}`, exact: true });
  const left = (count: number) => page.getByText(`${count} listen${count === 1 ? '' : 's'} left`);

  await item(dictation.index).click();
  await expect(left(allowed)).toBeVisible();
  await page.getByRole('button', { name: 'Listen' }).click();
  await expect(left(allowed - 1)).toBeVisible();
  await page.getByRole('button', { name: 'Stop' }).click();

  // Another exercise and back: the widget is created anew, the count is not.
  await item(other.index).click();
  await expect(left(allowed - 1)).toHaveCount(0);
  await item(dictation.index).click();
  await expect(left(allowed - 1)).toBeVisible();

  // The same after a reload, which resumes the open attempt.
  await page.reload();
  await item(dictation.index).click();
  await expect(left(allowed - 1)).toBeVisible();
});

test('a rhythm dictation says which clicks are only the metronome', async ({ page, request }) => {
  const email = uniqueEmail();
  await passFirstLessonViaApi(request, await registerViaApi(request, email));
  await signIn(page, email);

  const opened = nextAttempt(page);
  await page.goto(`/${lessonOf('rhythm-and-intervals')}/test`);
  const attempt: Attempt = await opened;
  const dictation = attempt.items.find((item) => item.exercise.type === 'rhythm-dictation')!;

  await page.getByRole('button', { name: `Exercise ${dictation.index + 1}`, exact: true }).click();
  await expect(page.getByTestId('count-in-notice')).toContainText(/clicks? (is|are) the metronome/);
});

test('the hub leads to the course and can be searched', async ({ page, request }) => {
  const email = uniqueEmail();
  await registerViaApi(request, email);
  await signIn(page, email);

  const card = page.getByRole('link', { name: new RegExp(COURSE.title) });
  await expect(card).toContainText('Official');
  // How much the course holds, whatever it has grown to.
  await expect(card).toContainText(/\d+ topics? · \d+ lessons? · by EasyMusic/);

  // Titles are searched in every language the course has.
  await page.getByLabel('Search by title').fill('сольфеджио');
  await expect(card).toBeVisible();
  await page.getByLabel('Search by title').fill('no such course anywhere');
  await expect(page.getByText('Nothing matches your search.')).toBeVisible();
  await expect(card).toHaveCount(0);

  await page.getByLabel('Search by title').fill('');
  await card.click();
  await expect(page.getByRole('heading', { level: 1, name: COURSE.title })).toBeVisible();
  await page.getByRole('link', { name: '← Hub' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Hub' })).toBeVisible();

  // A course that does not exist, or is not for this account, is simply not there.
  await page.goto('/easymusic/no-such-course');
  await expect(page.getByText('There is no such course.')).toBeVisible();
});
