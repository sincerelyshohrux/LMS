import {
  ArrowLeft,
  CalendarDays,
  CheckCircle2,
  Lock,
  MoreHorizontal,
  Pencil,
  Snowflake,
  Unlock,
  UserMinus,
  UserPlus,
  UsersRound,
} from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams, useSearchParams } from 'react-router'
import { toast } from 'sonner'

import {
  useAddMember,
  useGroup,
  useGroupLessons,
  useGroupProgress,
  useMembers,
  useReleaseLesson,
  useUpdateMember,
} from '@/shared/api/academics'
import { usePeople } from '@/shared/api/queries'
import { useCoinsEnabled } from '@/shared/api/rewards'
import type { Group, GroupLesson, Member } from '@/shared/api/types'
import { useAuth } from '@/shared/auth/AuthProvider'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { AnimatedPage } from '@/shared/components/motion'
import { useDebounce } from '@/shared/hooks/useDebounce'
import { errorMessage } from '@/shared/i18n'
import { formatDate, formatDateTime } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog, Dialog } from '@/shared/ui/dialog'
import { Menu, MenuItem, MenuSeparator } from '@/shared/ui/menu'
import {
  Avatar,
  Badge,
  Card,
  EmptyState,
  Input,
  Label,
  Switch,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
} from '@/shared/ui/primitives'

import { GroupAssignmentsTab } from '@/features/assignments/GroupAssignmentsTab'
import { GroupAttendanceTab } from '@/features/attendance/GroupAttendanceTab'
import { GroupCertificatesTab } from '@/features/certificates/GroupCertificatesTab'
import { GroupQuizzesTab } from '@/features/quizzes/GroupQuizzesTab'
import { GroupCoinsTab } from '@/features/rewards/GroupCoinsTab'

import { GroupFormDialog } from './GroupFormDialog'
import { formatSchedule } from './schedule'
import { GroupStatusBadge, MemberStatusBadge, ProgressBar } from './ui'

const TABS = [
  'members',
  'lessons',
  'assignments',
  'quizzes',
  'attendance',
  'progress',
  'certificates',
  'coins',
] as const
type Tab = (typeof TABS)[number]

export function GroupDetailPage() {
  const { t } = useTranslation()
  const { groupId = '' } = useParams()
  const { can } = useAuth()
  const group = useGroup(groupId)
  const [params, setParams] = useSearchParams()
  const showCoins = useCoinsEnabled() && can('coin.award')
  const wanted = params.get('tab') as Tab
  const tab: Tab = TABS.includes(wanted) && (wanted !== 'coins' || showCoins) ? wanted : 'members'
  const [editOpen, setEditOpen] = useState(false)

  return (
    <AnimatedPage>
      <Link to="/groups" className="mb-3 inline-flex items-center gap-1.5 text-sm text-muted hover:text-text">
        <ArrowLeft className="size-4" /> {t('groups.backToList')}
      </Link>
      <DataState query={group} isEmpty={false} skeleton={<RowsSkeleton rows={5} className="h-14" />}>
        {group.data && (
          <>
            <GroupHeader group={group.data} canEdit={can('group.manage')} onEdit={() => setEditOpen(true)} />
            {(group.data.status === 'finished' || group.data.status === 'archived') && (
              <p className="mb-4 flex items-center gap-2 rounded-xl border border-border bg-surface-2/50 px-3 py-2 text-sm text-muted">
                <Lock className="size-4 shrink-0" /> {t('groups.closedNote')}
              </p>
            )}
            <Tabs value={tab} onValueChange={(v) => setParams({ tab: v }, { replace: true })} className="grid gap-4">
              <TabsList className="w-fit max-w-full overflow-x-auto">
                <TabsTrigger value="members">{t('groups.tabMembers')}</TabsTrigger>
                <TabsTrigger value="lessons">{t('groups.tabLessons')}</TabsTrigger>
                <TabsTrigger value="assignments">{t('assignments.tab')}</TabsTrigger>
                <TabsTrigger value="quizzes">{t('quizzes.tab')}</TabsTrigger>
                <TabsTrigger value="attendance">{t('attendance.tab')}</TabsTrigger>
                <TabsTrigger value="progress">{t('groups.tabProgress')}</TabsTrigger>
                <TabsTrigger value="certificates">{t('certificates.tab')}</TabsTrigger>
                {showCoins && <TabsTrigger value="coins">{t('rewards.tab')}</TabsTrigger>}
              </TabsList>
              <TabsContent value="members">
                <MembersTab group={group.data} />
              </TabsContent>
              <TabsContent value="lessons">
                <LessonsTab group={group.data} />
              </TabsContent>
              <TabsContent value="assignments">
                <GroupAssignmentsTab group={group.data} />
              </TabsContent>
              <TabsContent value="quizzes">
                <GroupQuizzesTab group={group.data} />
              </TabsContent>
              <TabsContent value="attendance">
                <GroupAttendanceTab group={group.data} />
              </TabsContent>
              <TabsContent value="progress">
                <ProgressTab group={group.data} />
              </TabsContent>
              <TabsContent value="certificates">
                <GroupCertificatesTab groupId={group.data.id} />
              </TabsContent>
              {showCoins && (
                <TabsContent value="coins">
                  <GroupCoinsTab group={group.data} />
                </TabsContent>
              )}
            </Tabs>
            <GroupFormDialog open={editOpen} group={group.data} onClose={() => setEditOpen(false)} />
          </>
        )}
      </DataState>
    </AnimatedPage>
  )
}

function GroupHeader({ group, canEdit, onEdit }: { group: Group; canEdit: boolean; onEdit: () => void }) {
  const { t } = useTranslation()
  return (
    <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="font-display text-[26px] leading-tight font-semibold sm:text-[32px]">{group.name}</h1>
          <GroupStatusBadge status={group.status} />
        </div>
        <p className="mt-1 text-sm text-muted">
          {group.course.title} · {t('groups.teacher')}: {group.teacher.full_name}
        </p>
        <div className="mt-2 flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
          <span className="inline-flex items-center gap-1">
            <CalendarDays className="size-3.5" aria-hidden /> {formatSchedule(t, group.schedule)}
          </span>
          <span className="tabular">
            {formatDate(group.start_date)} — {group.end_date ? formatDate(group.end_date) : '…'}
          </span>
          <span className="inline-flex items-center gap-1 tabular">
            <UsersRound className="size-3.5" aria-hidden /> {t('groups.students', { count: group.students_count })}
          </span>
        </div>
      </div>
      {canEdit && (
        <Button variant="secondary" size="sm" onClick={onEdit}>
          <Pencil /> {t('common.edit')}
        </Button>
      )}
    </div>
  )
}

// ---------------------------------------------------------------------------
// Members
// ---------------------------------------------------------------------------

function MembersTab({ group }: { group: Group }) {
  const { t } = useTranslation()
  const { can } = useAuth()
  const [showLeft, setShowLeft] = useState(false)
  const members = useMembers(group.id, showLeft)
  const update = useUpdateMember(group.id)
  const [adding, setAdding] = useState(false)
  const [toRemove, setToRemove] = useState<Member | null>(null)
  const canManage = can('group.manage_members')
  const open = group.status === 'planned' || group.status === 'active'
  const list = members.data ?? []

  async function setStatus(m: Member, status: Member['status']) {
    try {
      await update.mutateAsync({ id: m.id, status })
      toast.success(t('groups.saved'))
      setToRemove(null)
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }

  return (
    <Card className="p-4 sm:p-5">
      <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
        <div className="flex items-center gap-2">
          <Switch id="show-left" checked={showLeft} onCheckedChange={setShowLeft} />
          <Label htmlFor="show-left" className="cursor-pointer text-sm text-muted">
            {t('groups.showLeft')}
          </Label>
        </div>
        {canManage && open && (
          <Button size="sm" onClick={() => setAdding(true)}>
            <UserPlus /> {t('groups.addMember')}
          </Button>
        )}
      </div>
      <DataState
        query={members}
        isEmpty={list.length === 0}
        emptyIcon={<UsersRound />}
        emptyTitle={t('groups.noMembers')}
        skeleton={<RowsSkeleton rows={4} />}
      >
        <ul className="divide-y divide-border/60">
          {list.map((m) => (
            <li key={m.id} className="flex items-center gap-3 py-3">
              <Avatar name={m.student.full_name} className="size-9" />
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium">{m.student.full_name}</p>
                <p className="text-xs text-muted tabular">
                  {t('groups.joined', { date: formatDateTime(m.joined_at) })}
                  {m.left_at && ` — ${formatDateTime(m.left_at)}`}
                </p>
              </div>
              <MemberStatusBadge status={m.status} />
              {canManage && m.status !== 'left' ? (
                <Menu
                  trigger={
                    <Button variant="ghost" size="icon" aria-label={`${t('common.actions')}: ${m.student.full_name}`}>
                      <MoreHorizontal />
                    </Button>
                  }
                >
                  {m.status === 'active' ? (
                    <MenuItem onSelect={() => void setStatus(m, 'frozen')}>
                      <Snowflake /> {t('groups.freeze')}
                    </MenuItem>
                  ) : (
                    <MenuItem onSelect={() => void setStatus(m, 'active')}>
                      <Unlock /> {t('groups.unfreeze')}
                    </MenuItem>
                  )}
                  <MenuSeparator />
                  <MenuItem danger onSelect={() => setToRemove(m)}>
                    <UserMinus /> {t('groups.remove')}
                  </MenuItem>
                </Menu>
              ) : (
                <span className="size-9" aria-hidden />
              )}
            </li>
          ))}
        </ul>
      </DataState>

      <AddMemberDialog
        open={adding}
        group={group}
        existing={new Set(list.filter((m) => m.status !== 'left').map((m) => m.student.id))}
        onClose={() => setAdding(false)}
      />
      <ConfirmDialog
        open={toRemove !== null}
        onOpenChange={(o) => !o && setToRemove(null)}
        title={t('groups.remove')}
        description={t('groups.confirmRemove', {
          name: toRemove?.student.full_name ?? '',
        })}
        confirmLabel={t('groups.remove')}
        danger
        loading={update.isPending}
        onConfirm={() => toRemove && void setStatus(toRemove, 'left')}
      />
    </Card>
  )
}

function AddMemberDialog({
  open,
  group,
  existing,
  onClose,
}: {
  open: boolean
  group: Group
  existing: Set<string>
  onClose: () => void
}) {
  const { t } = useTranslation()
  const [search, setSearch] = useState('')
  const debounced = useDebounce(search.trim(), 300)
  const add = useAddMember(group.id)
  const students = usePeople(
    'students',
    {
      search: debounced || undefined,
      branch_id: group.branch_id,
      is_active: true,
      offset: 0,
      limit: 8,
    },
    open,
  )
  const results = (students.data?.items ?? []).filter((s) => !existing.has(s.id))

  async function pick(id: string) {
    try {
      await add.mutateAsync(id)
      toast.success(t('groups.memberAdded'))
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(o) => {
        if (!o) {
          setSearch('')
          onClose()
        }
      }}
      title={t('groups.addMember')}
      description={group.name}
    >
      <div className="grid gap-3">
        <Input
          autoFocus
          aria-label={t('groups.findStudent')}
          placeholder={t('groups.findStudent')}
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
        <DataState
          query={students}
          isEmpty={results.length === 0}
          emptyIcon={<UsersRound />}
          emptyTitle={t('common.empty')}
          skeleton={<RowsSkeleton rows={3} className="h-11" />}
        >
          <ul className="grid gap-1" aria-live="polite">
            {results.map((s) => (
              <li key={s.id} className="flex items-center gap-3 rounded-xl px-2 py-2 hover:bg-surface-2/60">
                <Avatar name={s.full_name} className="size-8" />
                <div className="min-w-0 flex-1">
                  <p className="truncate text-sm font-medium">{s.full_name}</p>
                  <p className="truncate text-xs text-muted">{s.username ? `@${s.username}` : s.phone}</p>
                </div>
                <Button
                  size="sm"
                  variant="secondary"
                  loading={add.isPending && add.variables === s.id}
                  aria-label={`${t('groups.addMember')}: ${s.full_name}`}
                  onClick={() => void pick(s.id)}
                >
                  <UserPlus />
                </Button>
              </li>
            ))}
          </ul>
        </DataState>
      </div>
    </Dialog>
  )
}

// ---------------------------------------------------------------------------
// Lessons and releases
// ---------------------------------------------------------------------------

function LessonsTab({ group }: { group: Group }) {
  const { t } = useTranslation()
  const { can } = useAuth()
  const lessons = useGroupLessons(group.id)
  const release = useReleaseLesson(group.id)
  const [toRelease, setToRelease] = useState<GroupLesson | null>(null)
  const canRelease = can('lesson.release') && (group.status === 'planned' || group.status === 'active')
  const list = lessons.data ?? []

  // Group lessons by module, keeping course order.
  const modules: { id: string; title: string; lessons: GroupLesson[] }[] = []
  for (const l of list) {
    const last = modules.at(-1)
    if (last && last.id === l.module_id) last.lessons.push(l)
    else modules.push({ id: l.module_id, title: l.module_title, lessons: [l] })
  }
  // The next lesson to release is the first unreleased one in course order.
  const nextId = list.find((l) => !l.released_at)?.id

  async function doRelease() {
    if (!toRelease) return
    try {
      await release.mutateAsync(toRelease.id)
      toast.success(t('groups.lessonReleased'))
    } catch (error) {
      toast.error(errorMessage(error))
    }
    setToRelease(null)
  }

  return (
    <Card className="p-4 sm:p-5">
      <DataState
        query={lessons}
        isEmpty={list.length === 0}
        emptyIcon={<Lock />}
        emptyTitle={t('groups.noLessons')}
        skeleton={<RowsSkeleton rows={5} />}
      >
        <div className="grid gap-5">
          {modules.map((m, mi) => (
            <section key={m.id} aria-labelledby={`gm-${m.id}`} className="grid gap-2">
              <h3 id={`gm-${m.id}`} className="text-[13px] font-semibold text-muted">
                {mi + 1}. {m.title}
              </h3>
              <ol className="grid gap-1.5">
                {m.lessons.map((l) => (
                  <li
                    key={l.id}
                    className="flex flex-wrap items-center gap-3 rounded-xl border border-border/70 bg-surface-2/30 px-3 py-2.5"
                  >
                    {l.released_at ? (
                      <CheckCircle2 className="size-4 shrink-0 text-success" aria-hidden />
                    ) : (
                      <Lock className="size-4 shrink-0 text-muted" aria-hidden />
                    )}
                    <span className="min-w-0 flex-1 text-sm">{l.title}</span>
                    {l.released_at ? (
                      <span className="text-xs text-muted tabular">
                        {t('groups.releasedAt', {
                          time: formatDateTime(l.released_at),
                        })}
                      </span>
                    ) : canRelease ? (
                      <Button
                        size="sm"
                        variant={l.id === nextId ? 'primary' : 'secondary'}
                        onClick={() => setToRelease(l)}
                      >
                        <Unlock /> {t('groups.release')}
                      </Button>
                    ) : (
                      <Badge>{t('groups.notReleased')}</Badge>
                    )}
                  </li>
                ))}
              </ol>
            </section>
          ))}
        </div>
      </DataState>
      <ConfirmDialog
        open={toRelease !== null}
        onOpenChange={(o) => !o && setToRelease(null)}
        title={t('groups.release')}
        description={t('groups.confirmRelease', {
          name: toRelease?.title ?? '',
        })}
        confirmLabel={t('groups.release')}
        loading={release.isPending}
        onConfirm={() => void doRelease()}
      />
    </Card>
  )
}

// ---------------------------------------------------------------------------
// Progress
// ---------------------------------------------------------------------------

function ProgressTab({ group }: { group: Group }) {
  const { t } = useTranslation()
  const progress = useGroupProgress(group.id)
  const data = progress.data
  const behind = data ? Math.max(0, data.expected - data.released) : 0

  return (
    <DataState query={progress} isEmpty={false} skeleton={<RowsSkeleton rows={4} />}>
      {data && (
        <div className="grid gap-4">
          <Card className="grid gap-3 p-4 sm:p-5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <p className="text-sm">
                {t('groups.pace', {
                  expected: data.expected,
                  released: data.released,
                })}
              </p>
              {behind > 0 ? (
                <Badge tone="warning">{t('groups.behind', { count: behind })}</Badge>
              ) : (
                <Badge tone="success">{t('groups.onTrack')}</Badge>
              )}
            </div>
            <ProgressBar
              value={data.released}
              max={data.lessons_total}
              label={t('groups.released', {
                released: data.released,
                total: data.lessons_total,
              })}
            />
          </Card>
          <Card className="p-4 sm:p-5">
            {data.released === 0 ? (
              <EmptyState icon={<Lock />} title={t('groups.noProgress')} />
            ) : data.students.length === 0 ? (
              <EmptyState icon={<UsersRound />} title={t('groups.noMembers')} />
            ) : (
              <ul className="grid gap-4">
                {data.students.map((s) => (
                  <li
                    key={s.student.id}
                    className="grid gap-2 sm:grid-cols-[minmax(0,14rem)_1fr] sm:items-center sm:gap-4"
                  >
                    <div className="flex min-w-0 items-center gap-2">
                      <Avatar name={s.student.full_name} className="size-8" />
                      <span className="truncate text-sm font-medium">{s.student.full_name}</span>
                      {s.status !== 'active' && <MemberStatusBadge status={s.status} />}
                    </div>
                    <ProgressBar
                      value={s.completed}
                      max={data.released}
                      tone="success"
                      label={t('groups.completed', {
                        completed: s.completed,
                        released: data.released,
                      })}
                    />
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      )}
    </DataState>
  )
}
