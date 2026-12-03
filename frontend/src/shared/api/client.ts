import axios, { AxiosError, type AxiosRequestConfig, type InternalAxiosRequestConfig } from 'axios'

import type { TokenOut } from './types'

/**
 * Session handling:
 * - the access token lives only in memory (never localStorage), so XSS cannot read a
 *   long-lived credential from storage;
 * - the refresh token is an httpOnly cookie the browser sends to /api/v1/auth/* only;
 * - on 401 TOKEN_EXPIRED one refresh runs (single in-flight) and the request is retried;
 * - PASSWORD_CHANGE_REQUIRED and dead sessions are broadcast as events for the router.
 */

export interface ApiErrorBody {
  code: string
  message: string
  details: Record<string, unknown>
}

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly details: Record<string, unknown>

  constructor(status: number, body: ApiErrorBody) {
    super(body.message)
    this.status = status
    this.code = body.code
    this.details = body.details ?? {}
  }
}

type TokenScope = TokenOut['scope']

let accessToken: string | null = null
let tokenScope: TokenScope | null = null

export function setSession(token: TokenOut | null): void {
  accessToken = token?.access_token ?? null
  tokenScope = token?.scope ?? null
}

export function getTokenScope(): TokenScope | null {
  return tokenScope
}

/** For media players that load API playlists themselves (hls.js); never persisted. */
export function getAccessToken(): string | null {
  return accessToken
}

export function hasAccessToken(): boolean {
  return accessToken !== null
}

export type SessionEvent = 'session-ended' | 'password-change-required'
const listeners = new Set<(event: SessionEvent) => void>()

export function onSessionEvent(listener: (event: SessionEvent) => void): () => void {
  listeners.add(listener)
  return () => listeners.delete(listener)
}

function emit(event: SessionEvent): void {
  listeners.forEach((l) => l(event))
}

export const api = axios.create({
  baseURL: '/api/v1',
  withCredentials: true,
  timeout: 20_000,
})

api.interceptors.request.use((config: InternalAxiosRequestConfig) => {
  if (accessToken) config.headers.set('Authorization', `Bearer ${accessToken}`)
  return config
})

// Auth endpoints must never trigger a refresh: a wrong password is also a 401.
const NO_REFRESH = ['/auth/login', '/auth/refresh', '/auth/logout', '/auth/change-password']

let refreshing: Promise<TokenOut> | null = null

export function refreshSession(): Promise<TokenOut> {
  refreshing ??= api
    .post<TokenOut>('/auth/refresh')
    .then((r) => {
      setSession(r.data)
      return r.data
    })
    .finally(() => {
      refreshing = null
    })
  return refreshing
}

interface RetriableConfig extends AxiosRequestConfig {
  _retried?: boolean
}

function toApiError(error: AxiosError<{ error?: ApiErrorBody }>): ApiError {
  const status = error.response?.status ?? 0
  const body = error.response?.data?.error
  if (body) return new ApiError(status, body)
  if (!error.response) {
    return new ApiError(0, { code: 'NETWORK_ERROR', message: error.message, details: {} })
  }
  return new ApiError(status, { code: `HTTP_${status}`, message: error.message, details: {} })
}

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError<{ error?: ApiErrorBody }>) => {
    const apiError = toApiError(error)
    const config = error.config as RetriableConfig | undefined
    const url = config?.url ?? ''
    const isAuthCall = NO_REFRESH.some((p) => url.startsWith(p))

    if (apiError.code === 'PASSWORD_CHANGE_REQUIRED') {
      emit('password-change-required')
    } else if (apiError.status === 401 && !isAuthCall && config) {
      if (apiError.code === 'TOKEN_EXPIRED' && !config._retried) {
        config._retried = true
        try {
          await refreshSession()
          return api(config)
        } catch {
          setSession(null)
          emit('session-ended')
        }
      } else {
        setSession(null)
        emit('session-ended')
      }
    }
    return Promise.reject(apiError)
  },
)
