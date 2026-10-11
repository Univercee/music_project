/** The studio: a teacher's own courses and lessons, their drafts, exercise schemas and previews. */
import { baseApi } from '../baseApi';
import type {
  ContentTree,
  CourseDraftOut,
  DraftCourse,
  DraftLesson,
  DraftTopic,
  EditorTemplates,
  ExerciseTypes,
  LessonDraftOut,
  NewCourseIn,
  PreviewIn,
  PreviewOut,
  Publication,
  PublicationIn,
  SaveOut,
  StandaloneLessonOut,
  StudioOut,
  TopicDraftOut,
} from '../types';
/** Something inside a course: a topic or a lesson of it. */
interface InCourse {
  courseId: string;
  id: string;
}

interface SaveArgs<Body> {
  body: Body;
  /** Check the draft and report problems without saving it. */
  dryRun: boolean;
}

/** A real save changes what learners see, the editor's tree and what is unlocked. */
const savedTags = (_result: unknown, error: unknown, { dryRun }: { dryRun: boolean }) =>
  error || dryRun ? [] : (['Content', 'Editor', 'Progress'] as const);

export const authoringApi = baseApi.injectEndpoints({
  endpoints: (build) => ({
    getStudio: build.query<StudioOut, void>({
      query: () => '/authoring',
      providesTags: ['Editor'],
    }),
    // Starting points for new content, with a text field per given language.
    getEditorTemplates: build.query<EditorTemplates, string[]>({
      query: (locales) =>
        `/authoring/templates?${locales.map((locale) => `locales=${encodeURIComponent(locale)}`).join('&')}`,
    }),
    // The schema of every exercise type: what the editor builds its forms from.
    getExerciseTypes: build.query<ExerciseTypes, void>({
      query: () => '/authoring/exercise-types',
      keepUnusedDataFor: 3600,
    }),
    // An item of a draft as a learner would be shown it. Nothing is saved.
    previewItem: build.mutation<PreviewOut, PreviewIn>({
      query: (body) => ({ url: '/authoring/preview', method: 'POST', body }),
    }),
    createCourse: build.mutation<{ id: string }, NewCourseIn>({
      query: (body) => ({ url: '/authoring/courses', method: 'POST', body }),
      invalidatesTags: ['Editor'],
    }),
    getContentTree: build.query<ContentTree, string>({
      query: (courseId) => `/authoring/courses/${courseId}`,
      providesTags: ['Editor'],
    }),
    publishCourse: build.mutation<Publication, { id: string; body: PublicationIn }>({
      query: ({ id, body }) => ({ url: `/authoring/courses/${id}/publication`, method: 'PUT', body }),
      invalidatesTags: ['Editor', 'Content'],
    }),
    // Drafts are never served from the cache: an edit must start from the latest state.
    getCourseDraft: build.query<CourseDraftOut, string>({
      query: (courseId) => `/authoring/courses/${courseId}/course`,
      providesTags: ['Editor'],
      keepUnusedDataFor: 0,
    }),
    getTopicDraft: build.query<TopicDraftOut, InCourse>({
      query: ({ courseId, id }) => `/authoring/courses/${courseId}/topics/${id}`,
      providesTags: ['Editor'],
      keepUnusedDataFor: 0,
    }),
    getLessonDraft: build.query<LessonDraftOut, InCourse>({
      query: ({ courseId, id }) => `/authoring/courses/${courseId}/lessons/${id}`,
      providesTags: ['Editor'],
      keepUnusedDataFor: 0,
    }),
    saveCourse: build.mutation<
      SaveOut,
      SaveArgs<{ baseRevision: string; course: DraftCourse }> & { courseId: string }
    >({
      query: ({ courseId, body, dryRun }) => ({
        url: `/authoring/courses/${courseId}/course`,
        method: 'PUT',
        params: { dryRun },
        body,
      }),
      invalidatesTags: savedTags,
    }),
    saveTopic: build.mutation<
      SaveOut,
      SaveArgs<{ baseRevision: string | null; topic: DraftTopic }> & InCourse
    >({
      query: ({ courseId, id, body, dryRun }) => ({
        url: `/authoring/courses/${courseId}/topics/${id}`,
        method: 'PUT',
        params: { dryRun },
        body,
      }),
      invalidatesTags: savedTags,
    }),
    saveLesson: build.mutation<
      SaveOut,
      SaveArgs<{ baseRevision: string | null; topicId: string | null; lesson: DraftLesson }> &
        InCourse
    >({
      query: ({ courseId, id, body, dryRun }) => ({
        url: `/authoring/courses/${courseId}/lessons/${id}`,
        method: 'PUT',
        params: { dryRun },
        body,
      }),
      invalidatesTags: savedTags,
    }),
    // A lesson that stands alone, outside any course.
    getStandaloneLesson: build.query<StandaloneLessonOut, string>({
      query: (id) => `/authoring/lessons/${id}`,
      providesTags: ['Editor'],
      keepUnusedDataFor: 0,
    }),
    saveStandaloneLesson: build.mutation<
      SaveOut,
      SaveArgs<{
        baseRevision: string | null;
        lesson: DraftLesson;
        locales?: string[];
        defaultLocale?: string;
      }> & { id: string }
    >({
      query: ({ id, body, dryRun }) => ({
        url: `/authoring/lessons/${id}`,
        method: 'PUT',
        params: { dryRun },
        body,
      }),
      invalidatesTags: savedTags,
    }),
    publishLesson: build.mutation<Publication, { id: string; body: PublicationIn }>({
      query: ({ id, body }) => ({ url: `/authoring/lessons/${id}/publication`, method: 'PUT', body }),
      invalidatesTags: ['Editor', 'Content'],
    }),
  }),
});

export const {
  useGetExerciseTypesQuery,
  usePreviewItemMutation,
  useGetStudioQuery,
  useCreateCourseMutation,
  usePublishCourseMutation,
  usePublishLessonMutation,
  useGetStandaloneLessonQuery,
  useSaveStandaloneLessonMutation,
  useGetContentTreeQuery,
  useGetEditorTemplatesQuery,
  useGetCourseDraftQuery,
  useGetTopicDraftQuery,
  useGetLessonDraftQuery,
  useSaveCourseMutation,
  useSaveTopicMutation,
  useSaveLessonMutation,
} = authoringApi;
