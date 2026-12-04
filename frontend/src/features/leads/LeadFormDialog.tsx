import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { useActiveCourses } from '@/shared/api/academics'
import { useCreateLead } from '@/shared/api/growth'
import { useBranches } from '@/shared/api/queries'
import type { LeadInput, LeadSource } from '@/shared/api/types'
import { useAuth } from '@/shared/auth/context'
import { errorMessage } from '@/shared/i18n'
import { Button } from '@/shared/ui/button'
import { Dialog } from '@/shared/ui/dialog'
import { Field, Input, Select, Textarea } from '@/shared/ui/primitives'

import { SOURCES } from './constants'
import { useSyncOnChange } from '@/shared/lib/useSyncOnChange'

const EMPTY = { full_name: '', phone: '', branch_id: '', course_id: '', source: 'other' as LeadSource, note: '' }

/** A new enquiry: who, how to reach them, what they want and where they heard of us. */
export function LeadFormDialog({
  open,
  onOpenChange,
  onCreated,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  onCreated: (id: string) => void
}) {
  const { t } = useTranslation()
  const { me, can } = useAuth()
  const courses = useActiveCourses()
  const branches = useBranches()
  const create = useCreateLead()
  const [v, setV] = useState(EMPTY)
  const pickBranch = me?.data_scope === 'all' && can('branch.view')

  useSyncOnChange([open, me?.branch_id], () => {
    if (open) setV({ ...EMPTY, branch_id: me?.branch_id ?? '' })
  })

  const phoneOk = /^(\+?998)?\d{9}$/.test(v.phone.replace(/[\s\-()]/g, ''))
  const ok = v.full_name.trim().length >= 2 && phoneOk && (!pickBranch || v.branch_id !== '')

  function submit(e: FormEvent) {
    e.preventDefault()
    if (!ok) return
    const input: LeadInput = {
      full_name: v.full_name.trim(),
      phone: v.phone,
      source: v.source,
      note: v.note.trim(),
      course_id: v.course_id || null,
    }
    if (pickBranch) input.branch_id = v.branch_id
    create.mutate(input, {
      onSuccess: (lead) => {
        toast.success(t('leads.created'))
        onOpenChange(false)
        onCreated(lead.id)
      },
      onError: (err) => toast.error(errorMessage(err)),
    })
  }

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={t('leads.new')}
      footer={
        <>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="lead-form" disabled={!ok} loading={create.isPending}>
            {t('common.save')}
          </Button>
        </>
      }
    >
      <form id="lead-form" onSubmit={submit} className="grid gap-4">
        <Field label={t('leads.name')} htmlFor="lead-name">
          <Input
            id="lead-name"
            autoFocus
            maxLength={200}
            value={v.full_name}
            onChange={(e) => setV({ ...v, full_name: e.target.value })}
          />
        </Field>
        <Field
          label={t('staff.phone')}
          htmlFor="lead-phone"
          error={v.phone && !phoneOk ? t('staff.phoneInvalid') : undefined}
        >
          <Input
            id="lead-phone"
            type="tel"
            inputMode="tel"
            placeholder="+998 90 123 45 67"
            value={v.phone}
            onChange={(e) => setV({ ...v, phone: e.target.value })}
          />
        </Field>
        {pickBranch && (
          <Field label={t('staff.branch')} htmlFor="lead-branch">
            <Select id="lead-branch" value={v.branch_id} onChange={(e) => setV({ ...v, branch_id: e.target.value })}>
              <option value="">—</option>
              {(branches.data ?? []).map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </Select>
          </Field>
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label={t('leads.course')} htmlFor="lead-course">
            <Select id="lead-course" value={v.course_id} onChange={(e) => setV({ ...v, course_id: e.target.value })}>
              <option value="">{t('leads.anyCourse')}</option>
              {(courses.data ?? []).map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title}
                </option>
              ))}
            </Select>
          </Field>
          <Field label={t('leads.source')} htmlFor="lead-source">
            <Select
              id="lead-source"
              value={v.source}
              onChange={(e) => setV({ ...v, source: e.target.value as LeadSource })}
            >
              {SOURCES.map((s) => (
                <option key={s} value={s}>
                  {t(`leads.sources.${s}`)}
                </option>
              ))}
            </Select>
          </Field>
        </div>
        <Field label={t('leads.note')} htmlFor="lead-note">
          <Textarea
            id="lead-note"
            rows={3}
            maxLength={2000}
            value={v.note}
            onChange={(e) => setV({ ...v, note: e.target.value })}
          />
        </Field>
      </form>
    </Dialog>
  )
}
