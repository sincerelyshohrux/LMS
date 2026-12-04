import { zodResolver } from '@hookform/resolvers/zod'
import { Plus, X } from 'lucide-react'
import { useEffect } from 'react'
import { useFieldArray, useForm, useWatch } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'

import { useActiveCourses, useCreateGroup, useUpdateGroup, type GroupInput } from '@/shared/api/academics'
import { ClashList } from '@/features/schedule/ClashList'
import { ApiError } from '@/shared/api/client'
import { useBranches, usePeople } from '@/shared/api/queries'
import { useClashCheck, type ClashCheckInput } from '@/shared/api/schedule'
import type { Group, GroupStatus } from '@/shared/api/types'
import { useAuth } from '@/shared/auth/context'
import { useDebounce } from '@/shared/hooks/useDebounce'
import { errorMessage } from '@/shared/i18n'
import { todayTashkent } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { Dialog } from '@/shared/ui/dialog'
import { Field, Input, Select } from '@/shared/ui/primitives'

import { hhmm, weekdayLong } from './schedule'

const STATUSES: GroupStatus[] = ['planned', 'active', 'finished', 'archived']

const slot = z.object({
  weekday: z.string(),
  start_time: z.string().regex(/^\d{2}:\d{2}$/, 'errors.VALIDATION_ERROR'),
  duration_minutes: z.string().refine((v) => /^\d+$/.test(v) && +v >= 15 && +v <= 600, 'errors.VALIDATION_ERROR'),
})

const schema = z
  .object({
    name: z.string().trim().min(1, 'errors.VALIDATION_ERROR').max(64, 'errors.VALIDATION_ERROR'),
    branch_id: z.string(),
    course_id: z.string().min(1, 'errors.COURSE_NOT_FOUND'),
    teacher_id: z.string().min(1, 'errors.TEACHER_INVALID'),
    schedule: z.array(slot).max(14),
    start_date: z.string().min(1, 'errors.VALIDATION_ERROR'),
    end_date: z.string(),
    status: z.enum(STATUSES),
    monthly_fee: z.string().refine((v) => /^\d{0,9}$/.test(v.replace(/\s/g, '')), 'errors.VALIDATION_ERROR'),
    room: z.string().trim().max(64, 'errors.VALIDATION_ERROR'),
  })
  .refine((v) => !v.end_date || v.end_date >= v.start_date, {
    path: ['end_date'],
    message: 'errors.INVALID_DATES',
  })
  .refine((v) => new Set(v.schedule.map((s) => `${s.weekday}-${s.start_time}`)).size === v.schedule.length, {
    path: ['schedule'],
    message: 'groups.duplicateSlot',
  })
type FormValues = z.infer<typeof schema>

const FIELD_ERRORS: Record<string, keyof FormValues> = {
  GROUP_NAME_TAKEN: 'name',
  TEACHER_INVALID: 'teacher_id',
  COURSE_NOT_FOUND: 'course_id',
  BRANCH_NOT_FOUND: 'branch_id',
  BRANCH_REQUIRED: 'branch_id',
  INVALID_DATES: 'end_date',
}

export function GroupFormDialog({
  open,
  group,
  onClose,
  onSaved,
}: {
  open: boolean
  group: Group | null
  onClose: () => void
  onSaved?: (group: Group) => void
}) {
  const { t } = useTranslation()
  const { me, can } = useAuth()
  const create = useCreateGroup()
  const update = useUpdateGroup()
  const courses = useActiveCourses()
  const branches = useBranches()
  const editing = group !== null
  const canPickBranch = !editing && me?.data_scope === 'all' && can('branch.view')

  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    shouldFocusError: true,
    defaultValues: {
      name: '',
      branch_id: '',
      course_id: '',
      teacher_id: '',
      schedule: [],
      start_date: todayTashkent(),
      end_date: '',
      status: 'planned',
      monthly_fee: '',
      room: '',
    },
  })
  const slots = useFieldArray({ control: form.control, name: 'schedule' })

  useEffect(() => {
    if (!open) return
    form.reset({
      name: group?.name ?? '',
      branch_id: group?.branch_id ?? me?.branch_id ?? '',
      course_id: group?.course.id ?? '',
      teacher_id: group?.teacher.id ?? '',
      schedule: (group?.schedule ?? []).map((s) => ({
        weekday: String(s.weekday),
        start_time: hhmm(s.start_time),
        duration_minutes: String(s.duration_minutes),
      })),
      start_date: group?.start_date ?? todayTashkent(),
      end_date: group?.end_date ?? '',
      status: group?.status ?? 'planned',
      monthly_fee: group?.monthly_fee ? String(group.monthly_fee) : '',
      room: group?.room ?? '',
    })
  }, [open, group, me, form])

  const branchId = useWatch({ control: form.control, name: 'branch_id' })
  // Teachers must belong to the group's branch (the API enforces it too).
  const staff = usePeople(
    'staff',
    {
      is_active: true,
      branch_id: branchId || undefined,
      offset: 0,
      limit: 100,
    },
    open && can('staff.view') && Boolean(branchId),
  )
  const teachers = (staff.data?.items ?? []).filter((u) => u.user_type === 'staff')

  async function onSubmit(v: FormValues) {
    const fee = Number(v.monthly_fee.replace(/\s/g, '') || 0)
    const schedule = v.schedule.map((s) => ({
      weekday: Number(s.weekday),
      start_time: s.start_time,
      duration_minutes: Number(s.duration_minutes),
    }))
    try {
      let saved: Group
      if (group) {
        saved = await update.mutateAsync({
          id: group.id,
          input: {
            name: v.name,
            teacher_id: v.teacher_id,
            schedule,
            start_date: v.start_date,
            end_date: v.end_date || null,
            status: v.status,
            monthly_fee: fee,
            room: v.room.trim() || null,
          },
        })
      } else {
        const input: GroupInput = {
          name: v.name,
          course_id: v.course_id,
          teacher_id: v.teacher_id,
          schedule,
          start_date: v.start_date,
          end_date: v.end_date || null,
          monthly_fee: fee,
          room: v.room.trim() || null,
        }
        if (canPickBranch) input.branch_id = v.branch_id
        saved = await create.mutateAsync(input)
      }
      toast.success(group ? t('groups.saved') : t('groups.created'))
      onSaved?.(saved)
      onClose()
    } catch (error) {
      const field = error instanceof ApiError ? FIELD_ERRORS[error.code] : undefined
      if (field) form.setError(field, { message: errorMessage(error) }, { shouldFocus: true })
      else toast.error(errorMessage(error))
    }
  }

  // Warn (never block) about teacher or room clashes with other open groups.
  const watched = useWatch({ control: form.control })
  const checkInput = useDebounce(
    open && can('group.manage') && watched.teacher_id && watched.start_date
      ? JSON.stringify({
          group_id: group?.id,
          branch_id: canPickBranch ? watched.branch_id || undefined : undefined,
          teacher_id: watched.teacher_id,
          room: (watched.room ?? '').trim() || null,
          schedule: (watched.schedule ?? [])
            .filter(
              (s): s is { weekday: string; start_time: string; duration_minutes: string } =>
                /^\d{2}:\d{2}$/.test(s.start_time ?? '') && /^\d+$/.test(s.duration_minutes ?? ''),
            )
            .map((s) => ({
              weekday: Number(s.weekday),
              start_time: s.start_time,
              duration_minutes: Math.min(600, Math.max(15, Number(s.duration_minutes))),
            })),
          start_date: watched.start_date,
          end_date: watched.end_date || null,
        })
      : '',
    400,
  )
  const clashes = useClashCheck(checkInput ? (JSON.parse(checkInput) as ClashCheckInput) : null)

  const errors = form.formState.errors
  const msg = (m?: string) => (m ? t(m) : undefined)

  return (
    <Dialog
      open={open}
      onOpenChange={(o) => !o && onClose()}
      size="lg"
      title={editing ? t('groups.editTitle') : t('groups.add')}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="group-form" loading={create.isPending || update.isPending}>
            {editing ? t('common.save') : t('common.create')}
          </Button>
        </>
      }
    >
      <form id="group-form" noValidate onSubmit={form.handleSubmit(onSubmit)} className="grid gap-4 sm:grid-cols-2">
        <Field label={t('groups.name')} htmlFor="g-name" error={msg(errors.name?.message)}>
          <Input
            id="g-name"
            autoFocus
            placeholder="PY-12"
            aria-invalid={Boolean(errors.name)}
            {...form.register('name')}
          />
        </Field>
        {canPickBranch ? (
          <Field label={t('groups.branch')} htmlFor="g-branch" error={msg(errors.branch_id?.message)}>
            <Select
              id="g-branch"
              aria-invalid={Boolean(errors.branch_id)}
              {...form.register('branch_id', {
                onChange: () => form.setValue('teacher_id', ''),
              })}
            >
              <option value="">—</option>
              {(branches.data ?? [])
                .filter((b) => b.is_active)
                .map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
            </Select>
          </Field>
        ) : (
          <div className="hidden sm:block" />
        )}
        <Field label={t('groups.course')} htmlFor="g-course" error={msg(errors.course_id?.message)}>
          <Select
            id="g-course"
            disabled={editing}
            aria-invalid={Boolean(errors.course_id)}
            {...form.register('course_id')}
          >
            <option value="">—</option>
            {editing && group && <option value={group.course.id}>{group.course.title}</option>}
            {!editing &&
              (courses.data ?? []).map((c) => (
                <option key={c.id} value={c.id}>
                  {c.title}
                </option>
              ))}
          </Select>
        </Field>
        <Field label={t('groups.teacher')} htmlFor="g-teacher" error={msg(errors.teacher_id?.message)}>
          <Select id="g-teacher" aria-invalid={Boolean(errors.teacher_id)} {...form.register('teacher_id')}>
            <option value="">—</option>
            {group && !teachers.some((u) => u.id === group.teacher.id) && (
              <option value={group.teacher.id}>{group.teacher.full_name}</option>
            )}
            {teachers.map((u) => (
              <option key={u.id} value={u.id}>
                {u.full_name} · {u.role.name}
              </option>
            ))}
          </Select>
        </Field>
        <Field label={t('groups.startDate')} htmlFor="g-start" error={msg(errors.start_date?.message)}>
          <Input id="g-start" type="date" aria-invalid={Boolean(errors.start_date)} {...form.register('start_date')} />
        </Field>
        <Field
          label={
            <>
              {t('groups.endDate')} <span className="text-muted">({t('common.optional')})</span>
            </>
          }
          htmlFor="g-end"
          error={msg(errors.end_date?.message)}
        >
          <Input id="g-end" type="date" aria-invalid={Boolean(errors.end_date)} {...form.register('end_date')} />
        </Field>
        <Field
          label={t('groups.monthlyFee')}
          htmlFor="g-fee"
          error={msg(errors.monthly_fee?.message)}
          hint={t('groups.monthlyFeeHint')}
        >
          <Input
            id="g-fee"
            inputMode="numeric"
            placeholder="0"
            aria-invalid={Boolean(errors.monthly_fee)}
            {...form.register('monthly_fee')}
          />
        </Field>
        <Field label={t('groups.room')} htmlFor="g-room" hint={t('groups.roomHint')} error={msg(errors.room?.message)}>
          <Input id="g-room" maxLength={64} placeholder="101" {...form.register('room')} />
        </Field>
        {editing && (
          <Field label={t('groups.status')} htmlFor="g-status">
            <Select id="g-status" {...form.register('status')}>
              {STATUSES.map((s) => (
                <option key={s} value={s}>
                  {t(`groups.statuses.${s}`)}
                </option>
              ))}
            </Select>
          </Field>
        )}

        <fieldset className="grid gap-3 rounded-xl border border-border/70 bg-surface-2/40 p-4 sm:col-span-2">
          <legend className="px-1 text-sm font-medium">{t('groups.schedule')}</legend>
          <p className="-mt-1 text-xs text-muted">{t('groups.scheduleHint')}</p>
          {slots.fields.map((f, i) => (
            <div key={f.id} className="grid grid-cols-[1fr_auto] items-end gap-2 sm:grid-cols-[1.4fr_1fr_1fr_auto]">
              <Field label={t('groups.weekday')} htmlFor={`slot-${i}-day`} className="col-span-2 sm:col-span-1">
                <Select id={`slot-${i}-day`} {...form.register(`schedule.${i}.weekday`)}>
                  {[1, 2, 3, 4, 5, 6, 7].map((d) => (
                    <option key={d} value={String(d)}>
                      {weekdayLong(t, d)}
                    </option>
                  ))}
                </Select>
              </Field>
              <Field label={t('groups.startTime')} htmlFor={`slot-${i}-time`}>
                <Input
                  id={`slot-${i}-time`}
                  type="time"
                  aria-invalid={Boolean(errors.schedule?.[i]?.start_time)}
                  {...form.register(`schedule.${i}.start_time`)}
                />
              </Field>
              <Field label={t('groups.duration')} htmlFor={`slot-${i}-dur`}>
                <Input
                  id={`slot-${i}-dur`}
                  inputMode="numeric"
                  aria-invalid={Boolean(errors.schedule?.[i]?.duration_minutes)}
                  {...form.register(`schedule.${i}.duration_minutes`)}
                />
              </Field>
              <Button
                type="button"
                variant="ghost"
                size="icon"
                aria-label={`${t('groups.removeSlot')}: ${weekdayLong(t, Number(form.getValues(`schedule.${i}.weekday`)))}`}
                onClick={() => slots.remove(i)}
              >
                <X />
              </Button>
            </div>
          ))}
          {errors.schedule?.message && (
            <p role="alert" className="text-xs text-danger">
              {t(errors.schedule.message)}
            </p>
          )}
          <div>
            <Button
              type="button"
              variant="secondary"
              size="sm"
              disabled={slots.fields.length >= 14}
              onClick={() => {
                const last = form.getValues('schedule').at(-1)
                slots.append({
                  weekday: last ? String((Number(last.weekday) % 7) + 1) : '1',
                  start_time: last?.start_time ?? '14:00',
                  duration_minutes: last?.duration_minutes ?? '90',
                })
              }}
            >
              <Plus /> {t('groups.addSlot')}
            </Button>
          </div>
        </fieldset>
        {clashes.data && clashes.data.length > 0 && (
          <div className="sm:col-span-2">
            <ClashList clashes={clashes.data} compact />
          </div>
        )}
      </form>
    </Dialog>
  )
}
