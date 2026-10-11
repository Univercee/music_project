import { expect, test, type APIRequestContext } from '@playwright/test';

import { API, passFirstLessonViaApi, registerViaApi, signIn, uniqueEmail } from './helpers';

type Headers = Record<string, string>;

/** Fill every empty text of a template, as an author would. */
function write(node: unknown, title: string): unknown {
  if (Array.isArray(node)) return node.map((item) => write(item, title));
  if (typeof node !== 'object' || node === null) return node;
  const record = node as Record<string, unknown>;
  if ('$t' in record) return { $t: { en: title } };
  return Object.fromEntries(Object.entries(record).map(([key, value]) => [key, write(value, title)]));
}

/** Make the student a student of the teacher, as an accepted invitation does. */
async function join(request: APIRequestContext, teacher: Headers, student: Headers) {
  const invite = await request.post(`${API}/teaching/invites`, { headers: teacher, data: {} });
  const { code } = (await invite.json()) as { code: string };
  const accepted = await request.post(`${API}/invites/${code}/accept`, { headers: student });
  expect(accepted.ok()).toBe(true);
}

test('a student sends a result to a teacher, who answers it', async ({ page, browser, request }) => {
  const teacherEmail = uniqueEmail();
  const teacher = await registerViaApi(request, teacherEmail, 'teacher');
  const studentEmail = uniqueEmail();
  const student = await registerViaApi(request, studentEmail);
  await join(request, teacher, student);
  await passFirstLessonViaApi(request, student);

  // --- the student finds the run in the history and sends it
  await signIn(page, studentEmail);
  await page.getByRole('link', { name: 'History' }).click();
  await expect(page.getByRole('heading', { level: 1, name: 'History' })).toBeVisible();
  const run = page.getByRole('link', { name: /Notes on the staff/ });
  await expect(run.getByText('100%')).toBeVisible();
  await expect(run.getByText('Passed')).toBeVisible();
  await run.click();
  await expect(page.getByTestId('score')).toHaveText('100%');
  await expect(page.getByRole('region', { name: 'Review of your answers' })).toBeVisible();

  const panel = page.getByRole('region', { name: 'Send to a teacher' });
  // Public content: nothing went anywhere by itself.
  await expect(panel.getByText(/Sent to/)).toHaveCount(0);
  await panel.getByRole('checkbox', { name: 'Test Learner' }).check();
  await panel.getByRole('button', { name: 'Send' }).click();
  await expect(panel.getByText('Sent to Test Learner')).toBeVisible();
  await expect(panel.getByText('not looked at yet')).toBeVisible();
  await expect(panel.getByRole('checkbox')).toHaveCount(0);

  // --- the teacher finds it among the results and answers
  const context = await browser.newContext();
  const desk = await context.newPage();
  await signIn(desk, teacherEmail);
  await desk.getByRole('link', { name: 'Students' }).click();
  await desk.getByRole('navigation', { name: 'Teaching' }).getByRole('link', { name: /Results/ }).click();
  await expect(desk.getByText('1 result waits for you')).toBeVisible();
  const received = desk.getByRole('link', { name: /Test Learner · Notes on the staff/ });
  await expect(received.getByText(/sent by the student/)).toBeVisible();
  await received.click();
  await expect(desk.getByTestId('score')).toHaveText('100%');
  await expect(desk.getByRole('region', { name: "The student's answers" })).toBeVisible();
  const reply = desk.getByRole('region', { name: 'Your reply' });
  await reply.getByLabel('Comment for the student').fill('Clean work, go on.');
  await reply.getByRole('button', { name: 'Mark as looked at' }).click();
  await expect(reply.getByRole('button', { name: 'Save' })).toBeVisible();
  await desk.getByRole('link', { name: /Results/ }).click();
  await expect(desk.getByText('0 results wait for you')).toBeVisible();
  await context.close();

  // --- the student reads the answer where the result is
  await page.reload();
  await expect(panel.getByText('looked at', { exact: true })).toBeVisible();
  await expect(panel.getByText(/Clean work, go on\./)).toBeVisible();
});

test('a test of a private lesson reaches its author by itself, every time', async ({
  page,
  browser,
  request,
}) => {
  const id = `private-${crypto.randomUUID().slice(0, 8)}`;
  const title = `Private ${id}`;
  const teacherEmail = uniqueEmail();
  const teacher = await registerViaApi(request, teacherEmail, 'teacher');
  const studentEmail = uniqueEmail();
  const student = await registerViaApi(request, studentEmail);
  await join(request, teacher, student);

  const templates = (await (
    await request.get(`${API}/authoring/templates?locales=en`, { headers: teacher })
  ).json()) as { lesson: Record<string, unknown> };
  const saved = await request.put(`${API}/authoring/lessons/${id}`, {
    headers: teacher,
    data: { locales: ['en'], defaultLocale: 'en', lesson: write({ ...templates.lesson, id }, title) },
  });
  expect(saved.ok()).toBe(true);
  const me = (await (await request.get(`${API}/users/me`, { headers: student })).json()) as {
    id: string;
  };
  const shared = await request.put(`${API}/teaching/grants/lesson/${id}`, {
    headers: teacher,
    data: { studentIds: [me.id] },
  });
  expect(shared.ok()).toBe(true);

  // The student takes the test twice, answering nothing: both runs are kept and sent.
  for (let run = 0; run < 2; run += 1) {
    const started = await request.post(`${API}/attempts`, {
      headers: student,
      data: { kind: 'lesson_test', targetId: id, restart: true },
    });
    const attempt = (await started.json()) as { id: string };
    const finished = await request.post(`${API}/attempts/${attempt.id}/finish`, { headers: student });
    expect(finished.ok()).toBe(true);
  }

  await signIn(page, studentEmail);
  await page.goto('/history');
  const runs = page.getByRole('link', { name: new RegExp(title) });
  await expect(runs).toHaveCount(2);
  await runs.first().click();
  const panel = page.getByRole('region', { name: 'Send to a teacher' });
  await expect(panel.getByText(/went to its author by itself/)).toBeVisible();
  await expect(panel.getByText('Sent to Test Learner')).toBeVisible();
  await expect(panel.getByRole('checkbox')).toHaveCount(0);

  const context = await browser.newContext();
  const desk = await context.newPage();
  await signIn(desk, teacherEmail);
  await desk.goto('/teaching/inbox');
  await expect(desk.getByText('2 results wait for you')).toBeVisible();
  const received = desk.getByRole('link', { name: new RegExp(title) });
  await expect(received).toHaveCount(2);
  await expect(received.first().getByText(/sent automatically/)).toBeVisible();
  await context.close();
});
