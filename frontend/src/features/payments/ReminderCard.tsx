import { BellRing, Send } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { useReminderSettings, useRemindDebtors, useSetReminderSettings } from '@/shared/api/payments'
import type { ReminderSettings } from '@/shared/api/types'
import { useAuth } from '@/shared/auth/context'
import { errorMessage } from '@/shared/i18n'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/dialog'
import { Card, Input, Label, Switch } from '@/shared/ui/primitives'
import { useSyncOnChange } from '@/shared/lib/useSyncOnChange'

function valid(s: { day: string; repeat: string }): boolean {
  const day = Number(s.day)
  const repeat = Number(s.repeat)
  return Number.isInteger(day) && day >= 1 && day <= 28 && Number.isInteger(repeat) && repeat >= 0 && repeat <= 31
}

/** Monthly "please pay" reminders to students who owe money, plus a send-now button. */
export function ReminderCard({ branchId }: { branchId?: string }) {
  const { t } = useTranslation()
  const { can } = useAuth()
  const manage = can('invoice.manage')
  const settings = useReminderSettings(true)
  const save = useSetReminderSettings()
  const remind = useRemindDebtors()
  const [draft, setDraft] = useState({ day: '5', repeat: '7' })
  const [confirm, setConfirm] = useState(false)
  const current = settings.data

  useSyncOnChange([current], () => {
    if (current) setDraft({ day: String(current.day), repeat: String(current.repeat_days) })
  })

  function store(next: ReminderSettings) {
    save.mutate(next, {
      onSuccess: () => toast.success(t('payments.reminders.saved')),
      onError: (e) => toast.error(errorMessage(e)),
    })
  }

  const ok = valid(draft)
  const dirty = Boolean(
    current && ok && (Number(draft.day) !== current.day || Number(draft.repeat) !== current.repeat_days),
  )

  return (
    <Card className="grid gap-3 p-4">
      <div className="flex flex-wrap items-center gap-3">
        <div className="rounded-xl bg-warning/12 p-2.5 text-warning">
          <BellRing className="size-5" aria-hidden />
        </div>
        <div className="min-w-48 flex-1">
          <Label htmlFor="rem-enabled" className="text-base font-semibold">
            {t('payments.reminders.title')}
          </Label>
          <p className="text-sm text-muted">
            {current?.enabled
              ? t('payments.reminders.onHint', { day: current.day, count: current.repeat_days })
              : t('payments.reminders.offHint')}
          </p>
        </div>
        {manage && (
          <Button variant="secondary" onClick={() => setConfirm(true)}>
            <Send className="size-4" /> {t('payments.reminders.sendNow')}
          </Button>
        )}
        <Switch
          id="rem-enabled"
          checked={current?.enabled ?? false}
          disabled={!manage || !current || save.isPending}
          onCheckedChange={(enabled) => current && store({ ...current, enabled })}
        />
      </div>
      {manage && current?.enabled && (
        <form
          className="flex flex-wrap items-end gap-3 border-t border-border/60 pt-3"
          onSubmit={(e) => {
            e.preventDefault()
            if (ok) store({ enabled: true, day: Number(draft.day), repeat_days: Number(draft.repeat) })
          }}
        >
          <label htmlFor="rem-day" className="grid gap-1 text-sm text-muted">
            {t('payments.reminders.day')}
            <Input
              id="rem-day"
              type="number"
              min={1}
              max={28}
              value={draft.day}
              onChange={(e) => setDraft((d) => ({ ...d, day: e.target.value }))}
              className="w-24 tabular"
            />
          </label>
          <label htmlFor="rem-repeat" className="grid gap-1 text-sm text-muted">
            {t('payments.reminders.repeat')}
            <Input
              id="rem-repeat"
              type="number"
              min={0}
              max={31}
              value={draft.repeat}
              onChange={(e) => setDraft((d) => ({ ...d, repeat: e.target.value }))}
              className="w-24 tabular"
            />
          </label>
          <p className="min-w-40 flex-1 text-xs text-muted">{t('payments.reminders.repeatHint')}</p>
          <Button type="submit" disabled={!dirty} loading={save.isPending}>
            {t('common.save')}
          </Button>
        </form>
      )}
      <ConfirmDialog
        open={confirm}
        onOpenChange={setConfirm}
        title={t('payments.reminders.sendTitle')}
        description={t('payments.reminders.sendText')}
        confirmLabel={t('payments.reminders.sendNow')}
        loading={remind.isPending}
        onConfirm={() =>
          remind.mutate(branchId, {
            onSuccess: (r) => {
              toast.success(t('payments.reminders.sent', { count: r.students }))
              setConfirm(false)
            },
            onError: (e) => toast.error(errorMessage(e)),
          })
        }
      />
    </Card>
  )
}
