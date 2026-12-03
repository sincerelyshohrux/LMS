import { Film, Loader2, Paperclip, RotateCcw, Trash2 } from 'lucide-react'
import { useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { MaterialList } from '@/features/media/MaterialList'
import { UploadButton } from '@/features/media/UploadButton'
import { VideoPlayer } from '@/features/media/VideoPlayer'
import {
  MEDIA_RULES,
  useAddMaterial,
  useLessonMedia,
  useRemoveMaterial,
  useReprocessVideo,
  useSetLessonVideo,
} from '@/shared/api/media'
import type { MediaFile } from '@/shared/api/types'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { errorMessage } from '@/shared/i18n'
import { cn, formatBytes } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/dialog'

function formatDuration(seconds: number): string {
  const s = Math.round(seconds)
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  const rest = String(s % 60).padStart(2, '0')
  return h ? `${h}:${String(m).padStart(2, '0')}:${rest}` : `${m}:${rest}`
}

function useLessonMediaPolling(lessonId: string, active: boolean) {
  const qc = useQueryClient()
  useEffect(() => {
    if (!active) return
    const id = window.setInterval(() => void qc.invalidateQueries({ queryKey: ['lesson-media', lessonId] }), 15_000)
    return () => window.clearInterval(id)
  }, [active, lessonId, qc])
}

/** Lesson video and downloadable materials in the course editor. */
export function LessonMediaPanel({ lessonId, canEdit }: { lessonId: string; canEdit: boolean }) {
  const { t } = useTranslation()
  const media = useLessonMedia(lessonId)
  const setVideo = useSetLessonVideo(lessonId)
  const addMaterial = useAddMaterial(lessonId)
  const removeMaterial = useRemoveMaterial(lessonId)
  const reprocess = useReprocessVideo(lessonId)
  const [confirmVideo, setConfirmVideo] = useState(false)
  const [toRemove, setToRemove] = useState<MediaFile | null>(null)
  const video = media.data?.video ?? null
  const processing = video?.video_status === 'queued' || video?.video_status === 'processing'
  // Poll while the worker transcodes, so the status updates without a reload.
  useLessonMediaPolling(lessonId, processing)
  const materials = media.data?.materials ?? []

  async function removeVideo() {
    try {
      await setVideo.mutateAsync(null)
      toast.success(t('media.videoRemoved'))
    } catch (error) {
      toast.error(errorMessage(error))
    }
    setConfirmVideo(false)
  }

  async function doReprocess(mediaId: string) {
    try {
      await reprocess.mutateAsync(mediaId)
      toast.success(t('media.reprocessStarted'))
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }

  async function doRemoveMaterial() {
    if (!toRemove) return
    try {
      await removeMaterial.mutateAsync(toRemove.id)
    } catch (error) {
      toast.error(errorMessage(error))
    }
    setToRemove(null)
  }

  return (
    <DataState query={media} isEmpty={false} skeleton={<RowsSkeleton rows={2} className="h-24" />}>
      <section aria-labelledby={`video-${lessonId}`} className="grid gap-3 rounded-xl border border-border p-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h3 id={`video-${lessonId}`} className="flex items-center gap-2 text-sm font-medium">
            <Film className="size-4 text-muted" aria-hidden /> {t('media.video')}
          </h3>
          {video && canEdit && (
            <Button type="button" variant="ghost" size="sm" onClick={() => setConfirmVideo(true)}>
              <Trash2 /> {t('media.removeVideo')}
            </Button>
          )}
        </div>
        {video ? (
          <>
            <VideoPlayer video={video} />
            <p className="truncate text-xs text-muted">
              {video.original_name} · {formatBytes(video.size)}
              {video.duration_seconds ? ` · ${formatDuration(video.duration_seconds)}` : ''}
            </p>
            {video.video_status && (
              <div
                role="status"
                className={cn(
                  'flex flex-wrap items-center gap-2 rounded-lg border px-3 py-2 text-xs',
                  video.video_status === 'failed'
                    ? 'border-danger/40 bg-danger/5'
                    : video.video_status === 'done'
                      ? 'border-success/30 bg-success/5'
                      : 'border-border bg-surface-2/40',
                )}
              >
                {processing && <Loader2 className="size-3.5 animate-spin text-muted" aria-hidden />}
                <span className="flex-1">
                  {t(`media.videoStatus.${video.video_status}`)}
                  {processing && <span className="block text-muted">{t('media.videoStatusHint')}</span>}
                </span>
                {canEdit && video.video_status === 'failed' && (
                  <Button
                    type="button"
                    variant="secondary"
                    size="sm"
                    loading={reprocess.isPending}
                    onClick={() => void doReprocess(video.id)}
                  >
                    <RotateCcw /> {t('media.reprocess')}
                  </Button>
                )}
              </div>
            )}
          </>
        ) : (
          <p className="text-sm text-muted">{t('media.noVideo')}</p>
        )}
        {canEdit && (
          <UploadButton
            purpose="lesson_video"
            variant={video ? 'secondary' : 'primary'}
            onUploaded={async (m) => {
              await setVideo.mutateAsync(m.id)
            }}
          >
            {video ? t('media.replaceVideo') : t('media.uploadVideo')}
          </UploadButton>
        )}
        {canEdit && (
          <p className="text-xs text-muted">
            {t('media.videoHint', { max: formatBytes(MEDIA_RULES.lesson_video.maxBytes) })}
          </p>
        )}
      </section>

      <section
        aria-labelledby={`materials-${lessonId}`}
        className="mt-4 grid gap-3 rounded-xl border border-border p-4"
      >
        <h3 id={`materials-${lessonId}`} className="flex items-center gap-2 text-sm font-medium">
          <Paperclip className="size-4 text-muted" aria-hidden /> {t('media.materials')}
        </h3>
        {materials.length > 0 ? (
          <MaterialList
            materials={materials}
            onRemove={canEdit ? setToRemove : undefined}
            removingId={removeMaterial.isPending ? removeMaterial.variables : undefined}
          />
        ) : (
          <p className="text-sm text-muted">{t('media.noMaterials')}</p>
        )}
        {canEdit && (
          <>
            <UploadButton
              purpose="lesson_material"
              multiple
              onUploaded={async (m) => {
                await addMaterial.mutateAsync(m.id)
              }}
            >
              {t('media.addMaterial')}
            </UploadButton>
            <p className="text-xs text-muted">
              {t('media.materialHint', { max: formatBytes(MEDIA_RULES.lesson_material.maxBytes) })}
            </p>
          </>
        )}
      </section>

      <ConfirmDialog
        open={confirmVideo}
        onOpenChange={setConfirmVideo}
        title={t('media.removeVideo')}
        description={t('media.confirmRemoveVideo')}
        confirmLabel={t('media.removeVideo')}
        danger
        loading={setVideo.isPending}
        onConfirm={() => void removeVideo()}
      />
      <ConfirmDialog
        open={toRemove !== null}
        onOpenChange={(o) => !o && setToRemove(null)}
        title={t('media.removeMaterial')}
        description={t('media.confirmRemoveMaterial', { name: toRemove?.original_name ?? '' })}
        confirmLabel={t('media.removeMaterial')}
        danger
        loading={removeMaterial.isPending}
        onConfirm={() => void doRemoveMaterial()}
      />
    </DataState>
  )
}
