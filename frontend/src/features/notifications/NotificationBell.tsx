import {
  Award,
  Bell,
  BookOpen,
  CheckCheck,
  ClipboardCheck,
  Coins,
  FileText,
  Gift,
  Undo2,
  Wallet,
  type LucideIcon,
} from 'lucide-react'
import { Popover } from 'radix-ui'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { useMarkAllRead, useMarkRead, useNotifications, useUnreadCount } from '@/shared/api/notifications'
import type { AppNotification, NotificationKind } from '@/shared/api/types'
import { RowsSkeleton } from '@/shared/components/DataState'
import { cn, formatMoney, formatRelative } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'

const ICONS: Record<NotificationKind, LucideIcon> = {
  'lesson.released': BookOpen,
  'submission.new': FileText,
  'submission.graded': ClipboardCheck,
  'submission.returned': Undo2,
  'coin.awarded': Coins,
  'redemption.new': Gift,
  'reward.issued': Gift,
  'reward.rejected': Gift,
  'invoice.due': Wallet,
  'certificate.issued': Award,
}

/** One line of text for a notification, rendered in the reader's language. */
function useText() {
  const { t } = useTranslation()
  return (n: AppNotification): string => {
    const data = { ...n.data }
    if (n.kind === 'coin.awarded' && typeof data.reason === 'string') {
      data.reason = t(`rewards.reasons.${data.reason}`)
    }
    if (n.kind === 'invoice.due' && typeof data.total === 'number') {
      data.total = formatMoney(data.total)
    }
    const count = typeof data.amount === 'number' ? data.amount : undefined
    return t(`notifications.kinds.${n.kind.replace('.', '_')}`, { ...data, count, defaultValue: n.kind })
  }
}

/** The bell in the top bar: unread badge, the latest notifications, mark as read. */
export function NotificationBell() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const [open, setOpen] = useState(false)
  const unread = useUnreadCount()
  const list = useNotifications(open)
  const markRead = useMarkRead()
  const markAll = useMarkAllRead()
  const text = useText()
  const count = unread.data ?? 0
  const items = list.data?.items ?? []

  function openItem(n: AppNotification) {
    if (!n.read_at) markRead.mutate(n.id)
    setOpen(false)
    if (n.link) void navigate(n.link)
  }

  return (
    <Popover.Root open={open} onOpenChange={setOpen}>
      <Popover.Trigger asChild>
        <Button
          variant="ghost"
          size="icon"
          className="relative"
          aria-label={count ? t('notifications.titleUnread', { count }) : t('notifications.title')}
        >
          <Bell />
          {count > 0 && (
            <span className="absolute top-1 right-1 flex h-4 min-w-4 items-center justify-center rounded-full bg-danger px-1 text-[10px] leading-none font-bold text-white tabular">
              {count > 99 ? '99+' : count}
            </span>
          )}
        </Button>
      </Popover.Trigger>
      <Popover.Portal>
        <Popover.Content
          align="end"
          sideOffset={8}
          collisionPadding={8}
          className="glass z-50 flex max-h-[min(70dvh,520px)] w-[min(24rem,calc(100vw-1rem))] flex-col rounded-2xl shadow-2xl shadow-black/30 data-[state=open]:animate-[pop-in_140ms_ease-out]"
        >
          <div className="flex items-center justify-between gap-2 border-b border-border/70 px-4 py-3">
            <p className="font-display font-semibold">{t('notifications.title')}</p>
            {count > 0 && (
              <Button size="sm" variant="ghost" loading={markAll.isPending} onClick={() => markAll.mutate()}>
                <CheckCheck /> {t('notifications.readAll')}
              </Button>
            )}
          </div>
          <div className="overflow-y-auto p-1.5">
            {list.isLoading ? (
              <RowsSkeleton rows={3} className="h-12" />
            ) : items.length === 0 ? (
              <p className="px-3 py-8 text-center text-sm text-muted">{t('notifications.empty')}</p>
            ) : (
              <ul className="grid gap-0.5">
                {items.map((n) => {
                  const Icon = ICONS[n.kind] ?? Bell
                  return (
                    <li key={n.id}>
                      <button
                        type="button"
                        onClick={() => openItem(n)}
                        className={cn(
                          'flex w-full cursor-pointer items-start gap-3 rounded-xl px-3 py-2.5 text-left transition-colors hover:bg-surface-2/70 focus-visible:ring-2 focus-visible:ring-primary/40 focus-visible:outline-none',
                          !n.read_at && 'bg-primary/8',
                        )}
                      >
                        <span
                          className={cn(
                            'mt-0.5 rounded-lg p-1.5',
                            n.read_at ? 'bg-surface-2 text-muted' : 'bg-primary/15 text-primary',
                          )}
                        >
                          <Icon className="size-4" aria-hidden />
                        </span>
                        <span className="min-w-0 flex-1">
                          <span className={cn('block text-sm', !n.read_at && 'font-medium')}>{text(n)}</span>
                          <span className="text-xs text-muted">{formatRelative(n.created_at)}</span>
                        </span>
                        {!n.read_at && (
                          <span
                            className="mt-2 size-2 shrink-0 rounded-full bg-primary"
                            aria-label={t('notifications.unread')}
                          />
                        )}
                      </button>
                    </li>
                  )
                })}
              </ul>
            )}
          </div>
        </Popover.Content>
      </Popover.Portal>
    </Popover.Root>
  )
}
