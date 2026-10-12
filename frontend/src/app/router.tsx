import { createBrowserRouter } from 'react-router';

import { RequireAnonymous, RequireAuth, RequireRole } from '@/features/auth/RequireAuth';
import { LEARNERS, MODERATORS, STUDENTS } from '@/shared/lib/roles';
import { LoginPage, NotFoundPage, RegisterPage, VerifyEmailPage } from '@/pages/AuthPages';
import { CourseMapPage } from '@/pages/CourseMapPage';
import { HubPage } from '@/pages/HubPage';

import { RouteCrash } from './CrashPage';
import { AppShell } from './AppShell';

// The lesson and settings pages pull in the exercise engine and the Markdown
// renderer. They load on first visit, so signing in and the course map stay light.
const lessonPages = () => import('@/pages/LessonPages');
const settingsPage = () => import('@/pages/SettingsPage');
// The studio is used by teachers only; nobody else downloads it.
const studioPages = () => import('@/pages/StudioPages');
const accessPage = () => import('@/pages/AccessPage');
const moderationPage = () => import('@/pages/ModerationPage');
const teachingPages = () => import('@/pages/TeachingPages');
const historyPages = () => import('@/pages/HistoryPages');
const glossaryPage = () => import('@/pages/GlossaryPage');
const helpPages = () => import('@/pages/HelpPages');

export const router = createBrowserRouter([
  {
    element: <AppShell />,
    // If the frame itself fails there is nothing to keep around the message.
    errorElement: <RouteCrash />,
    children: [
      {
        // A page that fails is replaced by a message; the frame around it stays.
        errorElement: <RouteCrash />,
        children: [
      {
        element: <RequireAuth />,
        children: [
          { path: '/', element: <HubPage /> },
          // Content lives at its address: /author/course/lesson (shared/lib/address.ts).
          // `:course` is "-" for a lesson that stands alone. Every other page starts
          // with a word no author's handle can be: the server keeps a list of them,
          // and tests/test_addresses.py holds that list to the paths in this file.
          { path: '/:author/:course', element: <CourseMapPage /> },
          {
            path: '/:author/:course/:lesson',
            lazy: async () => ({ Component: (await lessonPages()).LessonPage }),
          },
          {
            path: '/:author/:course/:lesson/test',
            lazy: async () => ({ Component: (await lessonPages()).LessonTestPage }),
          },
          {
            path: '/:author/:course/topics/:topic/check',
            lazy: async () => ({ Component: (await lessonPages()).TopicCheckPage }),
          },
          {
            // Only a student has teachers of their own.
            element: <RequireRole roles={STUDENTS} />,
            children: [
              {
                // Where an invitation link leads.
                path: '/join/:code',
                lazy: async () => ({ Component: (await teachingPages()).JoinPage }),
              },
            ],
          },
          {
            // What those who take lessons and tests have: a history of results.
            element: <RequireRole roles={LEARNERS} />,
            children: [
              {
                path: '/history',
                lazy: async () => ({ Component: (await historyPages()).HistoryPage }),
              },
              {
                path: '/history/:attemptId',
                lazy: async () => ({ Component: (await historyPages()).HistoryAttemptPage }),
              },
            ],
          },
          {
            path: '/glossary',
            lazy: async () => ({ Component: (await glossaryPage()).GlossaryPage }),
          },
          {
            path: '/help',
            lazy: async () => ({ Component: (await helpPages()).HelpIndexPage }),
          },
          {
            // Refused by the server for anyone without the right to edit.
            path: '/help/new',
            handle: { wide: true },
            lazy: async () => ({ Component: (await helpPages()).HelpEditPage }),
          },
          {
            path: '/help/:slug',
            lazy: async () => ({ Component: (await helpPages()).HelpArticlePage }),
          },
          {
            path: '/help/:slug/edit',
            handle: { wide: true },
            lazy: async () => ({ Component: (await helpPages()).HelpEditPage }),
          },
          {
            path: '/settings',
            lazy: async () => ({ Component: (await settingsPage()).SettingsPage }),
          },
          {
            element: <RequireRole roles={['root']} />,
            children: [
              {
                path: '/access',
                lazy: async () => ({ Component: (await accessPage()).AccessPage }),
              },
            ],
          },
          {
            element: <RequireRole roles={MODERATORS} />,
            children: [
              {
                path: '/moderation',
                lazy: async () => ({ Component: (await moderationPage()).ModerationPage }),
              },
            ],
          },
          {
            element: <RequireRole roles={['teacher']} />,
            children: [
              {
                path: '/teaching',
                lazy: async () => ({ Component: (await teachingPages()).TeachingPage }),
              },
              {
                path: '/teaching/inbox',
                lazy: async () => ({ Component: (await teachingPages()).InboxPage }),
              },
              {
                path: '/teaching/inbox/:submissionId',
                lazy: async () => ({ Component: (await teachingPages()).InboxResultPage }),
              },
              {
                path: '/studio',
                lazy: async () => ({ Component: (await studioPages()).StudioPage }),
              },
              {
                path: '/studio/new-lesson',
                lazy: async () => ({ Component: (await studioPages()).NewStandaloneLessonPage }),
              },
              {
                // A lesson that stands alone: "-" where its course would be.
                path: '/studio/:author/-/:lesson',
                lazy: async () => ({ Component: (await studioPages()).StandaloneLessonPage }),
              },
              {
                path: '/studio/:author/:course',
                // The editor needs room for the course tree beside the form.
                handle: { wide: true },
                lazy: async () => ({ Component: (await studioPages()).CourseLayout }),
                children: [
                  {
                    index: true,
                    lazy: async () => ({ Component: (await studioPages()).CoursePage }),
                  },
                  {
                    path: 'topics/:topic',
                    lazy: async () => ({ Component: (await studioPages()).TopicPage }),
                  },
                  {
                    path: 'new-topic',
                    lazy: async () => ({ Component: (await studioPages()).NewTopicPage }),
                  },
                  {
                    path: 'lessons/:lesson',
                    lazy: async () => ({ Component: (await studioPages()).LessonPage }),
                  },
                  {
                    path: 'new-lesson',
                    lazy: async () => ({ Component: (await studioPages()).NewLessonPage }),
                  },
                ],
              },
            ],
          },
        ],
      },
      {
        element: <RequireAnonymous />,
        children: [
          { path: '/login', element: <LoginPage /> },
          { path: '/register', element: <RegisterPage /> },
        ],
      },
      // Opened from a mail, signed in or not.
      { path: '/verify-email', element: <VerifyEmailPage /> },
      { path: '*', element: <NotFoundPage /> },
        ],
      },
    ],
  },
]);
