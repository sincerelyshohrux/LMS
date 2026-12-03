import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from './client'
import type {
  MyQuiz,
  MyQuizDetail,
  QuestionKind,
  Quiz,
  QuizAnswer,
  QuizAttempt,
  QuizDetail,
  QuizResultRow,
  QuizReveal,
} from './types'

export interface QuizSettingsInput {
  title: string
  description: string
  opens_at: string | null
  closes_at: string
  time_limit_minutes: number | null
  max_attempts: number
  shuffle_questions: boolean
  reveal: QuizReveal
}

export interface QuestionInput {
  kind: QuestionKind
  prompt: string
  points: number
  options: { id?: string; text: string; correct: boolean }[]
  accepted_answers: string[]
}

// -- staff -------------------------------------------------------------------

export function useGroupQuizzes(groupId: string) {
  return useQuery({
    queryKey: ['quizzes', 'group', groupId],
    queryFn: async () => (await api.get<Quiz[]>(`/groups/${groupId}/quizzes`)).data,
  })
}

export function useQuiz(id: string) {
  return useQuery({
    queryKey: ['quiz', id],
    queryFn: async () => (await api.get<QuizDetail>(`/quizzes/${id}`)).data,
  })
}

export function useQuizResults(id: string, enabled: boolean) {
  return useQuery({
    queryKey: ['quiz', id, 'results'],
    queryFn: async () => (await api.get<QuizResultRow[]>(`/quizzes/${id}/results`)).data,
    enabled,
  })
}

export function useStaffAttempt(id: string | null) {
  return useQuery({
    queryKey: ['quiz-attempt', id],
    queryFn: async () => (await api.get<QuizAttempt>(`/quiz-attempts/${id}`)).data,
    enabled: Boolean(id),
  })
}

function useQuizSaved() {
  const qc = useQueryClient()
  return (quiz: QuizDetail) => {
    qc.setQueryData(['quiz', quiz.id], quiz)
    void qc.invalidateQueries({ queryKey: ['quizzes'] })
  }
}

export function useCreateQuiz(groupId: string) {
  const saved = useQuizSaved()
  return useMutation({
    mutationFn: async (input: QuizSettingsInput) =>
      (await api.post<QuizDetail>(`/groups/${groupId}/quizzes`, input)).data,
    onSuccess: saved,
  })
}

export function useUpdateQuiz(id: string) {
  const saved = useQuizSaved()
  return useMutation({
    mutationFn: async (input: Partial<QuizSettingsInput>) =>
      (await api.patch<QuizDetail>(`/quizzes/${id}`, input)).data,
    onSuccess: saved,
  })
}

export function useSetQuestions(id: string) {
  const saved = useQuizSaved()
  return useMutation({
    mutationFn: async (questions: QuestionInput[]) =>
      (await api.put<QuizDetail>(`/quizzes/${id}/questions`, { questions })).data,
    onSuccess: saved,
  })
}

export function usePublishQuiz(id: string) {
  const saved = useQuizSaved()
  return useMutation({
    mutationFn: async (publish: boolean) =>
      (await api.post<QuizDetail>(`/quizzes/${id}/${publish ? 'publish' : 'unpublish'}`)).data,
    onSuccess: saved,
  })
}

export function useDeleteQuiz(id: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async () => {
      await api.delete(`/quizzes/${id}`)
    },
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['quizzes'] }),
  })
}

// -- student -----------------------------------------------------------------

export function useMyQuizzes() {
  return useQuery({
    queryKey: ['my-quizzes'],
    queryFn: async () => (await api.get<MyQuiz[]>('/me/quizzes')).data,
  })
}

export function useMyQuiz(id: string) {
  return useQuery({
    queryKey: ['my-quizzes', id],
    queryFn: async () => (await api.get<MyQuizDetail>(`/me/quizzes/${id}`)).data,
  })
}

export function useMyAttempt(id: string | null) {
  return useQuery({
    queryKey: ['my-attempt', id],
    queryFn: async () => (await api.get<QuizAttempt>(`/me/quiz-attempts/${id}`)).data,
    enabled: Boolean(id),
    staleTime: Infinity, // the page owns the draft answers while taking the quiz
  })
}

export function useStartAttempt(quizId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async () => (await api.post<QuizAttempt>(`/me/quizzes/${quizId}/attempts`)).data,
    onSuccess: (attempt) => {
      qc.setQueryData(['my-attempt', attempt.id], attempt)
      void qc.invalidateQueries({ queryKey: ['my-quizzes'] })
    },
  })
}

export function useSaveAnswers(attemptId: string) {
  return useMutation({
    mutationFn: async (answers: Record<string, QuizAnswer | null>) =>
      (await api.put<QuizAttempt>(`/me/quiz-attempts/${attemptId}/answers`, { answers })).data,
  })
}

export function useSubmitAttempt(attemptId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (answers: Record<string, QuizAnswer | null>) =>
      (await api.post<QuizAttempt>(`/me/quiz-attempts/${attemptId}/submit`, { answers })).data,
    onSuccess: (attempt) => {
      qc.setQueryData(['my-attempt', attempt.id], attempt)
      void qc.invalidateQueries({ queryKey: ['my-quizzes'] })
    },
  })
}
