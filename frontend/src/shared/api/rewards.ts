import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import { api } from './client'
import type {
  AutoCoinRules,
  CoinReason,
  CoinTx,
  GroupBoard,
  GroupCoins,
  Leaderboard,
  LeaderPeriod,
  MyCoins,
  Page,
  Redemption,
  RedemptionStatus,
  Reward,
  RewardInput,
} from './types'

/** Whether the coin system is switched on. Everyone asks, to show or hide it. */
export function useRewardSettings() {
  return useQuery({
    queryKey: ['rewards', 'settings'],
    queryFn: async () => (await api.get<{ enabled: boolean }>('/rewards/settings')).data,
    staleTime: 60_000,
  })
}

export function useCoinsEnabled(): boolean {
  return useRewardSettings().data?.enabled ?? false
}

export function useAutoRules(enabled: boolean) {
  return useQuery({
    queryKey: ['rewards', 'auto-rules'],
    queryFn: async () => (await api.get<AutoCoinRules>('/rewards/auto-rules')).data,
    enabled,
  })
}

export function useSetAutoRules() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (data: AutoCoinRules) => (await api.put<AutoCoinRules>('/rewards/auto-rules', data)).data,
    onSuccess: (data) => qc.setQueryData(['rewards', 'auto-rules'], data),
  })
}

export function useSetRewardSettings() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (enabled: boolean) =>
      (await api.put<{ enabled: boolean }>('/rewards/settings', { enabled })).data,
    onSuccess: (data) => {
      qc.setQueryData(['rewards', 'settings'], data)
      void qc.invalidateQueries({ queryKey: ['rewards'] })
    },
  })
}

// --- Coins (teachers) ------------------------------------------------------

export function useGroupCoins(groupId: string, enabled = true) {
  return useQuery({
    queryKey: ['rewards', 'group', groupId],
    queryFn: async () => (await api.get<GroupCoins>(`/groups/${groupId}/coins`)).data,
    enabled,
  })
}

export function useAwardCoins(groupId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (input: { student_id: string; amount: number; reason: CoinReason; note: string | null }) =>
      (await api.post<CoinTx>(`/groups/${groupId}/coins`, input)).data,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['rewards', 'group', groupId] }),
  })
}

export function useRevokeCoins(groupId: string) {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async (txId: string) => (await api.post<CoinTx>(`/coins/${txId}/revoke`)).data,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['rewards', 'group', groupId] }),
  })
}

// --- Shop --------------------------------------------------------------------

export function useRewards(enabled = true) {
  return useQuery({
    queryKey: ['rewards', 'list'],
    queryFn: async () => (await api.get<Reward[]>('/rewards')).data,
    enabled,
  })
}

export function useSaveReward() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, input }: { id: string | null; input: Partial<RewardInput> }) =>
      id ? (await api.patch<Reward>(`/rewards/${id}`, input)).data : (await api.post<Reward>('/rewards', input)).data,
    onSuccess: () => void qc.invalidateQueries({ queryKey: ['rewards', 'list'] }),
  })
}

export function useRedemptions(status: RedemptionStatus | undefined, offset: number, limit: number) {
  return useQuery({
    queryKey: ['rewards', 'redemptions', status, offset, limit],
    queryFn: async () =>
      (
        await api.get<Page<Redemption>>('/redemptions', {
          params: { ...(status ? { status } : {}), offset, limit },
        })
      ).data,
    placeholderData: keepPreviousData,
  })
}

export function useDecideRedemption() {
  const qc = useQueryClient()
  return useMutation({
    mutationFn: async ({ id, action, note }: { id: string; action: 'issue' | 'reject'; note: string | null }) =>
      (await api.post<Redemption>(`/redemptions/${id}/${action}`, { note })).data,
    onSuccess: () => {
      void qc.invalidateQueries({ queryKey: ['rewards', 'redemptions'] })
      void qc.invalidateQueries({ queryKey: ['rewards', 'list'] })
    },
  })
}

// --- Student cabinet ---------------------------------------------------------

export function useMyCoins(enabled = true) {
  return useQuery({
    queryKey: ['rewards', 'me'],
    queryFn: async () => (await api.get<MyCoins>('/me/coins')).data,
    enabled,
  })
}

function useOnMyChange() {
  const qc = useQueryClient()
  return () => {
    void qc.invalidateQueries({ queryKey: ['rewards', 'me'] })
    void qc.invalidateQueries({ queryKey: ['rewards', 'list'] })
  }
}

export function useRedeem() {
  const changed = useOnMyChange()
  return useMutation({
    mutationFn: async (rewardId: string) => (await api.post<Redemption>(`/me/rewards/${rewardId}/redeem`)).data,
    onSuccess: changed,
  })
}

export function useCancelRedemption() {
  const changed = useOnMyChange()
  return useMutation({
    mutationFn: async (id: string) => (await api.post<Redemption>(`/me/redemptions/${id}/cancel`)).data,
    onSuccess: changed,
  })
}

// --- Leaderboard ---------------------------------------------------------------

export function useLeaderboard(period: LeaderPeriod, groupId: string | null, enabled = true) {
  return useQuery({
    queryKey: ['rewards', 'leaderboard', period, groupId],
    queryFn: async () =>
      (
        await api.get<Leaderboard>('/rewards/leaderboard', {
          params: { period, ...(groupId ? { group_id: groupId } : {}), limit: 100 },
        })
      ).data,
    placeholderData: keepPreviousData,
    enabled,
  })
}

export function useMyLeaderboard(period: LeaderPeriod, enabled = true) {
  return useQuery({
    queryKey: ['rewards', 'my-leaderboard', period],
    queryFn: async () => (await api.get<GroupBoard[]>('/me/leaderboard', { params: { period } })).data,
    placeholderData: keepPreviousData,
    enabled,
  })
}
