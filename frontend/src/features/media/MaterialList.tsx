import {
  Download,
  FileArchive,
  FileImage,
  FileSpreadsheet,
  FileText,
  Presentation,
  X,
  type LucideIcon,
} from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { fetchMediaUrl } from '@/shared/api/media'
import type { MediaFile } from '@/shared/api/types'
import { errorMessage } from '@/shared/i18n'
import { formatBytes } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'

function iconFor(mime: string): LucideIcon {
  if (mime.startsWith('image/')) return FileImage
  if (mime.includes('spreadsheet')) return FileSpreadsheet
  if (mime.includes('presentation')) return Presentation
  if (mime.includes('zip')) return FileArchive
  return FileText
}

/** Lesson materials with on-demand signed downloads; optional remove button for editors. */
export function MaterialList({
  materials,
  onRemove,
  removingId,
}: {
  materials: MediaFile[]
  onRemove?: (m: MediaFile) => void
  removingId?: string
}) {
  const { t } = useTranslation()
  const [downloading, setDownloading] = useState<string | null>(null)

  async function download(m: MediaFile) {
    setDownloading(m.id)
    try {
      const { url } = await fetchMediaUrl(m.id, true)
      // Content-Disposition: attachment makes this a download, not a navigation.
      const a = document.createElement('a')
      a.href = url
      a.rel = 'noopener'
      document.body.append(a)
      a.click()
      a.remove()
    } catch (error) {
      toast.error(errorMessage(error))
    } finally {
      setDownloading(null)
    }
  }

  return (
    <ul className="grid gap-2">
      {materials.map((m) => {
        const Icon = iconFor(m.mime_type)
        return (
          <li
            key={m.id}
            className="flex items-center gap-3 rounded-xl border border-border/70 bg-surface-2/30 px-3 py-2.5"
          >
            <Icon className="size-5 shrink-0 text-primary" aria-hidden />
            <div className="min-w-0 flex-1">
              <p className="truncate text-sm font-medium">{m.original_name}</p>
              <p className="text-xs text-muted tabular">{formatBytes(m.size)}</p>
            </div>
            <Button
              type="button"
              variant="ghost"
              size="icon"
              loading={downloading === m.id}
              aria-label={`${t('media.download')}: ${m.original_name}`}
              onClick={() => void download(m)}
            >
              {downloading !== m.id && <Download />}
            </Button>
            {onRemove && (
              <Button
                type="button"
                variant="ghost"
                size="icon"
                loading={removingId === m.id}
                aria-label={`${t('media.removeMaterial')}: ${m.original_name}`}
                onClick={() => onRemove(m)}
              >
                {removingId !== m.id && <X />}
              </Button>
            )}
          </li>
        )
      })}
    </ul>
  )
}
