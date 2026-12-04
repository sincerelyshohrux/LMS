import { useState, type FormEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { Button } from './button'
import { Dialog } from './dialog'
import { Field, Input } from './primitives'
import { useSyncOnChange } from '@/shared/lib/useSyncOnChange'

/** Asks for one short text value (rename, new item). */
export function PromptDialog({
  open,
  onOpenChange,
  title,
  label,
  initialValue = '',
  maxLength = 200,
  submitLabel,
  loading,
  onSubmit,
}: {
  open: boolean
  onOpenChange: (open: boolean) => void
  title: string
  label: string
  initialValue?: string
  maxLength?: number
  submitLabel?: string
  loading?: boolean
  onSubmit: (value: string) => void
}) {
  const { t } = useTranslation()
  const [value, setValue] = useState(initialValue)
  useSyncOnChange([open, initialValue], () => {
    if (open) setValue(initialValue)
  })
  const trimmed = value.trim()

  function submit(e: FormEvent) {
    e.preventDefault()
    if (trimmed) onSubmit(trimmed)
  }

  return (
    <Dialog
      open={open}
      onOpenChange={onOpenChange}
      title={title}
      footer={
        <>
          <Button variant="ghost" onClick={() => onOpenChange(false)}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="prompt-form" disabled={!trimmed} loading={loading}>
            {submitLabel ?? t('common.save')}
          </Button>
        </>
      }
    >
      <form id="prompt-form" onSubmit={submit} noValidate>
        <Field label={label} htmlFor="prompt-value">
          <Input
            id="prompt-value"
            autoFocus
            maxLength={maxLength}
            value={value}
            onChange={(e) => setValue(e.target.value)}
          />
        </Field>
      </form>
    </Dialog>
  )
}
