import { ArrowLeft, ChevronRight, Pencil, Trash2, UsersRound } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router'
import { toast } from 'sonner'

import { MaterialList } from '@/features/media/MaterialList'
import { useAssignment, useAssignmentSubmissions, useDeleteAssignment } from '@/shared/api/assignments'
import { useAuth } from '@/shared/auth/AuthProvider'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { Markdown } from '@/shared/components/Markdown'
import { AnimatedPage } from '@/shared/components/motion'
import { errorMessage } from '@/shared/i18n'
import { formatDateTime } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/dialog'
import { Avatar, Badge, Card } from '@/shared/ui/primitives'

import { MemberStatusBadge } from '@/features/groups/ui'

import { AssignmentFormDialog } from './AssignmentFormDialog'
import { ReviewDialog } from './ReviewDialog'
import { Deadline, StateBadge } from './ui'

export function AssignmentPage() {
  const { t } = useTranslation()
  const { assignmentId = '' } = useParams()
  const { can } = useAuth()
  const navigate = useNavigate()
  const assignment = useAssignment(assignmentId)
  const rows = useAssignmentSubmissions(assignmentId)
  const remove = useDeleteAssignment()
  const [params, setParams] = useSearchParams()
  const [editOpen, setEditOpen] = useState(false)
  const [confirmDelete, setConfirmDelete] = useState(false)
  const studentId = params.get('student')
  const list = rows.data ?? []
  const reviewing = list.find((r) => r.student.id === studentId)?.student ?? null

  async function doDelete() {
    if (!assignment.data) return
    try {
      await remove.mutateAsync(assignment.data.id)
      toast.success(t('assignments.deleted'))
      void navigate(`/groups/${assignment.data.group_id}?tab=assignments`, { replace: true })
    } catch (error) {
      toast.error(errorMessage(error))
      setConfirmDelete(false)
    }
  }

  return (
    <AnimatedPage>
      <DataState query={assignment} isEmpty={false} skeleton={<RowsSkeleton rows={5} className="h-14" />}>
        {assignment.data && (
          <>
            <Link
              to={`/groups/${assignment.data.group_id}?tab=assignments`}
              className="mb-3 inline-flex items-center gap-1.5 text-sm text-muted hover:text-text"
            >
              <ArrowLeft className="size-4" /> {assignment.data.group_name}
            </Link>
            <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
              <div className="min-w-0">
                <h1 className="font-display text-[26px] leading-tight font-semibold sm:text-[32px]">
                  {assignment.data.title}
                </h1>
                <div className="mt-2 flex flex-wrap items-center gap-x-4 gap-y-1.5 text-xs text-muted">
                  <Deadline deadline={assignment.data.deadline} />
                  <Badge>{t(`assignments.types.${assignment.data.submission_type}`)}</Badge>
                  <Badge tone="primary">{t('assignments.points', { count: assignment.data.max_score })}</Badge>
                  {assignment.data.allow_late && <span>{t('assignments.lateAllowed')}</span>}
                  {assignment.data.lesson && <span>{assignment.data.lesson.title}</span>}
                </div>
              </div>
              {can('assignment.manage') && (
                <div className="flex gap-2">
                  <Button variant="secondary" size="sm" onClick={() => setEditOpen(true)}>
                    <Pencil /> {t('common.edit')}
                  </Button>
                  <Button variant="danger" size="sm" onClick={() => setConfirmDelete(true)}>
                    <Trash2 /> {t('common.delete')}
                  </Button>
                </div>
              )}
            </div>

            <div className="grid gap-4 lg:grid-cols-[minmax(0,1fr)_minmax(0,1.2fr)]">
              <Card className="grid h-fit gap-4 p-4 sm:p-5">
                {assignment.data.description.trim() ? (
                  <Markdown>{assignment.data.description}</Markdown>
                ) : (
                  <p className="text-sm text-muted">{t('lessons.emptyPreview')}</p>
                )}
                {assignment.data.attachments.length > 0 && <MaterialList materials={assignment.data.attachments} />}
              </Card>

              <Card className="p-4 sm:p-5">
                <h2 className="mb-3 font-display text-lg font-semibold">{t('assignments.students')}</h2>
                <DataState
                  query={rows}
                  isEmpty={list.length === 0}
                  emptyIcon={<UsersRound />}
                  emptyTitle={t('assignments.noStudents')}
                  skeleton={<RowsSkeleton rows={4} />}
                >
                  <ul className="divide-y divide-border/60">
                    {list.map((r) => (
                      <li key={r.student.id}>
                        <button
                          type="button"
                          className="flex w-full items-center gap-3 rounded-lg px-1 py-3 text-left hover:bg-surface-2/50 focus-visible:ring-4 focus-visible:ring-primary/30 focus-visible:outline-none"
                          onClick={() => setParams({ student: r.student.id }, { replace: true })}
                        >
                          <Avatar name={r.student.full_name} className="size-9" />
                          <div className="min-w-0 flex-1">
                            <p className="truncate font-medium">{r.student.full_name}</p>
                            <p className="text-xs text-muted tabular">
                              {r.latest
                                ? `${t('assignments.versions', { count: r.versions })} · ${formatDateTime(r.latest.submitted_at)}`
                                : '—'}
                            </p>
                          </div>
                          {r.membership_status !== 'active' && <MemberStatusBadge status={r.membership_status} />}
                          {r.latest?.is_late && <Badge tone="danger">{t('assignments.late')}</Badge>}
                          {r.state === 'graded' && r.latest ? (
                            <Badge tone="success">
                              {t('assignments.scoreOf', { score: r.latest.score, max: assignment.data?.max_score })}
                            </Badge>
                          ) : (
                            <StateBadge state={r.state} />
                          )}
                          <ChevronRight className="size-4 shrink-0 text-muted" aria-hidden />
                        </button>
                      </li>
                    ))}
                  </ul>
                </DataState>
              </Card>
            </div>

            <ReviewDialog
              assignment={assignment.data}
              student={reviewing}
              onClose={() => setParams({}, { replace: true })}
            />
            <AssignmentFormDialog
              open={editOpen}
              groupId={assignment.data.group_id}
              assignment={assignment.data}
              onClose={() => setEditOpen(false)}
            />
            <ConfirmDialog
              open={confirmDelete}
              onOpenChange={setConfirmDelete}
              title={t('assignments.deleteTitle')}
              description={t('assignments.confirmDelete', { name: assignment.data.title })}
              confirmLabel={t('common.delete')}
              danger
              loading={remove.isPending}
              onConfirm={() => void doDelete()}
            />
          </>
        )}
      </DataState>
    </AnimatedPage>
  )
}
