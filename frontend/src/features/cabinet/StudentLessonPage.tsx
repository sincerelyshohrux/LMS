import { ArrowLeft, ArrowRight, CheckCircle2 } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link, useParams, useSearchParams } from 'react-router'
import { toast } from 'sonner'

import { useCompleteLesson, useMyGroupLessons, useMyLesson } from '@/shared/api/academics'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { Markdown } from '@/shared/components/Markdown'
import { errorMessage } from '@/shared/i18n'
import { Button } from '@/shared/ui/button'
import { Card } from '@/shared/ui/primitives'

import { CabinetShell } from './CabinetShell'
import { LessonMedia } from './LessonMedia'

export function StudentLessonPage() {
  const { t } = useTranslation()
  const { lessonId = '' } = useParams()
  const [params] = useSearchParams()
  const groupId = params.get('g') ?? undefined
  const lesson = useMyLesson(lessonId)
  const siblings = useMyGroupLessons(groupId)
  const complete = useCompleteLesson()

  const list = siblings.data ?? []
  const index = list.findIndex((l) => l.id === lessonId)
  const next = index >= 0 ? list[index + 1] : undefined
  const back = groupId ? `/cabinet/groups/${groupId}` : '/cabinet'

  async function markDone() {
    try {
      await complete.mutateAsync(lessonId)
      toast.success(t('cabinet.markedDone'))
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }

  return (
    <CabinetShell>
      <Link to={back} className="inline-flex w-fit items-center gap-1.5 text-sm text-muted hover:text-text">
        <ArrowLeft className="size-4" /> {groupId ? t('cabinet.backToGroup') : t('cabinet.backToCabinet')}
      </Link>
      <DataState query={lesson} isEmpty={false} skeleton={<RowsSkeleton rows={6} className="h-10" />}>
        {lesson.data && (
          <>
            <header>
              <p className="text-xs font-medium text-muted">{lesson.data.module_title}</p>
              <h1 className="mt-1 font-display text-[26px] leading-tight font-semibold">{lesson.data.title}</h1>
            </header>
            <LessonMedia lessonId={lesson.data.id} />
            <Card className="p-5">
              {lesson.data.content.trim() ? (
                <Markdown>{lesson.data.content}</Markdown>
              ) : (
                <p className="text-sm text-muted">{t('lessons.emptyPreview')}</p>
              )}
            </Card>
            <div className="flex flex-wrap items-center justify-between gap-3">
              {lesson.data.completed ? (
                <p className="inline-flex items-center gap-2 text-sm font-medium text-success" role="status">
                  <CheckCircle2 className="size-5" aria-hidden /> {t('cabinet.done')}
                </p>
              ) : (
                <Button loading={complete.isPending} onClick={() => void markDone()}>
                  <CheckCircle2 /> {t('cabinet.markDone')}
                </Button>
              )}
              {next && (
                <Button variant="secondary" asChild>
                  <Link to={`/cabinet/lessons/${next.id}?g=${groupId}`}>
                    {next.title} <ArrowRight />
                  </Link>
                </Button>
              )}
            </div>
          </>
        )}
      </DataState>
    </CabinetShell>
  )
}
