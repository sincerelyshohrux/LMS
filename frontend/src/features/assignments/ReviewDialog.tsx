import { CheckCircle2, Undo2 } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { useGradeSubmission, useReturnSubmission, useStudentHistory } from '@/shared/api/assignments'
import type { Assignment, PersonBrief, Submission } from '@/shared/api/types'
import { useAuth } from '@/shared/auth/AuthProvider'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { errorMessage } from '@/shared/i18n'
import { formatDateTime } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { Dialog } from '@/shared/ui/dialog'
import {
  Badge,
  EmptyState,
  Field,
  Input,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
  Textarea,
} from '@/shared/ui/primitives'

import { Review, StateBadge, SubmissionBody } from './ui'

/** One student's work on an assignment: latest version with grade/return, older versions below. */
export function ReviewDialog({
  assignment,
  student,
  onClose,
}: {
  assignment: Assignment
  student: PersonBrief | null
  onClose: () => void
}) {
  const { t } = useTranslation()
  const { can } = useAuth()
  const history = useStudentHistory(assignment.id, student?.id ?? null)
  const versions = history.data ?? []
  const latest = versions[0]
  const canGrade = can('submission.grade') && latest && latest.status !== 'returned'

  return (
    <Dialog
      open={student !== null}
      onOpenChange={(o) => !o && onClose()}
      size="lg"
      title={student?.full_name ?? ''}
      description={assignment.title}
    >
      <DataState query={history} isEmpty={false} skeleton={<RowsSkeleton rows={4} />}>
        {!latest ? (
          <EmptyState title={t('assignments.noSubmission')} />
        ) : (
          <div className="grid gap-5">
            <section className="grid gap-3">
              <div className="flex flex-wrap items-center gap-2 text-sm">
                <Badge tone="primary">{t('assignments.version', { n: latest.version })}</Badge>
                <StateBadge state={latest.status} />
                {latest.is_late && <Badge tone="danger">{t('assignments.late')}</Badge>}
                <span className="text-xs text-muted tabular">
                  {t('assignments.submittedAt', { time: formatDateTime(latest.submitted_at) })}
                </span>
              </div>
              <SubmissionBody submission={latest} />
              <Review submission={latest} maxScore={assignment.max_score} />
            </section>

            {canGrade && (
              <GradeForm
                key={`${latest.id}-${latest.status}`}
                submission={latest}
                maxScore={assignment.max_score}
                onDone={onClose}
              />
            )}

            {versions.length > 1 && (
              <section aria-labelledby="rv-history" className="grid gap-3">
                <h3 id="rv-history" className="text-sm font-semibold text-muted">
                  {t('assignments.history')}
                </h3>
                {versions.slice(1).map((v) => (
                  <details key={v.id} className="group rounded-xl border border-border/70 p-3">
                    <summary className="flex cursor-pointer flex-wrap items-center gap-2 text-sm">
                      <Badge>{t('assignments.version', { n: v.version })}</Badge>
                      <StateBadge state={v.status} />
                      {v.is_late && <Badge tone="danger">{t('assignments.late')}</Badge>}
                      <span className="text-xs text-muted tabular">{formatDateTime(v.submitted_at)}</span>
                    </summary>
                    <div className="mt-3 grid gap-3">
                      <SubmissionBody submission={v} />
                      <Review submission={v} maxScore={assignment.max_score} />
                    </div>
                  </details>
                ))}
              </section>
            )}
          </div>
        )}
      </DataState>
    </Dialog>
  )
}

function GradeForm({
  submission: latest,
  maxScore,
  onDone,
}: {
  submission: Submission
  maxScore: number
  onDone: () => void
}) {
  const { t } = useTranslation()
  const grade = useGradeSubmission()
  const giveBack = useReturnSubmission()
  const [score, setScore] = useState(latest.score != null ? String(latest.score) : '')
  const [feedback, setFeedback] = useState(latest.status === 'graded' ? (latest.feedback ?? '') : '')
  const [returnNote, setReturnNote] = useState('')
  const [scoreError, setScoreError] = useState<string>()
  const assignment = { max_score: maxScore }

  async function doGrade() {
    const value = Number(score)
    if (!/^\d+$/.test(score) || value > maxScore) {
      setScoreError(t('errors.SCORE_TOO_HIGH'))
      return
    }
    try {
      await grade.mutateAsync({ id: latest.id, score: value, feedback: feedback.trim() })
      toast.success(t('assignments.graded'))
      onDone()
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }

  async function doReturn() {
    if (!returnNote.trim()) return
    try {
      await giveBack.mutateAsync({ id: latest.id, feedback: returnNote.trim() })
      toast.success(t('assignments.returned'))
      onDone()
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }

  return (
    <Tabs defaultValue="grade" className="grid gap-3 rounded-xl border border-border p-4">
      <TabsList className="w-fit">
        <TabsTrigger value="grade">
          {latest.status === 'graded' ? t('assignments.regrade') : t('assignments.grade')}
        </TabsTrigger>
        {latest.status === 'submitted' && <TabsTrigger value="return">{t('assignments.returnForRework')}</TabsTrigger>}
      </TabsList>
      <TabsContent value="grade" className="grid gap-3">
        <Field label={`${t('assignments.score')} (0–${assignment.max_score})`} htmlFor="rv-score" error={scoreError}>
          <Input
            id="rv-score"
            inputMode="numeric"
            className="w-32"
            value={score}
            aria-invalid={Boolean(scoreError)}
            onChange={(e) => {
              setScore(e.target.value)
              setScoreError(undefined)
            }}
          />
        </Field>
        <Field label={t('assignments.feedbackOptional')} htmlFor="rv-feedback">
          <Textarea
            id="rv-feedback"
            value={feedback}
            maxLength={10_000}
            onChange={(e) => setFeedback(e.target.value)}
          />
        </Field>
        <div>
          <Button disabled={!score} loading={grade.isPending} onClick={() => void doGrade()}>
            <CheckCircle2 /> {latest.status === 'graded' ? t('assignments.regrade') : t('assignments.grade')}
          </Button>
        </div>
      </TabsContent>
      <TabsContent value="return" className="grid gap-3">
        <Field label={t('assignments.feedback')} htmlFor="rv-return" hint={t('assignments.feedbackRequired')}>
          <Textarea
            id="rv-return"
            value={returnNote}
            maxLength={10_000}
            onChange={(e) => setReturnNote(e.target.value)}
          />
        </Field>
        <div>
          <Button
            variant="secondary"
            disabled={!returnNote.trim()}
            loading={giveBack.isPending}
            onClick={() => void doReturn()}
          >
            <Undo2 /> {t('assignments.returnForRework')}
          </Button>
        </div>
      </TabsContent>
    </Tabs>
  )
}
