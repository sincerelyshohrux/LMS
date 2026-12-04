import { zodResolver } from '@hookform/resolvers/zod'
import { Building2, MapPin, Pencil, Plus, Power, PowerOff } from 'lucide-react'
import { motion } from 'motion/react'
import { useEffect, useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'

import { useBranches, useCreateBranch, useUpdateBranch } from '@/shared/api/queries'
import type { Branch } from '@/shared/api/types'
import { useAuth } from '@/shared/auth/context'
import { AnimatedPage, TiltCard } from '@/shared/components/motion'
import { staggerChild, staggerParent } from '@/shared/components/motion-variants'
import { PageHeader } from '@/shared/components/PageHeader'
import { errorMessage } from '@/shared/i18n'
import { formatDateTime } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog, Dialog } from '@/shared/ui/dialog'
import { DataState } from '@/shared/components/DataState'
import { Badge, Card, Field, Input, Skeleton } from '@/shared/ui/primitives'

const schema = z.object({
  name: z.string().trim().min(2).max(120),
  address: z.string().trim().max(300),
})
type FormValues = z.infer<typeof schema>

function BranchFormDialog({ open, branch, onClose }: { open: boolean; branch: Branch | null; onClose: () => void }) {
  const { t } = useTranslation()
  const create = useCreateBranch()
  const update = useUpdateBranch()
  const form = useForm<FormValues>({ resolver: zodResolver(schema), defaultValues: { name: '', address: '' } })

  useEffect(() => {
    if (open) form.reset({ name: branch?.name ?? '', address: branch?.address ?? '' })
  }, [open, branch, form])

  async function onSubmit(values: FormValues) {
    const input = { name: values.name, address: values.address || null }
    try {
      if (branch) await update.mutateAsync({ id: branch.id, input })
      else await create.mutateAsync(input)
      toast.success(branch ? t('staff.updated') : t('branches.created'))
      onClose()
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(o) => !o && onClose()}
      title={branch ? t('branches.editTitle') : t('branches.add')}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="branch-form" loading={create.isPending || update.isPending}>
            {branch ? t('common.save') : t('common.create')}
          </Button>
        </>
      }
    >
      <form id="branch-form" noValidate onSubmit={form.handleSubmit(onSubmit)} className="grid gap-4">
        <Field label={t('branches.name')} htmlFor="b-name" error={form.formState.errors.name && t('staff.nameInvalid')}>
          <Input id="b-name" autoFocus aria-invalid={Boolean(form.formState.errors.name)} {...form.register('name')} />
        </Field>
        <Field label={t('branches.address')} htmlFor="b-address">
          <Input id="b-address" {...form.register('address')} />
        </Field>
      </form>
    </Dialog>
  )
}

export function BranchesPage() {
  const { t } = useTranslation()
  const { me, can } = useAuth()
  const branches = useBranches()
  const update = useUpdateBranch()
  // Mirrors the backend: only center-wide users with branch.manage may manage branches.
  const canManage = can('branch.manage') && me?.data_scope === 'all'

  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState<Branch | null>(null)
  const [toDeactivate, setToDeactivate] = useState<Branch | null>(null)

  async function setActive(branch: Branch, active: boolean) {
    try {
      await update.mutateAsync({ id: branch.id, input: { is_active: active } })
      toast.success(t('staff.updated'))
      setToDeactivate(null)
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }

  return (
    <AnimatedPage>
      <PageHeader
        title={t('branches.title')}
        subtitle={t('branches.subtitle')}
        actions={
          canManage && (
            <Button
              onClick={() => {
                setEditing(null)
                setFormOpen(true)
              }}
            >
              <Plus /> {t('branches.add')}
            </Button>
          )
        }
      />

      {!canManage && can('branch.manage') && (
        <p className="mb-4 rounded-xl border border-border bg-surface-2/50 px-3 py-2 text-sm text-muted">
          {t('branches.manageNote')}
        </p>
      )}
      <DataState
        query={branches}
        isEmpty={(branches.data?.length ?? 0) === 0}
        emptyIcon={<Building2 />}
        skeleton={
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {Array.from({ length: 3 }, (_, i) => (
              <Skeleton key={i} className="h-40 rounded-2xl" />
            ))}
          </div>
        }
      >
        <motion.div
          variants={staggerParent}
          initial="hidden"
          animate="show"
          className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3"
        >
          {branches.data?.map((b) => (
            <motion.div key={b.id} variants={staggerChild}>
              <TiltCard className="h-full">
                <Card className="relative flex h-full flex-col gap-4 overflow-hidden p-5">
                  <div className="absolute -top-12 -right-12 size-36 rounded-full bg-gradient-to-br from-primary/20 to-accent/15 blur-2xl" />
                  <div className="relative flex items-start justify-between gap-3">
                    <div className="rounded-xl bg-success/15 p-2.5 text-success">
                      <Building2 className="size-5" />
                    </div>
                    <Badge tone={b.is_active ? 'success' : 'neutral'}>
                      {b.is_active ? t('common.active') : t('common.inactive')}
                    </Badge>
                  </div>
                  <div className="relative">
                    <h3 className="font-display text-lg font-semibold">{b.name}</h3>
                    <p className="mt-1 flex items-center gap-1.5 text-sm text-muted">
                      <MapPin className="size-3.5 shrink-0" /> {b.address || '—'}
                    </p>
                    <p className="mt-1 text-xs text-muted">{formatDateTime(b.created_at)}</p>
                  </div>
                  {canManage && (
                    <div className="relative mt-auto flex gap-2">
                      <Button
                        variant="secondary"
                        size="sm"
                        onClick={() => {
                          setEditing(b)
                          setFormOpen(true)
                        }}
                      >
                        <Pencil /> {t('common.edit')}
                      </Button>
                      {b.is_active ? (
                        <Button variant="ghost" size="sm" className="text-danger" onClick={() => setToDeactivate(b)}>
                          <PowerOff /> {t('staff.deactivate')}
                        </Button>
                      ) : (
                        <Button variant="ghost" size="sm" onClick={() => void setActive(b, true)}>
                          <Power /> {t('staff.activate')}
                        </Button>
                      )}
                    </div>
                  )}
                </Card>
              </TiltCard>
            </motion.div>
          ))}
        </motion.div>
      </DataState>

      <BranchFormDialog open={formOpen} branch={editing} onClose={() => setFormOpen(false)} />
      <ConfirmDialog
        open={toDeactivate !== null}
        onOpenChange={(o) => !o && setToDeactivate(null)}
        title={t('branches.confirmDeactivateTitle', { name: toDeactivate?.name ?? '' })}
        description={t('branches.confirmDeactivate')}
        confirmLabel={t('branches.confirmDeactivateButton')}
        danger
        loading={update.isPending}
        onConfirm={() => toDeactivate && void setActive(toDeactivate, false)}
      />
    </AnimatedPage>
  )
}
