import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from './client'
import type {
  Assignment,
  MyAssignment,
  MyAssignmentDetail,
  Page,
  PendingSubmission,
  StudentSubmissionRow,
  Submission,
  SubmissionType,
} from './types'

export interface AssignmentInput {
  title: string
  description: string
  lesson_id: string | null
  deadline: string
  max_score: number
  submission_type: SubmissionType
  allow_late: boolean
  attachment_ids: string[]
}

// -- staff -------------------------------------------------------------------

export function useGroupAssignments(groupId: string) {
  return useQuery({
    queryKey: ['assignments', 'group', groupId],
    queryFn: async () => (await api.get<Assignment[]>(`/groups/${groupId}/assignments`)).data,
  })
}

export function useAssignment(id: string) {
  return useQuery({
    queryKey: ['assignment', id],
    queryFn: async () => (await api.get<Assignment>(`/assignments/${id}`)).data,
  })
}

export function useAssignmentSubmissions(id: string) {
  return useQuery({
    queryKey: ['assignment', id, 'submissions'],
    queryFn: async () => (await api.get<StudentSubmissionRow[]>(`/assignments/${id}/submissions`)).data,
  })
}

export function useStudentHistory(assignmentId: string, studentId: string | null) {
  return useQuery({
    queryKey: ['assignment', assignmentId, 'history', studentId],
    queryFn: async () =>
      (await api.get<Submission[]>(`/assignments/${assignmentId}/students/${studentId}/submissions`)).data,
    enabled: Boolean(studentId),
  })
}

export function usePendingSubmissions(offset: number, limit: number) {
  return useQuery({
    queryKey: ['submissions', 'pending', offset, limit],
    queryFn: async () =>
      (await api.get<Page<PendingSubmission>>('/submissions/pending', { params: { offset, limit } })).data,
  })
}

function useInvalidateAssignments() {
  const qc = useQueryClient()
  return () => {
    void qc.invalidateQueries({ queryKey: ['assignments'] })
    void qc.invalidateQueries({ queryKey: ['assignment'] })
    void qc.invalidateQueries({ queryKey: ['submissions'] })
  }
}

export function useCreateAssignment(groupId: string) {
  const invalidate = useInvalidateAssignments()
  return useMutation({
    mutationFn: async (input: AssignmentInput) =>
      (await api.post<Assignment>(`/groups/${groupId}/assignments`, input)).data,
    onSuccess: invalidate,
  })
}

export function useUpdateAssignment() {
  const invalidate = useInvalidateAssignments()
  return useMutation({
    mutationFn: async ({ id, input }: { id: string; input: Partial<AssignmentInput> & { clear_lesson?: boolean } }) =>
      (await api.patch<Assignment>(`/assignments/${id}`, input)).data,
    onSuccess: invalidate,
  })
}

export function useDeleteAssignment() {
  const invalidate = useInvalidateAssignments()
  return useMutation({
    mutationFn: async (id: string) => {
      await api.delete(`/assignments/${id}`)
    },
    onSuccess: invalidate,
  })
}

export function useGradeSubmission() {
  const invalidate = useInvalidateAssignments()
  return useMutation({
    mutationFn: async ({ id, score, feedback }: { id: string; score: number; feedback: string }) =>
      (await api.post<Submission>(`/submissions/${id}/grade`, { score, feedback: feedback || null })).data,
    onSuccess: invalidate,
  })
}

export function useReturnSubmission() {
  const invalidate = useInvalidateAssignments()
  return useMutation({
    mutationFn: async ({ id, feedback }: { id: string; feedback: string }) =>
      (await api.post<Submission>(`/submissions/${id}/return`, { feedback })).data,
    onSuccess: invalidate,
  })
}

// -- student -------------------------------------------------------------------

/** All active-group assignments, or one group's when `groupId` is given (null = wait). */
export function useMyAssignments(groupId?: string | null) {
  return useQuery({
    queryKey: ['me', 'assignments', groupId ?? 'all'],
    queryFn: async () =>
      (await api.get<MyAssignment[]>('/me/assignments', { params: groupId ? { group_id: groupId } : {} })).data,
    enabled: groupId !== null,
  })
}

export function useMyAssignment(id: string) {
  return useQuery({
    queryKey: ['me', 'assignment', id],
    queryFn: async () => (await api.get<MyAssignmentDetail>(`/me/assignments/${id}`)).data,
  })
}

export function useSubmitAssignment(id: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (body: { text?: string; link?: string; file_ids?: string[] }) =>
      (await api.post<MyAssignmentDetail>(`/me/assignments/${id}/submissions`, body)).data,
    onSuccess: (detail) => {
      qc.setQueryData(['me', 'assignment', id], detail)
      void qc.invalidateQueries({ queryKey: ['me', 'assignments'] })
    },
  })
}
