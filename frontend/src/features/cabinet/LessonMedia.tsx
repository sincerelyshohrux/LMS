import { Paperclip } from 'lucide-react'
import { useTranslation } from 'react-i18next'

import { MaterialList } from '@/features/media/MaterialList'
import { VideoPlayer } from '@/features/media/VideoPlayer'
import { useMyLessonMedia } from '@/shared/api/media'
import { Skeleton } from '@/shared/ui/primitives'

/** Lesson video and materials for students; renders nothing when the lesson has none. */
export function LessonMedia({ lessonId }: { lessonId: string }) {
  const { t } = useTranslation()
  const media = useMyLessonMedia(lessonId)
  if (media.isPending) return <Skeleton className="aspect-video w-full rounded-2xl" />
  if (!media.data) return null
  const { video, materials } = media.data
  return (
    <>
      {video && <VideoPlayer video={video} />}
      {materials.length > 0 && (
        <section aria-labelledby="lesson-materials" className="grid gap-2">
          <h2 id="lesson-materials" className="flex items-center gap-2 text-sm font-semibold">
            <Paperclip className="size-4 text-muted" aria-hidden /> {t('media.materials')}
          </h2>
          <MaterialList materials={materials} />
        </section>
      )}
    </>
  )
}
