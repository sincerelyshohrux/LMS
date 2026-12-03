import { ArrowLeft, ChevronRight, Lock, Pencil, Send, Trash2, Undo2, UsersRound } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { toast } from 'sonner'

import { MemberStatusBadge } from '@/features/groups/ui'
import { useDeleteQuiz, usePublishQuiz, useQuiz, useQuizResults, useStaffAttempt } from '@/shared/api/quizzes'
import type { QuizDetail } from '@/shared/api/types'
import { useAuth } from '@/shared/auth/AuthProvider'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { Markdown } from '@/shared/components/Markdown'
import { AnimatedPage } from '@/shared/components/motion'
import { errorMessage } from '@/shared/i18n'
import { formatDateTime } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog, Dialog } from '@/shared/ui/dialog'
import { Avatar, Badge, Card, Tabs, TabsContent, TabsList, TabsTrigger } from '@/shared/ui/primitives'

import { QuestionEditor } from './QuestionEditor'
import { QuizFormDialog } from './QuizFormDialog'
import { QuestionView, QuizStatusBadge, QuizWindow } from './ui'

export function QuizPage() {
  const { t } = useTranslation()
  const { quizId = '' } = useParams()
  const { can } = useAuth()
  const navigate = useNavigate()
  const quiz = useQuiz(quizId)
  const publish = usePublishQuiz(quizId)
  const remove = useDeleteQuiz(quizId)
  const [params, setParams] = useSearchParams()
  const [editOpen, setEditOpen] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const tab = params.get('tab') === 'results' ? 'results' : 'questions'
  const canManage = can('quiz.manage')

  async function togglePublish(q: QuizDetail) {
    const next = q.status === 'draft'
    try {
      await publish.mutateAsync(next)
      toast.success(next ? t('quizzes.published') : t('quizzes.unpublished'))
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }

  async function doDelete(q: QuizDetail) {
    try {
      await remove.mutateAsync()
      toast.success(t('quizzes.deleted'))
      void navigate(`/groups/${q.group_id}?tab=quizzes`, { replace: true })
    } catch (error) {
      toast.error(errorMessage(error))
      setConfirmDelete(false)
    }
  }

  return (
    <AnimatedPage>
      <DataState query={quiz} isEmpty={false} skeleton={<RowsSkeleton rows={5} className="h-14" />}>
        {quiz.data && (
          <>
            <Link
              to={`/groups/${quiz.data.group_id}?tab=quizzes`}
              className="mb-3 inline-flex items-center gap-1.5 text-sm text-muted hover:text-text"
            >
              <ArrowLeft className="size-4" /> {quiz.data.group_name}
            </Link>
            <div className="mb-5 flex flex-col gap-3 lg:flex-row lg:items-end lg:justify-between">
              <div className="min-w-0">
                <h1 className="font-display text-[26px] leading-tight font-semibold sm:text-[32px]">
                  {quiz.data.title}
                </h1>
                <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-muted">
                  <QuizStatusBadge status={quiz.data.status} />
                  <QuizWindow opensAt={quiz.data.opens_at} closesAt={quiz.data.closes_at} />
                  <Badge tone="primary">{t('quizzes.points', { count: quiz.data.max_score })}</Badge>
                  <span>
                    {quiz.data.time_limit_minutes
                      ? t('quizzes.minutes', { count: quiz.data.time_limit_minutes })
                      : t('quizzes.noLimit')}
                  </span>
                  <span>{t('quizzes.attemptsCount', { count: quiz.data.max_attempts })}</span>
                  <span>{t(`quizzes.reveals.${quiz.data.reveal}`)}</span>
                </div>
              </div>
              {canManage && (
                <div className="flex flex-wrap gap-2">
                  <Button variant="secondary" size="sm" onClick={() => setEditOpen(true)}>
                    <Pencil /> {t('common.edit')}
                  </Button>
                  <Button
                    variant={quiz.data.status === 'draft' ? 'primary' : 'secondary'}
                    size="sm"
                    loading={publish.isPending}
                    onClick={() => quiz.data && void togglePublish(quiz.data)}
                  >
                    {quiz.data.status === 'draft' ? <Send /> : <Undo2 />}
                    {quiz.data.status === 'draft' ? t('quizzes.publish') : t('quizzes.unpublish')}
                  </Button>
                  <Button variant="danger" size="sm" onClick={() => setConfirmDelete(true)}>
                    <Trash2 /> {t('common.delete')}
                  </Button>
                </div>
              )}
            </div>

            {quiz.data.description.trim() && (
              <Card className="mb-4 p-4 sm:p-5">
                <Markdown>{quiz.data.description}</Markdown>
              </Card>
            )}

            <Tabs value={tab} onValueChange={(v) => setParams({ tab: v }, { replace: true })} className="grid gap-4">
              <TabsList className="w-fit">
                <TabsTrigger value="questions">
                  {t('quizzes.tabQuestions')} · {quiz.data.questions_count}
                </TabsTrigger>
                <TabsTrigger value="results">{t('quizzes.tabResults')}</TabsTrigger>
              </TabsList>
              <TabsContent value="questions">
                {quiz.data.status === 'draft' && canManage ? (
                  <QuestionEditor key={quiz.data.id} quiz={quiz.data} />
                ) : (
                  <div className="grid gap-3">
                    {quiz.data.status === 'published' && canManage && (
                      <p className="flex items-start gap-2 rounded-xl border border-border/70 bg-surface-2/40 px-3 py-2.5 text-sm text-muted">
                        <Lock className="mt-0.5 size-4 shrink-0" aria-hidden /> {t('quizzes.lockedNote')}
                      </p>
                    )}
                    {quiz.data.questions.length === 0 && (
                      <p className="py-6 text-center text-sm text-muted">{t('quizzes.noQuestions')}</p>
                    )}
                    {quiz.data.questions.map((q, i) => (
                      <QuestionView key={q.id} question={q} index={i} value={undefined} preview />
                    ))}
                  </div>
                )}
              </TabsContent>
              <TabsContent value="results">
                <Results quiz={quiz.data} active={tab === 'results'} />
              </TabsContent>
            </Tabs>

            <QuizFormDialog
              open={editOpen}
              groupId={quiz.data.group_id}
              quiz={quiz.data}
              onClose={() => setEditOpen(false)}
            />
            <ConfirmDialog
              open={confirmDelete}
              onOpenChange={setConfirmDelete}
              title={t('quizzes.deleteTitle')}
              description={t('quizzes.deleteText')}
              confirmLabel={t('common.delete')}
              danger
              loading={remove.isPending}
              onConfirm={() => quiz.data && void doDelete(quiz.data)}
            />
          </>
        )}
      </DataState>
    </AnimatedPage>
  )
}

function Results({ quiz, active }: { quiz: QuizDetail; active: boolean }) {
  const { t } = useTranslation()
  const rows = useQuizResults(quiz.id, active)
  const [attemptId, setAttemptId] = useState<string | null>(null)
  const list = rows.data ?? []

  return (
    <Card className="p-4 sm:p-5">
      <DataState
        query={rows}
        isEmpty={list.length === 0}
        emptyIcon={<UsersRound />}
        emptyTitle={t('quizzes.noStudents')}
        skeleton={<RowsSkeleton rows={4} />}
      >
        <ul className="divide-y divide-border/60">
          {list.map((r) => {
            const body = (
              <>
                <Avatar name={r.student.full_name} className="size-9" />
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium">{r.student.full_name}</p>
                  <p className="text-xs text-muted tabular">
                    {t('quizzes.attemptsCount', { count: r.attempts })}
                    {r.last_submitted_at && ` · ${formatDateTime(r.last_submitted_at)}`}
                  </p>
                </div>
                {r.membership_status && r.membership_status !== 'active' && (
                  <MemberStatusBadge status={r.membership_status} />
                )}
                {r.in_progress && <Badge tone="warning">{t('quizzes.inProgress')}</Badge>}
                {r.best_score !== null ? (
                  <Badge tone="success">{t('quizzes.score', { score: r.best_score, max: quiz.max_score })}</Badge>
                ) : (
                  !r.in_progress && <Badge>{t('quizzes.notSubmitted')}</Badge>
                )}
              </>
            )
            return (
              <li key={r.student.id}>
                {r.best_attempt_id ? (
                  <button
                    type="button"
                    className="flex w-full items-center gap-3 rounded-lg px-1 py-3 text-left hover:bg-surface-2/50 focus-visible:ring-4 focus-visible:ring-primary/30 focus-visible:outline-none"
                    onClick={() => setAttemptId(r.best_attempt_id)}
                  >
                    {body}
                    <ChevronRight className="size-4 shrink-0 text-muted" aria-hidden />
                  </button>
                ) : (
                  <div className="flex items-center gap-3 px-1 py-3">{body}</div>
                )}
              </li>
            )
          })}
        </ul>
      </DataState>
      <AttemptDialog attemptId={attemptId} onClose={() => setAttemptId(null)} />
    </Card>
  )
}

function AttemptDialog({ attemptId, onClose }: { attemptId: string | null; onClose: () => void }) {
  const { t } = useTranslation()
  const attempt = useStaffAttempt(attemptId)
  const a = attempt.data
  const results = new Map((a?.results ?? []).map((r) => [r.question_id, r]))

  return (
    <Dialog
      open={attemptId !== null}
      onOpenChange={(o) => !o && onClose()}
      size="lg"
      title={a ? t('quizzes.attemptTitle', { name: a.student.full_name, n: a.attempt_no }) : t('quizzes.result')}
      description={
        a?.submitted_at
          ? `${t('quizzes.score', { score: a.score, max: a.max_score })} · ${formatDateTime(a.submitted_at)}`
          : undefined
      }
    >
      <DataState query={attempt} isEmpty={false} skeleton={<RowsSkeleton rows={3} className="h-24" />}>
        {a && (
          <div className="grid gap-3">
            {a.questions.map((q, i) => (
              <QuestionView key={q.id} question={q} index={i} value={a.answers[q.id]} result={results.get(q.id)} />
            ))}
          </div>
        )}
      </DataState>
    </Dialog>
  )
}
