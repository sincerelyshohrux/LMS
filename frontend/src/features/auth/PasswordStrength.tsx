import { Check, Circle } from 'lucide-react'
import { motion } from 'motion/react'
import { useTranslation } from 'react-i18next'

import { cn } from '@/shared/lib/utils'

/** Rough client-side strength hint. The server policy is the source of truth. */
function score(password: string): number {
  let s = 0
  if (password.length >= 8) s++
  if (password.length >= 12) s++
  if (/[a-z]/.test(password) && /[A-Z]/.test(password)) s++
  if (/\d/.test(password)) s++
  if (/[^A-Za-z0-9]/.test(password)) s++
  return Math.min(4, s)
}

const colors = ['bg-danger', 'bg-danger', 'bg-warning', 'bg-accent', 'bg-success']

export function PasswordStrength({ value }: { value: string }) {
  const { t } = useTranslation()
  const labels = t('password.strength', { returnObjects: true }) as string[]
  const s = score(value)
  // Mirrors backend validate_password_policy; checks that need server data are listed as notes.
  const rules = [
    { ok: value.length >= 8 && value.length <= 128, label: t('password.ruleLength') },
    { ok: /[A-Za-z]/.test(value), label: t('password.ruleLetter') },
    { ok: /\d/.test(value), label: t('password.ruleDigit') },
  ]
  const notes = [t('password.ruleNotLogin'), t('password.ruleNotCommon'), t('password.ruleDifferent')]

  return (
    <div className="grid gap-3">
      {value && (
        <div className="grid gap-1.5" aria-live="polite">
          <div className="flex gap-1">
            {[0, 1, 2, 3].map((i) => (
              <div key={i} className="h-1.5 flex-1 overflow-hidden rounded-full bg-surface-2">
                <motion.div
                  className={cn('h-full', colors[s])}
                  initial={false}
                  animate={{ width: i < s ? '100%' : '0%' }}
                  transition={{ duration: 0.25, delay: i * 0.03 }}
                />
              </div>
            ))}
          </div>
          <span className="text-xs text-muted">{labels[s]}</span>
        </div>
      )}
      <ul className="grid gap-1 text-xs" aria-label={t('auth.policyTitle')}>
        {rules.map((r) => (
          <li key={r.label} className={cn('flex items-center gap-2', r.ok ? 'text-success' : 'text-muted')}>
            {r.ok ? <Check className="size-3.5" aria-hidden /> : <Circle className="size-3.5" aria-hidden />}
            {r.label}
          </li>
        ))}
        {notes.map((n) => (
          <li key={n} className="flex items-center gap-2 text-muted">
            <Circle className="size-3.5" aria-hidden />
            {n}
          </li>
        ))}
      </ul>
    </div>
  )
}
