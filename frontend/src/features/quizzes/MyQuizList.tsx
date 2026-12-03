import { ChevronRight, ListChecks } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import type { MyQuiz } from '@/shared/api/types'
import { Badge, Card, EmptyState } from '@/shared/ui/primitives'

import { MyQuizStateBadge, QuizWindow } from './ui'

/** Student quiz cards: best score once taken, otherwise the state. */
export function MyQuizList({ items, emptyTitle }: { items: MyQuiz[]; emptyTitle: string }) {
  const { t } = useTranslation()
  if (items.length === 0) return <EmptyState icon={<ListChecks />} title={emptyTitle} />
  return (
    <ul className="grid gap-2">
      {items.map((q) => (
        <li key={q.id}>
          <Link
            to={`/cabinet/quizzes/${q.id}`}
            className="block rounded-2xl focus-visible:ring-4 focus-visible:ring-primary/30 focus-visible:outline-none"
          >
            <Card className="flex items-center gap-3 p-4 transition-colors hover:border-primary/40">
              <div className="min-w-0 flex-1">
                <p className="font-medium">{q.title}</p>
                <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted">
                  <QuizWindow opensAt={q.opens_at} closesAt={q.closes_at} />
                  <span>{t('quizzes.questionsCount', { count: q.questions_count })}</span>
                  {q.time_limit_minutes && <span>{t('quizzes.minutes', { count: q.time_limit_minutes })}</span>}
                </div>
              </div>
              {q.best_score !== null && q.state !== 'in_progress' ? (
                <Badge tone="success">{t('quizzes.score', { score: q.best_score, max: q.max_score })}</Badge>
              ) : (
                <MyQuizStateBadge state={q.state} />
              )}
              <ChevronRight className="size-4 shrink-0 text-muted" aria-hidden />
            </Card>
          </Link>
        </li>
      ))}
    </ul>
  )
}
