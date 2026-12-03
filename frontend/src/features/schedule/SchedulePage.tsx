import { CalendarDays } from 'lucide-react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useTimetable } from '@/shared/api/schedule'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { AnimatedPage } from '@/shared/components/motion'
import { PageHeader } from '@/shared/components/PageHeader'
import { Card, Field, Select } from '@/shared/ui/primitives'

import { ClashList } from './ClashList'
import { slotEntries, type WeekEntry } from './entries'
import { WeekView } from './WeekView'

/** Staff timetable: every planned/active group in scope by weekday, with clash warnings. */
export function SchedulePage() {
  const { t } = useTranslation()
  const [teacher, setTeacher] = useState('')
  const [room, setRoom] = useState('')
  const table = useTimetable({})
  const groups = useMemo(() => table.data?.groups ?? [], [table.data])
  const clashes = useMemo(() => table.data?.clashes ?? [], [table.data])

  const teachers = useMemo(
    () =>
      [...new Map(groups.map((g) => [g.teacher.id, g.teacher.full_name])).entries()].sort((a, b) =>
        a[1].localeCompare(b[1]),
      ),
    [groups],
  )
  const rooms = useMemo(
    () => [...new Set(groups.map((g) => g.room).filter((r): r is string => Boolean(r)))].sort(),
    [groups],
  )
  const clashed = useMemo(() => {
    // "groupId-weekday" pairs that take part in a clash, to paint those cards red.
    const keys = new Set<string>()
    for (const c of clashes) {
      keys.add(`${c.first.id}-${c.weekday}`)
      keys.add(`${c.second.id}-${c.weekday}`)
    }
    return keys
  }, [clashes])

  const entries: WeekEntry[] = groups
    .filter((g) => (!teacher || g.teacher.id === teacher) && (!room || g.room === room))
    .flatMap((g) =>
      slotEntries(
        g.schedule,
        {
          title: g.name,
          subtitle: g.course_title,
          teacher: g.teacher.full_name,
          room: g.room,
          link: `/groups/${g.id}`,
        },
        g.id,
      ).map((e) => ({ ...e, clash: clashed.has(`${g.id}-${e.weekday}`) })),
    )

  return (
    <AnimatedPage className="grid gap-5">
      <PageHeader title={t('schedule.title')} subtitle={t('schedule.subtitle')} />
      <Card className="flex flex-wrap items-end gap-3 p-4">
        <Field label={t('schedule.teacher')} htmlFor="sc-teacher" className="w-56">
          <Select id="sc-teacher" value={teacher} onChange={(e) => setTeacher(e.target.value)}>
            <option value="">{t('schedule.allTeachers')}</option>
            {teachers.map(([id, name]) => (
              <option key={id} value={id}>
                {name}
              </option>
            ))}
          </Select>
        </Field>
        <Field label={t('schedule.room')} htmlFor="sc-room" className="w-44">
          <Select id="sc-room" value={room} onChange={(e) => setRoom(e.target.value)}>
            <option value="">{t('schedule.allRooms')}</option>
            {rooms.map((r) => (
              <option key={r} value={r}>
                {r}
              </option>
            ))}
          </Select>
        </Field>
      </Card>
      <ClashList clashes={clashes} />
      <DataState
        query={table}
        isEmpty={groups.length === 0}
        emptyIcon={<CalendarDays />}
        emptyTitle={t('schedule.empty')}
        skeleton={<RowsSkeleton rows={4} className="h-24" />}
      >
        <WeekView entries={entries} />
      </DataState>
    </AnimatedPage>
  )
}
