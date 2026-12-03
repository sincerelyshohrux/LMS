import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { api } from './client'
import type { DashboardOverview, TeacherKpi } from './types'

export interface DashboardFilters {
  days: number
  branch_id?: string
}

function params(f: DashboardFilters) {
  return f.branch_id ? f : { days: f.days }
}

export function useDashboardOverview(filters: DashboardFilters, enabled: boolean) {
  return useQuery({
    queryKey: ['dashboard', 'overview', filters],
    queryFn: async () => (await api.get<DashboardOverview>('/dashboard/overview', { params: params(filters) })).data,
    placeholderData: keepPreviousData,
    enabled,
  })
}

export function useTeacherKpis(filters: DashboardFilters, enabled: boolean) {
  return useQuery({
    queryKey: ['dashboard', 'teachers', filters],
    queryFn: async () => (await api.get<TeacherKpi[]>('/dashboard/teachers', { params: params(filters) })).data,
    placeholderData: keepPreviousData,
    enabled,
  })
}
