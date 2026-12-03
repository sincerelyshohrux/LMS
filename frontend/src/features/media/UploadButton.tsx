import { Upload, X } from 'lucide-react'
import { useEffect, useRef, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { ProgressBar } from '@/features/groups/ui'
import { MEDIA_RULES, mimeOf, UploadAborted, uploadFile } from '@/shared/api/media'
import type { MediaFile, MediaPurpose } from '@/shared/api/types'
import { errorMessage } from '@/shared/i18n'
import { formatBytes } from '@/shared/lib/utils'
import { Button, type ButtonProps } from '@/shared/ui/button'

interface Active {
  name: string
  size: number
  progress: number
  verifying: boolean
}

/**
 * Picks files and uploads them one after another straight to storage, with progress and
 * cancel. Each verified file is passed to `onUploaded` (for example to attach it to a lesson).
 */
export function UploadButton({
  purpose,
  multiple = false,
  onUploaded,
  children,
  variant = 'secondary',
}: {
  purpose: MediaPurpose
  multiple?: boolean
  /** Receives the verified file together with the picked File (for a local preview). */
  onUploaded: (media: MediaFile, file: File) => Promise<void> | void
  children: ReactNode
  variant?: ButtonProps['variant']
}) {
  const { t } = useTranslation()
  const input = useRef<HTMLInputElement>(null)
  const controller = useRef<AbortController | null>(null)
  const [active, setActive] = useState<Active | null>(null)
  const rules = MEDIA_RULES[purpose]

  // Leaving the page cancels a running upload; the server purges what is left.
  useEffect(() => () => controller.current?.abort(), [])

  useEffect(() => {
    if (!active) return
    const warn = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [active])

  async function run(files: File[]) {
    for (const file of files) {
      if (!rules.types.includes(mimeOf(file))) {
        toast.error(`${file.name}: ${t('errors.MEDIA_TYPE_NOT_ALLOWED')}`)
        continue
      }
      if (file.size > rules.maxBytes) {
        toast.error(`${file.name}: ${t('media.tooLarge', { max: formatBytes(rules.maxBytes) })}`)
        continue
      }
      const ctrl = new AbortController()
      controller.current = ctrl
      setActive({ name: file.name, size: file.size, progress: 0, verifying: false })
      try {
        const media = await uploadFile(file, purpose, {
          signal: ctrl.signal,
          onProgress: (fraction) =>
            setActive((a) => a && { ...a, progress: Math.min(1, fraction), verifying: fraction >= 1 }),
        })
        await onUploaded(media, file)
        toast.success(t('media.uploaded', { name: file.name }))
      } catch (error) {
        if (error instanceof UploadAborted) {
          toast(t('media.cancelled'))
          break
        }
        toast.error(
          `${file.name}: ${error instanceof Error && !('code' in error) ? t('media.storageError') : errorMessage(error)}`,
        )
      } finally {
        controller.current = null
        setActive(null)
      }
    }
  }

  return (
    <div className="grid gap-2">
      <input
        ref={input}
        type="file"
        hidden
        accept={rules.accept}
        multiple={multiple}
        onChange={(e) => {
          const files = [...(e.target.files ?? [])]
          e.target.value = ''
          if (files.length) void run(files)
        }}
      />
      {active ? (
        <div className="grid gap-2 rounded-xl border border-primary/30 bg-primary/5 p-3" aria-live="polite">
          <div className="flex items-center gap-2">
            <p className="min-w-0 flex-1 truncate text-sm font-medium">{active.name}</p>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              disabled={active.verifying}
              onClick={() => controller.current?.abort()}
            >
              <X /> {t('common.cancel')}
            </Button>
          </div>
          <ProgressBar
            value={Math.round(active.progress * 100)}
            max={100}
            label={
              active.verifying
                ? t('media.verifying')
                : `${formatBytes(active.progress * active.size)} / ${formatBytes(active.size)}`
            }
          />
        </div>
      ) : (
        <div>
          <Button type="button" variant={variant} size="sm" onClick={() => input.current?.click()}>
            <Upload /> {children}
          </Button>
        </div>
      )}
    </div>
  )
}
