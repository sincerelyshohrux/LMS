import { createContext, useContext } from 'react'

import type { Me, TokenOut } from '@/shared/api/types'

export type Status = 'loading' | 'anonymous' | 'password_change' | 'authenticated'

export interface AuthContextValue {
  status: Status
  me: Me | null
  login: (identifier: string, password: string) => Promise<TokenOut['scope']>
  changePassword: (current: string, next: string) => Promise<void>
  logout: () => Promise<void>
  logoutAll: () => Promise<void>
  can: (permission: string) => boolean
  sessionEndedNotice: boolean
}

export const AuthContext = createContext<AuthContextValue | null>(null)

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside <AuthProvider>')
  return ctx
}

/** Convenience for components that only render for authenticated users. */
export function useMe(): Me {
  const { me } = useAuth()
  if (!me) throw new Error('useMe called without an authenticated user')
  return me
}
