import { ArrowLeft, Coins, Gift, History, Trophy } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { toast } from 'sonner'

import { LeaderList, PeriodSelect } from '@/features/rewards/Leaderboard'
import { StockBadge } from '@/features/rewards/RewardsPage'
import { CoinAmount, RedemptionStatusBadge, RewardImage } from '@/features/rewards/ui'
import {
  useCancelRedemption,
  useCoinsEnabled,
  useMyCoins,
  useMyLeaderboard,
  useRedeem,
  useRewards,
} from '@/shared/api/rewards'
import type { CoinTx, LeaderPeriod, Reward } from '@/shared/api/types'
import { useMe } from '@/shared/auth/AuthProvider'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { errorMessage } from '@/shared/i18n'
import { formatDateTime } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/dialog'
import { Card, EmptyState } from '@/shared/ui/primitives'

import { CabinetShell } from './CabinetShell'

/** The student's coins: balance, the prize shop, their requests and history. */
export function StudentRewardsPage() {
  const { t } = useTranslation()
  const enabled = useCoinsEnabled()
  const mine = useMyCoins(enabled)
  const rewards = useRewards(enabled)
  const redeem = useRedeem()
  const cancel = useCancelRedemption()
  const [buying, setBuying] = useState<Reward | null>(null)
  const balance = mine.data?.balance ?? 0
  const shop = rewards.data ?? []
  const pending = (mine.data?.redemptions ?? []).filter((r) => r.status === 'pending')

  return (
    <CabinetShell>
      <Link to="/cabinet" className="inline-flex w-fit items-center gap-1.5 text-sm text-muted hover:text-text">
        <ArrowLeft className="size-4" /> {t('common.back')}
      </Link>
      {!enabled ? (
        <EmptyState icon={<Gift />} title={t('rewards.offForStudents')} />
      ) : (
        <>
          <Card glass className="flex items-center gap-4 p-5">
            <div className="rounded-2xl bg-warning/15 p-3 text-warning">
              <Coins className="size-7" aria-hidden />
            </div>
            <div>
              <p className="text-sm text-muted">{t('rewards.myBalance')}</p>
              <p className="font-display text-3xl font-semibold tabular">{balance}</p>
            </div>
          </Card>

          {pending.length > 0 && (
            <section aria-labelledby="pending-title" className="grid gap-3">
              <h2 id="pending-title" className="font-display text-xl font-semibold">
                {t('rewards.myRequests')}
              </h2>
              <ul className="grid gap-2">
                {pending.map((r) => (
                  <li key={r.id}>
                    <Card className="flex items-center gap-3 p-3">
                      <RewardImage url={r.image_url} alt="" className="size-12 shrink-0 rounded-lg" />
                      <div className="min-w-0 flex-1">
                        <p className="truncate font-medium">{r.reward_title}</p>
                        <p className="text-xs text-muted">{t('rewards.waitHint')}</p>
                      </div>
                      <Button
                        size="sm"
                        variant="ghost"
                        loading={cancel.isPending && cancel.variables === r.id}
                        onClick={() =>
                          cancel.mutate(r.id, {
                            onSuccess: () => toast.success(t('rewards.cancelledToast')),
                            onError: (e) => toast.error(errorMessage(e)),
                          })
                        }
                      >
                        {t('common.cancel')}
                      </Button>
                    </Card>
                  </li>
                ))}
              </ul>
            </section>
          )}

          <section aria-labelledby="shop-title" className="grid gap-3">
            <h2 id="shop-title" className="font-display text-xl font-semibold">
              {t('rewards.shop')}
            </h2>
            <DataState
              query={rewards}
              isEmpty={shop.length === 0}
              emptyIcon={<Gift />}
              emptyTitle={t('rewards.shopEmpty')}
              skeleton={<RowsSkeleton rows={2} className="h-40" />}
            >
              <ul className="grid grid-cols-2 gap-3">
                {shop.map((r) => {
                  const short = r.price - balance
                  const soldOut = r.stock === 0
                  return (
                    <li key={r.id}>
                      <Card className="grid h-full grid-rows-[auto_1fr] overflow-hidden">
                        <RewardImage url={r.image_url} alt={r.title} className="aspect-[4/3] w-full" />
                        <div className="grid content-between gap-2 p-3">
                          <div className="grid gap-1">
                            <p className="line-clamp-2 font-medium">{r.title}</p>
                            {r.description && <p className="line-clamp-2 text-xs text-muted">{r.description}</p>}
                          </div>
                          <div className="grid gap-2">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <CoinAmount value={r.price} />
                              {r.stock !== null && <StockBadge stock={r.stock} />}
                            </div>
                            <Button size="sm" disabled={short > 0 || soldOut} onClick={() => setBuying(r)}>
                              {soldOut
                                ? t('rewards.outOfStock')
                                : short > 0
                                  ? t('rewards.needMore', { count: short })
                                  : t('rewards.get')}
                            </Button>
                          </div>
                        </div>
                      </Card>
                    </li>
                  )
                })}
              </ul>
            </DataState>
          </section>

          <MyRanking />

          <section aria-labelledby="history-title" className="grid gap-3">
            <h2 id="history-title" className="font-display text-xl font-semibold">
              {t('rewards.history')}
            </h2>
            <DataState
              query={mine}
              isEmpty={(mine.data?.transactions.length ?? 0) === 0}
              emptyIcon={<History />}
              emptyTitle={t('rewards.historyEmpty')}
              skeleton={<RowsSkeleton rows={3} className="h-12" />}
            >
              <Card className="divide-y divide-border/60 px-4">
                {mine.data?.transactions.map((tx) => (
                  <HistoryRow key={tx.id} tx={tx} />
                ))}
              </Card>
            </DataState>
            {(mine.data?.redemptions.some((r) => r.status !== 'pending') ?? false) && (
              <ul className="grid gap-2">
                {mine.data?.redemptions
                  .filter((r) => r.status !== 'pending')
                  .map((r) => (
                    <li key={r.id} className="flex items-center gap-3 text-sm">
                      <span className="min-w-0 flex-1 truncate">{r.reward_title}</span>
                      {r.note && <span className="truncate text-xs text-muted">«{r.note}»</span>}
                      <RedemptionStatusBadge status={r.status} />
                    </li>
                  ))}
              </ul>
            )}
          </section>
        </>
      )}
      <ConfirmDialog
        open={buying !== null}
        onOpenChange={(o) => !o && setBuying(null)}
        title={t('rewards.getTitle')}
        description={t('rewards.getText', { title: buying?.title ?? '', count: buying?.price ?? 0 })}
        confirmLabel={t('rewards.get')}
        loading={redeem.isPending}
        onConfirm={() =>
          buying &&
          redeem.mutate(buying.id, {
            onSuccess: () => {
              toast.success(t('rewards.requestedToast'))
              setBuying(null)
            },
            onError: (e) => {
              toast.error(errorMessage(e))
              setBuying(null)
            },
          })
        }
      />
    </CabinetShell>
  )
}

function MyRanking() {
  const { t } = useTranslation()
  const me = useMe()
  const [period, setPeriod] = useState<LeaderPeriod>('month')
  const boards = useMyLeaderboard(period)
  const list = boards.data ?? []
  return (
    <section aria-labelledby="ranking-title" className="grid gap-3">
      <div className="flex items-center justify-between gap-3">
        <h2 id="ranking-title" className="font-display text-xl font-semibold">
          {t('rewards.tabRanking')}
        </h2>
        <div className="w-40">
          <PeriodSelect id="my-period" value={period} onChange={setPeriod} />
        </div>
      </div>
      <DataState
        query={boards}
        isEmpty={list.length === 0}
        emptyIcon={<Trophy />}
        emptyTitle={t('rewards.rankingEmpty')}
        skeleton={<RowsSkeleton rows={3} className="h-12" />}
      >
        <div className="grid gap-3">
          {list.map((b) => (
            <Card key={b.group_id} className="grid gap-3 p-4">
              <div className="flex items-baseline justify-between gap-3">
                <p className="min-w-0 truncate font-medium">
                  {b.course_title} <span className="text-sm text-muted">· {b.group_name}</span>
                </p>
                <span className="shrink-0 text-sm text-muted">
                  {b.my_rank ? t('rewards.myPlace', { rank: b.my_rank }) : t('rewards.noPlace')}
                </span>
              </div>
              {b.rows.length > 0 ? (
                <LeaderList rows={b.rows} highlight={me.id} />
              ) : (
                <p className="text-sm text-muted">{t('rewards.rankingEmpty')}</p>
              )}
            </Card>
          ))}
        </div>
      </DataState>
    </section>
  )
}

function HistoryRow({ tx }: { tx: CoinTx }) {
  const { t } = useTranslation()
  const label =
    tx.kind === 'award'
      ? t(`rewards.reasons.${tx.reason ?? 'other'}`)
      : tx.kind === 'redeem' || tx.kind === 'refund'
        ? `${t(`rewards.kinds.${tx.kind}`)}: ${tx.reward_title ?? ''}`
        : t('rewards.kinds.revoke')
  return (
    <div className="flex items-center gap-3 py-2.5 text-sm">
      <div className="min-w-0 flex-1">
        <p className={tx.revoked ? 'truncate line-through opacity-60' : 'truncate'}>{label}</p>
        {tx.note && tx.kind === 'award' && <p className="truncate text-xs text-muted">«{tx.note}»</p>}
        <p className="text-xs text-muted tabular">{formatDateTime(tx.created_at)}</p>
      </div>
      <CoinAmount value={tx.amount} signed />
    </div>
  )
}
