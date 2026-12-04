import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from './client'
import type {
  Certificate,
  CertificateCheck,
  CertificateDocument,
  CertificateRules,
  GroupCertificates,
  IssueResult,
  Lead,
  LeadBoard,
  LeadConverted,
  LeadDetail,
  LeadInput,
  LeadStatus,
  Page,
  StudentProgress,
} from './types'

// --- Progress ----------------------------------------------------------------

export function useStudentProgress(studentId: string, months: number) {
  return useQuery({
    queryKey: ['progress', studentId, months],
    queryFn: async () =>
      (await api.get<StudentProgress>(`/students/${studentId}/progress`, { params: { months } })).data,
    placeholderData: keepPreviousData,
  })
}

export function useMyProgress(months: number) {
  return useQuery({
    queryKey: ['progress', 'me', months],
    queryFn: async () => (await api.get<StudentProgress>('/me/progress', { params: { months } })).data,
    placeholderData: keepPreviousData,
  })
}

// --- Leads -------------------------------------------------------------------

export interface LeadFilters {
  status?: LeadStatus | ''
  search?: string
  mine?: boolean
  offset: number
  limit: number
}

export function useLeads(f: LeadFilters) {
  return useQuery({
    queryKey: ['leads', 'list', f],
    queryFn: async () =>
      (
        await api.get<Page<Lead>>('/leads', {
          params: {
            status: f.status || undefined,
            search: f.search || undefined,
            mine: f.mine || undefined,
            offset: f.offset,
            limit: f.limit,
          },
        })
      ).data,
    placeholderData: keepPreviousData,
  })
}

export function useLeadBoard() {
  return useQuery({
    queryKey: ['leads', 'board'],
    queryFn: async () => (await api.get<LeadBoard>('/leads/board')).data,
  })
}

export function useLead(id: string | null) {
  return useQuery({
    queryKey: ['leads', 'one', id],
    queryFn: async () => (await api.get<LeadDetail>(`/leads/${id}`)).data,
    enabled: Boolean(id),
  })
}

function useLeadMutation<I, O extends { id?: string }>(fn: (input: I) => Promise<O>) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: fn,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['leads'] }),
  })
}

export function useCreateLead() {
  return useLeadMutation(async (input: LeadInput) => (await api.post<LeadDetail>('/leads', input)).data)
}

export function useUpdateLead(id: string) {
  return useLeadMutation(
    async (input: Partial<LeadInput> & Record<string, unknown>) =>
      (await api.patch<LeadDetail>(`/leads/${id}`, input)).data,
  )
}

export function useSetLeadStatus(id: string) {
  return useLeadMutation(
    async (input: { status: Exclude<LeadStatus, 'enrolled'>; note?: string | null; lost_reason?: string | null }) =>
      (await api.post<LeadDetail>(`/leads/${id}/status`, input)).data,
  )
}

export function useAddLeadNote(id: string) {
  return useLeadMutation(async (text: string) => (await api.post<LeadDetail>(`/leads/${id}/notes`, { text })).data)
}

export function useConvertLead(id: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (input: { username?: string | null; phone?: string | null; group_id?: string | null }) =>
      (await api.post<LeadConverted>(`/leads/${id}/convert`, input)).data,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['leads'] })
      void qc.invalidateQueries({ queryKey: ['people'] })
      void qc.invalidateQueries({ queryKey: ['groups'] })
    },
  })
}

// --- Certificates --------------------------------------------------------------

export function useCertificateRules(enabled: boolean) {
  return useQuery({
    queryKey: ['certificates', 'rules'],
    queryFn: async () => (await api.get<CertificateRules>('/certificates/rules')).data,
    enabled,
  })
}

export function useSetCertificateRules() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (data: CertificateRules) => (await api.put<CertificateRules>('/certificates/rules', data)).data,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['certificates'] }),
  })
}

export function useCertificateDocument(enabled: boolean) {
  return useQuery({
    queryKey: ['certificates', 'document'],
    queryFn: async () => (await api.get<CertificateDocument>('/certificates/document')).data,
    enabled,
  })
}

export function useSetCertificateDocument() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (imageId: string | null) =>
      (await api.put<CertificateDocument>('/certificates/document', { image_id: imageId })).data,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['certificates'] }),
  })
}

export function useGroupCertificates(groupId: string) {
  return useQuery({
    queryKey: ['certificates', 'group', groupId],
    queryFn: async () => (await api.get<GroupCertificates>(`/groups/${groupId}/certificates`)).data,
  })
}

export function useIssueCertificates(groupId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (input: { student_ids: string[]; force: boolean }) =>
      (await api.post<IssueResult>(`/groups/${groupId}/certificates`, input)).data,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['certificates'] }),
  })
}

export function useRevokeCertificate() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, reason }: { id: string; reason: string }) =>
      (await api.post<Certificate>(`/certificates/${id}/revoke`, { reason })).data,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['certificates'] }),
  })
}

export function useCertificate(id: string, mine: boolean) {
  return useQuery({
    queryKey: ['certificates', mine ? 'mine' : 'one', id],
    queryFn: async () => (await api.get<Certificate>(mine ? `/me/certificates/${id}` : `/certificates/${id}`)).data,
  })
}

export function useMyCertificates() {
  return useQuery({
    queryKey: ['certificates', 'mine'],
    queryFn: async () => (await api.get<Certificate[]>('/me/certificates')).data,
  })
}

/** Public check by code: works without a session. */
export function useVerifyCertificate(code: string) {
  return useQuery({
    queryKey: ['certificates', 'verify', code],
    queryFn: async () => (await api.get<CertificateCheck>(`/certificates/verify/${encodeURIComponent(code)}`)).data,
    enabled: code.length > 0,
    retry: false,
  })
}

// --- Monitoring ----------------------------------------------------------------

export interface SystemError {
  at: string
  source: 'server' | 'client'
  kind: string
  message: string
  request_id: string | null
  path: string | null
  method: string | null
  stack: string | null
  release: string | null
  user_agent: string | null
}

export function useSystemErrors(enabled: boolean) {
  return useQuery({
    queryKey: ['monitoring', 'errors'],
    queryFn: async () => (await api.get<SystemError[]>('/system/errors', { params: { limit: 100 } })).data,
    enabled,
    refetchInterval: 60_000,
  })
}
