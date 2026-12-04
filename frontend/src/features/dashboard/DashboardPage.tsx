import { ArrowRight, Building2, GraduationCap, LogIn, ScrollText, Users, type LucideIcon } from 'lucide-react'
import { motion } from 'motion/react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useAuditLogs, useBranches, useLoginsLast24h, usePeople } from '@/shared/api/queries'
import { useAuth, useMe } from '@/shared/auth/context'
import { AnimatedPage, TiltCard } from '@/shared/components/motion'
import { staggerChild, staggerParent } from '@/shared/components/motion-variants'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { formatDateTime, formatRelative } from '@/shared/lib/utils'
import { KnowledgeCoreScene } from '@/shared/three'
import { Avatar, Card, Skeleton } from '@/shared/ui/primitives'

import { actionLabel } from '../activity/labels'
import { KpiSection } from './KpiSection'

interface MetricQuery {
  data?: number
  isLoading: boolean
  isError: boolean
}

function Stat({
  label,
  query,
  icon: Icon,
  tone,
  to,
  hint,
}: {
  label: string
  query: MetricQuery
  icon: LucideIcon
  tone: string
  to?: string
  hint?: string
}) {
  const { t } = useTranslation()
  const body = (
    <TiltCard className="h-full">
      <Card className="h-full p-5">
        <div className={`mb-4 inline-flex rounded-xl p-2.5 ${tone}`}>
          <Icon className="size-5" />
        </div>
        <p className="text-sm text-muted">{label}</p>
        {query.isLoading ? (
          <Skeleton className="mt-1 h-9 w-20" />
        ) : query.isError || query.data === undefined ? (
          // Unavailable is not zero: show a dash with an explanation.
          <p className="font-display text-3xl font-semibold text-muted" title={t('common.unavailable')}>
            —<span className="sr-only">{t('common.unavailable')}</span>
          </p>
        ) : (
          <p className="tabular font-display text-3xl font-semibold">{query.data}</p>
        )}
        {hint && <p className="mt-1 text-xs text-muted">{hint}</p>}
      </Card>
    </TiltCard>
  )
  return (
    <motion.div variants={staggerChild} className="h-full">
      {to ? (
        <Link to={to} className="block h-full rounded-2xl">
          {body}
        </Link>
      ) : (
        body
      )}
    </motion.div>
  )
}

function total<T extends { total: number }>(q: { data?: T; isLoading: boolean; isError: boolean }): MetricQuery {
  return { data: q.data?.total, isLoading: q.isLoading, isError: q.isError }
}

export function DashboardPage() {
  const { t } = useTranslation()
  const { can } = useAuth()
  const me = useMe()

  // Every count is a scoped server total (limit 1), never estimated from a page of rows.
  const staff = usePeople('staff', { offset: 0, limit: 1 }, can('staff.view'))
  const students = usePeople('students', { offset: 0, limit: 1 }, can('student.view'))
  const branches = useBranches()
  const logins = useLoginsLast24h(can('audit.view'))
  const audit = useAuditLogs({ offset: 0, limit: 8 }, can('audit.view'))

  const firstName = me.full_name.split(' ')[0] ?? me.full_name
  const activeBranches: MetricQuery = {
    data: branches.data?.filter((b) => b.is_active).length,
    isLoading: branches.isLoading,
    isError: branches.isError,
  }

  return (
    <AnimatedPage className="grid gap-6">
      <Card glass className="relative overflow-hidden">
        <div className="relative grid min-h-36 items-center gap-2 px-6 py-6 sm:grid-cols-[1fr_220px] sm:px-8">
          <div>
            <h1 className="font-display text-[26px] leading-tight font-semibold sm:text-[32px]">
              {t('dashboard.greeting', { name: '' })}
              <span className="gradient-text">{firstName}</span>
            </h1>
            <p className="mt-1 text-muted">{t('dashboard.subtitle')}</p>
          </div>
          <KnowledgeCoreScene className="hidden h-36 sm:block" />
        </div>
      </Card>

      <motion.div
        variants={staggerParent}
        initial="hidden"
        animate="show"
        className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4"
      >
        {can('staff.view') && (
          <Stat
            label={t('dashboard.staffCount')}
            query={total(staff)}
            icon={Users}
            tone="bg-primary/15 text-primary"
            to="/staff"
          />
        )}
        {can('student.view') && (
          <Stat
            label={t('dashboard.studentCount')}
            query={total(students)}
            icon={GraduationCap}
            tone="bg-accent/15 text-accent"
            to="/students"
          />
        )}
        {can('branch.view') && (
          <Stat
            label={t('dashboard.branchCount')}
            query={activeBranches}
            icon={Building2}
            tone="bg-success/15 text-success"
            to="/branches"
          />
        )}
        {can('audit.view') && (
          <Stat
            label={t('dashboard.loginsToday')}
            query={logins}
            icon={LogIn}
            tone="bg-warning/15 text-warning"
            to="/activity?tab=logins"
            hint={t('dashboard.loginsHint')}
          />
        )}
      </motion.div>

      {can('dashboard.view') && <KpiSection />}

      {can('audit.view') && (
        <Card className="overflow-hidden">
          <div className="flex items-center justify-between border-b border-border px-5 py-4">
            <h2 className="font-display text-xl font-semibold">{t('dashboard.recentActivity')}</h2>
            <Link to="/activity?tab=actions" className="flex items-center gap-1 text-sm text-primary hover:underline">
              {t('dashboard.seeAll')} <ArrowRight className="size-4" />
            </Link>
          </div>
          <DataState
            query={audit}
            isEmpty={(audit.data?.items.length ?? 0) === 0}
            emptyIcon={<ScrollText />}
            skeleton={<RowsSkeleton rows={4} className="h-10" />}
          >
            <ul className="divide-y divide-border/60">
              {audit.data?.items.map((log, i) => (
                <motion.li
                  key={log.id}
                  initial={{ opacity: 0, y: 6 }}
                  animate={{ opacity: 1, y: 0 }}
                  transition={{ delay: Math.min(i, 5) * 0.04 }}
                  className="flex items-center gap-3 px-5 py-3"
                >
                  <Avatar name={log.actor?.full_name ?? '?'} className="size-8" />
                  <div className="min-w-0 flex-1">
                    <p className="truncate">
                      <span className="font-medium">{log.actor?.full_name ?? '—'}</span>{' '}
                      <span className="text-muted">{actionLabel(t, log.action)}</span>
                    </p>
                    <p className="text-xs text-muted">{log.actor?.role_name}</p>
                  </div>
                  <time
                    className="shrink-0 text-xs text-muted"
                    dateTime={log.created_at}
                    title={formatDateTime(log.created_at)}
                  >
                    {formatRelative(log.created_at)}
                  </time>
                </motion.li>
              ))}
            </ul>
          </DataState>
        </Card>
      )}
    </AnimatedPage>
  )
}
