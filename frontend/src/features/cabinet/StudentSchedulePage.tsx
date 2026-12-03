import { ArrowLeft, CalendarDays } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { slotEntries } from '@/features/schedule/entries'
import { WeekView } from '@/features/schedule/WeekView'
import { useMyGroups } from '@/shared/api/academics'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'

import { CabinetShell } from './CabinetShell'

/** The student's week: lessons of every group they actively attend. */
export function StudentSchedulePage() {
  const { t } = useTranslation()
  const groups = useMyGroups()
  const active = (groups.data ?? []).filter(
    (g) => g.membership_status === 'active' && (g.group_status === 'active' || g.group_status === 'planned'),
  )
  const entries = active.flatMap((g) =>
    slotEntries(
      g.schedule,
      {
        title: g.course.title,
        subtitle: g.name,
        teacher: g.teacher.full_name,
        room: g.room,
        link: `/cabinet/groups/${g.id}`,
      },
      g.id,
    ),
  )
  return (
    <CabinetShell>
      <Link to="/cabinet" className="inline-flex w-fit items-center gap-1.5 text-sm text-muted hover:text-text">
        <ArrowLeft className="size-4" /> {t('common.back')}
      </Link>
      <h1 className="font-display text-2xl font-semibold">{t('schedule.myTitle')}</h1>
      <DataState
        query={groups}
        isEmpty={entries.length === 0}
        emptyIcon={<CalendarDays />}
        emptyTitle={t('schedule.myEmpty')}
        skeleton={<RowsSkeleton rows={4} className="h-20" />}
      >
        <WeekView entries={entries} />
      </DataState>
    </CabinetShell>
  )
}
