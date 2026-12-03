// Queries and mutations for courses, groups and the student cabinet (Phase 2).
import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { useAuth } from '@/shared/auth/AuthProvider'

import { api } from './client'
import type {
  Course,
  CourseDetail,
  Group,
  GroupLesson,
  GroupProgress,
  GroupStatus,
  Lesson,
  Member,
  MembershipStatus,
  MyGroup,
  MyLesson,
  MyLessonBrief,
  Page,
  ScheduleSlot,
} from './types'

type Params = Record<string, string | number | boolean | undefined | null>
const clean = (p: Params): Params =>
  Object.fromEntries(Object.entries(p).filter(([, v]) => v !== undefined && v !== null && v !== ''))

// ---------------------------------------------------------------------------
// Courses
// ---------------------------------------------------------------------------

export interface CourseFilters {
  search?: string
  is_active?: boolean
  offset: number
  limit: number
}

export function useCourses(filters: CourseFilters, enabled = true) {
  return useQuery({
    queryKey: ['courses', filters],
    queryFn: async () => (await api.get<Page<Course>>('/courses', { params: clean({ ...filters }) })).data,
    placeholderData: keepPreviousData,
    enabled,
  })
}

/** Active courses for pickers (groups). */
export function useActiveCourses() {
  const { can } = useAuth()
  return useQuery({
    queryKey: ['courses', 'active-all'],
    queryFn: async () =>
      (await api.get<Page<Course>>('/courses', { params: { is_active: true, limit: 100 } })).data.items,
    enabled: can('course.view'),
    staleTime: 60_000,
  })
}

export function useCourse(id: string | undefined) {
  return useQuery({
    queryKey: ['course', id],
    queryFn: async () => (await api.get<CourseDetail>(`/courses/${id}`)).data,
    enabled: Boolean(id),
  })
}

export interface CourseInput {
  title: string
  description: string | null
  duration_months: number | null
  is_active?: boolean
}

/** Every content mutation returns the updated course tree; put it straight into the cache. */
function useCourseMutation<V>(fn: (vars: V) => Promise<CourseDetail>) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSuccess: (course) => {
      qc.setQueryData(['course', course.id], course)
      void qc.invalidateQueries({ queryKey: ['courses'] })
    },
  })
}

export const useCreateCourse = () =>
  useCourseMutation(async (input: CourseInput) => (await api.post<CourseDetail>('/courses', input)).data)

export const useUpdateCourse = () =>
  useCourseMutation(
    async ({ id, input }: { id: string; input: Partial<CourseInput> }) =>
      (await api.patch<CourseDetail>(`/courses/${id}`, input)).data,
  )

export const useCreateModule = () =>
  useCourseMutation(
    async ({ courseId, title }: { courseId: string; title: string }) =>
      (await api.post<CourseDetail>(`/courses/${courseId}/modules`, { title })).data,
  )

export const useUpdateModule = () =>
  useCourseMutation(
    async ({ id, title }: { id: string; title: string }) =>
      (await api.patch<CourseDetail>(`/modules/${id}`, { title })).data,
  )

export const useDeleteModule = () =>
  useCourseMutation(async (id: string) => (await api.delete<CourseDetail>(`/modules/${id}`)).data)

export const useReorderModules = () =>
  useCourseMutation(
    async ({ courseId, ids }: { courseId: string; ids: string[] }) =>
      (await api.put<CourseDetail>(`/courses/${courseId}/modules/order`, { ids })).data,
  )

export const useReorderLessons = () =>
  useCourseMutation(
    async ({ moduleId, ids }: { moduleId: string; ids: string[] }) =>
      (await api.put<CourseDetail>(`/modules/${moduleId}/lessons/order`, { ids })).data,
  )

export function useLesson(id: string | null) {
  return useQuery({
    queryKey: ['lesson', id],
    queryFn: async () => (await api.get<Lesson>(`/lessons/${id}`)).data,
    enabled: Boolean(id),
  })
}

export function useCreateLesson(courseId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ moduleId, title }: { moduleId: string; title: string }) =>
      (await api.post<Lesson>(`/modules/${moduleId}/lessons`, { title, content: '' })).data,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['course', courseId] }),
  })
}

export function useUpdateLesson(courseId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, input }: { id: string; input: { title?: string; content?: string } }) =>
      (await api.patch<Lesson>(`/lessons/${id}`, input)).data,
    onSuccess: (lesson) => {
      qc.setQueryData(['lesson', lesson.id], lesson)
      void qc.invalidateQueries({ queryKey: ['course', courseId] })
    },
  })
}

export function useDeleteLesson(courseId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (id: string) => {
      await api.delete(`/lessons/${id}`)
    },
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['course', courseId] }),
  })
}

// ---------------------------------------------------------------------------
// Groups
// ---------------------------------------------------------------------------

export interface GroupFilters {
  search?: string
  status?: GroupStatus
  course_id?: string
  teacher_id?: string
  branch_id?: string
  offset: number
  limit: number
}

export function useGroups(filters: GroupFilters, enabled = true) {
  return useQuery({
    queryKey: ['groups', filters],
    queryFn: async () => (await api.get<Page<Group>>('/groups', { params: clean({ ...filters }) })).data,
    placeholderData: keepPreviousData,
    enabled,
  })
}

export function useGroup(id: string | undefined) {
  return useQuery({
    queryKey: ['group', id],
    queryFn: async () => (await api.get<Group>(`/groups/${id}`)).data,
    enabled: Boolean(id),
  })
}

export interface GroupInput {
  name: string
  course_id: string
  teacher_id: string
  branch_id?: string
  schedule: ScheduleSlot[]
  start_date: string
  end_date: string | null
  status?: GroupStatus
  monthly_fee?: number
  room?: string | null
}

export function useCreateGroup() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (input: GroupInput) => (await api.post<Group>('/groups', input)).data,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['groups'] }),
  })
}

export function useUpdateGroup() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, input }: { id: string; input: Partial<Omit<GroupInput, 'course_id' | 'branch_id'>> }) =>
      (await api.patch<Group>(`/groups/${id}`, input)).data,
    onSuccess: (group) => {
      qc.setQueryData(['group', group.id], group)
      void qc.invalidateQueries({ queryKey: ['groups'] })
    },
  })
}

export function useMembers(groupId: string, includeLeft: boolean) {
  return useQuery({
    queryKey: ['group', groupId, 'members', includeLeft],
    queryFn: async () =>
      (await api.get<Member[]>(`/groups/${groupId}/students`, { params: { include_left: includeLeft } })).data,
  })
}

function useGroupMutation<V, R>(groupId: string, fn: (vars: V) => Promise<R>) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['group', groupId] })
      void qc.invalidateQueries({ queryKey: ['groups'] })
      void qc.invalidateQueries({ queryKey: ['students'] })
    },
  })
}

export const useAddMember = (groupId: string) =>
  useGroupMutation(
    groupId,
    async (studentId: string) =>
      (await api.post<Member>(`/groups/${groupId}/students`, { student_id: studentId })).data,
  )

export const useUpdateMember = (groupId: string) =>
  useGroupMutation(
    groupId,
    async ({ id, status }: { id: string; status: MembershipStatus }) =>
      (await api.patch<Member>(`/groups/${groupId}/students/${id}`, { status })).data,
  )

export function useGroupLessons(groupId: string) {
  return useQuery({
    queryKey: ['group', groupId, 'lessons'],
    queryFn: async () => (await api.get<GroupLesson[]>(`/groups/${groupId}/lessons`)).data,
  })
}

export const useReleaseLesson = (groupId: string) =>
  useGroupMutation(
    groupId,
    async (lessonId: string) =>
      (await api.post<GroupLesson[]>(`/groups/${groupId}/releases`, { lesson_id: lessonId })).data,
  )

export function useGroupProgress(groupId: string) {
  return useQuery({
    queryKey: ['group', groupId, 'progress'],
    queryFn: async () => (await api.get<GroupProgress>(`/groups/${groupId}/progress`)).data,
  })
}

// ---------------------------------------------------------------------------
// Student cabinet
// ---------------------------------------------------------------------------

export function useMyGroups() {
  return useQuery({
    queryKey: ['me', 'groups'],
    queryFn: async () => (await api.get<MyGroup[]>('/me/groups')).data,
  })
}

export function useMyGroupLessons(groupId: string | undefined) {
  return useQuery({
    queryKey: ['me', 'groups', groupId, 'lessons'],
    queryFn: async () => (await api.get<MyLessonBrief[]>(`/me/groups/${groupId}/lessons`)).data,
    enabled: Boolean(groupId),
  })
}

export function useMyLesson(id: string | undefined) {
  return useQuery({
    queryKey: ['me', 'lesson', id],
    queryFn: async () => (await api.get<MyLesson>(`/me/lessons/${id}`)).data,
    enabled: Boolean(id),
  })
}

export function useCompleteLesson() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (id: string) => (await api.post<MyLesson>(`/me/lessons/${id}/complete`)).data,
    onSuccess: (lesson) => {
      qc.setQueryData(['me', 'lesson', lesson.id], lesson)
      void qc.invalidateQueries({ queryKey: ['me', 'groups'] })
    },
  })
}
