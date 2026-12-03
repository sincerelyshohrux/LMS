import { BookOpen, CalendarCheck, ClipboardList, GraduationCap, UsersRound, type LucideIcon } from 'lucide-react'
import { useState } from 'react'
import { type TFunction } from 'i18next'
import { useTranslation } from 'react-i18next'

import { percentTone } from '@/features/attendance/status'
import { useDashboardOverview, useTeacherKpis } from '@/shared/api/dashboard'
import { useBranches } from '@/shared/api/queries'
import type { Ratio } from '@/shared/api/types'
import { useMe } from '@/shared/auth/AuthProvider'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { cn } from '@/shared/lib/utils'
import { Card, Field, Select, Skeleton, Table, Td, Th } from '@/shared/ui/primitives'

import { TrendsSection } from './TrendsSection'

const PERIODS = [7, 30, 90]

function formatHours(t: TFunction, hours: number): string {
  if (hours < 1) return t('kpi.minutes', { value: Math.max(1, Math.round(hours * 60)) })
  return t('kpi.hours', { value: hours < 10 ? Math.round(hours * 10) / 10 : Math.round(hours) })
}

function RatioValue({ ratio, className }: { ratio: Ratio; className?: string }) {
  return (
    <span className={cn('font-semibold tabular', percentTone(ratio.percent), className)}>
      {ratio.percent === null ? '—' : `${Math.round(ratio.percent)}%`}
    </span>
  )
}

function Tile({
  icon: Icon,
  tone,
  label,
  loading,
  children,
  hint,
}: {
  icon: LucideIcon
  tone: string
  label: string
  loading: boolean
  children: React.ReactNode
  hint?: string
}) {
  return (
    <Card className="p-5">
      <div className={cn('mb-3 inline-flex rounded-xl p-2.5', tone)}>
        <Icon className="size-5" aria-hidden />
      </div>
      <p className="text-sm text-muted">{label}</p>
      {loading ? (
        <Skeleton className="mt-1 h-9 w-20" />
      ) : (
        <p className="font-display text-3xl font-semibold tabular">{children}</p>
      )}
      {hint && <p className="mt-1 text-xs text-muted tabular">{hint}</p>}
    </Card>
  )
}

/** Owner/administrator KPIs (SPEC FIX-33): centre overview and per-teacher performance. */
export function KpiSection() {
  const { t } = useTranslation()
  const me = useMe()
  const branches = useBranches()
  const [days, setDays] = useState(30)
  const [branchId, setBranchId] = useState('')
  const centreWide = me.data_scope === 'all'
  const filters = { days, branch_id: centreWide && branchId ? branchId : undefined }
  const overview = useDashboardOverview(filters, true)
  const teachers = useTeacherKpis(filters, true)
  const o = overview.data

  return (
    <section aria-labelledby="kpi-title" className="grid gap-4">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <h2 id="kpi-title" className="font-display text-xl font-semibold">
          {t('kpi.title')}
        </h2>
        <div className="flex flex-wrap gap-3">
          {centreWide && (branches.data?.length ?? 0) > 1 && (
            <Field label={t('kpi.branch')} htmlFor="kpi-branch" className="w-48">
              <Select id="kpi-branch" value={branchId} onChange={(e) => setBranchId(e.target.value)}>
                <option value="">{t('kpi.allBranches')}</option>
                {branches.data?.map((b) => (
                  <option key={b.id} value={b.id}>
                    {b.name}
                  </option>
                ))}
              </Select>
            </Field>
          )}
          <Field label={t('activity.period')} htmlFor="kpi-period" className="w-36">
            <Select id="kpi-period" value={days} onChange={(e) => setDays(Number(e.target.value))}>
              {PERIODS.map((d) => (
                <option key={d} value={d}>
                  {t('activity.days', { count: d })}
                </option>
              ))}
            </Select>
          </Field>
        </div>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Tile icon={GraduationCap} tone="bg-accent/15 text-accent" label={t('kpi.activeStudents')} loading={!o}>
          {o?.active_students}
        </Tile>
        <Tile icon={UsersRound} tone="bg-primary/15 text-primary" label={t('kpi.activeGroups')} loading={!o}>
          {o?.active_groups}
        </Tile>
        <Tile
          icon={ClipboardList}
          tone="bg-warning/15 text-warning"
          label={t('kpi.completion')}
          loading={!o}
          hint={
            o &&
            t('kpi.completionHint', {
              done: o.assignment_completion.numerator,
              total: o.assignment_completion.denominator,
            })
          }
        >
          {o && <RatioValue ratio={o.assignment_completion} />}
        </Tile>
        <Tile
          icon={CalendarCheck}
          tone="bg-success/15 text-success"
          label={t('kpi.attendance')}
          loading={!o}
          hint={o && t('kpi.attendanceHint', { done: o.attendance.numerator, total: o.attendance.denominator })}
        >
          {o && <RatioValue ratio={o.attendance} />}
        </Tile>
      </div>

      <TrendsSection branchId={filters.branch_id} />

      <Card className="overflow-hidden">
        <div className="border-b border-border px-5 py-4">
          <h3 className="font-display text-lg font-semibold">{t('kpi.teachers')}</h3>
          <p className="text-xs text-muted">{t('kpi.teachersHint')}</p>
        </div>
        <DataState
          query={teachers}
          isEmpty={(teachers.data ?? []).length === 0}
          emptyIcon={<BookOpen />}
          emptyTitle={t('kpi.noTeachers')}
          skeleton={<RowsSkeleton rows={3} className="h-10" />}
        >
          <Table>
            <thead>
              <tr>
                <Th>{t('kpi.teacher')}</Th>
                <Th className="text-right">{t('kpi.groups')}</Th>
                <Th className="text-right" title={t('kpi.reviewTimeHint')}>
                  {t('kpi.reviewTime')}
                </Th>
                <Th className="text-right">{t('kpi.ungraded')}</Th>
                <Th className="text-right" title={t('kpi.onTimeHint')}>
                  {t('kpi.onTime')}
                </Th>
                <Th className="text-right" title={t('kpi.pacingHint')}>
                  {t('kpi.pacing')}
                </Th>
              </tr>
            </thead>
            <tbody>
              {teachers.data?.map((k) => (
                <tr key={k.teacher_id}>
                  <Td className="font-medium">{k.full_name}</Td>
                  <Td className="text-right tabular">{k.active_groups}</Td>
                  <Td className="text-right tabular">
                    {k.avg_review_hours === null ? (
                      <span className="text-muted">—</span>
                    ) : (
                      formatHours(t, k.avg_review_hours)
                    )}
                    <span className="block text-xs text-muted">{t('kpi.reviews', { count: k.reviews })}</span>
                  </Td>
                  <Td className={cn('text-right tabular', k.ungraded > 0 && 'font-semibold text-warning')}>
                    {k.ungraded}
                  </Td>
                  <Td className="text-right">
                    <RatioValue ratio={k.attendance_on_time} />
                    <span className="block text-xs text-muted tabular">
                      {k.attendance_on_time.numerator}/{k.attendance_on_time.denominator}
                    </span>
                  </Td>
                  <Td className="text-right">
                    <RatioValue ratio={k.releases_vs_plan} />
                    <span className="block text-xs text-muted tabular">
                      {k.releases_vs_plan.numerator}/{k.releases_vs_plan.denominator}
                    </span>
                  </Td>
                </tr>
              ))}
            </tbody>
          </Table>
        </DataState>
      </Card>
    </section>
  )
}
