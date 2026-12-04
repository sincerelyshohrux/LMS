import { CalendarCheck, ClipboardCheck, ListChecks, Sparkles, type LucideIcon } from 'lucide-react'
import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { useAutoRules, useCoinsEnabled, useSetAutoRules } from '@/shared/api/rewards'
import type { AutoCoinRules } from '@/shared/api/types'
import { errorMessage } from '@/shared/i18n'
import { Button } from '@/shared/ui/button'
import { Card, Input, Skeleton } from '@/shared/ui/primitives'
import { useSyncOnChange } from '@/shared/lib/useSyncOnChange'

type Key = keyof AutoCoinRules
type Draft = Record<Key, string>

function toDraft(r: AutoCoinRules): Draft {
  return {
    attendance: String(r.attendance),
    homework: String(r.homework),
    homework_percent: String(r.homework_percent),
    quiz: String(r.quiz),
    quiz_percent: String(r.quiz_percent),
  }
}

const LIMITS: Record<Key, [number, number]> = {
  attendance: [0, 100],
  homework: [0, 100],
  homework_percent: [1, 100],
  quiz: [0, 100],
  quiz_percent: [1, 100],
}

function parse(d: Draft): AutoCoinRules | null {
  const out = {} as AutoCoinRules
  for (const key of Object.keys(LIMITS) as Key[]) {
    const v = Number(d[key])
    const [min, max] = LIMITS[key]
    if (d[key].trim() === '' || !Number.isInteger(v) || v < min || v > max) return null
    out[key] = v
  }
  return out
}

/** Coins the system gives by itself: on-time attendance, good homework, good quiz results. */
export function AutoRulesCard() {
  const { t } = useTranslation()
  const enabled = useCoinsEnabled()
  const rules = useAutoRules(true)
  const save = useSetAutoRules()
  const [draft, setDraft] = useState<Draft | null>(null)

  useSyncOnChange([rules.data], () => {
    if (rules.data) setDraft(toDraft(rules.data))
  })

  const parsed = draft ? parse(draft) : null
  const dirty = Boolean(rules.data && parsed && JSON.stringify(parsed) !== JSON.stringify(rules.data))

  function set(key: Key, value: string) {
    setDraft((d) => (d ? { ...d, [key]: value } : d))
  }

  function submit(e: FormEvent) {
    e.preventDefault()
    if (!parsed) return
    save.mutate(parsed, {
      onSuccess: () => toast.success(t('rewards.auto.saved')),
      onError: (err) => toast.error(errorMessage(err)),
    })
  }

  return (
    <Card className="grid gap-4 p-4 sm:p-5">
      <div className="flex items-start gap-3">
        <div className="rounded-xl bg-primary/12 p-2.5 text-primary">
          <Sparkles className="size-5" aria-hidden />
        </div>
        <div className="min-w-0 flex-1">
          <h2 className="font-display text-lg font-semibold">{t('rewards.auto.title')}</h2>
          <p className="text-sm text-muted">{t('rewards.auto.hint')}</p>
          {!enabled && <p className="mt-1 text-sm text-warning">{t('rewards.auto.offHint')}</p>}
        </div>
      </div>
      {!draft ? (
        <Skeleton className="h-40" />
      ) : (
        <form onSubmit={submit} className="grid gap-3">
          <Rule icon={CalendarCheck} label={t('rewards.auto.attendance')} hint={t('rewards.auto.attendanceHint')}>
            <Num id="ar-att" value={draft.attendance} onChange={(v) => set('attendance', v)} unit={t('rewards.coin')} />
          </Rule>
          <Rule icon={ClipboardCheck} label={t('rewards.auto.homework')} hint={t('rewards.auto.homeworkHint')}>
            <Num id="ar-hw" value={draft.homework} onChange={(v) => set('homework', v)} unit={t('rewards.coin')} />
            <Num
              id="ar-hw-p"
              value={draft.homework_percent}
              onChange={(v) => set('homework_percent', v)}
              unit={t('rewards.auto.minPercent')}
            />
          </Rule>
          <Rule icon={ListChecks} label={t('rewards.auto.quiz')} hint={t('rewards.auto.quizHint')}>
            <Num id="ar-quiz" value={draft.quiz} onChange={(v) => set('quiz', v)} unit={t('rewards.coin')} />
            <Num
              id="ar-quiz-p"
              value={draft.quiz_percent}
              onChange={(v) => set('quiz_percent', v)}
              unit={t('rewards.auto.minPercent')}
            />
          </Rule>
          <div className="flex items-center justify-end gap-3">
            {!parsed && <p className="text-sm text-danger">{t('rewards.auto.invalid')}</p>}
            <Button type="submit" disabled={!dirty} loading={save.isPending}>
              {t('common.save')}
            </Button>
          </div>
        </form>
      )}
    </Card>
  )
}

function Rule({
  icon: Icon,
  label,
  hint,
  children,
}: {
  icon: LucideIcon
  label: string
  hint: string
  children: React.ReactNode
}) {
  return (
    <div className="flex flex-wrap items-center gap-3 rounded-xl border border-border/70 bg-surface-2/30 px-3 py-2.5">
      <Icon className="size-5 shrink-0 text-muted" aria-hidden />
      <div className="min-w-40 flex-1">
        <p className="font-medium">{label}</p>
        <p className="text-xs text-muted">{hint}</p>
      </div>
      <div className="flex flex-wrap items-center gap-3">{children}</div>
    </div>
  )
}

function Num({
  id,
  value,
  onChange,
  unit,
}: {
  id: string
  value: string
  onChange: (v: string) => void
  unit: string
}) {
  return (
    <label htmlFor={id} className="flex items-center gap-1.5 text-sm text-muted">
      <Input
        id={id}
        type="number"
        inputMode="numeric"
        min={0}
        max={100}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        className="w-20 text-right tabular"
      />
      {unit}
    </label>
  )
}
