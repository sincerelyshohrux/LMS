import { ChevronRight, ClipboardList } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Deadline, StateBadge } from '@/features/assignments/ui'
import type { MyAssignment } from '@/shared/api/types'
import { Badge, Card, EmptyState } from '@/shared/ui/primitives'

/** Student assignment cards. Shows the score once graded, otherwise the state. */
export function AssignmentList({ items, emptyTitle }: { items: MyAssignment[]; emptyTitle: string }) {
  const { t } = useTranslation()
  if (items.length === 0) return <EmptyState icon={<ClipboardList />} title={emptyTitle} />
  return (
    <ul className="grid gap-2">
      {items.map((a) => (
        <li key={a.id}>
          <Link
            to={`/cabinet/assignments/${a.id}?g=${a.group_id}`}
            className="block rounded-2xl focus-visible:ring-4 focus-visible:ring-primary/30 focus-visible:outline-none"
          >
            <Card className="flex items-center gap-3 p-4 transition-colors hover:border-primary/40">
              <div className="min-w-0 flex-1">
                <p className="font-medium">{a.title}</p>
                <div className="mt-1 flex flex-wrap gap-x-3 gap-y-1 text-xs text-muted">
                  <Deadline deadline={a.deadline} />
                  <span>{a.group_name}</span>
                </div>
              </div>
              {a.state === 'graded' ? (
                <Badge tone="success">{t('assignments.scoreOf', { score: a.score, max: a.max_score })}</Badge>
              ) : (
                <StateBadge state={a.state} />
              )}
              <ChevronRight className="size-4 shrink-0 text-muted" aria-hidden />
            </Card>
          </Link>
        </li>
      ))}
    </ul>
  )
}
