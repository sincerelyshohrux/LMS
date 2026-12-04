import { zodResolver } from '@hookform/resolvers/zod'
import { useEffect } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'
import { z } from 'zod'

import { fromTashkentInput, toTashkentInput } from '@/features/assignments/time'
import { ApiError } from '@/shared/api/client'
import { useCreateQuiz, useUpdateQuiz, type QuizSettingsInput } from '@/shared/api/quizzes'
import type { Quiz, QuizDetail } from '@/shared/api/types'
import { errorMessage } from '@/shared/i18n'
import { Button } from '@/shared/ui/button'
import { Dialog } from '@/shared/ui/dialog'
import { Field, Input, Label, Select, Switch, Textarea } from '@/shared/ui/primitives'

const DATETIME = /^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/
const intIn = (min: number, max: number) => (v: string) => /^\d+$/.test(v) && +v >= min && +v <= max

const schema = z
  .object({
    title: z.string().trim().min(2, 'errors.VALIDATION_ERROR').max(200, 'errors.VALIDATION_ERROR'),
    description: z.string().max(20_000, 'errors.VALIDATION_ERROR'),
    opens_at: z.string().refine((v) => v === '' || DATETIME.test(v), 'errors.VALIDATION_ERROR'),
    closes_at: z.string().regex(DATETIME, 'errors.VALIDATION_ERROR'),
    time_limit: z.string().refine((v) => v === '' || intIn(1, 600)(v), 'errors.VALIDATION_ERROR'),
    max_attempts: z.string().refine(intIn(1, 20), 'errors.VALIDATION_ERROR'),
    shuffle_questions: z.boolean(),
    reveal: z.enum(['never', 'after_close', 'immediately']),
  })
  .refine((v) => !v.opens_at || v.opens_at < v.closes_at, { path: ['opens_at'], message: 'errors.INVALID_WINDOW' })
type FormValues = z.infer<typeof schema>

const FIELD_ERRORS: Record<string, keyof FormValues> = {
  INVALID_WINDOW: 'opens_at',
  CLOSES_IN_PAST: 'closes_at',
}

function defaultCloses(): string {
  return `${toTashkentInput(new Date(Date.now() + 7 * 86400_000).toISOString()).slice(0, 10)}T23:59`
}

export function QuizFormDialog({
  open,
  groupId,
  quiz,
  onClose,
  onSaved,
}: {
  open: boolean
  groupId: string
  quiz: Quiz | null
  onClose: () => void
  onSaved?: (quiz: QuizDetail) => void
}) {
  const { t } = useTranslation()
  const create = useCreateQuiz(groupId)
  const update = useUpdateQuiz(quiz?.id ?? '')
  const form = useForm<FormValues>({ resolver: zodResolver(schema), shouldFocusError: true })
  const shuffle = useWatch({ control: form.control, name: 'shuffle_questions' })

  useEffect(() => {
    if (!open) return
    form.reset({
      title: quiz?.title ?? '',
      description: quiz?.description ?? '',
      opens_at: quiz?.opens_at ? toTashkentInput(quiz.opens_at) : '',
      closes_at: quiz ? toTashkentInput(quiz.closes_at) : defaultCloses(),
      time_limit: quiz?.time_limit_minutes ? String(quiz.time_limit_minutes) : '',
      max_attempts: String(quiz?.max_attempts ?? 1),
      shuffle_questions: quiz?.shuffle_questions ?? false,
      reveal: quiz?.reveal ?? 'after_close',
    })
  }, [open, quiz, form])

  async function onSubmit(v: FormValues) {
    const input: QuizSettingsInput = {
      title: v.title,
      description: v.description,
      opens_at: v.opens_at ? fromTashkentInput(v.opens_at) : null,
      closes_at: fromTashkentInput(v.closes_at),
      time_limit_minutes: v.time_limit ? Number(v.time_limit) : null,
      max_attempts: Number(v.max_attempts),
      shuffle_questions: v.shuffle_questions,
      reveal: v.reveal,
    }
    try {
      const saved = quiz ? await update.mutateAsync(input) : await create.mutateAsync(input)
      toast.success(quiz ? t('quizzes.saved') : t('quizzes.created'))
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
      title={quiz ? t('quizzes.editTitle') : t('quizzes.create')}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="quiz-form" loading={create.isPending || update.isPending}>
            {quiz ? t('common.save') : t('common.create')}
          </Button>
        </>
      }
    >
      <form
        id="quiz-form"
        noValidate
        onSubmit={form.handleSubmit(onSubmit)}
        className="grid items-start gap-4 sm:grid-cols-2"
      >
        <Field
          label={t('quizzes.name')}
          htmlFor="qz-title"
          error={msg(errors.title?.message)}
          className="sm:col-span-2"
        >
          <Input
            id="qz-title"
            autoFocus
            maxLength={200}
            aria-invalid={Boolean(errors.title)}
            {...form.register('title')}
          />
        </Field>
        <Field
          label={t('quizzes.description')}
          htmlFor="qz-desc"
          error={msg(errors.description?.message)}
          className="sm:col-span-2"
        >
          <Textarea id="qz-desc" {...form.register('description')} />
        </Field>
        <Field
          label={t('quizzes.opensAt')}
          htmlFor="qz-opens"
          error={msg(errors.opens_at?.message)}
          hint={t('quizzes.opensHint')}
        >
          <Input
            id="qz-opens"
            type="datetime-local"
            aria-invalid={Boolean(errors.opens_at)}
            {...form.register('opens_at')}
          />
        </Field>
        <Field
          label={t('quizzes.closesAt')}
          htmlFor="qz-closes"
          error={msg(errors.closes_at?.message)}
          hint={t('quizzes.timeHint')}
        >
          <Input
            id="qz-closes"
            type="datetime-local"
            aria-invalid={Boolean(errors.closes_at)}
            {...form.register('closes_at')}
          />
        </Field>
        <Field
          label={t('quizzes.timeLimit')}
          htmlFor="qz-limit"
          error={msg(errors.time_limit?.message)}
          hint={t('quizzes.timeLimitHint')}
        >
          <Input
            id="qz-limit"
            inputMode="numeric"
            aria-invalid={Boolean(errors.time_limit)}
            {...form.register('time_limit')}
          />
        </Field>
        <Field label={t('quizzes.maxAttempts')} htmlFor="qz-attempts" error={msg(errors.max_attempts?.message)}>
          <Input
            id="qz-attempts"
            inputMode="numeric"
            aria-invalid={Boolean(errors.max_attempts)}
            {...form.register('max_attempts')}
          />
        </Field>
        <Field label={t('quizzes.reveal')} htmlFor="qz-reveal" className="sm:col-span-2">
          <Select id="qz-reveal" {...form.register('reveal')}>
            {(['after_close', 'immediately', 'never'] as const).map((r) => (
              <option key={r} value={r}>
                {t(`quizzes.reveals.${r}`)}
              </option>
            ))}
          </Select>
        </Field>
        <div className="flex items-center gap-3 sm:col-span-2">
          <Switch
            id="qz-shuffle"
            checked={shuffle}
            onCheckedChange={(v) => form.setValue('shuffle_questions', v, { shouldDirty: true })}
          />
          <Label htmlFor="qz-shuffle" className="cursor-pointer text-sm">
            {t('quizzes.shuffle')}
          </Label>
        </div>
      </form>
    </Dialog>
  )
}
