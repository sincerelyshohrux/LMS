import { CheckCircle2, Clock, XCircle } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import type { MyQuizState, QuestionResult, QuizAnswer, QuizQuestion, QuizStatus } from '@/shared/api/types'
import { cn, formatDateTime } from '@/shared/lib/utils'
import { Badge, Input } from '@/shared/ui/primitives'

import { windowState } from './clock'

export function QuizStatusBadge({ status }: { status: QuizStatus }) {
  const { t } = useTranslation()
  return <Badge tone={status === 'published' ? 'success' : 'neutral'}>{t(`quizzes.statuses.${status}`)}</Badge>
}

const STATE_TONE = {
  upcoming: 'neutral',
  open: 'primary',
  in_progress: 'warning',
  done: 'success',
  closed: 'neutral',
} as const

export function MyQuizStateBadge({ state }: { state: MyQuizState }) {
  const { t } = useTranslation()
  return <Badge tone={STATE_TONE[state]}>{t(`quizzes.states.${state}`)}</Badge>
}

/** Opening / closing time of a quiz, in the same style as assignment deadlines. */
export function QuizWindow({ opensAt, closesAt }: { opensAt: string | null; closesAt: string }) {
  const { t } = useTranslation()
  const { upcoming, closed } = windowState(opensAt, closesAt)
  return (
    <span className={cn('inline-flex items-center gap-1 tabular', closed && 'text-muted')}>
      <Clock className="size-3.5" aria-hidden />
      {upcoming
        ? t('quizzes.opens', { time: formatDateTime(opensAt) })
        : t('quizzes.closes', { time: formatDateTime(closesAt) })}
    </span>
  )
}

function isChosen(value: QuizAnswer | undefined, id: string): boolean {
  return Array.isArray(value) ? value.includes(id) : value === id
}

/**
 * One question. Editable while taking a quiz (onChange given), read-only in results.
 * Correct options are marked only when the API revealed them (`correct` is not null).
 */
export function QuestionView({
  question,
  index,
  value,
  onChange,
  result,
  preview = false,
}: {
  question: QuizQuestion
  index: number
  value: QuizAnswer | undefined
  onChange?: (value: QuizAnswer | null) => void
  result?: QuestionResult
  /** Staff view of the question itself: no answer box. */
  preview?: boolean
}) {
  const { t } = useTranslation()
  const readOnly = !onChange
  const name = `q-${question.id}`

  function toggle(id: string) {
    if (!onChange) return
    if (question.kind === 'single') return onChange(id)
    const current = Array.isArray(value) ? value : []
    const next = current.includes(id) ? current.filter((x) => x !== id) : [...current, id]
    onChange(next.length ? next : null)
  }

  return (
    <fieldset
      className={cn(
        'grid gap-3 rounded-2xl border p-4 sm:p-5',
        result
          ? result.correct
            ? 'border-success/40 bg-success/5'
            : 'border-danger/40 bg-danger/5'
          : 'border-border/70',
      )}
    >
      <legend className="sr-only">{t('quizzes.question', { n: index + 1 })}</legend>
      <div className="flex flex-wrap items-start justify-between gap-2">
        <p className="text-xs font-medium text-muted">
          {t('quizzes.question', { n: index + 1 })} · {t('quizzes.points', { count: question.points })}
          {question.kind === 'multiple' && ` · ${t('quizzes.selectMany')}`}
        </p>
        {result && (
          <Badge tone={result.correct ? 'success' : 'danger'}>
            {result.correct ? (
              <CheckCircle2 aria-hidden className="size-3.5" />
            ) : (
              <XCircle aria-hidden className="size-3.5" />
            )}
            {result.correct ? t('quizzes.right') : t('quizzes.wrong')} · {result.points}/{question.points}
          </Badge>
        )}
      </div>
      <p className="font-medium break-words whitespace-pre-wrap">{question.prompt}</p>

      {question.kind === 'text' ? (
        <div className="grid gap-2">
          {preview ? null : readOnly ? (
            <p className="rounded-xl border border-border/70 bg-surface px-3 py-2 text-sm break-words">
              {typeof value === 'string' && value.trim() ? (
                value
              ) : (
                <span className="text-muted">{t('quizzes.noAnswer')}</span>
              )}
            </p>
          ) : (
            <Input
              aria-label={question.prompt}
              placeholder={t('quizzes.textPlaceholder')}
              maxLength={500}
              value={typeof value === 'string' ? value : ''}
              onChange={(e) => onChange(e.target.value === '' ? null : e.target.value)}
            />
          )}
          {question.accepted_answers && (
            <p className="text-sm text-success">
              {t('quizzes.correct')}: {question.accepted_answers.join(' / ')}
            </p>
          )}
        </div>
      ) : (
        <ul className="grid gap-2">
          {question.options.map((o) => {
            const chosen = isChosen(value, o.id)
            return (
              <li key={o.id}>
                <label
                  className={cn(
                    'flex items-start gap-3 rounded-xl border px-3 py-2.5 text-sm transition-colors',
                    readOnly ? 'cursor-default' : 'cursor-pointer hover:border-primary/40',
                    chosen ? 'border-primary/60 bg-primary/5' : 'border-border/70',
                    o.correct === true && 'border-success/60 bg-success/10',
                  )}
                >
                  <input
                    type={question.kind === 'single' ? 'radio' : 'checkbox'}
                    name={name}
                    className="mt-0.5 size-4 shrink-0 accent-primary"
                    checked={chosen}
                    disabled={readOnly}
                    onChange={() => toggle(o.id)}
                  />
                  <span className="min-w-0 flex-1 break-words">{o.text}</span>
                  {o.correct === true && (
                    <CheckCircle2 className="size-4 shrink-0 text-success" aria-label={t('quizzes.correct')} />
                  )}
                </label>
              </li>
            )
          })}
        </ul>
      )}
      {readOnly && !preview && value === undefined && question.kind !== 'text' && (
        <p className="text-xs text-muted">{t('quizzes.noAnswer')}</p>
      )}
    </fieldset>
  )
}
