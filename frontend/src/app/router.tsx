import { createBrowserRouter } from 'react-router';

import { RequireAdmin, RequireAnonymous, RequireAuth } from '@/features/auth/RequireAuth';
import { LoginPage, NotFoundPage, RegisterPage } from '@/pages/AuthPages';
import { CourseMapPage } from '@/pages/CourseMapPage';

import { AppShell } from './AppShell';

// The lesson and settings pages pull in the exercise engine and the Markdown
// renderer. They load on first visit, so signing in and the course map stay light.
const lessonPages = () => import('@/pages/LessonPages');
const settingsPage = () => import('@/pages/SettingsPage');
// The content editor is used by admins only; nobody else downloads it.
const adminPages = () => import('@/pages/AdminPages');

export const router = createBrowserRouter([
  {
    element: <AppShell />,
    children: [
      {
        element: <RequireAuth />,
        children: [
          { path: '/', element: <CourseMapPage /> },
          {
            path: '/lessons/:lessonId',
            lazy: async () => ({ Component: (await lessonPages()).LessonPage }),
          },
          {
            path: '/lessons/:lessonId/test',
            lazy: async () => ({ Component: (await lessonPages()).LessonTestPage }),
          },
          {
            path: '/topics/:topicId/check',
            lazy: async () => ({ Component: (await lessonPages()).TopicCheckPage }),
          },
          {
            path: '/settings',
            lazy: async () => ({ Component: (await settingsPage()).SettingsPage }),
          },
          {
            element: <RequireAdmin />,
            children: [
              {
                path: '/admin',
                // The editor needs room for the course tree beside the form.
                handle: { wide: true },
                lazy: async () => ({ Component: (await adminPages()).AdminLayout }),
                children: [
                  {
                    index: true,
                    lazy: async () => ({ Component: (await adminPages()).AdminCoursePage }),
                  },
                  {
                    path: 'topics/:topicId',
                    lazy: async () => ({ Component: (await adminPages()).AdminTopicPage }),
                  },
                  {
                    path: 'new-topic',
                    lazy: async () => ({ Component: (await adminPages()).AdminNewTopicPage }),
                  },
                  {
                    path: 'lessons/:lessonId',
                    lazy: async () => ({ Component: (await adminPages()).AdminLessonPage }),
                  },
                  {
                    path: 'new-lesson',
                    lazy: async () => ({ Component: (await adminPages()).AdminNewLessonPage }),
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
      { path: '*', element: <NotFoundPage /> },
    ],
  },
]);
