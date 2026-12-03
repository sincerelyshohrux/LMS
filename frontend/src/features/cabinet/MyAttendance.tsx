import { CalendarCheck } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Percent, StatusChip } from '@/features/attendance/ui'
import { useMyAttendance } from '@/shared/api/attendance'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { formatDate } from '@/shared/lib/utils'
import { Card } from '@/shared/ui/primitives'

const RECENT = 10

/** The student's attendance per active group: percentage, counts and the latest marks. */
export function MyAttendance() {
  const { t } = useTranslation()
  const attendance = useMyAttendance()
  const groups = (attendance.data ?? []).filter((g) => g.marks.length > 0)

  return (
    <section aria-labelledby="attendance-title" className="grid gap-3">
      <h2 id="attendance-title" className="font-display text-xl font-semibold">
        {t('cabinet.attendance')}
      </h2>
      <DataState
        query={attendance}
        isEmpty={groups.length === 0}
        emptyIcon={<CalendarCheck />}
        emptyTitle={t('attendance.noMarks')}
        skeleton={<RowsSkeleton rows={1} className="h-28" />}
      >
        <ul className="grid gap-3">
          {groups.map((g) => (
            <li key={g.group.id}>
              <Card className="grid gap-3 p-4">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <p className="truncate font-medium">{g.group.name}</p>
                    <p className="text-xs text-muted tabular">
                      {t('attendance.countsLine', {
                        present: g.counts.present,
                        late: g.counts.late,
                        absent: g.counts.absent,
                        excused: g.counts.excused,
                      })}
                    </p>
                  </div>
                  <Percent value={g.counts.percent} className="font-display text-2xl" />
                </div>
                <ul className="flex flex-wrap gap-1.5" aria-label={t('attendance.recent')}>
                  {g.marks.slice(0, RECENT).map((m) => (
                    <li key={m.date} className="grid justify-items-center gap-0.5">
                      <StatusChip status={m.status} />
                      <span className="text-[10px] text-muted tabular">{formatDate(m.date).slice(0, 5)}</span>
                    </li>
                  ))}
                </ul>
              </Card>
            </li>
          ))}
        </ul>
      </DataState>
    </section>
  )
}
