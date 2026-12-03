import { useQueryClient } from '@tanstack/react-query'
import { ArrowLeft, CheckCircle2, ChevronRight, Eye, Play, Send, Timer } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams, useSearchParams } from 'react-router'
import { toast } from 'sonner'

import { formatClock, useServerNow } from '@/features/quizzes/clock'
import { MyQuizStateBadge, QuestionView, QuizWindow } from '@/features/quizzes/ui'
import { api, ApiError } from '@/shared/api/client'
import { useMyAttempt, useMyQuiz, useSaveAnswers, useStartAttempt, useSubmitAttempt } from '@/shared/api/quizzes'
import type { MyQuizDetail, QuizAnswer, QuizAttempt } from '@/shared/api/types'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { Markdown } from '@/shared/components/Markdown'
import { errorMessage } from '@/shared/i18n'
import { cn, formatDateTime } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/dialog'
import { Badge, Card } from '@/shared/ui/primitives'

import { CabinetShell } from './CabinetShell'

export function StudentQuizPage() {
  const { t } = useTranslation()
  const { quizId = '' } = useParams()
  const [params, setParams] = useSearchParams()
  const quiz = useMyQuiz(quizId)
  const attemptId = params.get('attempt')
  const back = attemptId
    ? `/cabinet/quizzes/${quizId}`
    : quiz.data
      ? `/cabinet/groups/${quiz.data.group_id}?tab=quizzes`
      : '/cabinet'

  return (
    <CabinetShell>
      <Link to={back} className="inline-flex w-fit items-center gap-1.5 text-sm text-muted hover:text-text">
        <ArrowLeft className="size-4" /> {attemptId && quiz.data ? quiz.data.title : t('quizzes.back')}
      </Link>
      <DataState query={quiz} isEmpty={false} skeleton={<RowsSkeleton rows={5} className="h-12" />}>
        {quiz.data &&
          (attemptId ? (
            <AttemptView quiz={quiz.data} attemptId={attemptId} />
          ) : (
            <QuizInfo quiz={quiz.data} onOpen={(id) => setParams({ attempt: id })} />
          ))}
      </DataState>
    </CabinetShell>
  )
}

function QuizInfo({ quiz, onOpen }: { quiz: MyQuizDetail; onOpen: (attemptId: string) => void }) {
  const { t } = useTranslation()
  const start = useStartAttempt(quiz.id)

  async function begin() {
    if (quiz.open_attempt_id) return onOpen(quiz.open_attempt_id)
    try {
      const attempt = await start.mutateAsync()
      onOpen(attempt.id)
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }

  return (
    <>
      <header className="grid gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <MyQuizStateBadge state={quiz.state} />
          <Badge tone="primary">{t('quizzes.points', { count: quiz.max_score })}</Badge>
        </div>
        <h1 className="font-display text-[26px] leading-tight font-semibold">{quiz.title}</h1>
        <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
          <QuizWindow opensAt={quiz.opens_at} closesAt={quiz.closes_at} />
          <span>{t('quizzes.questionsCount', { count: quiz.questions_count })}</span>
          <span>
            {quiz.time_limit_minutes ? t('quizzes.minutes', { count: quiz.time_limit_minutes }) : t('quizzes.noLimit')}
          </span>
          <span className="tabular">
            {t('quizzes.attemptsUsed', { used: quiz.attempts_used, max: quiz.max_attempts })}
          </span>
        </div>
      </header>

      <Card className="grid gap-4 p-5">
        {quiz.description.trim() && <Markdown>{quiz.description}</Markdown>}
        {quiz.best_score !== null && (
          <p className="font-display text-lg font-semibold tabular">
            {t('quizzes.best')}: {t('quizzes.score', { score: quiz.best_score, max: quiz.max_score })}
          </p>
        )}
        {(quiz.open_attempt_id || quiz.can_start) && (
          <Button className="w-fit" loading={start.isPending} onClick={() => void begin()}>
            <Play />
            {quiz.open_attempt_id ? t('quizzes.resume') : quiz.attempts_used ? t('quizzes.again') : t('quizzes.start')}
          </Button>
        )}
      </Card>

      {quiz.attempts.length > 0 && (
        <section aria-labelledby="my-attempts" className="grid gap-2">
          <h2 id="my-attempts" className="text-[13px] font-semibold text-muted">
            {t('quizzes.myAttempts')}
          </h2>
          <ul className="grid gap-2">
            {quiz.attempts.map((a) => (
              <li key={a.id}>
                <button
                  type="button"
                  onClick={() => onOpen(a.id)}
                  className="block w-full rounded-2xl text-left focus-visible:ring-4 focus-visible:ring-primary/30 focus-visible:outline-none"
                >
                  <Card className="flex items-center gap-3 p-4 transition-colors hover:border-primary/40">
                    <div className="min-w-0 flex-1">
                      <p className="font-medium">{t('quizzes.attemptN', { n: a.attempt_no })}</p>
                      <p className="text-xs text-muted tabular">{formatDateTime(a.submitted_at ?? a.started_at)}</p>
                    </div>
                    {a.score !== null ? (
                      <Badge tone="success">{t('quizzes.score', { score: a.score, max: a.max_score })}</Badge>
                    ) : (
                      <Badge tone="warning">{t('quizzes.states.in_progress')}</Badge>
                    )}
                    <ChevronRight className="size-4 shrink-0 text-muted" aria-hidden />
                  </Card>
                </button>
              </li>
            ))}
          </ul>
        </section>
      )}
    </>
  )
}

function AttemptView({ quiz, attemptId }: { quiz: MyQuizDetail; attemptId: string }) {
  const attempt = useMyAttempt(attemptId)
  return (
    <DataState query={attempt} isEmpty={false} skeleton={<RowsSkeleton rows={4} className="h-28" />}>
      {attempt.data &&
        (attempt.data.submitted_at ? (
          <AttemptResult quiz={quiz} attempt={attempt.data} />
        ) : (
          <TakeQuiz key={attempt.data.id} quiz={quiz} attempt={attempt.data} />
        ))}
    </DataState>
  )
}

type Answers = Record<string, QuizAnswer | null>
type SaveState = 'idle' | 'saving' | 'saved' | 'error'

function TakeQuiz({ quiz, attempt }: { quiz: MyQuizDetail; attempt: QuizAttempt }) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const save = useSaveAnswers(attempt.id)
  const submit = useSubmitAttempt(attempt.id)
  const [answers, setAnswers] = useState<Answers>(attempt.answers)
  const [saveState, setSaveState] = useState<SaveState>('idle')
  const [confirm, setConfirm] = useState(false)
  const latest = useRef<Answers>(attempt.answers)
  const timer = useRef<number | null>(null)
  const submitted = useRef(false)
  // Server clock minus local clock, so a wrong device clock does not change the countdown.
  const [offset] = useState(() => new Date(attempt.server_time).getTime() - Date.now())
  const now = useServerNow(offset)
  const remaining = new Date(attempt.expires_at).getTime() - now
  const unanswered = attempt.questions.filter((q) => answers[q.id] == null).length

  const reload = () => void qc.invalidateQueries({ queryKey: ['my-attempt', attempt.id] })

  async function flush() {
    timer.current = null
    setSaveState('saving')
    try {
      await save.mutateAsync(latest.current)
      setSaveState('saved')
    } catch (error) {
      if (error instanceof ApiError && (error.code === 'ATTEMPT_EXPIRED' || error.code === 'ATTEMPT_SUBMITTED')) {
        reload()
      } else setSaveState('error')
    }
  }

  function change(questionId: string, value: QuizAnswer | null) {
    const next = { ...latest.current, [questionId]: value }
    latest.current = next
    setAnswers(next)
    if (timer.current !== null) window.clearTimeout(timer.current)
    timer.current = window.setTimeout(() => void flush(), 700)
  }

  async function finish(auto: boolean) {
    if (submitted.current) return
    submitted.current = true
    if (timer.current !== null) window.clearTimeout(timer.current)
    timer.current = null
    try {
      await submit.mutateAsync(latest.current)
      toast.success(auto ? t('quizzes.autoSubmitted') : t('quizzes.submittedToast'))
    } catch (error) {
      if (error instanceof ApiError && (error.code === 'ATTEMPT_EXPIRED' || error.code === 'ATTEMPT_SUBMITTED')) {
        reload()
      } else {
        submitted.current = false
        toast.error(errorMessage(error))
      }
    }
    setConfirm(false)
  }

  // Time is up: hand in what is on screen (the API accepts it within a short grace period).
  useEffect(() => {
    if (remaining <= 0 && !submitted.current) void finish(true)
  })

  // Leaving the page with an unsaved change: send it without waiting.
  useEffect(
    () => () => {
      if (timer.current !== null && !submitted.current) {
        window.clearTimeout(timer.current)
        void api.put(`/me/quiz-attempts/${attempt.id}/answers`, { answers: latest.current }).catch(() => undefined)
      }
    },
    [attempt.id],
  )

  const short = remaining < 24 * 3600_000
  return (
    <>
      <div className="sticky top-2 z-10 flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-border/70 bg-surface/90 px-4 py-3 backdrop-blur">
        <div className="min-w-0">
          <p className="truncate font-medium">{quiz.title}</p>
          <p className="text-xs text-muted" aria-live="polite">
            {saveState === 'saving'
              ? t('quizzes.saving')
              : saveState === 'saved'
                ? t('quizzes.savedAuto')
                : saveState === 'error'
                  ? t('quizzes.saveFailed')
                  : t('quizzes.attemptN', { n: attempt.attempt_no })}
          </p>
        </div>
        <div className="flex items-center gap-3">
          <span
            className={cn(
              'inline-flex items-center gap-1.5 font-display text-lg font-semibold tabular',
              remaining < 60_000 && 'text-danger',
            )}
            role="timer"
            aria-label={t('quizzes.timeLeft')}
          >
            <Timer className="size-4" aria-hidden />
            {remaining <= 0 ? t('quizzes.timeUp') : short ? formatClock(remaining) : formatDateTime(attempt.expires_at)}
          </span>
          <Button size="sm" loading={submit.isPending} onClick={() => setConfirm(true)}>
            <Send /> {t('quizzes.submit')}
          </Button>
        </div>
      </div>

      <div className="grid gap-3">
        {attempt.questions.map((q, i) => (
          <QuestionView
            key={q.id}
            question={q}
            index={i}
            value={answers[q.id] ?? undefined}
            onChange={(v) => change(q.id, v)}
          />
        ))}
      </div>
      <Button className="w-fit" loading={submit.isPending} onClick={() => setConfirm(true)}>
        <Send /> {t('quizzes.submit')}
      </Button>

      <ConfirmDialog
        open={confirm}
        onOpenChange={setConfirm}
        title={t('quizzes.submitTitle')}
        description={unanswered ? t('quizzes.submitText', { count: unanswered }) : t('quizzes.submitTextAll')}
        confirmLabel={t('quizzes.submit')}
        loading={submit.isPending}
        onConfirm={() => void finish(false)}
      />
    </>
  )
}

function AttemptResult({ quiz, attempt }: { quiz: MyQuizDetail; attempt: QuizAttempt }) {
  const { t } = useTranslation()
  const results = new Map((attempt.results ?? []).map((r) => [r.question_id, r]))
  return (
    <>
      <Card glass className="grid gap-1 p-5">
        <p className="text-sm text-muted">
          {t('quizzes.result')} · {t('quizzes.attemptN', { n: attempt.attempt_no })}
        </p>
        <p className="inline-flex items-center gap-2 font-display text-[28px] font-semibold tabular">
          <CheckCircle2 className="size-6 text-primary" aria-hidden />
          {t('quizzes.score', { score: attempt.score, max: attempt.max_score })}
        </p>
        {attempt.submitted_at && <p className="text-xs text-muted tabular">{formatDateTime(attempt.submitted_at)}</p>}
      </Card>
      {attempt.results ? (
        <div className="grid gap-3">
          {attempt.questions.map((q, i) => (
            <QuestionView key={q.id} question={q} index={i} value={attempt.answers[q.id]} result={results.get(q.id)} />
          ))}
        </div>
      ) : (
        <p className="flex items-start gap-2 rounded-xl border border-border/70 bg-surface-2/40 px-3 py-2.5 text-sm text-muted">
          <Eye className="mt-0.5 size-4 shrink-0" aria-hidden />
          {quiz.reveal === 'never' ? t('quizzes.hiddenNever') : t('quizzes.hiddenAfterClose')}
        </p>
      )}
    </>
  )
}
