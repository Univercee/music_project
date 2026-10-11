import { expect, test } from '@playwright/test';

import { API, registerViaApi, signIn, uniqueEmail } from './helpers';

/** Fill every empty text of a template, as an author would. */
function write(node: unknown, title: string): unknown {
  if (Array.isArray(node)) return node.map((item) => write(item, title));
  if (typeof node !== 'object' || node === null) return node;
  const record = node as Record<string, unknown>;
  if ('$t' in record) return { $t: { en: title } };
  return Object.fromEntries(Object.entries(record).map(([key, value]) => [key, write(value, title)]));
}

test('a teacher invites a student and shares a private lesson with them', async ({
  page,
  browser,
  request,
}) => {
  const id = `private-${crypto.randomUUID().slice(0, 8)}`;
  const title = `Private ${id}`;
  const teacherEmail = uniqueEmail();
  const teacher = await registerViaApi(request, teacherEmail, 'teacher');
  const studentEmail = uniqueEmail();
  await registerViaApi(request, studentEmail);

  // The teacher has a private lesson, made over the API.
  const templates = (await (
    await request.get(`${API}/authoring/templates?locales=en`, { headers: teacher })
  ).json()) as { lesson: Record<string, unknown> };
  const saved = await request.put(`${API}/authoring/lessons/${id}`, {
    headers: teacher,
    data: { locales: ['en'], defaultLocale: 'en', lesson: write({ ...templates.lesson, id }, title) },
  });
  expect(saved.ok()).toBe(true);

  // --- the teacher makes an invitation
  await signIn(page, teacherEmail);
  await page.getByRole('link', { name: 'Students' }).click();
  await expect(page.getByText('Nobody has joined yet.')).toBeVisible();
  await page.getByRole('button', { name: 'New invitation' }).click();
  const link = await page.getByRole('textbox', { name: 'Invitations' }).inputValue();
  expect(link).toMatch(/\/join\/[a-z0-9]{12}$/);

  // --- the student opens the link and joins
  const context = await browser.newContext();
  const student = await context.newPage();
  await signIn(student, studentEmail);
  await expect(student.getByRole('region', { name: 'Shared with you' })).toHaveCount(0);
  await student.goto(new URL(link).pathname);
  await expect(student.getByText('Test Learner invites you to become their student.')).toBeVisible();
  await student.getByRole('button', { name: 'Join' }).click();
  await expect(student.getByText('You are a student of Test Learner.')).toBeVisible();

  // Being a student gives nothing by itself: the lesson is still closed.
  await student.goto(`/lessons/${id}`);
  await expect(student.getByText('There is no such lesson.')).toBeVisible();

  // --- the teacher sees the student and gives them access
  await page.reload();
  await expect(
    page.getByRole('region', { name: 'Your students' }).getByText(studentEmail),
  ).toBeVisible();
  await page.goto(`/studio/lessons/${id}`);
  const access = page.getByRole('region', { name: 'Students with access' });
  await access.getByRole('checkbox').click();
  await expect(access.getByRole('checkbox')).toBeChecked();

  // --- the student finds it among what was shared, and opens it
  await student.goto('/');
  const shared = student.getByRole('region', { name: 'Shared with you' });
  await shared.getByRole('link', { name: new RegExp(title) }).click();
  await expect(student.getByRole('link', { name: 'Take the lesson test' })).toBeVisible();

  // --- the student leaves the teacher: the access ends with the link
  student.on('dialog', (dialog) => void dialog.accept());
  await student.getByRole('link', { name: 'Settings' }).click();
  const teachers = student.getByRole('region', { name: 'My teachers' });
  await expect(teachers.getByText('Test Learner')).toBeVisible();
  await teachers.getByRole('button', { name: 'Leave' }).click();
  await expect(teachers.getByText(/You have no teachers yet/)).toBeVisible();
  await student.goto(`/lessons/${id}`);
  await expect(student.getByText('There is no such lesson.')).toBeVisible();
  await student.goto('/');
  await expect(student.getByRole('heading', { level: 1, name: 'Hub' })).toBeVisible();
  await expect(student.getByRole('region', { name: 'Shared with you' })).toHaveCount(0);

  await context.close();
});
