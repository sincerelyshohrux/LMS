import { CalendarDays, CheckCheck, Lock, UsersRound } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { MemberStatusBadge } from '@/features/groups/ui'
import { useDayAttendance, useGroupAttendance, useSaveAttendance } from '@/shared/api/attendance'
import type { AttendanceStatus, DayAttendance, Group } from '@/shared/api/types'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { errorMessage } from '@/shared/i18n'
import { cn, formatDate, todayTashkent } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { Avatar, Badge, Card, EmptyState, Input, Label } from '@/shared/ui/primitives'

import { STATUS_CLASS, STATUSES } from './status'
import { Percent, StatusChip } from './ui'

/** Teacher/administrator view: mark one day, and see the whole history below. */
export function GroupAttendanceTab({ group }: { group: Group }) {
  const { t } = useTranslation()
  const today = todayTashkent()
  const [date, setDate] = useState(today)
  const day = useDayAttendance(group.id, date)

  return (
    <div className="grid gap-4">
      <Card className="grid gap-4 p-4 sm:p-5">
        <div className="flex flex-wrap items-end justify-between gap-3">
          <div className="grid gap-1.5">
            <Label htmlFor="attendance-date">{t('attendance.date')}</Label>
            <Input
              id="attendance-date"
              type="date"
              value={date}
              min={group.start_date}
              max={today}
              onChange={(e) => e.target.value && setDate(e.target.value)}
              className="w-44"
            />
          </div>
          {date !== today && (
            <Button variant="ghost" size="sm" onClick={() => setDate(today)}>
              <CalendarDays className="size-4" /> {t('attendance.today')}
            </Button>
          )}
        </div>
        <DataState query={day} isEmpty={false} skeleton={<RowsSkeleton rows={4} className="h-12" />}>
          {day.data && (
            // Remount the editor whenever the server copy changes so the draft starts from it.
            <DayEditor key={`${day.data.date}-${day.dataUpdatedAt}`} groupId={group.id} day={day.data} />
          )}
        </DataState>
      </Card>
      <HistoryCard groupId={group.id} selected={date} onSelect={setDate} />
    </div>
  )
}

function DayEditor({ groupId, day }: { groupId: string; day: DayAttendance }) {
  const { t } = useTranslation()
  const save = useSaveAttendance(groupId, day.date)
  const saved = Object.fromEntries(day.rows.map((r) => [r.student.id, r.status]))
  const [draft, setDraft] = useState<Record<string, AttendanceStatus | null>>(saved)
  const changed = day.rows
    .map((r) => ({ student_id: r.student.id, status: draft[r.student.id] ?? null }))
    .filter(
      (m): m is { student_id: string; status: AttendanceStatus } =>
        m.status !== null && m.status !== saved[m.student_id],
    )
  const unmarked = day.rows.filter((r) => !draft[r.student.id]).length
  const editable = day.can_edit

  if (day.rows.length === 0) {
    return <EmptyState icon={<UsersRound />} title={t('groups.noMembers')} />
  }

  const submit = () =>
    save.mutate(changed, {
      onSuccess: () => toast.success(t('attendance.saved')),
      onError: (e) => toast.error(errorMessage(e)),
    })

  return (
    <div className="grid gap-3">
      {!editable && day.locked_reason && (
        <p className="flex items-center gap-2 rounded-xl border border-border bg-surface-2/50 px-3 py-2 text-sm text-muted">
          <Lock className="size-4 shrink-0" aria-hidden /> {t(`attendance.locked.${day.locked_reason}`)}
        </p>
      )}
      {editable && (
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm text-muted">
            {day.session_exists ? t('attendance.sessionExists') : t('attendance.newSession')}
          </p>
          <Button
            variant="secondary"
            size="sm"
            onClick={() =>
              setDraft((d) => Object.fromEntries(day.rows.map((r) => [r.student.id, d[r.student.id] ?? 'present'])))
            }
            disabled={unmarked === 0}
          >
            <CheckCheck className="size-4" /> {t('attendance.allPresent')}
          </Button>
        </div>
      )}
      <ul className="divide-y divide-border/60">
        {day.rows.map((row) => {
          const value = draft[row.student.id] ?? null
          return (
            <li
              key={row.student.id}
              className="grid gap-2 py-2.5 sm:grid-cols-[minmax(0,1fr)_auto] sm:items-center sm:gap-4"
            >
              <div className="flex min-w-0 items-center gap-2">
                <Avatar name={row.student.full_name} className="size-8" />
                <span className="truncate text-sm font-medium">{row.student.full_name}</span>
                {row.membership_status && row.membership_status !== 'active' && (
                  <MemberStatusBadge status={row.membership_status} />
                )}
              </div>
              <div role="radiogroup" aria-label={row.student.full_name} className="flex flex-wrap gap-1.5">
                {STATUSES.map((status) => (
                  <button
                    key={status}
                    type="button"
                    role="radio"
                    aria-checked={value === status}
                    disabled={!editable}
                    onClick={() => setDraft((d) => ({ ...d, [row.student.id]: status }))}
                    className={cn(
                      'h-8 rounded-lg border px-2.5 text-xs font-medium transition-colors focus-visible:ring-4 focus-visible:ring-primary/30 focus-visible:outline-none disabled:cursor-not-allowed',
                      value === status
                        ? STATUS_CLASS[status]
                        : 'border-border text-muted hover:bg-surface-2 disabled:hover:bg-transparent',
                      !editable && value !== status && 'opacity-50',
                    )}
                  >
                    {t(`attendance.statuses.${status}`)}
                  </button>
                ))}
              </div>
            </li>
          )
        })}
      </ul>
      {editable && (
        <div className="flex flex-wrap items-center justify-end gap-3">
          {unmarked > 0 && <span className="text-xs text-muted">{t('attendance.unmarked', { count: unmarked })}</span>}
          <Button onClick={submit} loading={save.isPending} disabled={changed.length === 0}>
            {t('common.save')}
          </Button>
        </div>
      )}
    </div>
  )
}

function HistoryCard({
  groupId,
  selected,
  onSelect,
}: {
  groupId: string
  selected: string
  onSelect: (date: string) => void
}) {
  const { t } = useTranslation()
  const history = useGroupAttendance(groupId)
  const data = history.data

  return (
    <Card className="grid gap-3 p-4 sm:p-5">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h3 className="font-display text-lg font-semibold">{t('attendance.history')}</h3>
        {data && <Badge>{t('attendance.sessionsCount', { count: data.sessions.length })}</Badge>}
      </div>
      <DataState query={history} isEmpty={false} skeleton={<RowsSkeleton rows={3} className="h-10" />}>
        {data &&
          (data.sessions.length === 0 ? (
            <EmptyState icon={<CalendarDays />} title={t('attendance.noSessions')} />
          ) : (
            <div className="-mx-4 overflow-x-auto px-4 sm:-mx-5 sm:px-5">
              <table className="w-max min-w-full border-separate border-spacing-0 text-sm">
                <caption className="sr-only">{t('attendance.history')}</caption>
                <thead>
                  <tr>
                    <th
                      scope="col"
                      className="sticky left-0 z-10 bg-surface pr-3 pb-2 text-left font-medium text-muted"
                    >
                      {t('attendance.student')}
                    </th>
                    {data.sessions.map((d) => (
                      <th key={d} scope="col" className="px-0.5 pb-2 font-normal">
                        <button
                          type="button"
                          onClick={() => onSelect(d)}
                          aria-pressed={d === selected}
                          title={formatDate(d)}
                          className={cn(
                            'rounded-md px-1 text-xs tabular text-muted hover:text-text focus-visible:ring-2 focus-visible:ring-primary/40 focus-visible:outline-none',
                            d === selected && 'bg-primary/12 text-primary',
                          )}
                        >
                          {formatDate(d).slice(0, 5)}
                        </button>
                      </th>
                    ))}
                    <th scope="col" className="pb-2 pl-3 text-right font-medium text-muted">
                      %
                    </th>
                  </tr>
                </thead>
                <tbody>
                  {data.students.map((s) => (
                    <tr key={s.student.id} className={cn(s.membership_status === 'left' && 'opacity-60')}>
                      <th
                        scope="row"
                        className="sticky left-0 z-10 max-w-48 truncate bg-surface py-1 pr-3 text-left font-medium"
                      >
                        {s.student.full_name}
                      </th>
                      {s.marks.map((m, i) => (
                        <td key={data.sessions[i]} className="px-0.5 py-1 text-center">
                          <StatusChip status={m} />
                        </td>
                      ))}
                      <td className="py-1 pl-3 text-right">
                        <Percent value={s.counts.percent} />
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ))}
      </DataState>
    </Card>
  )
}
