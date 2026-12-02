import { ChevronRight, ClipboardCheck } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { usePendingSubmissions } from '@/shared/api/assignments'
import { DataState } from '@/shared/components/DataState'
import { AnimatedPage } from '@/shared/components/motion'
import { PageHeader } from '@/shared/components/PageHeader'
import { PAGE_SIZE, Pagination } from '@/shared/components/Pagination'
import { formatRelative } from '@/shared/lib/utils'
import { Avatar, Badge, Card } from '@/shared/ui/primitives'

/** Teacher queue: latest versions waiting for a grade, oldest first. */
export function ReviewsPage() {
  const { t } = useTranslation()
  const [offset, setOffset] = useState(0)
  const pending = usePendingSubmissions(offset, PAGE_SIZE)
  const items = pending.data?.items ?? []

  return (
    <AnimatedPage>
      <PageHeader title={t('assignments.reviewsTitle')} subtitle={t('assignments.reviewsSubtitle')} />
      <DataState
        query={pending}
        isEmpty={items.length === 0}
        emptyIcon={<ClipboardCheck />}
        emptyTitle={t('assignments.reviewsEmpty')}
      >
        <Card className="p-2 sm:p-3">
          <ul className="divide-y divide-border/60">
            {items.map(({ submission: s, assignment, group }) => (
              <li key={s.id}>
                <Link
                  to={`/assignments/${assignment.id}?student=${s.student.id}`}
                  className="flex items-center gap-3 rounded-lg px-2 py-3 hover:bg-surface-2/50 focus-visible:ring-4 focus-visible:ring-primary/30 focus-visible:outline-none"
                >
                  <Avatar name={s.student.full_name} className="size-9" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate font-medium">{s.student.full_name}</p>
                    <p className="truncate text-xs text-muted">
                      {group.title} · {assignment.title}
                    </p>
                  </div>
                  {s.version > 1 && <Badge>{t('assignments.version', { n: s.version })}</Badge>}
                  {s.is_late && <Badge tone="danger">{t('assignments.late')}</Badge>}
                  <span className="hidden text-xs text-muted tabular sm:inline">{formatRelative(s.submitted_at)}</span>
                  <ChevronRight className="size-4 shrink-0 text-muted" aria-hidden />
                </Link>
              </li>
            ))}
          </ul>
        </Card>
        <Pagination offset={offset} total={pending.data?.total ?? 0} onChange={setOffset} />
      </DataState>
    </AnimatedPage>
  )
}
