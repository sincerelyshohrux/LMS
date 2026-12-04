import { Check, Coins, Gift, Inbox, Pencil, Plus, Trash2, X } from 'lucide-react'
import { useEffect, useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { UploadButton } from '@/features/media/UploadButton'
import { MEDIA_RULES } from '@/shared/api/media'
import {
  useDecideRedemption,
  useRedemptions,
  useRewards,
  useRewardSettings,
  useSaveReward,
  useSetRewardSettings,
} from '@/shared/api/rewards'
import type { Redemption, RedemptionStatus, Reward } from '@/shared/api/types'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { AnimatedPage } from '@/shared/components/motion'
import { PageHeader } from '@/shared/components/PageHeader'
import { PAGE_SIZE, Pagination } from '@/shared/components/Pagination'
import { errorMessage } from '@/shared/i18n'
import { formatBytes, formatDateTime } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { Dialog } from '@/shared/ui/dialog'
import { PromptDialog } from '@/shared/ui/prompt-dialog'
import {
  Badge,
  Card,
  Field,
  Input,
  Label,
  Select,
  Switch,
  Tabs,
  TabsContent,
  TabsList,
  TabsTrigger,
  Textarea,
} from '@/shared/ui/primitives'

import { AutoRulesCard } from './AutoRulesCard'
import { LeaderboardPanel } from './Leaderboard'
import { CoinAmount, RedemptionStatusBadge, RewardImage } from './ui'
import { useSyncOnChange } from '@/shared/lib/useSyncOnChange'

const STATUSES: RedemptionStatus[] = ['pending', 'issued', 'rejected', 'cancelled']

/** Staff with reward.manage: switch the coin system on, run the shop and hand out prizes. */
export function RewardsPage() {
  const { t } = useTranslation()
  const [tab, setTab] = useState('shop')
  const [editing, setEditing] = useState<Reward | 'new' | null>(null)

  return (
    <AnimatedPage className="grid gap-5">
      <PageHeader
        title={t('rewards.title')}
        subtitle={t('rewards.subtitle')}
        actions={
          <Button onClick={() => setEditing('new')}>
            <Plus /> {t('rewards.add')}
          </Button>
        }
      />
      <EnableCard />
      <AutoRulesCard />
      <Tabs value={tab} onValueChange={setTab} className="grid gap-4">
        <TabsList className="w-fit">
          <TabsTrigger value="shop">{t('rewards.tabShop')}</TabsTrigger>
          <TabsTrigger value="requests">{t('rewards.tabRequests')}</TabsTrigger>
          <TabsTrigger value="ranking">{t('rewards.tabRanking')}</TabsTrigger>
        </TabsList>
        <TabsContent value="shop">
          <ShopGrid onEdit={setEditing} />
        </TabsContent>
        <TabsContent value="requests">
          <Requests />
        </TabsContent>
        <TabsContent value="ranking">
          <LeaderboardPanel />
        </TabsContent>
      </Tabs>
      <RewardFormDialog
        open={editing !== null}
        reward={editing === 'new' ? null : editing}
        onClose={() => setEditing(null)}
      />
    </AnimatedPage>
  )
}

function EnableCard() {
  const { t } = useTranslation()
  const settings = useRewardSettings()
  const save = useSetRewardSettings()
  const enabled = settings.data?.enabled ?? false
  return (
    <Card className="flex items-start gap-4 p-4 sm:items-center">
      <div className="rounded-xl bg-warning/12 p-2.5 text-warning">
        <Coins className="size-5" aria-hidden />
      </div>
      <div className="min-w-0 flex-1">
        <Label htmlFor="coins-enabled" className="text-base font-semibold">
          {enabled ? t('rewards.enabled') : t('rewards.disabled')}
        </Label>
        <p className="mt-0.5 text-sm text-muted">{t('rewards.enableHint')}</p>
      </div>
      <Switch
        id="coins-enabled"
        checked={enabled}
        disabled={settings.isLoading || save.isPending}
        onCheckedChange={(value) =>
          save.mutate(value, {
            onSuccess: () => toast.success(value ? t('rewards.enabledToast') : t('rewards.disabledToast')),
            onError: (e) => toast.error(errorMessage(e)),
          })
        }
      />
    </Card>
  )
}

function ShopGrid({ onEdit }: { onEdit: (reward: Reward) => void }) {
  const { t } = useTranslation()
  const rewards = useRewards()
  const list = rewards.data ?? []
  return (
    <DataState
      query={rewards}
      isEmpty={list.length === 0}
      emptyIcon={<Gift />}
      emptyTitle={t('rewards.empty')}
      skeleton={<RowsSkeleton rows={2} className="h-40" />}
    >
      <ul className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-4">
        {list.map((r) => (
          <li key={r.id}>
            <button
              type="button"
              onClick={() => onEdit(r)}
              className="group grid w-full cursor-pointer overflow-hidden rounded-2xl border border-border/70 bg-surface text-left transition-colors hover:border-primary/40 focus-visible:ring-4 focus-visible:ring-primary/30 focus-visible:outline-none"
            >
              <RewardImage
                url={r.image_url}
                alt={r.title}
                className={`aspect-[4/3] w-full ${r.is_active ? '' : 'opacity-50'}`}
              />
              <div className="grid gap-1.5 p-3">
                <p className="line-clamp-2 font-medium">{r.title}</p>
                <div className="flex flex-wrap items-center gap-1.5 text-xs">
                  <CoinAmount value={r.price} className="text-sm" />
                  <StockBadge stock={r.stock} />
                  {!r.is_active && <Badge>{t('rewards.hidden')}</Badge>}
                </div>
                <span className="inline-flex items-center gap-1 text-xs text-muted group-hover:text-text">
                  <Pencil className="size-3" aria-hidden /> {t('common.edit')}
                </span>
              </div>
            </button>
          </li>
        ))}
      </ul>
    </DataState>
  )
}

export function StockBadge({ stock }: { stock: number | null }) {
  const { t } = useTranslation()
  if (stock === null) return <Badge>{t('rewards.unlimited')}</Badge>
  if (stock === 0) return <Badge tone="danger">{t('rewards.outOfStock')}</Badge>
  return <Badge tone="primary">{t('rewards.inStock', { count: stock })}</Badge>
}

function RewardFormDialog({ open, reward, onClose }: { open: boolean; reward: Reward | null; onClose: () => void }) {
  const { t } = useTranslation()
  const save = useSaveReward()
  const [title, setTitle] = useState('')
  const [description, setDescription] = useState('')
  const [price, setPrice] = useState('')
  const [stock, setStock] = useState('')
  const [active, setActive] = useState(true)
  const [imageId, setImageId] = useState<string | null>(null)
  const [preview, setPreview] = useState<string | null>(null)

  useSyncOnChange([open, reward], () => {
    if (!open) return
    setTitle(reward?.title ?? '')
    setDescription(reward?.description ?? '')
    setPrice(reward ? String(reward.price) : '')
    setStock(reward?.stock != null ? String(reward.stock) : '')
    setActive(reward?.is_active ?? true)
    setImageId(reward?.image_id ?? null)
    setPreview(reward?.image_url ?? null)
  })

  // Local previews are blob: URLs; free them when replaced.
  useEffect(
    () => () => {
      if (preview?.startsWith('blob:')) URL.revokeObjectURL(preview)
    },
    [preview],
  )

  const priceNum = Number(price)
  const stockNum = stock.trim() === '' ? null : Number(stock)
  const valid =
    title.trim().length >= 2 &&
    Number.isInteger(priceNum) &&
    priceNum >= 1 &&
    (stockNum === null || (Number.isInteger(stockNum) && stockNum >= 0))

  function submit(e: FormEvent) {
    e.preventDefault()
    if (!valid) return
    save.mutate(
      {
        id: reward?.id ?? null,
        input: {
          title: title.trim(),
          description: description.trim(),
          price: priceNum,
          stock: stockNum,
          is_active: active,
          image_id: imageId,
        },
      },
      {
        onSuccess: () => {
          toast.success(reward ? t('rewards.saved') : t('rewards.created'))
          onClose()
        },
        onError: (err) => toast.error(errorMessage(err)),
      },
    )
  }

  return (
    <Dialog
      open={open}
      onOpenChange={(o) => !o && onClose()}
      title={reward ? t('rewards.editTitle') : t('rewards.add')}
      footer={
        <>
          <Button variant="ghost" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="reward-form" disabled={!valid} loading={save.isPending}>
            {t('common.save')}
          </Button>
        </>
      }
    >
      <form id="reward-form" onSubmit={submit} className="grid gap-4">
        <div className="grid gap-2">
          <Label>{t('rewards.image')}</Label>
          <div className="flex items-center gap-3">
            <RewardImage url={preview} alt="" className="size-24 shrink-0 rounded-xl" />
            <div className="grid gap-2">
              <UploadButton
                purpose="reward_image"
                onUploaded={(media, file) => {
                  setImageId(media.id)
                  setPreview(URL.createObjectURL(file))
                }}
              >
                {imageId ? t('rewards.replaceImage') : t('rewards.uploadImage')}
              </UploadButton>
              {imageId && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  className="w-fit"
                  onClick={() => {
                    setImageId(null)
                    setPreview(null)
                  }}
                >
                  <Trash2 /> {t('rewards.removeImage')}
                </Button>
              )}
              <p className="text-xs text-muted">
                {t('rewards.imageHint', { max: formatBytes(MEDIA_RULES.reward_image.maxBytes) })}
              </p>
            </div>
          </div>
        </div>
        <Field label={t('rewards.name')} htmlFor="rw-title">
          <Input id="rw-title" value={title} maxLength={120} onChange={(e) => setTitle(e.target.value)} required />
        </Field>
        <Field label={t('rewards.description')} htmlFor="rw-desc">
          <Textarea
            id="rw-desc"
            rows={3}
            value={description}
            maxLength={1000}
            onChange={(e) => setDescription(e.target.value)}
          />
        </Field>
        <div className="grid grid-cols-2 gap-3">
          <Field label={t('rewards.price')} htmlFor="rw-price">
            <Input
              id="rw-price"
              type="number"
              inputMode="numeric"
              min={1}
              value={price}
              onChange={(e) => setPrice(e.target.value)}
              required
            />
          </Field>
          <Field label={t('rewards.stock')} htmlFor="rw-stock" hint={t('rewards.stockHint')}>
            <Input
              id="rw-stock"
              type="number"
              inputMode="numeric"
              min={0}
              value={stock}
              onChange={(e) => setStock(e.target.value)}
            />
          </Field>
        </div>
        <label className="flex cursor-pointer items-center justify-between gap-3 rounded-xl border border-border/70 px-3 py-2.5">
          <span className="text-sm">{t('rewards.active')}</span>
          <Switch checked={active} onCheckedChange={setActive} aria-label={t('rewards.active')} />
        </label>
      </form>
    </Dialog>
  )
}

function Requests() {
  const { t } = useTranslation()
  const [status, setStatus] = useState<RedemptionStatus | ''>('pending')
  const [offset, setOffset] = useState(0)
  const requests = useRedemptions(status || undefined, offset, PAGE_SIZE)
  const decide = useDecideRedemption()
  const [rejecting, setRejecting] = useState<Redemption | null>(null)
  const items = requests.data?.items ?? []

  function act(r: Redemption, action: 'issue' | 'reject', note: string | null) {
    decide.mutate(
      { id: r.id, action, note },
      {
        onSuccess: () => {
          toast.success(action === 'issue' ? t('rewards.issuedToast') : t('rewards.rejectedToast'))
          setRejecting(null)
        },
        onError: (e) => toast.error(errorMessage(e)),
      },
    )
  }

  return (
    <Card className="grid gap-4 p-4 sm:p-5">
      <Field label={t('payments.status')} htmlFor="rd-status" className="w-48">
        <Select
          id="rd-status"
          value={status}
          onChange={(e) => {
            setStatus(e.target.value as RedemptionStatus | '')
            setOffset(0)
          }}
        >
          <option value="">{t('payments.allStatuses')}</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {t(`rewards.statuses.${s}`)}
            </option>
          ))}
        </Select>
      </Field>
      <DataState
        query={requests}
        isEmpty={items.length === 0}
        emptyIcon={<Inbox />}
        emptyTitle={t('rewards.requestsEmpty')}
        skeleton={<RowsSkeleton rows={3} className="h-16" />}
      >
        <ul className="grid gap-2">
          {items.map((r) => (
            <li
              key={r.id}
              className="flex flex-wrap items-center gap-3 rounded-xl border border-border/70 bg-surface-2/30 p-3"
            >
              <RewardImage url={r.image_url} alt="" className="size-14 shrink-0 rounded-lg" />
              <div className="min-w-0 flex-1">
                <p className="truncate font-medium">{r.reward_title}</p>
                <p className="truncate text-sm text-muted">{r.student?.full_name ?? '—'}</p>
                <div className="mt-1 flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted">
                  <CoinAmount value={r.price} />
                  {r.status === 'pending' && r.student_balance !== null && (
                    <span>{t('rewards.balanceNow', { count: r.student_balance })}</span>
                  )}
                  <span className="tabular">{formatDateTime(r.created_at)}</span>
                  {r.decided_by && (
                    <span>
                      {r.decided_by.full_name}, {formatDateTime(r.decided_at)}
                    </span>
                  )}
                </div>
                {r.note && <p className="mt-1 text-xs text-muted">«{r.note}»</p>}
              </div>
              <div className="flex flex-wrap items-center gap-2">
                <RedemptionStatusBadge status={r.status} />
                {r.status === 'pending' && (
                  <>
                    <Button size="sm" loading={decide.isPending} onClick={() => act(r, 'issue', null)}>
                      <Check /> {t('rewards.issue')}
                    </Button>
                    <Button size="sm" variant="secondary" onClick={() => setRejecting(r)}>
                      <X /> {t('rewards.reject')}
                    </Button>
                  </>
                )}
              </div>
            </li>
          ))}
        </ul>
      </DataState>
      <Pagination offset={offset} total={requests.data?.total ?? 0} onChange={setOffset} />
      <PromptDialog
        open={rejecting !== null}
        onOpenChange={(o) => !o && setRejecting(null)}
        title={t('rewards.rejectTitle')}
        label={t('rewards.rejectReason')}
        maxLength={300}
        submitLabel={t('rewards.reject')}
        loading={decide.isPending}
        onSubmit={(note) => rejecting && act(rejecting, 'reject', note)}
      />
    </Card>
  )
}
