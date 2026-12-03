import { useQueryClient } from '@tanstack/react-query'
import type Hls from 'hls.js'
import { Film } from 'lucide-react'
import { type RefObject, useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { getAccessToken, refreshSession } from '@/shared/api/client'
import { usePlayback } from '@/shared/api/media'
import type { MediaFile, Playback } from '@/shared/api/types'
import { Button } from '@/shared/ui/button'
import { Skeleton } from '@/shared/ui/primitives'

/**
 * Plays a lesson video. Once the server has made HLS renditions it streams them with
 * hls.js (adaptive quality, poster image); before that, or where HLS cannot play, it uses
 * the original file. Playlists come from the API with the in-memory access token; segments
 * and the original are short-lived signed storage URLs. When they expire mid-lesson the
 * player fetches fresh ones and resumes from the same second.
 */
export function VideoPlayer({ video }: { video: MediaFile }) {
  const { t } = useTranslation()
  const qc = useQueryClient()
  const playback = usePlayback(video.id)
  const resumeAt = useRef(0)
  const retried = useRef(false)
  const [original, setOriginal] = useState(false)

  if (playback.isPending) return <Skeleton className="aspect-video w-full rounded-2xl" />
  if (playback.isError) {
    return (
      <div className="flex aspect-video w-full flex-col items-center justify-center gap-3 rounded-2xl border border-border bg-surface-2/50 text-sm text-muted">
        <Film className="size-8" aria-hidden />
        {t('media.videoUnavailable')}
        <Button type="button" variant="secondary" size="sm" onClick={() => void playback.refetch()}>
          {t('common.retry')}
        </Button>
      </div>
    )
  }

  async function onExpired(at: number, unauthorized: boolean) {
    resumeAt.current = at
    if (retried.current) {
      // A second failure in a row: stop streaming and play the original file.
      setOriginal(true)
      return
    }
    retried.current = true
    if (unauthorized) await refreshSession().catch(() => undefined)
    void qc.invalidateQueries({ queryKey: ['playback', video.id] })
  }

  return (
    <Player
      key={playback.dataUpdatedAt}
      data={playback.data}
      label={video.original_name}
      streaming={!original}
      resumeAtRef={resumeAt}
      onExpired={(at, unauthorized) => void onExpired(at, unauthorized)}
      onPlaying={() => {
        retried.current = false
      }}
    />
  )
}

function Player({
  data,
  label,
  streaming,
  resumeAtRef,
  onExpired,
  onPlaying,
}: {
  data: Playback
  label: string
  streaming: boolean
  resumeAtRef: RefObject<number>
  onExpired: (at: number, unauthorized: boolean) => void
  onPlaying: () => void
}) {
  const ref = useRef<HTMLVideoElement>(null)
  const [unsupported, setUnsupported] = useState(false)
  const useHls = streaming && data.hls !== null && !unsupported
  // Latest callback without restarting the stream when the parent re-renders.
  const expired = useRef(onExpired)
  useEffect(() => {
    expired.current = onExpired
  })

  useEffect(() => {
    const el = ref.current
    if (!el || !useHls || !data.hls) return
    let hls: Hls | null = null
    let cancelled = false
    let mediaRecovered = false
    const source = `/api/v1/${data.hls}`
    void import('hls.js').then(({ default: HlsClass }) => {
      if (cancelled) return
      if (!HlsClass.isSupported()) {
        // Safari without MSE cannot send the API token with native HLS: use the original.
        setUnsupported(true)
        return
      }
      const instance = new HlsClass({
        xhrSetup: (xhr, url) => {
          // The token goes to our own API only, never to storage (signed URLs).
          if (new URL(url, window.location.href).origin !== window.location.origin) return
          const token = getAccessToken()
          if (token) xhr.setRequestHeader('Authorization', `Bearer ${token}`)
        },
      })
      hls = instance
      instance.on(HlsClass.Events.ERROR, (_event, error) => {
        if (!error.fatal) return
        if (error.type === HlsClass.ErrorTypes.MEDIA_ERROR && !mediaRecovered) {
          mediaRecovered = true
          instance.recoverMediaError()
          return
        }
        if (error.type === HlsClass.ErrorTypes.NETWORK_ERROR) {
          expired.current(el.currentTime, error.response?.code === 401)
          return
        }
        setUnsupported(true)
      })
      instance.loadSource(source)
      instance.attachMedia(el)
    })
    return () => {
      cancelled = true
      hls?.destroy()
    }
  }, [useHls, data.hls])

  return (
    <video
      ref={ref}
      src={useHls ? undefined : data.url}
      poster={data.poster_url ?? undefined}
      controls
      playsInline
      preload="metadata"
      controlsList="nodownload"
      aria-label={label}
      className="aspect-video w-full rounded-2xl bg-black"
      onContextMenu={(e) => e.preventDefault()}
      onLoadedMetadata={(e) => {
        if (resumeAtRef.current > 0) {
          e.currentTarget.currentTime = resumeAtRef.current
          void e.currentTarget.play().catch(() => undefined)
          resumeAtRef.current = 0
        }
      }}
      onError={() => {
        // The original file failed (most likely an expired signature): refresh and resume.
        if (!useHls) onExpired(ref.current?.currentTime ?? 0, false)
      }}
      onPlaying={onPlaying}
    />
  )
}
