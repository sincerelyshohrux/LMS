import { Coins, Crown, Plus, Undo2 } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { useAwardCoins, useGroupCoins, useRevokeCoins } from '@/shared/api/rewards'
import type { CoinReason, CoinTx, Group, MemberCoins } from '@/shared/api/types'
import { useAuth, useMe } from '@/shared/auth/context'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { errorMessage } from '@/shared/i18n'
import { cn, formatDateTime } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog, Dialog } from '@/shared/ui/dialog'
import { Avatar, Badge, Card, Field, Input, Select } from '@/shared/ui/primitives'

import { CoinAmount } from './ui'
import { useSyncOnChange } from '@/shared/lib/useSyncOnChange'

const REASONS: CoinReason[] = ['homework', 'attendance', 'activity', 'other']
const QUICK = [1, 2, 5, 10]

/** Teachers reward students of this group with coins and can take a mistaken award back. */
export function GroupCoinsTab({ group }: { group: Group }) {
  const { t } = useTranslation()
  const coins = useGroupCoins(group.id)
  const [target, setTarget] = useState<MemberCoins | null>(null)
  const open = group.status === 'planned' || group.status === 'active'
  // Top earners in this group first, so the class ranking is visible at a glance.
  const members = [...(coins.data?.members ?? [])].sort(
    (a, b) => b.earned_in_group - a.earned_in_group || a.student.full_name.localeCompare(b.student.full_name),
  )
  const top = members[0]?.earned_in_group ?? 0

  return (
    <div className="grid gap-4 lg:grid-cols-[minmax(0,3fr)_minmax(0,2fr)]">
      <Card className="grid content-start gap-3 p-4 sm:p-5">
        <h3 className="font-display text-lg font-semibold">{t('rewards.groupMembers')}</h3>
        <DataState
          query={coins}
          isEmpty={members.length === 0}
          emptyIcon={<Coins />}
          emptyTitle={t('rewards.noMembers')}
          skeleton={<RowsSkeleton rows={4} className="h-14" />}
        >
          <ul className="grid gap-2">
            {members.map((m) => (
              <li
                key={m.student.id}
                className="flex items-center gap-3 rounded-xl border border-border/70 bg-surface-2/30 px-3 py-2.5"
              >
                <Avatar name={m.student.full_name} className="size-9" />
                {top > 0 && m.earned_in_group === top && (
                  <Crown className="-ml-1 size-4 shrink-0 text-warning" aria-label={t('rewards.topEarner')} />
                )}
                <div className="min-w-0 flex-1">
                  <p className="truncate font-medium">{m.student.full_name}</p>
                  <p className="text-xs text-muted">{t('rewards.earnedHere', { count: m.earned_in_group })}</p>
                </div>
                <CoinAmount value={m.balance} className="text-base" />
                {open && (
                  <Button size="sm" variant="secondary" onClick={() => setTarget(m)} aria-label={t('rewards.award')}>
                    <Plus /> <span className="hidden sm:inline">{t('rewards.award')}</span>
                  </Button>
                )}
              </li>
            ))}
          </ul>
        </DataState>
      </Card>
      <RecentAwards groupId={group.id} items={coins.data?.recent ?? []} loading={coins.isLoading} />
      <AwardDialog groupId={group.id} member={target} onClose={() => setTarget(null)} />
    </div>
  )
}

function RecentAwards({ groupId, items, loading }: { groupId: string; items: CoinTx[]; loading: boolean }) {
  const { t } = useTranslation()
  const { can } = useAuth()
  const me = useMe()
  const revoke = useRevokeCoins(groupId)
  const [confirm, setConfirm] = useState<CoinTx | null>(null)
  const manager = can('reward.manage')

  return (
    <Card className="grid content-start gap-3 p-4 sm:p-5">
      <h3 className="font-display text-lg font-semibold">{t('rewards.recent')}</h3>
      {loading ? (
        <RowsSkeleton rows={3} className="h-12" />
      ) : items.length === 0 ? (
        <p className="text-sm text-muted">{t('rewards.noRecent')}</p>
      ) : (
        <ul className="grid gap-2">
          {items.map((tx) => {
            const mayRevoke = tx.kind === 'award' && !tx.revoked && (manager || tx.created_by?.id === me.id)
            return (
              <li key={tx.id} className={cn('flex items-start gap-2 text-sm', tx.revoked && 'opacity-55')}>
                <CoinAmount value={tx.amount} signed className="mt-0.5 w-12 shrink-0" />
                <div className="min-w-0 flex-1">
                  <p className="truncate">
                    <span className={cn('font-medium', tx.revoked && 'line-through')}>{tx.student?.full_name}</span>
                    {tx.reason && <span className="text-muted"> · {t(`rewards.reasons.${tx.reason}`)}</span>}
                  </p>
                  {tx.note && <p className="truncate text-xs text-muted">«{tx.note}»</p>}
                  <p className="text-xs text-muted">
                    {tx.auto ? t('rewards.autoBy') : tx.created_by?.full_name} ·{' '}
                    <span className="tabular">{formatDateTime(tx.created_at)}</span>
                  </p>
                </div>
                {tx.revoked && <Badge>{t('rewards.revoked')}</Badge>}
                {mayRevoke && (
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => setConfirm(tx)}
                    aria-label={t('rewards.revoke')}
                    title={t('rewards.revoke')}
                  >
                    <Undo2 />
                  </Button>
                )}
              </li>
            )
          })}
        </ul>
      )}
      <ConfirmDialog
        open={confirm !== null}
        onOpenChange={(o) => !o && setConfirm(null)}
        title={t('rewards.revokeTitle')}
        description={t('rewards.revokeText', { count: confirm?.amount ?? 0, name: confirm?.student?.full_name ?? '' })}
        confirmLabel={t('rewards.revoke')}
        danger
        loading={revoke.isPending}
        onConfirm={() =>
          confirm &&
          revoke.mutate(confirm.id, {
            onSuccess: () => {
              toast.success(t('rewards.revokedToast'))
              setConfirm(null)
            },
            onError: (e) => toast.error(errorMessage(e)),
          })
        }
      />
    </Card>
  )
}

function AwardDialog({
  groupId,
  member,
  onClose,
}: {
  groupId: string
  member: MemberCoins | null
  onClose: () => void
}) {
  const { t } = useTranslation()
  const award = useAwardCoins(groupId)
  const [amount, setAmount] = useState('1')
  const [reason, setReason] = useState<CoinReason>('activity')
  const [note, setNote] = useState('')

  useSyncOnChange([member], () => {
    if (!member) return
    setAmount('1')
    setReason('activity')
    setNote('')
  })

  const value = Number(amount)
  const valid = Number.isInteger(value) && value >= 1 && value <= 100

  function submit(e: FormEvent) {
    e.preventDefault()
    if (!member || !valid) return
    award.mutate(
      { student_id: member.student.id, amount: value, reason, note: note.trim() || null },
      {
        onSuccess: () => {
          toast.success(t('rewards.awardedToast', { count: value, name: member.student.full_name }))
          onClose()
        },
        onError: (err) => toast.error(errorMessage(err)),
      },
    )
  }

  return (
    <Dialog
      open={member !== null}
      onOpenChange={(o) => !o && onClose()}
      title={t('rewards.awardTitle')}
      description={member?.student.full_name}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="award-form" disabled={!valid} loading={award.isPending}>
            <Coins /> {t('rewards.award')}
          </Button>
        </>
      }
    >
      <form id="award-form" onSubmit={submit} className="grid gap-4">
        <Field label={t('rewards.amount')} htmlFor="aw-amount" hint={t('rewards.amountHint')}>
          <div className="flex flex-wrap items-center gap-2">
            {QUICK.map((q) => (
              <Button
                key={q}
                type="button"
                size="sm"
                variant={value === q ? 'primary' : 'secondary'}
                onClick={() => setAmount(String(q))}
                aria-pressed={value === q}
              >
                +{q}
              </Button>
            ))}
            <Input
              id="aw-amount"
              type="number"
              inputMode="numeric"
              min={1}
              max={100}
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              className="w-24"
            />
          </div>
        </Field>
        <Field label={t('rewards.reason')} htmlFor="aw-reason">
          <Select id="aw-reason" value={reason} onChange={(e) => setReason(e.target.value as CoinReason)}>
            {REASONS.map((r) => (
              <option key={r} value={r}>
                {t(`rewards.reasons.${r}`)}
              </option>
            ))}
          </Select>
        </Field>
        <Field label={t('rewards.note')} htmlFor="aw-note">
          <Input id="aw-note" value={note} maxLength={300} onChange={(e) => setNote(e.target.value)} />
        </Field>
      </form>
    </Dialog>
  )
}
