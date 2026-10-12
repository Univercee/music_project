import { expect, test } from '@playwright/test';

import {
  createLessonViaApi,
  openSettings,
  register,
  registerViaApi,
  signIn,
  uniqueEmail,
} from './helpers';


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
  const lesson = await createLessonViaApi(request, teacher, title);

  // --- the teacher makes an invitation
  await signIn(page, teacherEmail);
  await page.getByRole('link', { name: 'Students' }).click();
  await expect(page.getByText('Nobody has joined yet.')).toBeVisible();
  await page.getByRole('button', { name: 'New invitation' }).click();
  const link = await page.getByRole('textbox', { name: 'Invitations' }).inputValue();
  expect(link).toMatch(/\/join\/[a-z0-9]{12}$/);
  const invitations = page.getByRole('region', { name: 'Invitations' });
  await expect(invitations.getByText(/for one student · works until/)).toBeVisible();
  // A teacher is nobody's student: the link is not for them, and they have no teachers.
  await page.goto(new URL(link).pathname);
  await expect(page).toHaveURL(/\/studio$/);
  await openSettings(page);
  await expect(page.getByText('Your role: Teacher')).toBeVisible();
  await expect(page.getByRole('region', { name: 'My teachers' })).toHaveCount(0);
  await page.getByRole('link', { name: 'Students' }).click();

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
  await student.goto(`/${lesson}`);
  await expect(student.getByText('There is no such lesson.')).toBeVisible();

  // --- the invitation is spent: it is gone from the teacher's list and opens nothing again
  await page.reload();
  await expect(
    page.getByRole('region', { name: 'Your students' }).getByText(studentEmail),
  ).toBeVisible();
  await expect(invitations.getByText('No invitation is active.')).toBeVisible();
  const second = await browser.newContext();
  const late = await second.newPage();
  await register(late);
  await late.goto(new URL(link).pathname);
  await expect(late.getByText(/This invitation does not work/)).toBeVisible();
  await second.close();

  // --- the teacher gives the student access: ticked is not given until it is saved
  await page.goto(`/studio/${lesson}`);
  const access = page.getByRole('region', { name: 'Students with access' });
  await access.getByRole('checkbox').check();
  await student.reload();
  await expect(student.getByText('There is no such lesson.')).toBeVisible();
  const sharing = page.getByRole('region', { name: 'Who can see it' });
  await sharing.getByRole('button', { name: 'Save access' }).click();
  await expect(sharing.getByText('Saved.', { exact: true })).toBeVisible();
  await page.reload();
  await expect(access.getByRole('checkbox')).toBeChecked();

  // --- the student finds it among what was shared, and opens it
  await student.goto('/');
  const shared = student.getByRole('region', { name: 'Shared with you' });
  await shared.getByRole('link', { name: new RegExp(title) }).click();
  await expect(student.getByRole('link', { name: 'Take the lesson test' })).toBeVisible();

  // --- the student leaves the teacher: the access ends with the link
  await openSettings(student);
  const teachers = student.getByRole('region', { name: 'My teachers' });
  await expect(teachers.getByText('Test Learner')).toBeVisible();
  await teachers.getByRole('button', { name: 'Leave' }).click();
  await student
    .getByRole('alertdialog', { name: /lose access/ })
    .getByRole('button', { name: 'Leave' })
    .click();
  await expect(teachers.getByText(/You have no teachers yet/)).toBeVisible();
  await student.goto(`/${lesson}`);
  await expect(student.getByText('There is no such lesson.')).toBeVisible();
  await student.goto('/');
  await expect(student.getByRole('heading', { level: 1, name: 'Hub' })).toBeVisible();
  await expect(student.getByRole('region', { name: 'Shared with you' })).toHaveCount(0);

  await context.close();
});
