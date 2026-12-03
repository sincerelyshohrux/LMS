import { AlertTriangle, DoorOpen, User } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { weekdayLong } from '@/features/groups/schedule'
import { cn, todayTashkent } from '@/shared/lib/utils'

import type { WeekEntry } from './entries'

function isoWeekday(isoDate: string): number {
  const day = new Date(`${isoDate}T12:00:00Z`).getUTCDay()
  return day === 0 ? 7 : day
}

/** Seven day columns (stacked on phones), lessons sorted by time; today is highlighted. */
export function WeekView({ entries }: { entries: WeekEntry[] }) {
  const { t } = useTranslation()
  const today = isoWeekday(todayTashkent())
  const days = [1, 2, 3, 4, 5, 6, 7]
  return (
    <div className="grid gap-3 md:grid-cols-2 xl:grid-cols-7">
      {days.map((day) => {
        const list = entries.filter((e) => e.weekday === day).sort((a, b) => a.start.localeCompare(b.start))
        return (
          <section
            key={day}
            aria-label={weekdayLong(t, day)}
            className={cn(
              'grid content-start gap-2 rounded-2xl border border-border/70 bg-surface/60 p-2.5',
              day === today && 'border-primary/50 bg-primary/5',
            )}
          >
            <h3 className="flex items-center justify-between px-1 text-sm font-semibold">
              {weekdayLong(t, day)}
              {day === today && <span className="text-xs font-medium text-primary">{t('schedule.today')}</span>}
            </h3>
            {list.length === 0 ? (
              <p className="px-1 pb-1 text-xs text-muted">{t('schedule.free')}</p>
            ) : (
              list.map((e) => (
                <Link
                  key={e.key}
                  to={e.link}
                  className={cn(
                    'grid gap-1 rounded-xl border bg-surface-2/50 p-2.5 text-sm transition-colors hover:border-primary/40 focus-visible:ring-2 focus-visible:ring-primary/40 focus-visible:outline-none',
                    e.clash ? 'border-danger/60 bg-danger/8' : 'border-border/60',
                  )}
                >
                  <span className="flex items-center justify-between gap-2 text-xs font-semibold tabular">
                    {e.start}–{e.end}
                    {e.clash && <AlertTriangle className="size-3.5 text-danger" aria-label={t('schedule.clash')} />}
                  </span>
                  <span className="truncate font-medium">{e.title}</span>
                  <span className="truncate text-xs text-muted">{e.subtitle}</span>
                  {(e.teacher || e.room) && (
                    <span className="flex flex-wrap gap-x-3 gap-y-0.5 text-xs text-muted">
                      {e.teacher && (
                        <span className="inline-flex min-w-0 items-center gap-1">
                          <User className="size-3 shrink-0" aria-hidden />
                          <span className="truncate">{e.teacher}</span>
                        </span>
                      )}
                      {e.room && (
                        <span className="inline-flex items-center gap-1">
                          <DoorOpen className="size-3 shrink-0" aria-hidden /> {e.room}
                        </span>
                      )}
                    </span>
                  )}
                </Link>
              ))
            )}
          </section>
        )
      })}
    </div>
  )
}
