import { Activity, Bug, CheckCircle2, ChevronDown, LogIn, ScrollText, Users, X, XCircle } from 'lucide-react'
import { AnimatePresence, motion } from 'motion/react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'

import { useAuditLogs, useBranches, useLoginHistory, useStaffActivity, useStaffMember } from '@/shared/api/queries'
import type { AuditLog, StaffActivity } from '@/shared/api/types'
import { useAuth } from '@/shared/auth/AuthProvider'
import { DataState } from '@/shared/components/DataState'
import { AnimatedPage } from '@/shared/components/motion'
import { PageHeader } from '@/shared/components/PageHeader'
import { PAGE_SIZE, Pagination } from '@/shared/components/Pagination'
import { cn, formatDateTime, formatRelative } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import {
  Avatar,
  Badge,
  Card,
  Field,
  Input,
  Select,
  Table,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
  Td,
  Th,
} from '@/shared/ui/primitives'

import { ErrorsTab } from './ErrorsTab'
import { actionLabel, deviceLabel, failureLabel } from './labels'

type Tab = 'staff' | 'logins' | 'actions' | 'errors'
const TABS: Tab[] = ['staff', 'logins', 'actions', 'errors']

/** A calendar day in Tashkent (UTC+5, no DST) as an ISO instant for the API. */
function dayStart(d: string): string | undefined {
  return d ? `${d}T00:00:00+05:00` : undefined
}
function dayEnd(d: string): string | undefined {
  return d ? `${d}T23:59:59+05:00` : undefined
}

function DateRange({ from, to, onChange }: { from: string; to: string; onChange: (from: string, to: string) => void }) {
  const { t } = useTranslation()
  return (
    <>
      <Field label={t('activity.dateFrom')} htmlFor="date-from" className="flex-[1_1_9rem]">
        <Input
          id="date-from"
          type="date"
          value={from}
          max={to || undefined}
          onChange={(e) => onChange(e.target.value, to)}
        />
      </Field>
      <Field label={t('activity.dateTo')} htmlFor="date-to" className="flex-[1_1_9rem]">
        <Input
          id="date-to"
          type="date"
          value={to}
          min={from || undefined}
          onChange={(e) => onChange(from, e.target.value)}
        />
      </Field>
    </>
  )
}

// ---------------------------------------------------------------------------
// Staff summary
// ---------------------------------------------------------------------------

function StaffTab({ onPick }: { onPick: (a: StaffActivity) => void }) {
  const { t } = useTranslation()
  const [days, setDays] = useState(7)
  const query = useStaffActivity(days)
  const rows = [...(query.data ?? [])].sort(
    (a, b) => (b.last_login_at ?? '').localeCompare(a.last_login_at ?? '') || b.actions - a.actions,
  )
  const max = Math.max(1, ...rows.map((r) => r.actions))

  return (
    <Card className="overflow-hidden">
      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-border p-4">
        <Field label={t('activity.period')} htmlFor="period" className="w-40">
          <Select id="period" value={days} onChange={(e) => setDays(Number(e.target.value))}>
            {[1, 7, 30, 90].map((d) => (
              <option key={d} value={d}>
                {t('activity.days', { count: d })}
              </option>
            ))}
          </Select>
        </Field>
      </div>
      <DataState query={query} isEmpty={rows.length === 0} emptyIcon={<Users />}>
        <Table>
          <thead>
            <tr>
              <Th>{t('activity.user')}</Th>
              <Th>{t('staff.lastLogin')}</Th>
              <Th className="text-right">{t('activity.logins')}</Th>
              <Th className="text-right">{t('activity.failed')}</Th>
              <Th>{t('activity.actions')}</Th>
              <Th>{t('activity.lastAction')}</Th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.user_id} className="transition-colors hover:bg-surface-2/40">
                <Td>
                  {/* A real button, so the row action works from the keyboard. */}
                  <button
                    type="button"
                    onClick={() => onPick(r)}
                    className="flex cursor-pointer items-center gap-3 rounded-lg text-left"
                    aria-label={`${r.full_name}: ${t('activity.viewHistory')}`}
                  >
                    <Avatar name={r.full_name} className="size-8" />
                    <span className="min-w-0">
                      <span className="block truncate font-medium">
                        {r.full_name}
                        {!r.is_active && <Badge className="ml-2">{t('common.inactive')}</Badge>}
                      </span>
                      <span className="block text-xs text-muted">{r.role_name}</span>
                    </span>
                  </button>
                </Td>
                <Td className="text-muted" title={formatDateTime(r.last_login_at)}>
                  {r.last_login_at ? formatRelative(r.last_login_at) : t('staff.neverLoggedIn')}
                </Td>
                <Td className="text-right">{r.logins}</Td>
                <Td className={cn('text-right', r.failed_logins > 0 && 'font-semibold text-danger')}>
                  {r.failed_logins}
                </Td>
                <Td>
                  <div className="flex items-center gap-2">
                    <div className="h-1.5 w-24 overflow-hidden rounded-full bg-surface-2" aria-hidden>
                      <motion.div
                        initial={{ width: 0 }}
                        animate={{ width: `${(r.actions / max) * 100}%` }}
                        transition={{ duration: 0.5, ease: 'easeOut' }}
                        className="h-full rounded-full bg-gradient-to-r from-primary to-accent"
                      />
                    </div>
                    <span className="text-xs">{r.actions}</span>
                  </div>
                </Td>
                <Td className="text-muted" title={formatDateTime(r.last_action_at)}>
                  {r.last_action_at ? formatRelative(r.last_action_at) : '—'}
                </Td>
              </tr>
            ))}
          </tbody>
        </Table>
      </DataState>
    </Card>
  )
}

// ---------------------------------------------------------------------------
// Login history
// ---------------------------------------------------------------------------

function LoginsTab({ userId }: { userId: string | undefined }) {
  const { t } = useTranslation()
  const [result, setResult] = useState<'' | 'true' | 'false'>('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [offset, setOffset] = useState(0)
  const query = useLoginHistory({
    user_id: userId,
    success: result === '' ? undefined : result === 'true',
    date_from: dayStart(from),
    date_to: dayEnd(to),
    offset,
    limit: PAGE_SIZE,
  })
  const rows = query.data?.items ?? []
  const filtered = result !== '' || from !== '' || to !== ''

  return (
    <Card className="overflow-hidden">
      <div className="flex flex-wrap items-end gap-3 border-b border-border p-4">
        <Field label={t('activity.result')} htmlFor="login-result" className="flex-[1_1_12rem]">
          <Select
            id="login-result"
            value={result}
            onChange={(e) => {
              setResult(e.target.value as typeof result)
              setOffset(0)
            }}
          >
            <option value="">{t('common.all')}</option>
            <option value="true">{t('activity.onlySuccess')}</option>
            <option value="false">{t('activity.onlyFailed')}</option>
          </Select>
        </Field>
        <DateRange
          from={from}
          to={to}
          onChange={(f, tt) => {
            setFrom(f)
            setTo(tt)
            setOffset(0)
          }}
        />
      </div>
      <DataState
        query={query}
        isEmpty={rows.length === 0}
        filtered={filtered}
        onClearFilters={() => {
          setResult('')
          setFrom('')
          setTo('')
        }}
        emptyIcon={<LogIn />}
      >
        <Table>
          <thead>
            <tr>
              <Th>{t('activity.time')}</Th>
              <Th>{t('activity.user')}</Th>
              <Th>{t('activity.result')}</Th>
              <Th>{t('activity.ip')}</Th>
              <Th>{t('activity.device')}</Th>
            </tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.id}>
                <Td className="whitespace-nowrap text-muted">
                  <time dateTime={r.created_at}>{formatDateTime(r.created_at)}</time>
                </Td>
                <Td>
                  <p className="font-medium">{r.user?.full_name ?? r.attempted_identifier}</p>
                  <p className="text-xs text-muted">{r.user ? r.user.role_name : r.attempted_identifier}</p>
                </Td>
                <Td>
                  {r.success ? (
                    <Badge tone="success">
                      <CheckCircle2 className="size-3" aria-hidden /> {t('activity.success')}
                    </Badge>
                  ) : (
                    <Badge tone="danger">
                      <XCircle className="size-3" aria-hidden />{' '}
                      {failureLabel(t, r.failure_reason) || t('activity.failure')}
                    </Badge>
                  )}
                </Td>
                <Td className="font-mono text-xs text-muted">{r.ip ?? '—'}</Td>
                <Td className="text-xs text-muted" title={r.user_agent ?? ''}>
                  {deviceLabel(r.user_agent)}
                </Td>
              </tr>
            ))}
          </tbody>
        </Table>
      </DataState>
      <Pagination offset={offset} total={query.data?.total ?? 0} onChange={setOffset} />
    </Card>
  )
}

// ---------------------------------------------------------------------------
// Audit log
// ---------------------------------------------------------------------------

function ChangesView({ log }: { log: AuditLog }) {
  if (!log.changes || Object.keys(log.changes).length === 0) return null
  return (
    <pre className="mt-2 max-h-64 overflow-auto rounded-xl border border-border bg-bg/60 p-3 text-xs leading-relaxed">
      {JSON.stringify(log.changes, null, 2)}
    </pre>
  )
}

function ActionsTab({
  userId,
  actors,
  onActorChange,
}: {
  userId: string | undefined
  actors: StaffActivity[]
  onActorChange: (id: string | null) => void
}) {
  const { t } = useTranslation()
  const { me, can } = useAuth()
  const branches = useBranches()
  const showBranch = me?.data_scope === 'all' && can('branch.view')
  const [action, setAction] = useState('')
  const [branchId, setBranchId] = useState('')
  const [from, setFrom] = useState('')
  const [to, setTo] = useState('')
  const [offset, setOffset] = useState(0)
  const [open, setOpen] = useState<number | null>(null)
  const query = useAuditLogs({
    actor_id: userId,
    action: action || undefined,
    branch_id: branchId || undefined,
    date_from: dayStart(from),
    date_to: dayEnd(to),
    offset,
    limit: PAGE_SIZE,
  })
  const rows = query.data?.items ?? []
  const actionNames = t('activity.actionNames', { returnObjects: true }) as Record<string, string>
  const filtered = Boolean(userId) || action !== '' || branchId !== '' || from !== '' || to !== ''

  function reset() {
    setAction('')
    setBranchId('')
    setFrom('')
    setTo('')
    setOffset(0)
    onActorChange(null)
  }

  return (
    <Card className="overflow-hidden">
      <div className="flex flex-wrap items-end gap-3 border-b border-border p-4">
        <Field label={t('activity.actor')} htmlFor="audit-actor" className="flex-[1_1_12rem]">
          <Select
            id="audit-actor"
            value={userId ?? ''}
            onChange={(e) => {
              setOffset(0)
              onActorChange(e.target.value || null)
            }}
          >
            <option value="">{t('common.all')}</option>
            {userId && !actors.some((a) => a.user_id === userId) && (
              <option value={userId}>{t('activity.selectedUser')}</option>
            )}
            {actors.map((a) => (
              <option key={a.user_id} value={a.user_id}>
                {a.full_name}
              </option>
            ))}
          </Select>
        </Field>
        <Field label={t('activity.actionFilter')} htmlFor="audit-action" className="flex-[1_1_12rem]">
          <Select
            id="audit-action"
            value={action}
            onChange={(e) => {
              setAction(e.target.value)
              setOffset(0)
            }}
          >
            <option value="">{t('common.all')}</option>
            {Object.entries(actionNames).map(([code, label]) => (
              <option key={code} value={code}>
                {label}
              </option>
            ))}
          </Select>
        </Field>
        {showBranch && (
          <Field label={t('staff.branch')} htmlFor="audit-branch" className="flex-[1_1_10rem]">
            <Select
              id="audit-branch"
              value={branchId}
              onChange={(e) => {
                setBranchId(e.target.value)
                setOffset(0)
              }}
            >
              <option value="">{t('common.all')}</option>
              {(branches.data ?? []).map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </Select>
          </Field>
        )}
        <DateRange
          from={from}
          to={to}
          onChange={(f, tt) => {
            setFrom(f)
            setTo(tt)
            setOffset(0)
          }}
        />
      </div>
      <DataState
        query={query}
        isEmpty={rows.length === 0}
        filtered={filtered}
        onClearFilters={reset}
        emptyIcon={<ScrollText />}
      >
        <ul className="divide-y divide-border/60">
          {rows.map((log) => {
            const expanded = open === log.id
            const hasDetails = Boolean(log.changes && Object.keys(log.changes).length > 0)
            const panelId = `audit-${log.id}`
            return (
              <li key={log.id} className="px-4 py-3">
                <button
                  type="button"
                  disabled={!hasDetails}
                  aria-expanded={hasDetails ? expanded : undefined}
                  aria-controls={hasDetails ? panelId : undefined}
                  onClick={() => setOpen(expanded ? null : log.id)}
                  className="flex w-full cursor-pointer items-center gap-3 rounded-lg text-left disabled:cursor-default"
                >
                  <Avatar name={log.actor?.full_name ?? '?'} className="size-8" />
                  <div className="min-w-0 flex-1">
                    <p>
                      <span className="font-medium">{log.actor?.full_name ?? '—'}</span>{' '}
                      <span className="text-muted">{actionLabel(t, log.action)}</span>
                    </p>
                    <p className="truncate text-xs text-muted">
                      {log.actor?.role_name} · {log.entity_type}
                      {log.ip && ` · ${log.ip}`}
                    </p>
                  </div>
                  <time
                    className="shrink-0 text-xs text-muted"
                    dateTime={log.created_at}
                    title={formatDateTime(log.created_at)}
                  >
                    {formatRelative(log.created_at)}
                  </time>
                  {hasDetails && (
                    <ChevronDown
                      className={cn('size-4 text-muted transition-transform', expanded && 'rotate-180')}
                      aria-hidden
                    />
                  )}
                </button>
                <AnimatePresence initial={false}>
                  {expanded && (
                    <motion.div
                      id={panelId}
                      initial={{ height: 0, opacity: 0 }}
                      animate={{ height: 'auto', opacity: 1 }}
                      exit={{ height: 0, opacity: 0 }}
                      className="overflow-hidden"
                    >
                      <ChangesView log={log} />
                    </motion.div>
                  )}
                </AnimatePresence>
              </li>
            )
          })}
        </ul>
      </DataState>
      <Pagination offset={offset} total={query.data?.total ?? 0} onChange={setOffset} />
    </Card>
  )
}

// ---------------------------------------------------------------------------
// Page
// ---------------------------------------------------------------------------

export function ActivityPage() {
  const { t } = useTranslation()
  const [params, setParams] = useSearchParams()
  // Only an opaque user ID ever goes into the URL; the name is resolved from data.
  const userId = params.get('user') ?? undefined
  const rawTab = params.get('tab') as Tab | null
  const tab: Tab = rawTab && TABS.includes(rawTab) ? rawTab : userId ? 'logins' : 'staff'
  const actors = useStaffActivity(90)
  const member = useStaffMember(userId)
  const userName = actors.data?.find((a) => a.user_id === userId)?.full_name ?? member.data?.full_name

  function update(next: Record<string, string | null>) {
    const p = new URLSearchParams(params)
    for (const [k, v] of Object.entries(next)) {
      if (v === null) p.delete(k)
      else p.set(k, v)
    }
    setParams(p, { replace: true })
  }

  return (
    <AnimatedPage>
      <PageHeader title={t('activity.title')} subtitle={t('activity.subtitle')} />
      <Tabs value={tab} onValueChange={(v) => update({ tab: v })} className="grid gap-4">
        <div className="flex flex-wrap items-center gap-3">
          <TabsList>
            <TabsTrigger value="staff">
              <Activity className="size-4" aria-hidden /> {t('activity.tabStaff')}
            </TabsTrigger>
            <TabsTrigger value="logins">
              <LogIn className="size-4" aria-hidden /> {t('activity.tabLogins')}
            </TabsTrigger>
            <TabsTrigger value="actions">
              <ScrollText className="size-4" aria-hidden /> {t('activity.tabActions')}
            </TabsTrigger>
            <TabsTrigger value="errors">
              <Bug className="size-4" aria-hidden /> {t('monitoring.tab')}
            </TabsTrigger>
          </TabsList>
          {userId && tab !== 'staff' && (
            <Badge tone="primary" className="gap-2 py-1 pr-1">
              {t('activity.filteredBy', { name: userName ?? t('activity.selectedUser') })}
              <Button
                variant="ghost"
                size="icon"
                className="size-6"
                aria-label={t('common.clearFilters')}
                onClick={() => update({ user: null })}
              >
                <X className="size-3.5" />
              </Button>
            </Badge>
          )}
        </div>
        <TabsContent value="staff">
          <StaffTab onPick={(a) => update({ user: a.user_id, tab: 'logins' })} />
        </TabsContent>
        <TabsContent value="logins">
          <LoginsTab key={userId ?? 'all'} userId={userId} />
        </TabsContent>
        <TabsContent value="actions">
          <ActionsTab userId={userId} actors={actors.data ?? []} onActorChange={(id) => update({ user: id })} />
        </TabsContent>
        <TabsContent value="errors">
          <ErrorsTab />
        </TabsContent>
      </Tabs>
    </AnimatedPage>
  )
}
