/** Teaching: invitations, students and teachers, access to private content. */
import { baseApi } from '../baseApi';
import type {
  CatalogItem,
  Grants,
  Invite,
  InvitePreview,
  Student,
  Teacher,
} from '../types';
/** A private course or standalone lesson that its author shares with students. */
interface Shared {
  kind: 'course' | 'lesson';
  id: string;
}

export const teachingApi = baseApi.injectEndpoints({
  endpoints: (build) => ({
    getShared: build.query<CatalogItem[], string>({
      query: (lang) => ({ url: '/catalog/shared', params: { lang } }),
      providesTags: ['Content', 'Teaching'],
    }),
    listInvites: build.query<Invite[], void>({
      query: () => '/teaching/invites',
      providesTags: ['Teaching'],
    }),
    createInvite: build.mutation<Invite, void>({
      query: () => ({ url: '/teaching/invites', method: 'POST', body: {} }),
      invalidatesTags: ['Teaching'],
    }),
    revokeInvite: build.mutation<void, string>({
      query: (code) => ({ url: `/teaching/invites/${code}`, method: 'DELETE' }),
      invalidatesTags: ['Teaching'],
    }),
    previewInvite: build.query<InvitePreview, string>({
      query: (code) => `/invites/${code}`,
      providesTags: ['Teaching'],
    }),
    acceptInvite: build.mutation<Teacher, string>({
      query: (code) => ({ url: `/invites/${code}/accept`, method: 'POST' }),
      invalidatesTags: ['Teaching'],
    }),
    listStudents: build.query<Student[], void>({
      query: () => '/teaching/students',
      providesTags: ['Teaching'],
    }),
    removeStudent: build.mutation<void, string>({
      query: (id) => ({ url: `/teaching/students/${id}`, method: 'DELETE' }),
      invalidatesTags: ['Teaching'],
    }),
    listMyTeachers: build.query<Teacher[], void>({
      query: () => '/me/teachers',
      providesTags: ['Teaching'],
    }),
    // Leaving a teacher also takes away the private content they shared.
    leaveTeacher: build.mutation<void, string>({
      query: (id) => ({ url: `/me/teachers/${id}`, method: 'DELETE' }),
      invalidatesTags: ['Teaching', 'Content'],
    }),
    getGrants: build.query<Grants, Shared>({
      query: ({ kind, id }) => `/teaching/grants/${kind}/${id}`,
      providesTags: ['Teaching'],
    }),
    setGrants: build.mutation<Grants, Shared & { studentIds: string[] }>({
      query: ({ kind, id, studentIds }) => ({
        url: `/teaching/grants/${kind}/${id}`,
        method: 'PUT',
        body: { studentIds },
      }),
      invalidatesTags: ['Teaching'],
    }),
  }),
});

export const {
  useGetSharedQuery,
  useListInvitesQuery,
  useCreateInviteMutation,
  useRevokeInviteMutation,
  usePreviewInviteQuery,
  useAcceptInviteMutation,
  useListStudentsQuery,
  useRemoveStudentMutation,
  useListMyTeachersQuery,
  useLeaveTeacherMutation,
  useGetGrantsQuery,
  useSetGrantsMutation,
} = teachingApi;
