import { Plus, Search, Target } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useLeadBoard, useLeads } from '@/shared/api/growth'
import type { LeadStatus } from '@/shared/api/types'
import { useAuth } from '@/shared/auth/context'
import { DataState } from '@/shared/components/DataState'
import { AnimatedPage } from '@/shared/components/motion'
import { PageHeader } from '@/shared/components/PageHeader'
import { PAGE_SIZE, Pagination } from '@/shared/components/Pagination'
import { useDebounce } from '@/shared/hooks/useDebounce'
import { cn, formatRelative } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { Card, Input, Label, Switch, Table, Td, Th } from '@/shared/ui/primitives'

import { LeadDialog } from './LeadDialog'
import { LeadFormDialog } from './LeadFormDialog'
import { STATUSES } from './constants'
import { LeadStatusBadge } from './ui'

/** Enquiries from people who may become students, from first contact to enrolment. */
export function LeadsPage() {
  const { t } = useTranslation()
  const { can } = useAuth()
  const [status, setStatus] = useState<LeadStatus | ''>('')
  const [search, setSearch] = useState('')
  const [mine, setMine] = useState(false)
  const [offset, setOffset] = useState(0)
  const [openId, setOpenId] = useState<string | null>(null)
  const [creating, setCreating] = useState(false)
  const q = useDebounce(search.trim())
  const board = useLeadBoard()
  const leads = useLeads({ status, search: q, mine, offset, limit: PAGE_SIZE })
  const filtered = Boolean(status || q || mine)

  function pick(next: LeadStatus | '') {
    setStatus(next)
    setOffset(0)
  }

  return (
    <AnimatedPage>
      <PageHeader
        title={t('leads.title')}
        subtitle={t('leads.subtitle')}
        actions={
          can('lead.manage') && (
            <Button onClick={() => setCreating(true)}>
              <Plus className="size-4" /> {t('leads.new')}
            </Button>
          )
        }
      />

      <div className="mb-4 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-6">
        {STATUSES.map((s) => (
          <button
            key={s}
            type="button"
            aria-pressed={status === s}
            onClick={() => pick(status === s ? '' : s)}
            className={cn(
              'panel rounded-2xl p-3 text-left transition-colors hover:border-primary/40 focus-visible:ring-4 focus-visible:ring-primary/30 focus-visible:outline-none',
              status === s && 'border-primary/60 bg-primary/5',
            )}
          >
            <LeadStatusBadge status={s} />
            <p className="mt-2 font-display text-2xl font-semibold tabular">{board.data?.counts[s] ?? '—'}</p>
          </button>
        ))}
        <Card className="p-3">
          <p className="text-xs text-muted">{t('leads.conversion')}</p>
          <p className="mt-2 font-display text-2xl font-semibold tabular">
            {board.data?.conversion_90d === null || board.data === undefined ? '—' : `${board.data.conversion_90d}%`}
          </p>
          <p className="text-xs text-muted">{t('leads.conversionHint')}</p>
        </Card>
      </div>

      <Card>
        <div className="flex flex-wrap items-center gap-3 border-b border-border/70 p-3">
          <div className="relative min-w-56 flex-1">
            <Search
              className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted"
              aria-hidden
            />
            <Input
              aria-label={t('leads.search')}
              placeholder={t('leads.search')}
              value={search}
              onChange={(e) => {
                setSearch(e.target.value)
                setOffset(0)
              }}
              className="pl-9"
            />
          </div>
          <div className="flex items-center gap-2">
            <Switch
              id="leads-mine"
              checked={mine}
              onCheckedChange={(v) => {
                setMine(v)
                setOffset(0)
              }}
            />
            <Label htmlFor="leads-mine">{t('leads.mine')}</Label>
          </div>
        </div>
        <DataState
          query={leads}
          isEmpty={(leads.data?.items.length ?? 0) === 0}
          filtered={filtered}
          onClearFilters={() => {
            pick('')
            setSearch('')
            setMine(false)
          }}
          emptyIcon={<Target />}
          emptyTitle={t('leads.empty')}
        >
          <div className="overflow-x-auto">
            <Table>
              <thead>
                <tr>
                  <Th>{t('leads.name')}</Th>
                  <Th>{t('staff.phone')}</Th>
                  <Th>{t('leads.course')}</Th>
                  <Th>{t('leads.statusLabel')}</Th>
                  <Th>{t('leads.source')}</Th>
                  <Th>{t('leads.assigned')}</Th>
                  <Th>{t('leads.created')}</Th>
                </tr>
              </thead>
              <tbody>
                {leads.data?.items.map((l) => (
                  <tr key={l.id} className="hover:bg-surface-2/40">
                    <Td>
                      <button
                        type="button"
                        onClick={() => setOpenId(l.id)}
                        className="text-left font-medium hover:text-primary focus-visible:underline focus-visible:outline-none"
                      >
                        {l.full_name}
                      </button>
                    </Td>
                    <Td className="tabular whitespace-nowrap">{l.phone}</Td>
                    <Td className="text-muted">{l.course?.name ?? '—'}</Td>
                    <Td>
                      <LeadStatusBadge status={l.status} />
                    </Td>
                    <Td className="text-muted">{t(`leads.sources.${l.source}`)}</Td>
                    <Td className="text-muted">{l.assigned_to?.full_name ?? '—'}</Td>
                    <Td className="text-muted whitespace-nowrap">{formatRelative(l.created_at)}</Td>
                  </tr>
                ))}
              </tbody>
            </Table>
          </div>
        </DataState>
        <Pagination offset={offset} total={leads.data?.total ?? 0} onChange={setOffset} />
      </Card>

      <LeadFormDialog open={creating} onOpenChange={setCreating} onCreated={setOpenId} />
      <LeadDialog leadId={openId} onClose={() => setOpenId(null)} />
    </AnimatedPage>
  )
}
