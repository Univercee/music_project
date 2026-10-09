import { createAsyncThunk } from '@reduxjs/toolkit';

import { baseApi, refreshSession, type RefreshOutcome } from './baseApi';
import { sessionEnded, sessionStarted, userUpdated } from './sessionSlice';
import type {
  Answer,
  AnswerOut,
  AttemptKind,
  AttemptOut,
  ContentTree,
  CourseDraftOut,
  CourseOut,
  DraftCourse,
  DraftLesson,
  DraftTopic,
  EditorTemplates,
  Glossary,
  LessonDraftOut,
  LessonOut,
  LoginIn,
  ProgressOut,
  RegisterIn,
  SaveOut,
  SessionOut,
  SetupOut,
  TopicDraftOut,
  UserOut,
  UserPatch,
} from './types';

export interface AttemptRef {
  id: string;
  lang: string;
}

export interface SubmitAnswerArgs {
  attemptId: string;
  itemIndex: number;
  answer: Answer;
  /** Makes a repeated delivery of the same answer harmless. */
  idempotencyKey: string;
  lang: string;
}

interface SaveArgs<Body> {
  body: Body;
  /** Check the draft and report problems without saving it. */
  dryRun: boolean;
}

/** A real save changes what learners see, the editor's tree and what is unlocked. */
const savedTags = (_result: unknown, error: unknown, { dryRun }: { dryRun: boolean }) =>
  error || dryRun ? [] : (['Content', 'Editor', 'Progress'] as const);

export const api = baseApi.injectEndpoints({
  endpoints: (build) => ({
    // ------------------------------------------------------------------ content
    getCourse: build.query<CourseOut, string>({
      query: (lang) => ({ url: '/content/course', params: { lang } }),
      providesTags: ['Content'],
    }),
    getLesson: build.query<LessonOut, { id: string; lang: string }>({
      query: ({ id, lang }) => ({ url: `/content/lessons/${id}`, params: { lang } }),
      providesTags: ['Content'],
    }),
    getGlossary: build.query<Glossary, string>({
      query: (lang) => ({ url: '/content/glossary', params: { lang } }),
    }),

    // ----------------------------------------------------------------- progress
    getProgress: build.query<ProgressOut, void>({
      query: () => '/progress',
      providesTags: ['Progress'],
    }),
    setPosition: build.mutation<void, { lessonId: string; stepIndex: number }>({
      query: ({ lessonId, stepIndex }) => ({
        url: `/progress/lessons/${lessonId}/position`,
        method: 'PUT',
        body: { stepIndex },
      }),
    }),

    // ----------------------------------------------------------------- attempts
    startAttempt: build.mutation<
      AttemptOut,
      { kind: AttemptKind; targetId: string; restart?: boolean; lang: string }
    >({
      query: ({ lang, kind, targetId, restart = false }) => ({
        url: '/attempts',
        method: 'POST',
        params: { lang },
        body: { kind, targetId, restart },
      }),
      async onQueryStarted({ lang }, { dispatch, queryFulfilled }) {
        try {
          const { data } = await queryFulfilled;
          dispatch(api.util.upsertQueryData('getAttempt', { id: data.id, lang }, data));
        } catch {
          // The component reads the error from the mutation state.
        }
      },
    }),
    getAttempt: build.query<AttemptOut, AttemptRef>({
      query: ({ id, lang }) => ({ url: `/attempts/${id}`, params: { lang } }),
      providesTags: (_result, _error, { id }) => [{ type: 'Attempt', id }],
    }),
    submitAnswer: build.mutation<AnswerOut, SubmitAnswerArgs>({
      query: ({ attemptId, itemIndex, answer, idempotencyKey }) => ({
        url: `/attempts/${attemptId}/answers`,
        method: 'POST',
        headers: { 'Idempotency-Key': idempotencyKey },
        body: { itemIndex, answer },
      }),
      async onQueryStarted({ attemptId, lang }, { dispatch, queryFulfilled }) {
        try {
          const { data } = await queryFulfilled;
          // The attempt in the cache is the single place the UI reads results from.
          dispatch(
            api.util.updateQueryData('getAttempt', { id: attemptId, lang }, (attempt) => {
              const item = attempt.items[data.itemIndex];
              if (item) item.result = data.result;
            }),
          );
        } catch {
          // The outbox decides whether to retry.
        }
      },
    }),
    finishAttempt: build.mutation<AttemptOut, AttemptRef>({
      query: ({ id, lang }) => ({ url: `/attempts/${id}/finish`, method: 'POST', params: { lang } }),
      invalidatesTags: ['Progress'],
      async onQueryStarted({ lang }, { dispatch, queryFulfilled }) {
        try {
          const { data } = await queryFulfilled;
          dispatch(api.util.upsertQueryData('getAttempt', { id: data.id, lang }, data));
        } catch {
          // Reported through the mutation state.
        }
      },
    }),

    // --------------------------------------------------------------------- auth
    getSetup: build.query<SetupOut, void>({
      query: () => '/auth/setup',
      // Asked anew whenever the registration page opens: it changes once, for good.
      keepUnusedDataFor: 0,
    }),
    register: build.mutation<SessionOut, RegisterIn>({
      query: (body) => ({ url: '/auth/register', method: 'POST', body }),
      async onQueryStarted(_, { dispatch, queryFulfilled }) {
        try {
          dispatch(sessionStarted((await queryFulfilled).data));
        } catch {
          // Shown by the form.
        }
      },
    }),
    login: build.mutation<SessionOut, LoginIn>({
      query: (body) => ({ url: '/auth/login', method: 'POST', body }),
      async onQueryStarted(_, { dispatch, queryFulfilled }) {
        try {
          dispatch(sessionStarted((await queryFulfilled).data));
        } catch {
          // Shown by the form.
        }
      },
    }),
    logout: build.mutation<void, void>({
      query: () => ({ url: '/auth/logout', method: 'POST' }),
      async onQueryStarted(_, { dispatch, queryFulfilled }) {
        try {
          await queryFulfilled;
        } finally {
          // Sign out locally even if the server could not be reached.
          dispatch(sessionEnded());
          dispatch(api.util.resetApiState());
        }
      },
    }),
    // ----------------------------------------------------- content editor (admins)
    getContentTree: build.query<ContentTree, void>({
      query: () => '/admin/content',
      providesTags: ['Editor'],
    }),
    getEditorTemplates: build.query<EditorTemplates, void>({
      query: () => '/admin/content/templates',
    }),
    // Drafts are never served from the cache: an edit must start from the latest state.
    getCourseDraft: build.query<CourseDraftOut, void>({
      query: () => '/admin/content/course',
      providesTags: ['Editor'],
      keepUnusedDataFor: 0,
    }),
    getTopicDraft: build.query<TopicDraftOut, string>({
      query: (id) => `/admin/content/topics/${id}`,
      providesTags: ['Editor'],
      keepUnusedDataFor: 0,
    }),
    getLessonDraft: build.query<LessonDraftOut, string>({
      query: (id) => `/admin/content/lessons/${id}`,
      providesTags: ['Editor'],
      keepUnusedDataFor: 0,
    }),
    saveCourse: build.mutation<SaveOut, SaveArgs<{ baseRevision: string; course: DraftCourse }>>({
      query: ({ body, dryRun }) => ({
        url: '/admin/content/course',
        method: 'PUT',
        params: { dryRun },
        body,
      }),
      invalidatesTags: savedTags,
    }),
    saveTopic: build.mutation<
      SaveOut,
      SaveArgs<{ baseRevision: string | null; topic: DraftTopic }> & { id: string }
    >({
      query: ({ id, body, dryRun }) => ({
        url: `/admin/content/topics/${id}`,
        method: 'PUT',
        params: { dryRun },
        body,
      }),
      invalidatesTags: savedTags,
    }),
    saveLesson: build.mutation<
      SaveOut,
      SaveArgs<{ baseRevision: string | null; topicId: string | null; lesson: DraftLesson }> & {
        id: string;
      }
    >({
      query: ({ id, body, dryRun }) => ({
        url: `/admin/content/lessons/${id}`,
        method: 'PUT',
        params: { dryRun },
        body,
      }),
      invalidatesTags: savedTags,
    }),

    updateMe: build.mutation<UserOut, UserPatch>({
      query: (body) => ({ url: '/users/me', method: 'PATCH', body }),
      async onQueryStarted(_, { dispatch, queryFulfilled }) {
        try {
          dispatch(userUpdated((await queryFulfilled).data));
        } catch {
          // Preferences stay local; they sync on the next change.
        }
      },
    }),
  }),
});

export const {
  useGetCourseQuery,
  useGetLessonQuery,
  useGetGlossaryQuery,
  useGetProgressQuery,
  useStartAttemptMutation,
  useGetAttemptQuery,
  useFinishAttemptMutation,
  useGetSetupQuery,
  useRegisterMutation,
  useLoginMutation,
  useLogoutMutation,
  useUpdateMeMutation,
  useGetContentTreeQuery,
  useGetEditorTemplatesQuery,
  useGetCourseDraftQuery,
  useGetTopicDraftQuery,
  useGetLessonDraftQuery,
  useSaveCourseMutation,
  useSaveTopicMutation,
  useSaveLessonMutation,
} = api;

/** On startup: turn the refresh cookie, if there is one, into a session. */
export const restoreSession = createAsyncThunk<RefreshOutcome>('session/restore', (_, thunkApi) =>
  refreshSession({ ...thunkApi, endpoint: 'restoreSession', type: 'mutation' }),
);
