import { useQueryClient } from '@tanstack/react-query'
import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from 'react'

import { api, onSessionEvent, refreshSession, setSession } from '@/shared/api/client'
import type { Me, TokenOut } from '@/shared/api/types'

type Status = 'loading' | 'anonymous' | 'password_change' | 'authenticated'

interface AuthContextValue {
  status: Status
  me: Me | null
  login: (identifier: string, password: string) => Promise<TokenOut['scope']>
  changePassword: (current: string, next: string) => Promise<void>
  logout: () => Promise<void>
  logoutAll: () => Promise<void>
  can: (permission: string) => boolean
  sessionEndedNotice: boolean
}

const AuthContext = createContext<AuthContextValue | null>(null)

async function fetchMe(): Promise<Me> {
  return (await api.get<Me>('/auth/me')).data
}

export function AuthProvider({ children }: { children: ReactNode }) {
  const queryClient = useQueryClient()
  const [status, setStatus] = useState<Status>('loading')
  const [me, setMe] = useState<Me | null>(null)
  const [sessionEndedNotice, setSessionEndedNotice] = useState(false)

  const becomeAnonymous = useCallback(() => {
    setSession(null)
    setMe(null)
    setStatus('anonymous')
    queryClient.clear() // never show the previous user's cached data
  }, [queryClient])

  // On page load the access token is gone (memory only); restore it from the refresh cookie.
  useEffect(() => {
    let cancelled = false
    refreshSession()
      .then(fetchMe)
      .then((user) => {
        if (cancelled) return
        setMe(user)
        setStatus('authenticated')
      })
      .catch(() => {
        if (!cancelled) becomeAnonymous()
      })
    return () => {
      cancelled = true
    }
  }, [becomeAnonymous])

  useEffect(
    () =>
      onSessionEvent((event) => {
        if (event === 'session-ended') {
          setSessionEndedNotice(true)
          becomeAnonymous()
        } else {
          setStatus('password_change')
        }
      }),
    [becomeAnonymous],
  )

  const login = useCallback(async (identifier: string, password: string) => {
    const { data } = await api.post<TokenOut>('/auth/login', { identifier, password })
    // A different account may sign in on this device: never let scoped data cross sessions.
    queryClient.clear()
    setSession(data)
    setSessionEndedNotice(false)
    if (data.scope === 'password_change') {
      setMe(null)
      setStatus('password_change')
    } else {
      setMe(await fetchMe())
      setStatus('authenticated')
    }
    return data.scope
  }, [queryClient])

  const changePassword = useCallback(async (current: string, next: string) => {
    const { data } = await api.post<TokenOut>('/auth/change-password', {
      current_password: current,
      new_password: next,
    })
    setSession(data)
    setMe(await fetchMe())
    setStatus('authenticated')
  }, [])

  const logout = useCallback(async () => {
    try {
      await api.post('/auth/logout')
    } finally {
      becomeAnonymous()
    }
  }, [becomeAnonymous])

  const logoutAll = useCallback(async () => {
    try {
      await api.post('/auth/logout-all')
    } finally {
      becomeAnonymous()
    }
  }, [becomeAnonymous])

  const can = useCallback(
    (permission: string) => Boolean(me && (me.is_owner || me.permissions.includes(permission))),
    [me],
  )

  const value = useMemo(
    () => ({ status, me, login, changePassword, logout, logoutAll, can, sessionEndedNotice }),
    [status, me, login, changePassword, logout, logoutAll, can, sessionEndedNotice],
  )
  return <AuthContext.Provider value={value}>{children}</AuthContext.Provider>
}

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
