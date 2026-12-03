import { ListChecks, Plus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import { useGroupQuizzes } from '@/shared/api/quizzes'
import type { Group } from '@/shared/api/types'
import { useAuth } from '@/shared/auth/AuthProvider'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { Button } from '@/shared/ui/button'
import { Badge, Card } from '@/shared/ui/primitives'

import { QuizFormDialog } from './QuizFormDialog'
import { QuizStatusBadge, QuizWindow } from './ui'

export function GroupQuizzesTab({ group }: { group: Group }) {
  const { t } = useTranslation()
  const { can } = useAuth()
  const navigate = useNavigate()
  const quizzes = useGroupQuizzes(group.id)
  const [formOpen, setFormOpen] = useState(false)
  const canManage = can('quiz.manage') && (group.status === 'planned' || group.status === 'active')
  const list = quizzes.data ?? []

  return (
    <Card className="p-4 sm:p-5">
      {canManage && (
        <div className="mb-4 flex justify-end">
          <Button size="sm" onClick={() => setFormOpen(true)}>
            <Plus /> {t('quizzes.add')}
          </Button>
        </div>
      )}
      <DataState
        query={quizzes}
        isEmpty={list.length === 0}
        emptyIcon={<ListChecks />}
        emptyTitle={t('quizzes.empty')}
        skeleton={<RowsSkeleton rows={3} className="h-20" />}
      >
        <ul className="grid gap-2">
          {list.map((q) => (
            <li key={q.id}>
              <Link
                to={`/quizzes/${q.id}`}
                className="block rounded-xl focus-visible:ring-4 focus-visible:ring-primary/30 focus-visible:outline-none"
              >
                <div className="grid gap-2 rounded-xl border border-border/70 bg-surface-2/30 px-4 py-3 transition-colors hover:border-primary/40">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <p className="min-w-0 font-medium">{q.title}</p>
                    <div className="flex flex-wrap gap-1.5">
                      <QuizStatusBadge status={q.status} />
                      <Badge tone="primary">{t('quizzes.points', { count: q.max_score })}</Badge>
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
                    <QuizWindow opensAt={q.opens_at} closesAt={q.closes_at} />
                    <span>{t('quizzes.questionsCount', { count: q.questions_count })}</span>
                    <span>
                      {q.time_limit_minutes
                        ? t('quizzes.minutes', { count: q.time_limit_minutes })
                        : t('quizzes.noLimit')}
                    </span>
                    {q.status === 'published' && (
                      <span className="tabular">
                        {t('quizzes.done', { done: q.students_done, total: q.students_total })}
                      </span>
                    )}
                  </div>
                </div>
              </Link>
            </li>
          ))}
        </ul>
      </DataState>
      <QuizFormDialog
        open={formOpen}
        groupId={group.id}
        quiz={null}
        onClose={() => setFormOpen(false)}
        onSaved={(q) => void navigate(`/quizzes/${q.id}`)}
      />
    </Card>
  )
}
