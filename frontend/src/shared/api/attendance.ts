import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from './client'
import type { AttendanceStatus, DayAttendance, GroupAttendance, MyGroupAttendance } from './types'

export function useGroupAttendance(groupId: string) {
  return useQuery({
    queryKey: ['attendance', 'group', groupId],
    queryFn: async () => (await api.get<GroupAttendance>(`/groups/${groupId}/attendance`)).data,
  })
}

export function useDayAttendance(groupId: string, date: string) {
  return useQuery({
    queryKey: ['attendance', 'group', groupId, 'day', date],
    queryFn: async () => (await api.get<DayAttendance>(`/groups/${groupId}/attendance/${date}`)).data,
    enabled: Boolean(date),
  })
}

export function useSaveAttendance(groupId: string, date: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (marks: { student_id: string; status: AttendanceStatus }[]) =>
      (await api.put<DayAttendance>(`/groups/${groupId}/attendance/${date}`, { marks })).data,
    onSuccess: (day) => {
      qc.setQueryData(['attendance', 'group', groupId, 'day', date], day)
      void qc.invalidateQueries({ queryKey: ['attendance', 'group', groupId], exact: true })
    },
  })
}

export function useMyAttendance() {
  return useQuery({
    queryKey: ['attendance', 'me'],
    queryFn: async () => (await api.get<MyGroupAttendance[]>('/me/attendance')).data,
  })
}
