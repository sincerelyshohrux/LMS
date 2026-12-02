import { Clock, ExternalLink } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { MaterialList } from '@/features/media/MaterialList'
import type { StudentState, Submission } from '@/shared/api/types'
import { cn, formatDateTime } from '@/shared/lib/utils'

import { isOverdue } from './time'
import { Badge } from '@/shared/ui/primitives'

const STATE_TONE = {
  not_submitted: 'neutral',
  submitted: 'accent',
  returned: 'warning',
  graded: 'success',
} as const

export function StateBadge({ state }: { state: StudentState }) {
  const { t } = useTranslation()
  return <Badge tone={STATE_TONE[state]}>{t(`assignments.states.${state}`)}</Badge>
}

export function Deadline({ deadline, className }: { deadline: string; className?: string }) {
  const { t } = useTranslation()
  const overdue = isOverdue(deadline)
  return (
    <span className={cn('inline-flex items-center gap-1 tabular', overdue && 'text-danger', className)}>
      <Clock className="size-3.5" aria-hidden />
      {t('assignments.due', { time: formatDateTime(deadline) })}
      {overdue && <span className="sr-only">({t('assignments.overdue')})</span>}
    </span>
  )
}

/** The content of one submission version: text, link and files. */
export function SubmissionBody({ submission }: { submission: Submission }) {
  const { t } = useTranslation()
  return (
    <div className="grid gap-3">
      {submission.text && (
        <p className="rounded-xl border border-border/70 bg-surface-2/30 p-3 text-sm break-words whitespace-pre-wrap">
          {submission.text}
        </p>
      )}
      {submission.link && (
        <a
          href={submission.link}
          target="_blank"
          rel="noopener noreferrer nofollow"
          className="inline-flex w-fit max-w-full items-center gap-1.5 rounded-lg text-sm break-all text-primary underline-offset-4 hover:underline"
        >
          <ExternalLink className="size-4 shrink-0" aria-hidden />
          {submission.link}
          <span className="sr-only">({t('assignments.openLink')})</span>
        </a>
      )}
      {submission.files.length > 0 && <MaterialList materials={submission.files} />}
    </div>
  )
}

/** Teacher feedback and score of a reviewed version. */
export function Review({ submission, maxScore }: { submission: Submission; maxScore: number }) {
  const { t } = useTranslation()
  if (submission.status === 'submitted') return null
  return (
    <div
      className={cn(
        'grid gap-1.5 rounded-xl border p-3 text-sm',
        submission.status === 'graded' ? 'border-success/40 bg-success/5' : 'border-warning/40 bg-warning/5',
      )}
    >
      {submission.status === 'graded' && (
        <p className="font-display text-lg font-semibold tabular">
          {t('assignments.scoreOf', { score: submission.score, max: maxScore })}
        </p>
      )}
      {submission.feedback && <p className="break-words whitespace-pre-wrap">{submission.feedback}</p>}
      {submission.graded_by && (
        <p className="text-xs text-muted">
          {t('assignments.gradedBy', {
            name: submission.graded_by.full_name,
            time: formatDateTime(submission.graded_at),
          })}
        </p>
      )}
    </div>
  )
}
