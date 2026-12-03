import { Crown, Medal, Trophy } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useGroups } from '@/shared/api/academics'
import { useLeaderboard } from '@/shared/api/rewards'
import type { LeaderPeriod, LeaderRow } from '@/shared/api/types'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { cn } from '@/shared/lib/utils'
import { Avatar, Card, Field, Select } from '@/shared/ui/primitives'

import { CoinAmount } from './ui'

const PLACE = ['text-warning', 'text-slate-400', 'text-amber-700'] as const

function Place({ rank }: { rank: number }) {
  if (rank <= 3) {
    const Icon = rank === 1 ? Crown : Medal
    return (
      <span className={cn('flex size-8 items-center justify-center', PLACE[rank - 1])} aria-label={`#${rank}`}>
        <Icon className="size-5" aria-hidden />
      </span>
    )
  }
  return (
    <span className="flex size-8 items-center justify-center text-sm font-semibold text-muted tabular">{rank}</span>
  )
}

/** Ranked students; `highlight` marks the viewer's own row in the student cabinet. */
export function LeaderList({ rows, highlight }: { rows: LeaderRow[]; highlight?: string }) {
  const { t } = useTranslation()
  return (
    <ol className="grid gap-1.5">
      {rows.map((r) => (
        <li
          key={r.student.id}
          className={cn(
            'flex items-center gap-3 rounded-xl border border-border/70 px-3 py-2',
            r.rank === 1 ? 'bg-warning/8' : 'bg-surface-2/30',
            r.student.id === highlight && 'border-primary/50 bg-primary/10',
          )}
        >
          <Place rank={r.rank} />
          <Avatar name={r.student.full_name} className="size-8" />
          <span className="min-w-0 flex-1 truncate font-medium">{r.student.full_name}</span>
          {r.balance !== null && (
            <span className="hidden text-xs text-muted sm:inline">{t('rewards.balanceNow', { count: r.balance })}</span>
          )}
          <CoinAmount value={r.earned} className="text-base" />
        </li>
      ))}
    </ol>
  )
}

export function PeriodSelect({
  value,
  onChange,
  id,
}: {
  value: LeaderPeriod
  onChange: (p: LeaderPeriod) => void
  id: string
}) {
  const { t } = useTranslation()
  return (
    <Select id={id} value={value} onChange={(e) => onChange(e.target.value as LeaderPeriod)}>
      <option value="month">{t('rewards.periodMonth')}</option>
      <option value="all">{t('rewards.periodAll')}</option>
    </Select>
  )
}

/** Centre-wide (or one group's) top coin earners, for staff. */
export function LeaderboardPanel() {
  const { t } = useTranslation()
  const [period, setPeriod] = useState<LeaderPeriod>('month')
  const [groupId, setGroupId] = useState('')
  const groups = useGroups({ offset: 0, limit: 100 })
  const board = useLeaderboard(period, groupId || null)
  const rows = board.data?.rows ?? []

  return (
    <Card className="grid gap-4 p-4 sm:p-5">
      <div className="flex flex-wrap items-end gap-3">
        <Field label={t('rewards.period')} htmlFor="lb-period" className="w-44">
          <PeriodSelect id="lb-period" value={period} onChange={setPeriod} />
        </Field>
        <Field label={t('rewards.groupFilter')} htmlFor="lb-group" className="w-60">
          <Select id="lb-group" value={groupId} onChange={(e) => setGroupId(e.target.value)}>
            <option value="">{t('rewards.allGroups')}</option>
            {(groups.data?.items ?? []).map((g) => (
              <option key={g.id} value={g.id}>
                {g.name} · {g.course.title}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      <p className="text-xs text-muted">{t('rewards.rankingHint')}</p>
      <DataState
        query={board}
        isEmpty={rows.length === 0}
        emptyIcon={<Trophy />}
        emptyTitle={t('rewards.rankingEmpty')}
        skeleton={<RowsSkeleton rows={5} className="h-12" />}
      >
        <LeaderList rows={rows} />
      </DataState>
    </Card>
  )
}
