import { ClipboardList, Paperclip, Plus } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import { useGroupAssignments } from '@/shared/api/assignments'
import type { Group } from '@/shared/api/types'
import { useAuth } from '@/shared/auth/AuthProvider'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { Button } from '@/shared/ui/button'
import { Badge, Card } from '@/shared/ui/primitives'

import { AssignmentFormDialog } from './AssignmentFormDialog'
import { Deadline } from './ui'

export function GroupAssignmentsTab({ group }: { group: Group }) {
  const { t } = useTranslation()
  const { can } = useAuth()
  const navigate = useNavigate()
  const assignments = useGroupAssignments(group.id)
  const [formOpen, setFormOpen] = useState(false)
  const canManage = can('assignment.manage') && (group.status === 'planned' || group.status === 'active')
  const list = assignments.data ?? []

  return (
    <Card className="p-4 sm:p-5">
      {canManage && (
        <div className="mb-4 flex justify-end">
          <Button size="sm" onClick={() => setFormOpen(true)}>
            <Plus /> {t('assignments.add')}
          </Button>
        </div>
      )}
      <DataState
        query={assignments}
        isEmpty={list.length === 0}
        emptyIcon={<ClipboardList />}
        emptyTitle={t('assignments.empty')}
        skeleton={<RowsSkeleton rows={3} className="h-20" />}
      >
        <ul className="grid gap-2">
          {list.map((a) => (
            <li key={a.id}>
              <Link
                to={`/assignments/${a.id}`}
                className="block rounded-xl focus-visible:ring-4 focus-visible:ring-primary/30 focus-visible:outline-none"
              >
                <div className="grid gap-2 rounded-xl border border-border/70 bg-surface-2/30 px-4 py-3 transition-colors hover:border-primary/40">
                  <div className="flex flex-wrap items-start justify-between gap-2">
                    <p className="min-w-0 font-medium">{a.title}</p>
                    <div className="flex flex-wrap gap-1.5">
                      <Badge>{t(`assignments.types.${a.submission_type}`)}</Badge>
                      <Badge tone="primary">{t('assignments.points', { count: a.max_score })}</Badge>
                      {a.submitted_count > 0 && <Badge tone="accent">{a.submitted_count}</Badge>}
                    </div>
                  </div>
                  <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
                    <Deadline deadline={a.deadline} />
                    <span className="tabular">
                      {t('assignments.counters', {
                        submitted: a.submitted_count,
                        graded: a.graded_count,
                        total: a.students_total,
                      })}
                    </span>
                    {a.lesson && <span>{a.lesson.title}</span>}
                    {a.attachments.length > 0 && (
                      <span className="inline-flex items-center gap-1">
                        <Paperclip className="size-3.5" aria-hidden /> {a.attachments.length}
                      </span>
                    )}
                  </div>
                </div>
              </Link>
            </li>
          ))}
        </ul>
      </DataState>
      <AssignmentFormDialog
        open={formOpen}
        groupId={group.id}
        assignment={null}
        onClose={() => setFormOpen(false)}
        onSaved={(a) => void navigate(`/assignments/${a.id}`)}
      />
    </Card>
  )
}
