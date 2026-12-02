import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'

import { useCreateCourse, useUpdateCourse } from '@/shared/api/academics'
import type { Course, CourseDetail } from '@/shared/api/types'
import { errorMessage } from '@/shared/i18n'
import { Button } from '@/shared/ui/button'
import { Dialog } from '@/shared/ui/dialog'
import { Field, Input, Textarea } from '@/shared/ui/primitives'

const schema = z.object({
  title: z.string().trim().min(2, 'courses.courseTitle').max(200),
  description: z.string().trim().max(5000),
  duration: z.string().refine((v) => v === '' || (/^\d+$/.test(v) && +v >= 1 && +v <= 60), 'courses.duration'),
})
type FormValues = z.infer<typeof schema>

export function CourseFormDialog({
  open,
  course,
  onClose,
  onSaved,
}: {
  open: boolean
  course: Course | null
  onClose: () => void
  onSaved?: (course: CourseDetail) => void
}) {
  const { t } = useTranslation()
  const create = useCreateCourse()
  const update = useUpdateCourse()
  const form = useForm<FormValues>({
    resolver: zodResolver(schema),
    defaultValues: { title: '', description: '', duration: '' },
  })

  useEffect(() => {
    if (open)
      form.reset({
        title: course?.title ?? '',
        description: course?.description ?? '',
        duration: course?.duration_months ? String(course.duration_months) : '',
      })
  }, [open, course, form])

  async function onSubmit(v: FormValues) {
    const input = {
      title: v.title,
      description: v.description || null,
      duration_months: v.duration ? Number(v.duration) : null,
    }
    try {
      const saved = course ? await update.mutateAsync({ id: course.id, input }) : await create.mutateAsync(input)
      toast.success(course ? t('courses.saved') : t('courses.created'))
      onSaved?.(saved)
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
      title={course ? t('courses.editTitle') : t('courses.add')}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="course-form" loading={create.isPending || update.isPending}>
            {course ? t('common.save') : t('common.create')}
          </Button>
        </>
      }
    >
      <form id="course-form" noValidate onSubmit={form.handleSubmit(onSubmit)} className="grid gap-4">
        <Field
          label={t('courses.courseTitle')}
          htmlFor="c-title"
          error={errors.title && t('errors.VALIDATION_ERROR')}
        >
          <Input id="c-title" autoFocus aria-invalid={Boolean(errors.title)} {...form.register('title')} />
        </Field>
        <Field
          label={
            <>
              {t('courses.description')} <span className="text-muted">({t('common.optional')})</span>
            </>
          }
          htmlFor="c-desc"
        >
          <Textarea id="c-desc" rows={3} {...form.register('description')} />
        </Field>
        <Field
          label={
            <>
              {t('courses.duration')} <span className="text-muted">({t('common.optional')})</span>
            </>
          }
          htmlFor="c-duration"
          error={errors.duration && '1–60'}
        >
          <Input
            id="c-duration"
            inputMode="numeric"
            className="max-w-32"
            aria-invalid={Boolean(errors.duration)}
            {...form.register('duration')}
          />
        </Field>
      </form>
    </Dialog>
  )
}
