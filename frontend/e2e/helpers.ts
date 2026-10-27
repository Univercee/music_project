/**
 * Helpers that play the part of a learner who always knows the answer.
 *
 * The API never sends solutions, so the tests work the answers out from what a
 * learner is shown or played: the note on the staff, the notes of the melody.
 */
import { execFileSync } from 'node:child_process';
import { createHmac } from 'node:crypto';
import { fileURLToPath } from 'node:url';

import { expect, type APIRequestContext, type Locator, type Page } from '@playwright/test';

export const API = '/api/v1';
export const PASSWORD = 'correct horse battery staple';
/** The accounts the stack starts with (.env.e2e); global-setup.ts confirms their e-mail. */
export const ROOT = { email: 'root@example.com', password: 'e2e root password' };
/** What a change to another account is confirmed with: root's password, typed again. */
export const ROOT_CONFIRMED = { 'X-Confirm-Password': ROOT.password };
/** The author of the official course: the only account that may edit it. */
export const AUTHOR = { email: 'official@example.com', password: 'e2e official password' };
/** Mailpit, which catches the mail of the stack (docker-compose.e2e.yml). */
export const MAIL = process.env.E2E_MAIL_URL ?? 'http://localhost:8026';
/** The command that addresses the stack under test, as README.md starts it. */
const STACK =
  process.env.E2E_STACK ??
  'docker compose -p easymusic-e2e --env-file .env.e2e -f docker-compose.prod.yml -f docker-compose.e2e.yml';
const REPOSITORY = fileURLToPath(new URL('../..', import.meta.url));

/**
 * Give an account another role the only way there is: from the server, as whoever
 * operates the installation does (`scripts.roles`). Nobody changes a role through
 * the application, root included, so the tests cannot either.
 */
export function setRoleOnServer(
  email: string,
  role: 'student' | 'teacher' | 'admin' | 'developer',
): void {
  const [command, ...stack] = STACK.split(/\s+/);
  execFileSync(
    command!,
    [...stack, 'exec', '-T', 'backend', 'python', '-m', 'scripts.roles', 'set', email, role],
    { cwd: REPOSITORY, stdio: 'pipe' },
  );
}

export interface Exercise {
  type: string;
  prompt: { text: string | null; params: Record<string, string> };
  stimuli: {
    kind: string;
    score?: { clef: string; measures: { keys: string[]; dur: string; dots: number; rest: boolean }[][] };
    audio?: { events: { notes: string[] }[] };
    maxPlays?: number | null;
  }[];
  response: {
    kind: string;
    clef?: string;
    fixed?: string[];
    options?: { id: string; music?: string | null }[];
  };
}

export interface Attempt {
  id: string;
  status: string;
  items: { index: number; exercise: Exercise; result: unknown }[];
}

export type Answer =
  | { kind: 'choice'; selected: string[] }
  | { kind: 'notes'; notes: string[] }
  | { kind: 'rhythm'; pattern: { dur: string; dots: number; rest: boolean }[] }
  | { kind: 'onsets'; onsetsMs: number[] };

/** Unique across parallel workers and repeated runs against the same database. */
/**
 * Choose an option of the kit's Select: a button with a list of its own, not the
 * browser's <select>, so it is opened and an option pressed, as a person does.
 */
export async function choose(combobox: Locator, option: string | RegExp): Promise<void> {
  const list = combobox.page().locator(`#${await combobox.getAttribute('aria-controls')}`);
  await combobox.click();
  await list.getByRole('option', { name: option, exact: typeof option === 'string' }).click();
}

export const uniqueEmail = () => `learner-${crypto.randomUUID()}@example.com`;

const LETTERS = 'CDEFGAB';
const BEATS: Record<string, number> = { w: 4, h: 2, q: 1, '8': 0.5, '16': 0.25 };

/** Staff position of a natural note in treble clef: 0 is the top line (F5), 8 the bottom (E4). */
function treblePosition(pitch: string): number {
  const octave = Number(pitch.at(-1));
  return 38 - (octave * 7 + LETTERS.indexOf(pitch[0]!));
}

/** The demo course's fixed multiple-choice questions, recognised by what they show. */
function knownChoice(exercise: Exercise): string {
  const ids = exercise.response.options!.map((option) => option.id);
  const shown = exercise.stimuli.find((s) => s.kind === 'notation')?.score?.measures[0]?.[0];
  // "Which note value is this?" shows the value it asks about.
  if (shown) return shown.dur === '8' ? 'e' : shown.dur;
  if (ids.includes('five')) return 'five'; // the lines of a staff
  if (ids.includes('second')) return 'second'; // the line that holds G
  if (ids.includes('C5')) return 'C5'; // the note in the third space
  if (ids.includes('C4')) return 'C4'; // the note on a ledger line below the staff
  throw new Error(`no known answer among ${ids.join(', ')}`);
}

/** Onset times of a notated rhythm, in milliseconds from its first beat. */
export function onsetsOf(exercise: Exercise, tempo: number): number[] {
  const notes = exercise.stimuli.find((s) => s.kind === 'notation')!.score!.measures.flat();
  const onsets: number[] = [];
  let beats = 0;
  for (const note of notes) {
    if (!note.rest) onsets.push((beats * 60_000) / tempo);
    beats += BEATS[note.dur]! * (2 - 1 / 2 ** note.dots);
  }
  return onsets;
}

/** The correct answer to an exercise, derived from its public description. */
export function solve(exercise: Exercise, tempo = 72): Answer {
  const score = exercise.stimuli.find((s) => s.kind === 'notation')?.score;
  const audio = exercise.stimuli.find((s) => s.kind === 'audio')?.audio;
  switch (exercise.type) {
    case 'note-identify': {
      const note = score!.measures[0]![0]!.keys[0]!;
      return exercise.response.kind === 'choice'
        ? { kind: 'choice', selected: [note.slice(0, -1)] }
        : { kind: 'notes', notes: [`${note.slice(0, -1)}4`] };
    }
    case 'note-place':
      return { kind: 'notes', notes: [exercise.prompt.params.note!.replace('note:', '')] };
    case 'melodic-dictation':
      return { kind: 'notes', notes: audio!.events.map((event) => event.notes[0]!) };
    case 'theory-choice':
      return { kind: 'choice', selected: [knownChoice(exercise)] };
    case 'rhythm-tap':
      return { kind: 'onsets', onsetsMs: onsetsOf(exercise, tempo) };
    default:
      throw new Error(`the e2e helpers cannot solve ${exercise.type}`);
  }
}

/**
 * The code an authenticator shows for this secret (RFC 6238), `steps` periods of 30 s
 * from now: the next one is a code the account has not used yet.
 */
export function authenticatorCode(secret: string, steps = 0): string {
  const alphabet = 'ABCDEFGHIJKLMNOPQRSTUVWXYZ234567';
  let bits = '';
  for (const char of secret.replace(/=+$/, '').toUpperCase()) {
    bits += alphabet.indexOf(char).toString(2).padStart(5, '0');
  }
  const key = Buffer.from(bits.match(/.{8}/g)!.map((byte) => parseInt(byte, 2)));
  const counter = Buffer.alloc(8);
  counter.writeBigUInt64BE(BigInt(Math.floor(Date.now() / 30_000) + steps));
  const digest = createHmac('sha1', key).update(counter).digest();
  const offset = digest[digest.length - 1]! & 0x0f;
  const number = (digest.readUInt32BE(offset) & 0x7fffffff) % 1_000_000;
  return String(number).padStart(6, '0');
}

/** Where the interface of each role starts: the page an account lands on after signing in. */
const HOME_HEADING = /^(Hub|Studio|Moderation|Access|Tools)$/;

// -------------------------------------------------------------------------- mail

/** The token of the confirmation link most recently mailed to this address. */
export async function confirmationToken(request: APIRequestContext, email: string): Promise<string> {
  const query = encodeURIComponent(`to:"${email.toLowerCase()}"`);
  let token: string | undefined;
  await expect
    .poll(
      async () => {
        const found = await request.get(`${MAIL}/api/v1/search?query=${query}`);
        const [latest] = ((await found.json()) as { messages: { ID: string }[] }).messages;
        if (!latest) return false;
        const message = await request.get(`${MAIL}/api/v1/message/${latest.ID}`);
        token = /token=([\w.~%-]+)/.exec(((await message.json()) as { Text: string }).Text)?.[1];
        return Boolean(token);
      },
      { message: `a confirmation mail to ${email}`, timeout: 15_000 },
    )
    .toBe(true);
  return token!;
}

/**
 * Open the link that was mailed to this address, over the API. An account that was
 * registered (and so has no password yet) is given one, which also signs it in:
 * the session is returned. An account the stack started with is only confirmed.
 */
export async function confirmEmail(
  request: APIRequestContext,
  email: string,
  password?: string,
): Promise<{ accessToken: string } | null> {
  const response = await request.post(`${API}/auth/verify-email`, {
    data: { token: await confirmationToken(request, email), password },
  });
  expect(response.status()).toBe(200);
  return ((await response.json()) as { session: { accessToken: string } | null }).session;
}

// ------------------------------------------------------------------- through the UI

/** Ask for an account through the form; ends on "Check your mail". */
export async function requestAccount(
  page: Page,
  email: string,
  role: 'Student' | 'Teacher' = 'Student',
  name = 'Test Learner',
): Promise<void> {
  await page.goto('/register');
  // Exactly: "Your name in addresses" is another field, filled in from this one.
  await page.getByLabel('Your name', { exact: true }).fill(name);
  await page.getByLabel('E-mail').fill(email);
  await page.getByRole('radio', { name: new RegExp(role) }).check();
  await page.getByRole('button', { name: 'Create account' }).click();
  // Registering does not sign in, and asks for no password: that comes with the link.
  await expect(page.getByRole('heading', { level: 1, name: 'Check your mail' })).toBeVisible();
}

/** Open the mailed link in the browser and choose the password there, which signs in. */
export async function choosePassword(
  page: Page,
  email: string,
  password = PASSWORD,
  /** A name in addresses to type in place of the one made from the display name. */
  handle?: string,
): Promise<void> {
  await page.goto(`/verify-email?token=${await confirmationToken(page.request, email)}`);
  await expect(page.getByRole('heading', { level: 1, name: 'Choose a password' })).toBeVisible();
  // The name in addresses is chosen here too, by whoever opened the link.
  const name = page.getByLabel('Your name in addresses');
  await expect(name).toHaveValue(/^[a-z0-9]+(-[a-z0-9]+)*$/);
  if (handle) {
    await name.fill(handle);
    await expect(page.getByText(new RegExp(`/${handle}/…`))).toBeVisible();
  }
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByLabel('Repeat the password').fill(password);
  await page.getByRole('button', { name: 'Save and sign in' }).click();
  await expect(page.getByRole('heading', { level: 1, name: HOME_HEADING })).toBeVisible();
}

/** Create an account the way a person does: the form, the mail, the password. Ends signed in. */
export async function register(
  page: Page,
  email = uniqueEmail(),
  role: 'Student' | 'Teacher' = 'Student',
): Promise<string> {
  await requestAccount(page, email, role);
  await choosePassword(page, email);
  return email;
}

/** Resolves with the attempt the page opens next (a practice step or a test). */
export function nextAttempt(page: Page): Promise<Attempt> {
  return page
    .waitForResponse(
      (response) =>
        response.request().method() === 'POST' &&
        new URL(response.url()).pathname === `${API}/attempts` &&
        response.ok(),
    )
    .then((response) => response.json() as Promise<Attempt>);
}

/** Write notes on the staff with the keyboard alone, starting from the active slot. */
async function writeOnStaff(staff: Locator, notes: string[]): Promise<void> {
  await staff.focus();
  for (const [index, note] of notes.entries()) {
    if (index > 0) await staff.press('ArrowRight');
    await staff.press('ArrowUp'); // an empty slot starts on the middle line (position 4)
    const steps = treblePosition(note) - 4;
    for (let step = 0; step < Math.abs(steps); step += 1) {
      await staff.press(steps > 0 ? 'ArrowDown' : 'ArrowUp');
    }
  }
}

/** Enter the correct answer into the exercise currently on screen, without submitting it. */
export async function enterAnswer(page: Page, exercise: Exercise): Promise<void> {
  const answer = solve(exercise);
  const kind = exercise.response.kind;
  if (kind === 'choice' && answer.kind === 'choice') {
    const option = exercise.response.options!.findIndex((o) => o.id === answer.selected[0]);
    await page.getByRole('radio').nth(option).click();
  } else if (kind === 'keyboard' && answer.kind === 'notes') {
    await page.getByRole('button', { name: answer.notes[0]!, exact: true }).click();
  } else if (kind === 'staff' && answer.kind === 'notes') {
    const staff = page.getByRole('group', { name: /Staff for writing notes/ }).first();
    // Wait for the engraved staff: before that there is nothing to write on.
    await expect(page.locator('svg').first()).toBeVisible();
    const given = exercise.response.fixed?.length ?? 0;
    await writeOnStaff(staff, answer.notes.slice(exercise.type === 'melodic-dictation' ? given : 0));
  } else {
    throw new Error(`cannot enter an answer into a ${kind} widget`);
  }
}

/** Work through a practice step: answer, check, move on, until it is complete. */
export async function completePractice(page: Page, attempt: Attempt): Promise<void> {
  for (const [position, item] of attempt.items.entries()) {
    await expect(page.getByText(`Exercise ${position + 1} of ${attempt.items.length}`)).toBeVisible();
    await enterAnswer(page, item.exercise);
    await page.getByRole('button', { name: 'Check' }).click();
    await expect(page.getByText('Correct!')).toBeVisible();
    const last = position === attempt.items.length - 1;
    await page.getByRole('button', { name: last ? 'Finish practice' : 'Next exercise' }).click();
  }
  await expect(page.getByText('Practice complete')).toBeVisible();
}

// ------------------------------------------------------------------ through the API

/** A template with every text written, the same in each language it has. */
export function written(node: unknown, text: string): unknown {
  if (Array.isArray(node)) return node.map((item) => written(item, text));
  if (typeof node !== 'object' || node === null) return node;
  const record = node as Record<string, unknown>;
  if ('$t' in record) return { $t: { en: text } };
  return Object.fromEntries(
    Object.entries(record).map(([key, value]) => [key, written(value, text)]),
  );
}

/**
 * A teacher writes a lesson that stands alone, over the API. It is private, in
 * English, and every text of it is `title`. Returns its address, which the server
 * makes from the teacher's handle and the title (`handle/-/name`): it is the id of
 * the lesson everywhere, and the path of its page.
 */
export async function createLessonViaApi(
  request: APIRequestContext,
  teacher: Record<string, string>,
  title: string,
): Promise<string> {
  const templates = (await (
    await request.get(`${API}/authoring/templates?locales=en`, { headers: teacher })
  ).json()) as { lesson: Record<string, unknown> };
  const created = await request.post(`${API}/authoring/lessons`, {
    headers: teacher,
    data: { locales: ['en'], defaultLocale: 'en', lesson: written(templates.lesson, title) },
  });
  expect(created.ok(), await created.text()).toBe(true);
  return ((await created.json()) as { id: string }).id;
}

/** Where the author of a lesson that stands alone edits it over the API. */
export function authoringOf(lesson: string): string {
  const [author, , name] = lesson.split('/');
  return `${API}/authoring/${author}/-/lessons/${name}`;
}

/** Create an account over the API (its password is PASSWORD) and return headers that authenticate as it. */
export async function registerViaApi(
  request: APIRequestContext,
  email: string,
  role: 'student' | 'teacher' = 'student',
) {
  const response = await request.post(`${API}/auth/register`, {
    data: { email, displayName: 'Test Learner', locale: 'en', role },
  });
  expect(response.status()).toBe(201);
  const session = await confirmEmail(request, email, PASSWORD);
  return { Authorization: `Bearer ${session!.accessToken}` };
}

/** Headers that authenticate as an existing, confirmed account. */
export async function signInViaApi(request: APIRequestContext, email: string, password = PASSWORD) {
  const response = await request.post(`${API}/auth/login`, { data: { email, password } });
  expect(response.status()).toBe(200);
  const session = (await response.json()) as { accessToken: string };
  return { Authorization: `Bearer ${session.accessToken}` };
}

/** Pass the first lesson's test over the API, to get straight to what it unlocks. */
export async function passFirstLessonViaApi(
  request: APIRequestContext,
  headers: Record<string, string>,
): Promise<void> {
  const started = await request.post(`${API}/attempts`, {
    headers,
    data: { kind: 'lesson_test', targetId: `${COURSE.id}/notes-on-the-staff`, restart: false },
  });
  const attempt = (await started.json()) as Attempt;
  for (const item of attempt.items) {
    const answered = await request.post(`${API}/attempts/${attempt.id}/answers`, {
      headers,
      data: { itemIndex: item.index, answer: solve(item.exercise) },
    });
    expect(answered.ok()).toBe(true);
  }
  const finished = await request.post(`${API}/attempts/${attempt.id}/finish`, { headers });
  expect(((await finished.json()) as { passed: boolean }).passed).toBe(true);
}


/**
 * Sign in through the form. Works for any confirmed account. Ends where the
 * interface of the account's role starts: the hub for a student, the studio for a
 * teacher, moderation for an admin, the accounts for root.
 */
export async function signIn(page: Page, email: string, password = PASSWORD): Promise<void> {
  await page.goto('/login');
  await page.getByLabel('E-mail').fill(email);
  await page.getByLabel('Password', { exact: true }).fill(password);
  await page.getByRole('button', { name: 'Sign in' }).click();
  await expect(page.getByRole('heading', { level: 1, name: HOME_HEADING })).toBeVisible();
}

/** Go to the hub from anywhere: it is a section of every role's interface. */
export async function openHub(page: Page): Promise<void> {
  await page.getByRole('navigation', { name: 'Main navigation' }).getByRole('link', { name: 'Hub' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'Hub' })).toBeVisible();
}

/**
 * The official course, as seeded from the repository. Its id is its address, and the
 * path of its page: the handle of the official account, which is named after the
 * product, and the name of the course. Lessons and topics are under it.
 */
export const COURSE = { id: 'easymusic/solfeggio-basics', title: 'Solfeggio: the basics' };
/** The address of a lesson of the official course: also the path of its page. */
export const lessonOf = (name: string) => `${COURSE.id}/${name}`;

/** Open the official course from the hub: its card leads to the course map. */
export async function openCourse(page: Page): Promise<void> {
  await openHub(page);
  await page.getByRole('link', { name: new RegExp(COURSE.title) }).click();
  await expect(page.getByRole('heading', { level: 1, name: COURSE.title })).toBeVisible();
}

/** The account's menu, behind the avatar: settings, language, signing out. In any interface language. */
export async function openAccountMenu(page: Page) {
  const name = /^(Account|Аккаунт|账户)$/;
  const menu = page.getByRole('dialog', { name });
  if (!(await menu.isVisible())) await page.getByRole('button', { name }).click();
  return menu;
}

/** Switch the interface language from the account's menu; `name` is the language's own name. */
export async function switchLanguage(page: Page, name: 'English' | 'Русский' | '中文'): Promise<void> {
  const menu = await openAccountMenu(page);
  await menu.getByRole('combobox').click();
  await page.getByRole('option', { name }).click();
  await page.keyboard.press('Escape');
  await expect(menu).toBeHidden();
}

export async function openSettings(page: Page): Promise<void> {
  const menu = await openAccountMenu(page);
  await menu.getByRole('link').first().click();
}

export async function signOut(page: Page): Promise<void> {
  const menu = await openAccountMenu(page);
  // Until the server has answered, the session is still there: a page opened at once
  // (the sign-in form, say) would cut the request short and find the account signed in.
  const signedOut = page.waitForResponse(
    (response) => response.url().endsWith('/api/v1/auth/logout') && response.request().method() === 'POST',
  );
  await menu.getByRole('button', { name: 'Sign out' }).click();
  await signedOut;
}
