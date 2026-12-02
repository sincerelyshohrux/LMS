import { useQueryClient } from '@tanstack/react-query'
import { Film } from 'lucide-react'
import { useRef } from 'react'
import { useTranslation } from 'react-i18next'

import { useMediaUrl } from '@/shared/api/media'
import type { MediaFile } from '@/shared/api/types'
import { Button } from '@/shared/ui/button'
import { Skeleton } from '@/shared/ui/primitives'

/**
 * Plays a lesson video from a short-lived signed URL. When the URL expires mid-lesson the
 * player fetches a new one and resumes from the same second.
 */
export function VideoPlayer({ video }: { video: MediaFile }) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const url = useMediaUrl(video.id)
  const ref = useRef<HTMLVideoElement>(null)
  const resumeAt = useRef(0)
  const retried = useRef(false)

  if (url.isPending) return <Skeleton className="aspect-video w-full rounded-2xl" />
  if (url.isError) {
    return (
      <div className="flex aspect-video w-full flex-col items-center justify-center gap-3 rounded-2xl border border-border bg-surface-2/50 text-sm text-muted">
        <Film className="size-8" aria-hidden />
        {t('media.videoUnavailable')}
        <Button type="button" variant="secondary" size="sm" onClick={() => void url.refetch()}>
          {t('common.retry')}
        </Button>
      </div>
    )
  }

  return (
    <video
      ref={ref}
      key={url.data.url}
      src={url.data.url}
      controls
      playsInline
      preload="metadata"
      controlsList="nodownload"
      aria-label={video.original_name}
      className="aspect-video w-full rounded-2xl bg-black"
      onContextMenu={(e) => e.preventDefault()}
      onLoadedMetadata={(e) => {
        if (resumeAt.current > 0) {
          e.currentTarget.currentTime = resumeAt.current
          void e.currentTarget.play().catch(() => undefined)
          resumeAt.current = 0
        }
      }}
      onError={() => {
        // Most likely an expired signature: refresh once and resume.
        if (retried.current) return
        retried.current = true
        resumeAt.current = ref.current?.currentTime ?? 0
        void qc.invalidateQueries({ queryKey: ['media-url', video.id] })
      }}
      onPlaying={() => {
        retried.current = false
      }}
    />
  )
}
