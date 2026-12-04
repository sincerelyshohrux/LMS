import { CalendarCheck, ClipboardCheck, Coins, ListChecks, Printer, type LucideIcon } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { Legend, LineChart, type Column, type Series } from '@/features/dashboard/charts'
import type { GroupProgress, ScoreSummary, StudentProgress } from '@/shared/api/types'
import { formatDateTime } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { Card, EmptyState, Field, Select, Table, Td, Th } from '@/shared/ui/primitives'

const RANGES = [3, 6, 12]

function useMonthName() {
  const { t } = useTranslation()
  const names = t('payments.months', { returnObjects: true }) as string[]
  return (month: string) => {
    const [y, m] = month.split('-')
    const name = names[Number(m) - 1] ?? m ?? ''
    return { label: name.slice(0, 3), title: `${name} ${y}` }
  }
}

const pct = (v: number | null | undefined) => (v === null || v === undefined ? '—' : `${v}%`)

function Stat({ icon: Icon, label, value, hint }: { icon: LucideIcon; label: string; value: string; hint: string }) {
  return (
    <div className="flex items-start gap-2.5 rounded-xl border border-border/70 bg-surface-2/30 p-3">
      <Icon className="mt-0.5 size-4 shrink-0 text-muted" aria-hidden />
      <div className="min-w-0">
        <p className="text-xs text-muted">{label}</p>
        <p className="font-display text-xl font-semibold tabular">{value}</p>
        <p className="text-xs text-muted">{hint}</p>
      </div>
    </div>
  )
}

function useScoreHint() {
  const { t } = useTranslation()
  return (s: ScoreSummary) => t('progress.scoreHint', { done: s.done, due: s.due, graded: s.graded })
}

function GroupCard({ g, showCoins }: { g: GroupProgress; showCoins: boolean }) {
  const { t } = useTranslation()
  const scoreHint = useScoreHint()
  return (
    <Card className="grid gap-3 p-4 break-inside-avoid">
      <div>
        <h3 className="font-display text-lg font-semibold">{g.group_name}</h3>
        <p className="text-sm text-muted">
          {g.course_title} · {t(`groups.memberStatuses.${g.membership_status}`, { defaultValue: g.membership_status })}
        </p>
      </div>
      <div className="grid gap-2 sm:grid-cols-2 lg:grid-cols-4">
        <Stat
          icon={CalendarCheck}
          label={t('progress.attendance')}
          value={pct(g.attendance.percent)}
          hint={t('progress.attendanceHint', { attended: g.attendance.numerator, total: g.attendance.denominator })}
        />
        <Stat
          icon={ClipboardCheck}
          label={t('progress.homework')}
          value={pct(g.homework.average_percent)}
          hint={scoreHint(g.homework)}
        />
        <Stat
          icon={ListChecks}
          label={t('progress.quizzes')}
          value={pct(g.quizzes.average_percent)}
          hint={scoreHint(g.quizzes)}
        />
        {showCoins && (
          <Stat
            icon={Coins}
            label={t('progress.coins')}
            value={String(g.coins_earned)}
            hint={t('progress.coinsHint')}
          />
        )}
      </div>
    </Card>
  )
}

/** A student's progress: per group totals, a monthly chart and table. Prints as a monthly report. */
export function ProgressReport({
  data,
  months,
  onMonths,
  showCoins,
}: {
  data: StudentProgress
  months: number
  onMonths: (n: number) => void
  showCoins: boolean
}) {
  const { t } = useTranslation()
  const monthName = useMonthName()
  const series: Series[] = [
    { name: t('progress.attendance'), color: 'var(--color-viz-1)' },
    { name: t('progress.homework'), color: 'var(--color-viz-2)' },
    { name: t('progress.quizzes'), color: 'var(--color-viz-3)' },
  ]
  const columns: Column[] = data.months.map((m) => ({
    ...monthName(m.month),
    values: [m.attendance, m.homework, m.quizzes],
  }))

  return (
    <div className="print-area grid gap-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div>
          <h2 className="font-display text-2xl font-semibold">{data.student.full_name}</h2>
          <p className="text-sm text-muted">
            {t('progress.reportTitle')} · {formatDateTime(data.generated_at)}
          </p>
        </div>
        <div className="no-print flex items-end gap-2">
          <Field label={t('activity.period')} htmlFor="progress-range" className="w-36">
            <Select id="progress-range" value={months} onChange={(e) => onMonths(Number(e.target.value))}>
              {RANGES.map((n) => (
                <option key={n} value={n}>
                  {t('trends.months', { count: n })}
                </option>
              ))}
            </Select>
          </Field>
          <Button variant="secondary" onClick={() => window.print()}>
            <Printer className="size-4" /> {t('progress.print')}
          </Button>
        </div>
      </div>

      {data.groups.length === 0 ? (
        <EmptyState title={t('progress.noGroups')} />
      ) : (
        data.groups.map((g) => <GroupCard key={g.group_id} g={g} showCoins={showCoins} />)
      )}

      <Card className="grid gap-3 p-4 break-inside-avoid">
        <div className="flex flex-wrap items-baseline justify-between gap-2">
          <div>
            <h3 className="font-display text-lg font-semibold">{t('progress.byMonth')}</h3>
            <p className="text-xs text-muted">{t('progress.byMonthHint')}</p>
          </div>
          <Legend series={series} />
        </div>
        <LineChart
          series={series}
          columns={columns}
          tick={(v) => `${v}%`}
          format={(v) => `${v}%`}
          max={100}
          ariaLabel={t('progress.byMonth')}
          emptyText={t('trends.empty')}
        />
        <Table>
          <thead>
            <tr>
              <Th>{t('payments.month')}</Th>
              <Th className="text-right">{t('progress.attendance')}</Th>
              <Th className="text-right">{t('progress.homework')}</Th>
              <Th className="text-right">{t('progress.quizzes')}</Th>
            </tr>
          </thead>
          <tbody>
            {data.months.map((m) => (
              <tr key={m.month}>
                <Td>{monthName(m.month).title}</Td>
                <Td className="text-right tabular">{pct(m.attendance)}</Td>
                <Td className="text-right tabular">{pct(m.homework)}</Td>
                <Td className="text-right tabular">{pct(m.quizzes)}</Td>
              </tr>
            ))}
          </tbody>
        </Table>
      </Card>
    </div>
  )
}
