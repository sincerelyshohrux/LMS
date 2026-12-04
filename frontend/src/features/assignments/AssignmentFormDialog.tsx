import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect, useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'

import { MaterialList } from '@/features/media/MaterialList'
import { UploadButton } from '@/features/media/UploadButton'
import { useGroupLessons } from '@/shared/api/academics'
import { useCreateAssignment, useUpdateAssignment, type AssignmentInput } from '@/shared/api/assignments'
import { ApiError } from '@/shared/api/client'
import type { Assignment, MediaFile } from '@/shared/api/types'
import { errorMessage } from '@/shared/i18n'
import { Button } from '@/shared/ui/button'
import { Dialog } from '@/shared/ui/dialog'
import { Field, Input, Label, Select, Switch, Textarea } from '@/shared/ui/primitives'

import { fromTashkentInput, toTashkentInput } from './time'
import { useSyncOnChange } from '@/shared/lib/useSyncOnChange'

const schema = z.object({
  title: z.string().trim().min(2, 'errors.VALIDATION_ERROR').max(200, 'errors.VALIDATION_ERROR'),
  description: z.string().max(50_000, 'errors.VALIDATION_ERROR'),
  lesson_id: z.string(),
  deadline: z.string().regex(/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/, 'errors.VALIDATION_ERROR'),
  max_score: z.string().refine((v) => /^\d+$/.test(v) && +v >= 1 && +v <= 1000, 'errors.VALIDATION_ERROR'),
  submission_type: z.enum(['file', 'text', 'link']),
  allow_late: z.boolean(),
})
type FormValues = z.infer<typeof schema>

const FIELD_ERRORS: Record<string, keyof FormValues> = {
  DEADLINE_IN_PAST: 'deadline',
  LESSON_NOT_IN_COURSE: 'lesson_id',
  MAX_SCORE_BELOW_GRADES: 'max_score',
  SUBMISSIONS_EXIST: 'submission_type',
}

function defaultDeadline(): string {
  // One week ahead, 23:59 Tashkent time.
  return `${toTashkentInput(new Date(Date.now() + 7 * 86400_000).toISOString()).slice(0, 10)}T23:59`
}

export function AssignmentFormDialog({
  open,
  groupId,
  assignment,
  onClose,
  onSaved,
}: {
  open: boolean
  groupId: string
  assignment: Assignment | null
  onClose: () => void
  onSaved?: (a: Assignment) => void
}) {
  const { t } = useTranslation()
  const create = useCreateAssignment(groupId)
  const update = useUpdateAssignment()
  const lessons = useGroupLessons(groupId)
  const [attachments, setAttachments] = useState<MediaFile[]>([])
  const editing = assignment !== null

  const form = useForm<FormValues>({ resolver: zodResolver(schema), shouldFocusError: true })
  const allowLate = useWatch({ control: form.control, name: 'allow_late' })

  useEffect(() => {
    if (!open) return
    form.reset({
      title: assignment?.title ?? '',
      description: assignment?.description ?? '',
      lesson_id: assignment?.lesson?.id ?? '',
      deadline: assignment ? toTashkentInput(assignment.deadline) : defaultDeadline(),
      max_score: String(assignment?.max_score ?? 10),
      submission_type: assignment?.submission_type ?? 'file',
      allow_late: assignment?.allow_late ?? false,
    })
  }, [open, assignment, form])
  useSyncOnChange([open, assignment], () => {
    if (open) setAttachments(assignment?.attachments ?? [])
  })

  async function onSubmit(v: FormValues) {
    const input: AssignmentInput = {
      title: v.title,
      description: v.description,
      lesson_id: v.lesson_id || null,
      deadline: fromTashkentInput(v.deadline),
      max_score: Number(v.max_score),
      submission_type: v.submission_type,
      allow_late: v.allow_late,
      attachment_ids: attachments.map((a) => a.id),
    }
    try {
      let saved: Assignment
      if (assignment) {
        const { lesson_id, ...rest } = input
        const patch: Partial<AssignmentInput> & { clear_lesson?: boolean } = { ...rest }
        // Unchanged values are left out so the API does not refuse a no-op change.
        if (rest.submission_type === assignment.submission_type) delete patch.submission_type
        if (rest.max_score === assignment.max_score) delete patch.max_score
        if (lesson_id) patch.lesson_id = lesson_id
        else patch.clear_lesson = true
        saved = await update.mutateAsync({ id: assignment.id, input: patch })
      } else {
        saved = await create.mutateAsync(input)
      }
      toast.success(editing ? t('assignments.saved') : t('assignments.created'))
      onSaved?.(saved)
      onClose()
    } catch (error) {
      const field = error instanceof ApiError ? FIELD_ERRORS[error.code] : undefined
      if (field) form.setError(field, { message: errorMessage(error) }, { shouldFocus: true })
      else toast.error(errorMessage(error))
    }
  }

  const errors = form.formState.errors
  const msg = (m?: string) => (m ? (m.startsWith('errors.') ? t(m) : m) : undefined)

  return (
    <Dialog
      open={open}
      onOpenChange={(o) => !o && onClose()}
      size="lg"
      title={editing ? t('assignments.editTitle') : t('assignments.add')}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="assignment-form" loading={create.isPending || update.isPending}>
            {editing ? t('common.save') : t('common.create')}
          </Button>
        </>
      }
    >
      <form
        id="assignment-form"
        noValidate
        onSubmit={form.handleSubmit(onSubmit)}
        className="grid gap-4 sm:grid-cols-2"
      >
        <Field
          label={t('assignments.name')}
          htmlFor="as-title"
          error={msg(errors.title?.message)}
          className="sm:col-span-2"
        >
          <Input
            id="as-title"
            autoFocus
            maxLength={200}
            aria-invalid={Boolean(errors.title)}
            {...form.register('title')}
          />
        </Field>
        <Field
          label={t('assignments.description')}
          htmlFor="as-desc"
          error={msg(errors.description?.message)}
          className="sm:col-span-2"
        >
          <Textarea id="as-desc" className="min-h-32" {...form.register('description')} />
        </Field>
        <Field
          label={t('assignments.deadline')}
          htmlFor="as-deadline"
          error={msg(errors.deadline?.message)}
          hint={t('assignments.deadlineHint')}
        >
          <Input
            id="as-deadline"
            type="datetime-local"
            aria-invalid={Boolean(errors.deadline)}
            {...form.register('deadline')}
          />
        </Field>
        <Field label={t('assignments.maxScore')} htmlFor="as-score" error={msg(errors.max_score?.message)}>
          <Input
            id="as-score"
            inputMode="numeric"
            aria-invalid={Boolean(errors.max_score)}
            {...form.register('max_score')}
          />
        </Field>
        <Field label={t('assignments.type')} htmlFor="as-type" error={msg(errors.submission_type?.message)}>
          <Select id="as-type" aria-invalid={Boolean(errors.submission_type)} {...form.register('submission_type')}>
            {(['file', 'text', 'link'] as const).map((type) => (
              <option key={type} value={type}>
                {t(`assignments.types.${type}`)}
              </option>
            ))}
          </Select>
        </Field>
        <Field label={t('assignments.lesson')} htmlFor="as-lesson" error={msg(errors.lesson_id?.message)}>
          <Select id="as-lesson" {...form.register('lesson_id')}>
            <option value="">{t('assignments.noLesson')}</option>
            {(lessons.data ?? []).map((l) => (
              <option key={l.id} value={l.id}>
                {l.module_title} · {l.title}
              </option>
            ))}
          </Select>
        </Field>
        <div className="flex items-center gap-3 sm:col-span-2">
          <Switch
            id="as-late"
            checked={allowLate}
            onCheckedChange={(v) => form.setValue('allow_late', v, { shouldDirty: true })}
          />
          <Label htmlFor="as-late" className="cursor-pointer text-sm">
            {t('assignments.allowLate')}
          </Label>
        </div>
        <fieldset className="grid gap-3 rounded-xl border border-border/70 bg-surface-2/40 p-4 sm:col-span-2">
          <legend className="px-1 text-sm font-medium">{t('assignments.attachments')}</legend>
          {attachments.length > 0 && (
            <MaterialList
              materials={attachments}
              onRemove={(m) => setAttachments((list) => list.filter((a) => a.id !== m.id))}
            />
          )}
          <UploadButton
            purpose="assignment_attachment"
            multiple
            onUploaded={(m) => setAttachments((list) => (list.length >= 10 ? list : [...list, m]))}
          >
            {t('assignments.addAttachment')}
          </UploadButton>
        </fieldset>
      </form>
    </Dialog>
  )
}
