import { Check, Copy, ShieldAlert } from 'lucide-react'
import { motion } from 'motion/react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Button } from '@/shared/ui/button'
import { Dialog } from '@/shared/ui/dialog'

/**
 * Shows a server-generated password exactly once. The value lives only in component state
 * and is dropped as soon as the dialog closes; it is never cached or stored.
 */
export function GeneratedPasswordDialog({
  password,
  userName,
  onClose,
}: {
  password: string | null
  userName: string
  onClose: () => void
}) {
  const { t } = useTranslation()
  const [copied, setCopied] = useState(false)

  async function copy() {
    if (!password) return
    await navigator.clipboard.writeText(password)
    setCopied(true)
    setTimeout(() => setCopied(false), 1500)
  }

  return (
    <Dialog
      open={password !== null}
      onOpenChange={(open) => {
        if (!open) {
          setCopied(false)
          onClose()
        }
      }}
      title={`${t('password.shownOnceTitle')} — ${userName}`}
      footer={
        <Button
          onClick={() => {
            setCopied(false)
            onClose()
          }}
        >
          {t('password.understood')}
        </Button>
      }
    >
      <div className="grid gap-4">
        <p className="flex gap-2 rounded-xl border border-warning/30 bg-warning/10 p-3 text-sm text-warning">
          <ShieldAlert className="mt-0.5 size-4 shrink-0" />
          {t('password.shownOnceText')}
        </p>
        <motion.div
          initial={{ rotateX: 90, opacity: 0 }}
          animate={{ rotateX: 0, opacity: 1 }}
          transition={{ type: 'spring', stiffness: 220, damping: 18 }}
          style={{ transformPerspective: 600 }}
          className="flex flex-col items-stretch gap-3 rounded-2xl sm:flex-row sm:items-center sm:justify-between border border-primary/30 bg-gradient-to-r from-primary/15 to-accent/10 p-4"
        >
          <code className="min-w-0 text-center font-mono text-lg font-semibold tracking-wider break-all select-all sm:text-left">{password}</code>
          <Button variant="secondary" size="sm" onClick={() => void copy()}>
            {copied ? <Check /> : <Copy />}
            {copied ? t('common.copied') : t('common.copy')}
          </Button>
        </motion.div>
      </div>
    </Dialog>
  )
}
