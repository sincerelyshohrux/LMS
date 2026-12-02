import { ShieldX } from 'lucide-react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Navigate, Outlet, useLocation } from 'react-router'

import { EmptyState } from '@/shared/ui/primitives'

import { useAuth } from './AuthProvider'

export function FullScreenLoader() {
  return (
    <div className="grid min-h-dvh place-items-center">
      <div className="relative size-14">
        <div className="absolute inset-0 animate-spin rounded-2xl border-2 border-primary/30 border-t-primary" />
        <div className="absolute inset-3 animate-pulse rounded-lg bg-gradient-to-br from-primary to-accent" />
      </div>
    </div>
  )
}

/** Any authenticated, fully logged-in user. */
export function RequireAuth() {
  const { status } = useAuth()
  const location = useLocation()
  if (status === 'loading') return <FullScreenLoader />
  if (status === 'password_change') return <Navigate to="/change-password" replace />
  if (status === 'anonymous') return <Navigate to="/login" replace state={{ from: location.pathname }} />
  return <Outlet />
}

/** Routes only for staff/owner; students go to their cabinet. */
export function RequireStaff() {
  const { me } = useAuth()
  if (me?.user_type === 'student') return <Navigate to="/cabinet" replace />
  return <Outlet />
}

export function RequireStudent() {
  const { me } = useAuth()
  if (me && me.user_type !== 'student') return <Navigate to="/" replace />
  return <Outlet />
}

/** Hides a page the user has no permission for. The backend enforces it regardless. */
export function RequirePermission({ permission, children }: { permission: string; children: ReactNode }) {
  const { can } = useAuth()
  const { t } = useTranslation()
  if (!can(permission)) {
    return <EmptyState icon={<ShieldX />} title={t('errors.PERMISSION_DENIED')} />
  }
  return <>{children}</>
}
