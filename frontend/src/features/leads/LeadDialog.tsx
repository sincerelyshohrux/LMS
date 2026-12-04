import { ArrowRightLeft, MessageSquarePlus, Phone, UserPlus } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { toast } from 'sonner'

import { GeneratedPasswordDialog } from '@/features/people/GeneratedPasswordDialog'
import { useGroups } from '@/shared/api/academics'
import { useAddLeadNote, useConvertLead, useLead, useSetLeadStatus } from '@/shared/api/growth'
import type { LeadDetail, LeadStatus } from '@/shared/api/types'
import { useAuth } from '@/shared/auth/context'
import { DataState } from '@/shared/components/DataState'
import { errorMessage } from '@/shared/i18n'
import { formatDate, formatDateTime } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { Dialog } from '@/shared/ui/dialog'
import { Field, Input, Select, Skeleton, Textarea } from '@/shared/ui/primitives'
import { PromptDialog } from '@/shared/ui/prompt-dialog'

import { LeadStatusBadge } from './ui'
import { useSyncOnChange } from '@/shared/lib/useSyncOnChange'

const MOVES: Exclude<LeadStatus, 'enrolled'>[] = ['new', 'contacted', 'trial', 'lost']

/** One lead: details, status changes, notes, history and turning it into a student. */
export function LeadDialog({ leadId, onClose }: { leadId: string | null; onClose: () => void }) {
  const { t } = useTranslation()
  const lead = useLead(leadId)
  return (
    <Dialog
      open={leadId !== null}
      onOpenChange={(open) => !open && onClose()}
      title={lead.data?.full_name ?? t('leads.title')}
      size="lg"
    >
      <DataState query={lead} isEmpty={!lead.data} skeleton={<Skeleton className="h-80" />}>
        {lead.data && <LeadBody lead={lead.data} />}
      </DataState>
    </Dialog>
  )
}

function LeadBody({ lead }: { lead: LeadDetail }) {
  const { t } = useTranslation()
  const { can } = useAuth()
  const manage = can('lead.manage')
  const status = useSetLeadStatus(lead.id)
  const note = useAddLeadNote(lead.id)
  const [text, setText] = useState('')
  const [losing, setLosing] = useState(false)
  const [converting, setConverting] = useState(false)
  const open = lead.status !== 'enrolled'

  function move(next: Exclude<LeadStatus, 'enrolled'>, lostReason?: string) {
    status.mutate(
      { status: next, lost_reason: lostReason ?? null },
      {
        onSuccess: () => {
          toast.success(t('leads.statusChanged'))
          setLosing(false)
        },
        onError: (e) => toast.error(errorMessage(e)),
      },
    )
  }

  function addNote(e: FormEvent) {
    e.preventDefault()
    if (!text.trim()) return
    note.mutate(text.trim(), {
      onSuccess: () => setText(''),
      onError: (err) => toast.error(errorMessage(err)),
    })
  }

  return (
    <div className="grid gap-5">
      <dl className="grid gap-3 text-sm sm:grid-cols-2">
        <Info label={t('leads.statusLabel')}>
          <LeadStatusBadge status={lead.status} />
          {lead.lost_reason && <span className="ml-2 text-muted">{lead.lost_reason}</span>}
        </Info>
        <Info label={t('staff.phone')}>
          <a href={`tel:${lead.phone}`} className="inline-flex items-center gap-1.5 text-primary hover:underline">
            <Phone className="size-3.5" aria-hidden /> {lead.phone}
          </a>
        </Info>
        <Info label={t('leads.course')}>{lead.course?.name ?? t('leads.anyCourse')}</Info>
        <Info label={t('leads.source')}>{t(`leads.sources.${lead.source}`)}</Info>
        {lead.trial_group && (
          <Info label={t('leads.trial')}>
            {lead.trial_group.name}
            {lead.trial_date && ` · ${formatDate(lead.trial_date)}`}
          </Info>
        )}
        <Info label={t('leads.created')}>
          {formatDateTime(lead.created_at)}
          {lead.created_by && ` · ${lead.created_by.full_name}`}
        </Info>
        {lead.note && (
          <div className="sm:col-span-2">
            <dt className="text-xs text-muted">{t('leads.note')}</dt>
            <dd className="whitespace-pre-wrap">{lead.note}</dd>
          </div>
        )}
      </dl>

      {manage && open && (
        <div className="grid gap-2">
          <p className="text-xs text-muted">{t('leads.moveTo')}</p>
          <div className="flex flex-wrap gap-2">
            {MOVES.filter((m) => m !== lead.status).map((m) => (
              <Button
                key={m}
                size="sm"
                variant={m === 'lost' ? 'ghost' : 'secondary'}
                loading={status.isPending && status.variables?.status === m}
                onClick={() => (m === 'lost' ? setLosing(true) : move(m))}
              >
                <ArrowRightLeft className="size-3.5" /> {t(`leads.status.${m}`)}
              </Button>
            ))}
            {can('student.create') && (
              <Button size="sm" onClick={() => setConverting(true)}>
                <UserPlus className="size-4" /> {t('leads.convert')}
              </Button>
            )}
          </div>
        </div>
      )}
      {lead.student_id && can('student.view') && (
        <Link to={`/students/${lead.student_id}/progress`} className="text-sm text-primary hover:underline">
          {t('leads.openStudent')}
        </Link>
      )}

      {manage && (
        <form onSubmit={addNote} className="grid gap-2">
          <Field label={t('leads.addNote')} htmlFor="lead-note-new">
            <Textarea
              id="lead-note-new"
              rows={2}
              maxLength={2000}
              value={text}
              onChange={(e) => setText(e.target.value)}
            />
          </Field>
          <Button
            type="submit"
            size="sm"
            variant="secondary"
            className="w-fit"
            disabled={!text.trim()}
            loading={note.isPending}
          >
            <MessageSquarePlus className="size-4" /> {t('leads.addNote')}
          </Button>
        </form>
      )}

      <section aria-labelledby="lead-history" className="grid gap-2">
        <h3 id="lead-history" className="font-display text-base font-semibold">
          {t('leads.history')}
        </h3>
        <ol className="grid gap-2 border-l border-border pl-4">
          {lead.events.map((e) => (
            <li key={e.id} className="relative text-sm">
              <span className="absolute top-1.5 -left-[21px] size-2.5 rounded-full bg-primary/60" aria-hidden />
              <p>
                {e.kind === 'created' && t('leads.events.created')}
                {e.kind === 'note' && <span className="whitespace-pre-wrap">{e.text}</span>}
                {e.kind === 'status' && (
                  <>
                    {t('leads.events.status', {
                      from: e.from_status ? t(`leads.status.${e.from_status}`) : '—',
                      to: e.to_status ? t(`leads.status.${e.to_status}`) : '—',
                    })}
                    {e.text && <span className="text-muted"> — {e.text}</span>}
                  </>
                )}
              </p>
              <p className="text-xs text-muted">
                {formatDateTime(e.created_at)}
                {e.created_by && ` · ${e.created_by.full_name}`}
              </p>
            </li>
          ))}
        </ol>
      </section>

      <PromptDialog
        open={losing}
        onOpenChange={setLosing}
        title={t('leads.lostTitle')}
        label={t('leads.lostReason')}
        maxLength={300}
        loading={status.isPending}
        onSubmit={(reason) => move('lost', reason)}
      />
      <ConvertDialog lead={lead} open={converting} onOpenChange={setConverting} />
    </div>
  )
}

function Info({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}

function ConvertDialog({
  lead,
  open,
  onOpenChange,
}: {
  lead: LeadDetail
  open: boolean
  onOpenChange: (open: boolean) => void
}) {
  const { t } = useTranslation()
  const { can } = useAuth()
  const convert = useConvertLead(lead.id)
  const canJoin = can('group.manage_members')
  const groups = useGroups(
    { status: 'active', limit: 100, offset: 0, ...(lead.course ? { course_id: lead.course.id } : {}) },
    open && canJoin,
  )
  const [username, setUsername] = useState('')
  const [groupId, setGroupId] = useState('')
  const [shown, setShown] = useState<{ name: string; password: string } | null>(null)

  useSyncOnChange([open, lead.trial_group?.id], () => {
    if (open) {
      setUsername('')
      setGroupId(lead.trial_group?.id ?? '')
    }
  })

  function submit(e: FormEvent) {
    e.preventDefault()
    convert.mutate(
      { username: username.trim() || null, group_id: groupId || null },
      {
        onSuccess: (r) => {
          onOpenChange(false)
          toast.success(t('leads.converted'))
          if (r.group_error)
            toast.error(
              t('leads.groupFailed', { reason: t(`errors.${r.group_error}`, { defaultValue: r.group_error }) }),
            )
          if (r.created.generated_password) {
            setShown({ name: r.created.user.full_name, password: r.created.generated_password })
          }
        },
        onError: (err) => toast.error(errorMessage(err)),
      },
    )
  }

  return (
    <>
      <Dialog
        open={open}
        onOpenChange={onOpenChange}
        title={t('leads.convertTitle', { name: lead.full_name })}
        description={t('leads.convertHint')}
        footer={
          <>
            <Button variant="ghost" onClick={() => onOpenChange(false)}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" form="convert-form" loading={convert.isPending}>
              <UserPlus className="size-4" /> {t('leads.convert')}
            </Button>
          </>
        }
      >
        <form id="convert-form" onSubmit={submit} className="grid gap-4">
          <Field label={t('staff.username')} htmlFor="convert-username" hint={t('leads.usernameHint')}>
            <Input
              id="convert-username"
              autoComplete="off"
              maxLength={32}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
            />
          </Field>
          {canJoin && (
            <Field label={t('leads.addToGroup')} htmlFor="convert-group">
              <Select id="convert-group" value={groupId} onChange={(e) => setGroupId(e.target.value)}>
                <option value="">{t('leads.noGroup')}</option>
                {lead.trial_group && !(groups.data?.items ?? []).some((g) => g.id === lead.trial_group?.id) && (
                  <option value={lead.trial_group.id}>{lead.trial_group.name}</option>
                )}
                {(groups.data?.items ?? []).map((g) => (
                  <option key={g.id} value={g.id}>
                    {g.name}
                  </option>
                ))}
              </Select>
            </Field>
          )}
        </form>
      </Dialog>
      <GeneratedPasswordDialog
        password={shown?.password ?? null}
        userName={shown?.name ?? ''}
        onClose={() => setShown(null)}
      />
    </>
  )
}
