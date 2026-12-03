import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { api } from './client'
import type { Clash, ScheduleSlot, Timetable } from './types'

export function useTimetable(filters: { branch_id?: string; teacher_id?: string }) {
  return useQuery({
    queryKey: ['schedule', filters],
    queryFn: async () =>
      (
        await api.get<Timetable>('/schedule', {
          params: Object.fromEntries(Object.entries(filters).filter(([, v]) => v)),
        })
      ).data,
    placeholderData: keepPreviousData,
  })
}

export interface ClashCheckInput {
  group_id?: string
  branch_id?: string
  teacher_id: string
  room: string | null
  schedule: ScheduleSlot[]
  start_date: string
  end_date: string | null
}

/** Teacher/room clashes a group's timetable would have; checked while the form is edited. */
export function useClashCheck(input: ClashCheckInput | null) {
  return useQuery({
    queryKey: ['schedule', 'check', input],
    queryFn: async () => (await api.post<Clash[]>('/schedule/check', input)).data,
    enabled: input !== null,
    placeholderData: keepPreviousData,
    staleTime: 10_000,
  })
}
