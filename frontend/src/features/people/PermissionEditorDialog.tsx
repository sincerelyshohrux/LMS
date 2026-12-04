import { RotateCcw } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { usePermissionRegistry, useSaveStaffPermissions, useStaffPermissions } from '@/shared/api/queries'
import type { Override, User } from '@/shared/api/types'
import { useAuth } from '@/shared/auth/context'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { errorMessage } from '@/shared/i18n'
import { Button } from '@/shared/ui/button'
import { Dialog } from '@/shared/ui/dialog'
import { Badge } from '@/shared/ui/primitives'

import { PermissionLegend, PermissionToggles, type ToggleState } from './PermissionToggles'
import { useSyncOnChange } from '@/shared/lib/useSyncOnChange'

export function PermissionEditorDialog({ user, onClose }: { user: User | null; onClose: () => void }) {
  const { t } = useTranslation()
  const { can, me } = useAuth()
  const registry = usePermissionRegistry()
  const current = useStaffPermissions(user?.id ?? null)
  const save = useSaveStaffPermissions()
  const [state, setState] = useState<ToggleState>({})
  const isOwnerTarget = user?.user_type === 'owner'
  const isSelf = user?.id === me?.id
  const editable = can('staff.manage_permissions') && !isOwnerTarget && !isSelf

  function lockReason(code: string): string | null {
    if (isOwnerTarget) return t('perms.lockedOwner')
    if (isSelf) return t('errors.CANNOT_MANAGE_SELF')
    if (!can('staff.manage_permissions')) return t('staff.notAllowed')
    if (!can(code)) return t('perms.locked')
    return null
  }

  const base = useMemo(() => new Set(current.data?.role_permissions ?? []), [current.data])

  useSyncOnChange([current.data, registry.data], () => {
    if (current.data && registry.data) {
      const effective = new Set(current.data.effective)
      setState(Object.fromEntries(registry.data.map((p) => [p.code, effective.has(p.code)])))
    }
  })

  const overrides: Override[] = useMemo(
    () =>
      Object.entries(state)
        .filter(([code, enabled]) => enabled !== base.has(code))
        .map(([code, enabled]) => ({ code, effect: enabled ? 'grant' : 'deny' })),
    [state, base],
  )

  async function onSave() {
    if (!user) return
    try {
      await save.mutateAsync({ userId: user.id, overrides })
      toast.success(t('perms.saved'))
      onClose()
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }

  const effectiveCount = Object.values(state).filter(Boolean).length

  return (
    <Dialog
      open={user !== null}
      onOpenChange={(open) => !open && onClose()}
      size="xl"
      title={t('perms.title', { name: user?.full_name ?? '' })}
      description={t('perms.subtitle')}
      footer={
        editable ? (
          <>
            <Button
              variant="ghost"
              onClick={() => setState(Object.fromEntries((registry.data ?? []).map((p) => [p.code, base.has(p.code)])))}
            >
              <RotateCcw /> {t('perms.reset')}
            </Button>
            <Button onClick={() => void onSave()} loading={save.isPending}>
              {t('common.save')}
            </Button>
          </>
        ) : undefined
      }
    >
      <DataState
        query={{
          isLoading: current.isLoading || registry.isLoading,
          isError: current.isError || registry.isError,
          error: current.error ?? registry.error,
          refetch: () => Promise.all([current.refetch(), registry.refetch()]),
        }}
        isEmpty={false}
        skeleton={<RowsSkeleton rows={8} className="h-14" />}
      >
        <div className="grid gap-4">
          <div className="flex flex-wrap gap-2">
            <Badge tone="primary">{user?.role.name}</Badge>
            <Badge>{t('perms.effective', { count: effectiveCount })}</Badge>
            {overrides.length > 0 && <Badge tone="warning">{t('perms.overrides', { count: overrides.length })}</Badge>}
          </div>
          <PermissionLegend />
          <PermissionToggles
            registry={registry.data ?? []}
            base={base}
            value={state}
            onChange={(code, enabled) => setState((s) => ({ ...s, [code]: enabled }))}
            lockReason={lockReason}
          />
        </div>
      </DataState>
    </Dialog>
  )
}
