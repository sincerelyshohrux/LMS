import { zodResolver } from '@hookform/resolvers/zod'
import { ArrowLeft, Lock, Pencil, Plus, ShieldCheck, Trash2 } from 'lucide-react'
import { motion } from 'motion/react'
import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'

import { PermissionLegend, PermissionToggles, type ToggleState } from '@/features/people/PermissionToggles'
import {
  useCreateRole,
  useDeleteRole,
  usePermissionRegistry,
  useRoles,
  useUpdateRole,
  type RoleInput,
} from '@/shared/api/queries'
import type { DataScope, Role } from '@/shared/api/types'
import { useAuth } from '@/shared/auth/context'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { AnimatedPage } from '@/shared/components/motion'
import { PageHeader } from '@/shared/components/PageHeader'
import { errorMessage } from '@/shared/i18n'
import { cn } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog, Dialog } from '@/shared/ui/dialog'
import { Badge, Card, Field, Input, Select } from '@/shared/ui/primitives'
import { useSyncOnChange } from '@/shared/lib/useSyncOnChange'

type StaffScope = RoleInput['data_scope']
const SCOPE_RANK: Record<DataScope, number> = { self: 0, own_groups: 1, branch: 2, all: 3 }
const STAFF_SCOPES: StaffScope[] = ['all', 'branch', 'own_groups']

const schema = z.object({
  name: z.string().trim().min(2, 'roles.nameInvalid').max(64, 'roles.nameInvalid'),
  description: z.string().trim().max(255),
  data_scope: z.enum(['all', 'branch', 'own_groups']),
})
type FormValues = z.infer<typeof schema>

function RoleFormDialog({
  open,
  role,
  onClose,
  onSaved,
}: {
  open: boolean
  role: Role | null
  onClose: () => void
  onSaved: (r: Role) => void
}) {
  const { t } = useTranslation()
  const { me } = useAuth()
  const create = useCreateRole()
  const update = useUpdateRole()
  // Backend rule: no scope wider than your own.
  const myRank = me?.is_owner ? 3 : SCOPE_RANK[me?.data_scope ?? 'self']
  const scopes = STAFF_SCOPES.filter((s) => SCOPE_RANK[s] <= myRank)
  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { name: '', description: '', data_scope: 'branch' },
  })

  useEffect(() => {
    if (!open) return
    form.reset({
      name: role?.name ?? '',
      description: role?.description ?? '',
      data_scope:
        role && role.data_scope !== 'self'
          ? role.data_scope
          : scopes.includes('branch')
            ? 'branch'
            : (scopes[0] ?? 'own_groups'),
    })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [open, role])

  async function onSubmit(v: FormValues) {
    const input = { name: v.name, description: v.description || null, data_scope: v.data_scope }
    try {
      const saved = role
        ? await update.mutateAsync({ id: role.id, input })
        : await create.mutateAsync({ ...input, permissions: [] })
      toast.success(role ? t('roles.saved') : t('roles.created'))
      onSaved(saved)
      onClose()
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }

  const errors = form.formState.errors
  return (
    <Dialog
      open={open}
      onOpenChange={(o) => !o && onClose()}
      title={role ? t('common.edit') : t('roles.add')}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="role-form" loading={create.isPending || update.isPending}>
            {role ? t('common.save') : t('common.create')}
          </Button>
        </>
      }
    >
      <form id="role-form" noValidate onSubmit={form.handleSubmit(onSubmit)} className="grid gap-4">
        <Field label={t('roles.name')} htmlFor="r-name" error={errors.name?.message && t(errors.name.message)}>
          <Input id="r-name" autoFocus aria-invalid={Boolean(errors.name)} {...form.register('name')} />
        </Field>
        <Field label={t('roles.description')} htmlFor="r-desc">
          <Input id="r-desc" {...form.register('description')} />
        </Field>
        <Field label={t('roles.scope')} htmlFor="r-scope">
          <Select id="r-scope" {...form.register('data_scope')}>
            {scopes.map((s) => (
              <option key={s} value={s}>
                {t(`roles.scopes.${s}`)}
              </option>
            ))}
          </Select>
        </Field>
      </form>
    </Dialog>
  )
}

export function RolesPage() {
  const { t } = useTranslation()
  const { can } = useAuth()
  const roles = useRoles()
  const registry = usePermissionRegistry()
  const update = useUpdateRole()
  const remove = useDeleteRole()
  const canManage = can('role.manage')

  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [mobileDetail, setMobileDetail] = useState(false)
  const [state, setState] = useState<ToggleState>({})
  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState<Role | null>(null)
  const [toDelete, setToDelete] = useState<Role | null>(null)

  const list = roles.data ?? []
  const selected: Role | undefined = list.find((r) => r.id === selectedId) ?? list[0]
  const editable = Boolean(selected && !selected.is_system && canManage)

  useSyncOnChange([selected, registry.data], () => {
    if (selected && registry.data) {
      const set = new Set(selected.permissions)
      setState(Object.fromEntries(registry.data.map((p) => [p.code, set.has(p.code)])))
    }
  })

  const dirty = selected ? Object.entries(state).some(([c, on]) => on !== selected.permissions.includes(c)) : false

  function lockReason(code: string): string | null {
    if (selected?.is_system) return t('roles.systemLocked')
    if (!canManage) return t('roles.readOnly')
    if (!can(code)) return t('perms.locked')
    return null
  }

  async function save() {
    if (!selected) return
    try {
      await update.mutateAsync({
        id: selected.id,
        input: {
          permissions: Object.entries(state)
            .filter(([, on]) => on)
            .map(([c]) => c),
        },
      })
      toast.success(t('roles.saved'))
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }

  async function confirmDelete() {
    if (!toDelete) return
    try {
      await remove.mutateAsync(toDelete.id)
      toast.success(t('roles.deleted'))
      setToDelete(null)
      setSelectedId(null)
      setMobileDetail(false)
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }

  return (
    <AnimatedPage>
      <PageHeader
        title={t('roles.title')}
        subtitle={t('roles.subtitle')}
        actions={
          canManage && (
            <Button
              onClick={() => {
                setEditing(null)
                setFormOpen(true)
              }}
            >
              <Plus /> {t('roles.add')}
            </Button>
          )
        }
      />
      <DataState
        query={roles}
        isEmpty={list.length === 0}
        emptyIcon={<ShieldCheck />}
        skeleton={<RowsSkeleton rows={5} className="h-16" />}
      >
        <div className="grid gap-4 lg:grid-cols-[300px_1fr]">
          {/* On phones the list and the editor are two separate panels. */}
          <Card className={cn('h-fit p-2', mobileDetail && 'hidden lg:block')}>
            <ul className="grid gap-1">
              {list.map((r) => {
                const active = r.id === selected?.id
                return (
                  <li key={r.id}>
                    <button
                      type="button"
                      aria-current={active ? 'true' : undefined}
                      onClick={() => {
                        setSelectedId(r.id)
                        setMobileDetail(true)
                      }}
                      className={cn(
                        'relative w-full cursor-pointer rounded-xl px-3 py-3 text-left transition-colors',
                        active ? 'text-text' : 'text-muted hover:bg-surface-2/60 hover:text-text',
                      )}
                    >
                      {active && (
                        <motion.span
                          layoutId="role-active"
                          className="absolute inset-0 hidden rounded-xl border border-primary/25 bg-primary/12 lg:block"
                          transition={{ type: 'spring', stiffness: 420, damping: 34 }}
                        />
                      )}
                      <span className="relative flex items-center justify-between gap-2">
                        <span className="flex items-center gap-2 font-medium">
                          {r.is_system && <Lock className="size-3.5" aria-label={t('roles.system')} />}
                          {r.name}
                        </span>
                        <span className="tabular text-xs">
                          {t('roles.permissionsCount', { count: r.permissions.length })}
                        </span>
                      </span>
                      <span className="relative mt-0.5 block text-xs">{t(`roles.scopes.${r.data_scope}`)}</span>
                    </button>
                  </li>
                )
              })}
            </ul>
          </Card>

          {selected && (
            <Card className={cn('p-5', !mobileDetail && 'hidden lg:block')}>
              <Button variant="ghost" size="sm" className="mb-3 -ml-2 lg:hidden" onClick={() => setMobileDetail(false)}>
                <ArrowLeft /> {t('common.back')}
              </Button>
              <div className="mb-5 flex flex-wrap items-start justify-between gap-3">
                <div className="min-w-0">
                  <h2 className="font-display text-xl font-semibold">{selected.name}</h2>
                  {selected.description && <p className="mt-1 text-sm text-muted">{selected.description}</p>}
                  <div className="mt-2 flex flex-wrap gap-2">
                    <Badge tone="primary">
                      {t('roles.scope')}: {t(`roles.scopes.${selected.data_scope}`)}
                    </Badge>
                    {selected.is_system && (
                      <Badge tone="warning">
                        <Lock className="size-3" /> {t('roles.system')}
                      </Badge>
                    )}
                  </div>
                </div>
                {editable && (
                  <div className="flex flex-wrap gap-2">
                    <Button
                      variant="secondary"
                      size="sm"
                      onClick={() => {
                        setEditing(selected)
                        setFormOpen(true)
                      }}
                    >
                      <Pencil /> {t('common.edit')}
                    </Button>
                    <Button variant="danger" size="sm" onClick={() => setToDelete(selected)}>
                      <Trash2 /> {t('common.delete')}
                    </Button>
                    <Button size="sm" onClick={() => void save()} disabled={!dirty} loading={update.isPending}>
                      {t('common.save')}
                    </Button>
                  </div>
                )}
              </div>
              {!editable && (
                <p className="mb-4 flex items-center gap-2 rounded-xl border border-border bg-surface-2/50 px-3 py-2 text-sm text-muted">
                  <Lock className="size-4 shrink-0" />{' '}
                  {selected.is_system ? t('roles.systemLocked') : t('roles.readOnly')}
                </p>
              )}
              <DataState query={registry} isEmpty={false} skeleton={<RowsSkeleton rows={8} className="h-14" />}>
                <div className="grid gap-4">
                  <PermissionLegend />
                  <PermissionToggles
                    registry={registry.data ?? []}
                    base={new Set(selected.permissions)}
                    value={state}
                    onChange={(code, on) => setState((s) => ({ ...s, [code]: on }))}
                    lockReason={lockReason}
                  />
                </div>
              </DataState>
            </Card>
          )}
        </div>
      </DataState>

      <RoleFormDialog
        open={formOpen}
        role={editing}
        onClose={() => setFormOpen(false)}
        onSaved={(r) => setSelectedId(r.id)}
      />
      <ConfirmDialog
        open={toDelete !== null}
        onOpenChange={(o) => !o && setToDelete(null)}
        title={t('common.delete')}
        description={t('roles.confirmDelete', { name: toDelete?.name ?? '' })}
        confirmLabel={t('common.delete')}
        danger
        loading={remove.isPending}
        onConfirm={() => void confirmDelete()}
      />
    </AnimatedPage>
  )
}
