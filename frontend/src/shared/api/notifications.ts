import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from './client'
import type { AppNotification, NotificationPage } from './types'

const POLL_MS = 30_000

/** Unread badge count; polled while the tab is open, and refreshed on focus. */
export function useUnreadCount() {
  return useQuery({
    queryKey: ['notifications', 'unread'],
    queryFn: async () => (await api.get<{ unread: number }>('/me/notifications/unread-count')).data.unread,
    refetchInterval: POLL_MS,
    refetchIntervalInBackground: false,
  })
}

export function useNotifications(enabled: boolean) {
  return useQuery({
    queryKey: ['notifications', 'list'],
    queryFn: async () => (await api.get<NotificationPage>('/me/notifications', { params: { limit: 30 } })).data,
    enabled,
  })
}

export function useMarkRead() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (id: string) => (await api.post<AppNotification>(`/me/notifications/${id}/read`)).data,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['notifications'] }),
  })
}

export function useMarkAllRead() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async () => (await api.post('/me/notifications/read-all')).data,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['notifications'] }),
  })
}
