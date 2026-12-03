import { AlertTriangle } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { hhmm, weekdayLong } from '@/features/groups/schedule'
import type { Clash } from '@/shared/api/types'

/** Human-readable clash warnings ("Monday 11:00–11:30: A and B share a teacher"). */
export function ClashList({ clashes, compact = false }: { clashes: Clash[]; compact?: boolean }) {
  const { t } = useTranslation()
  if (clashes.length === 0) return null
  return (
    <div role="alert" className="grid gap-2 rounded-xl border border-danger/40 bg-danger/8 p-3 text-sm">
      <p className="flex items-center gap-2 font-semibold text-danger">
        <AlertTriangle className="size-4" aria-hidden /> {t('schedule.clashesTitle', { count: clashes.length })}
      </p>
      <ul className="grid gap-1">
        {clashes.slice(0, compact ? 4 : 50).map((c, i) => (
          <li key={i} className="text-text/90">
            <span className="font-medium">
              {weekdayLong(t, c.weekday)} {hhmm(c.start_time)}–{hhmm(c.end_time)}:
            </span>{' '}
            {t(c.kind === 'teacher' ? 'schedule.clashTeacher' : 'schedule.clashRoom', {
              first: c.first.name || t('schedule.thisGroup'),
              second: c.second.name,
            })}
          </li>
        ))}
      </ul>
      {!compact && <p className="text-xs text-muted">{t('schedule.clashHint')}</p>}
    </div>
  )
}
