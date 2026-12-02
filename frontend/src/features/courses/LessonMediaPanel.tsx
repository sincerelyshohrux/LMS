import { Film, Paperclip, Trash2 } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { MaterialList } from '@/features/media/MaterialList'
import { UploadButton } from '@/features/media/UploadButton'
import { VideoPlayer } from '@/features/media/VideoPlayer'
import { MEDIA_RULES, useAddMaterial, useLessonMedia, useRemoveMaterial, useSetLessonVideo } from '@/shared/api/media'
import type { MediaFile } from '@/shared/api/types'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { errorMessage } from '@/shared/i18n'
import { formatBytes } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/dialog'

/** Lesson video and downloadable materials in the course editor. */
export function LessonMediaPanel({ lessonId, canEdit }: { lessonId: string; canEdit: boolean }) {
  const { t } = useTranslation()
  const media = useLessonMedia(lessonId)
  const setVideo = useSetLessonVideo(lessonId)
  const addMaterial = useAddMaterial(lessonId)
  const removeMaterial = useRemoveMaterial(lessonId)
  const [confirmVideo, setConfirmVideo] = useState(false)
  const [toRemove, setToRemove] = useState<MediaFile | null>(null)
  const video = media.data?.video ?? null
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
            </p>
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
