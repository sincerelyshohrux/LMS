import { keepPreviousData, useMutation, useQuery, useQueryClient, type QueryKey } from '@tanstack/react-query'
import { useCallback, useEffect, useRef, useState } from 'react'

import { useAuth } from '@/shared/auth/context'

import { api } from './client'
import type {
  AuditLog,
  Branch,
  LoginHistory,
  Override,
  Page,
  PasswordReset,
  Permission,
  Role,
  StaffActivity,
  User,
  UserCreated,
  UserPermissions,
} from './types'

type Params = Record<string, string | number | boolean | undefined | null>

function clean(params: Params): Params {
  return Object.fromEntries(Object.entries(params).filter(([, v]) => v !== undefined && v !== null && v !== ''))
}

// ---------------------------------------------------------------------------
// Lookups
// ---------------------------------------------------------------------------

export function useBranches() {
  const { can } = useAuth()
  return useQuery({
    queryKey: ['branches'],
    queryFn: async () => (await api.get<Branch[]>('/branches')).data,
    enabled: can('branch.view'),
    staleTime: 60_000,
  })
}

export function useRoles() {
  const { can } = useAuth()
  return useQuery({
    queryKey: ['roles'],
    queryFn: async () => (await api.get<Role[]>('/roles')).data,
    enabled: can('role.view'),
    staleTime: 60_000,
  })
}

export function usePermissionRegistry() {
  const { can } = useAuth()
  return useQuery({
    queryKey: ['permissions'],
    queryFn: async () => (await api.get<Permission[]>('/permissions')).data,
    enabled: can('role.view'),
    staleTime: 5 * 60_000,
  })
}

// ---------------------------------------------------------------------------
// People (staff and students share the same shape)
// ---------------------------------------------------------------------------

export type PeopleKind = 'staff' | 'students'

export interface PeopleFilters {
  search?: string
  is_active?: boolean
  branch_id?: string
  offset: number
  limit: number
}

export function usePeople(kind: PeopleKind, filters: PeopleFilters, enabled = true) {
  return useQuery({
    queryKey: [kind, filters],
    queryFn: async () => (await api.get<Page<User>>(`/${kind}`, { params: clean({ ...filters }) })).data,
    placeholderData: keepPreviousData,
    enabled,
  })
}

export interface PersonInput {
  full_name: string
  phone?: string | null
  username?: string | null
  email?: string | null
  branch_id?: string | null
  role_id?: string
  password?: string | null
}

/**
 * Runs a request whose variables or response carry a credential (a manual password in,
 * a generated password out). Unlike useMutation, nothing is kept in the mutation cache or
 * devtools: the result goes straight back to the caller, which holds it in component state.
 */
function useSensitiveAction<TVars, TResult>(fn: (vars: TVars) => Promise<TResult>, invalidate: QueryKey) {
  const qc = useQueryClient()
  const [isPending, setPending] = useState(false)
  const mounted = useRef(true)
  useEffect(() => {
    mounted.current = true
    return () => {
      mounted.current = false
    }
  }, [])
  // A string stands for the key, so a new array with the same parts keeps the callback stable.
  const invalidateKey = JSON.stringify(invalidate)
  const mutateAsync = useCallback(
    async (vars: TVars): Promise<TResult> => {
      setPending(true)
      try {
        const result = await fn(vars)
        void qc.invalidateQueries({ queryKey: JSON.parse(invalidateKey) as QueryKey })
        return result
      } finally {
        if (mounted.current) setPending(false)
      }
    },
    [qc, fn, invalidateKey],
  )
  return { mutateAsync, isPending }
}

const createPerson = (kind: PeopleKind) => async (input: PersonInput) =>
  (await api.post<UserCreated>(`/${kind}`, input)).data
const createStaff = createPerson('staff')
const createStudent = createPerson('students')

export function useCreatePerson(kind: PeopleKind) {
  return useSensitiveAction(kind === 'staff' ? createStaff : createStudent, [kind])
}

export function useUpdatePerson(kind: PeopleKind) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, input }: { id: string; input: Partial<PersonInput> }) =>
      (await api.patch<User>(`/${kind}/${id}`, input)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: [kind] }),
  })
}

export function useSetPersonActive(kind: PeopleKind) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, active }: { id: string; active: boolean }) =>
      (await api.post<User>(`/${kind}/${id}/${active ? 'activate' : 'deactivate'}`)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: [kind] }),
  })
}

const resetStaff = async (id: string) => (await api.post<PasswordReset>(`/staff/${id}/reset-password`)).data
const resetStudent = async (id: string) =>
  (await api.post<PasswordReset>(`/students/${id}/reset-password`)).data

export function useResetPassword(kind: PeopleKind) {
  return useSensitiveAction(kind === 'staff' ? resetStaff : resetStudent, [kind])
}

// ---------------------------------------------------------------------------
// Permissions
// ---------------------------------------------------------------------------

export function useStaffPermissions(userId: string | null) {
  return useQuery({
    queryKey: ['staff-permissions', userId],
    queryFn: async () => (await api.get<UserPermissions>(`/staff/${userId}/permissions`)).data,
    enabled: Boolean(userId),
  })
}

export function useSaveStaffPermissions() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ userId, overrides }: { userId: string; overrides: Override[] }) =>
      (await api.put<UserPermissions>(`/staff/${userId}/permissions`, { overrides })).data,
    onSuccess: (data) => qc.setQueryData(['staff-permissions', data.user_id], data),
  })
}

export interface RoleInput {
  name: string
  description?: string | null
  data_scope: Exclude<Role['data_scope'], 'self'>
  permissions: string[]
}

export function useCreateRole() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (input: RoleInput) => (await api.post<Role>('/roles', input)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['roles'] }),
  })
}

export function useUpdateRole() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, input }: { id: string; input: Partial<RoleInput> }) =>
      (await api.patch<Role>(`/roles/${id}`, input)).data,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['roles'] })
      void qc.invalidateQueries({ queryKey: ['staff-permissions'] })
    },
  })
}

export function useDeleteRole() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (id: string) => {
      await api.delete(`/roles/${id}`)
    },
    onSuccess: () => qc.invalidateQueries({ queryKey: ['roles'] }),
  })
}

// ---------------------------------------------------------------------------
// Branches
// ---------------------------------------------------------------------------

export function useCreateBranch() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (input: { name: string; address?: string | null }) =>
      (await api.post<Branch>('/branches', input)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['branches'] }),
  })
}

export function useUpdateBranch() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, input }: { id: string; input: Partial<Pick<Branch, 'name' | 'address' | 'is_active'>> }) =>
      (await api.patch<Branch>(`/branches/${id}`, input)).data,
    onSuccess: () => qc.invalidateQueries({ queryKey: ['branches'] }),
  })
}

// ---------------------------------------------------------------------------
// Activity
// ---------------------------------------------------------------------------

export function useStaffActivity(days: number, enabled = true) {
  return useQuery({
    queryKey: ['activity-staff', days],
    queryFn: async () => (await api.get<StaffActivity[]>('/activity/staff', { params: { days } })).data,
    enabled,
  })
}

export interface LoginFilters {
  user_id?: string
  success?: boolean
  date_from?: string
  date_to?: string
  offset: number
  limit: number
}

export function useLoginHistory(filters: LoginFilters, enabled = true) {
  return useQuery({
    queryKey: ['login-history', filters],
    queryFn: async () =>
      (await api.get<Page<LoginHistory>>('/login-history', { params: clean({ ...filters }) })).data,
    placeholderData: keepPreviousData,
    enabled,
  })
}

export interface AuditFilters {
  actor_id?: string
  action?: string
  branch_id?: string
  date_from?: string
  date_to?: string
  offset: number
  limit: number
}

export function useAuditLogs(filters: AuditFilters, enabled = true) {
  return useQuery({
    queryKey: ['audit-logs', filters],
    queryFn: async () => (await api.get<Page<AuditLog>>('/audit-logs', { params: clean({ ...filters }) })).data,
    placeholderData: keepPreviousData,
    enabled,
  })
}

/**
 * Successful logins in the last 24 hours across the viewer's scope. Uses the real scoped
 * total of /login-history (limit 1), never an estimate from one page of results.
 */
export function useLoginsLast24h(enabled = true) {
  return useQuery({
    queryKey: ['logins-24h'],
    queryFn: async () => {
      const since = new Date(Date.now() - 24 * 3600 * 1000).toISOString()
      const { data } = await api.get<Page<LoginHistory>>('/login-history', {
        params: { success: true, date_from: since, offset: 0, limit: 1 },
      })
      return data.total
    },
    enabled,
    staleTime: 60_000,
  })
}

export function useStaffMember(id: string | undefined) {
  const { can } = useAuth()
  return useQuery({
    queryKey: ['staff-member', id],
    queryFn: async () => (await api.get<User>(`/staff/${id}`)).data,
    enabled: Boolean(id) && can('staff.view'),
    retry: false,
  })
}
