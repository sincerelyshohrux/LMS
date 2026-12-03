import { ArrowRight, BellRing, TrendingUp, Wallet } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useDashboardTrends } from '@/shared/api/dashboard'
import { useDebtors } from '@/shared/api/payments'
import type { TrendMonth } from '@/shared/api/types'
import { useAuth } from '@/shared/auth/AuthProvider'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { formatMoney } from '@/shared/lib/utils'
import { Avatar, Card, Field, Select, Skeleton, Table, Td, Th } from '@/shared/ui/primitives'

import { BarChart, Legend, LineChart, type Column, type Series } from './charts'

const RANGES = [6, 12]

function useCompact() {
  const { t } = useTranslation()
  return (v: number) => {
    if (v >= 1_000_000) return t('trends.mln', { value: Math.round((v / 1_000_000) * 10) / 10 })
    if (v >= 1_000) return t('trends.thousand', { value: Math.round(v / 1_000) })
    return String(v)
  }
}

function useMonthNames() {
  const { t } = useTranslation()
  const names = t('payments.months', { returnObjects: true }) as string[]
  return (month: string) => {
    const [y, m] = month.split('-')
    const name = names[Number(m) - 1] ?? m ?? ''
    return { label: name.slice(0, 3), title: `${name} ${y}` }
  }
}

function ChartCard({
  title,
  hint,
  legend,
  children,
}: {
  title: string
  hint?: string
  legend?: Series[]
  children: React.ReactNode
}) {
  return (
    <Card className="grid content-start gap-3 p-4 sm:p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <div>
          <h3 className="font-display text-lg font-semibold">{title}</h3>
          {hint && <p className="text-xs text-muted">{hint}</p>}
        </div>
        {legend && <Legend series={legend} />}
      </div>
      {children}
    </Card>
  )
}

/** Monthly dynamics: money in vs billed, attendance and coins, plus who owes the most. */
export function TrendsSection({ branchId }: { branchId?: string }) {
  const { t } = useTranslation()
  const { can } = useAuth()
  const [months, setMonths] = useState(6)
  const trends = useDashboardTrends(months, branchId, true)
  const compact = useCompact()
  const monthName = useMonthNames()
  const data = trends.data ?? []
  const money = data.some((m) => m.revenue !== null)

  const moneySeries: Series[] = [
    { name: t('trends.received'), color: 'var(--color-viz-1)' },
    { name: t('trends.invoiced'), color: 'var(--color-viz-2)' },
  ]
  const column = (m: TrendMonth, values: (number | null)[]): Column => ({ ...monthName(m.month), values })

  return (
    <section aria-labelledby="trends-title" className="grid gap-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h2 id="trends-title" className="font-display text-xl font-semibold">
          {t('trends.title')}
        </h2>
        <Field label={t('activity.period')} htmlFor="trend-range" className="w-40">
          <Select id="trend-range" value={months} onChange={(e) => setMonths(Number(e.target.value))}>
            {RANGES.map((n) => (
              <option key={n} value={n}>
                {t('trends.months', { count: n })}
              </option>
            ))}
          </Select>
        </Field>
      </div>

      {trends.isLoading ? (
        <div className="grid gap-4 lg:grid-cols-2">
          <Skeleton className="h-64" />
          <Skeleton className="h-64" />
        </div>
      ) : (
        <div className="grid gap-4 lg:grid-cols-2">
          {money && (
            <ChartCard title={t('trends.revenue')} hint={t('trends.revenueHint')} legend={moneySeries}>
              <BarChart
                series={moneySeries}
                columns={data.map((m) => column(m, [m.revenue, m.invoiced]))}
                tick={compact}
                format={formatMoney}
                ariaLabel={t('trends.revenue')}
                emptyText={t('trends.empty')}
              />
            </ChartCard>
          )}
          {can('payment.view') && <DebtorsCard branchId={branchId} />}
          <ChartCard title={t('trends.attendance')} hint={t('trends.attendanceHint')}>
            <LineChart
              series={[{ name: t('trends.attendance'), color: 'var(--color-viz-1)' }]}
              columns={data.map((m) => column(m, [m.attendance]))}
              tick={(v) => `${v}%`}
              format={(v) => `${v}%`}
              max={100}
              ariaLabel={t('trends.attendance')}
              emptyText={t('trends.empty')}
            />
          </ChartCard>
          <ChartCard title={t('trends.coins')} hint={t('trends.coinsHint')}>
            <BarChart
              series={[{ name: t('trends.coins'), color: 'var(--color-viz-1)' }]}
              columns={data.map((m) => column(m, [m.coins_earned]))}
              tick={compact}
              format={(v) => t('trends.coinValue', { count: v })}
              ariaLabel={t('trends.coins')}
              emptyText={t('trends.empty')}
            />
          </ChartCard>
        </div>
      )}

      {data.length > 0 && (
        <details className="rounded-2xl border border-border/70 bg-surface/40">
          <summary className="cursor-pointer px-4 py-3 text-sm text-muted hover:text-text">{t('trends.table')}</summary>
          <Table>
            <thead>
              <tr>
                <Th>{t('payments.month')}</Th>
                {money && <Th className="text-right">{t('trends.received')}</Th>}
                {money && <Th className="text-right">{t('trends.invoiced')}</Th>}
                <Th className="text-right">{t('trends.attendance')}</Th>
                <Th className="text-right">{t('trends.coins')}</Th>
              </tr>
            </thead>
            <tbody>
              {data.map((m) => (
                <tr key={m.month}>
                  <Td>{monthName(m.month).title}</Td>
                  {money && <Td className="text-right tabular">{formatMoney(m.revenue ?? 0)}</Td>}
                  {money && <Td className="text-right tabular">{formatMoney(m.invoiced ?? 0)}</Td>}
                  <Td className="text-right tabular">{m.attendance === null ? '—' : `${m.attendance}%`}</Td>
                  <Td className="text-right tabular">{m.coins_earned}</Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </details>
      )}
    </section>
  )
}

function DebtorsCard({ branchId }: { branchId?: string }) {
  const { t } = useTranslation()
  const debtors = useDebtors(branchId, true)
  const d = debtors.data
  return (
    <Card className="grid content-start gap-3 p-4 sm:p-5">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <div className="rounded-xl bg-danger/12 p-2.5 text-danger">
            <Wallet className="size-5" aria-hidden />
          </div>
          <div>
            <h3 className="font-display text-lg font-semibold">{t('trends.debtors')}</h3>
            {d ? (
              <p className="text-sm text-muted">
                <strong className="font-display text-xl font-semibold text-text tabular">
                  {formatMoney(d.total_debt)}
                </strong>{' '}
                · {t('trends.debtorsCount', { count: d.debtors })}
              </p>
            ) : (
              <Skeleton className="mt-1 h-6 w-40" />
            )}
          </div>
        </div>
        <Link to="/payments" className="flex shrink-0 items-center gap-1 text-sm text-primary hover:underline">
          {t('dashboard.seeAll')} <ArrowRight className="size-4" />
        </Link>
      </div>
      <DataState
        query={debtors}
        isEmpty={(d?.top.length ?? 0) === 0}
        emptyIcon={<TrendingUp />}
        emptyTitle={t('trends.noDebtors')}
        skeleton={<RowsSkeleton rows={4} className="h-10" />}
      >
        <ul className="grid gap-1.5">
          {d?.top.map((row) => (
            <li key={row.student.id} className="flex items-center gap-3 rounded-xl px-1 py-1.5">
              <Avatar name={row.student.full_name} className="size-8" />
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium">{row.student.full_name}</p>
                <p className="text-xs text-muted">{t('trends.debtMonths', { count: row.months })}</p>
              </div>
              <span className="font-semibold text-danger tabular">{formatMoney(row.debt)}</span>
            </li>
          ))}
        </ul>
        <p className="flex items-center gap-1.5 text-xs text-muted">
          <BellRing className="size-3.5" aria-hidden /> {t('trends.remindHint')}
        </p>
      </DataState>
    </Card>
  )
}
