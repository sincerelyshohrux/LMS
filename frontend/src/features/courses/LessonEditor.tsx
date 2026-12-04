import { Save, Trash2 } from 'lucide-react'
import { useEffect, useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { toast } from 'sonner'

import { useDeleteLesson, useLesson, useUpdateLesson } from '@/shared/api/academics'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { Markdown } from '@/shared/components/Markdown'
import { errorMessage } from '@/shared/i18n'
import { formatRelative } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/dialog'
import { Field, Input, Tabs, TabsContent, TabsList, TabsTrigger, Textarea } from '@/shared/ui/primitives'
import { useSyncOnChange } from '@/shared/lib/useSyncOnChange'

/**
 * Edits one lesson's title and Markdown content. Reports unsaved changes to the parent so
 * switching lessons can ask before discarding them.
 */
export function LessonEditor({
  courseId,
  lessonId,
  canEdit,
  onDirtyChange,
  onDeleted,
  extra,
}: {
  courseId: string
  lessonId: string
  canEdit: boolean
  onDirtyChange: (dirty: boolean) => void
  onDeleted: () => void
  /** Extra sections under the editor (lesson media in Phase 3). */
  extra?: ReactNode
}) {
  const { t } = useTranslation()
  const lesson = useLesson(lessonId)
  const update = useUpdateLesson(courseId)
  const remove = useDeleteLesson(courseId)
  const [title, setTitle] = useState('')
  const [content, setContent] = useState('')
  const [confirmDelete, setConfirmDelete] = useState(false)

  useSyncOnChange([lesson.data], () => {
    if (lesson.data) {
      setTitle(lesson.data.title)
      setContent(lesson.data.content)
    }
  })

  const dirty = Boolean(lesson.data && (title !== lesson.data.title || content !== lesson.data.content))
  useEffect(() => onDirtyChange(dirty), [dirty, onDirtyChange])

  async function save() {
    if (!lesson.data || !title.trim()) return
    const input: { title?: string; content?: string } = {}
    if (title.trim() !== lesson.data.title) input.title = title.trim()
    if (content !== lesson.data.content) input.content = content
    try {
      await update.mutateAsync({ id: lesson.data.id, input })
      toast.success(t('courses.saved'))
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }

  async function doDelete() {
    try {
      await remove.mutateAsync(lessonId)
      toast.success(t('lessons.deleted'))
      setConfirmDelete(false)
      onDirtyChange(false)
      onDeleted()
    } catch (error) {
      setConfirmDelete(false)
      toast.error(errorMessage(error))
    }
  }

  return (
    <DataState query={lesson} isEmpty={false} skeleton={<RowsSkeleton rows={6} className="h-12" />}>
      <form
        className="grid gap-4"
        onSubmit={(e) => {
          e.preventDefault()
          void save()
        }}
        onKeyDown={(e) => {
          // Ctrl/Cmd+S saves without leaving the keyboard.
          if ((e.metaKey || e.ctrlKey) && e.key === 's') {
            e.preventDefault()
            void save()
          }
        }}
      >
        <Field label={t('courses.lessonTitle')} htmlFor="lesson-title">
          <Input
            id="lesson-title"
            maxLength={200}
            value={title}
            readOnly={!canEdit}
            aria-invalid={!title.trim()}
            onChange={(e) => setTitle(e.target.value)}
          />
        </Field>

        <Tabs defaultValue={canEdit ? 'write' : 'preview'} className="grid gap-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="text-sm font-medium">{t('lessons.content')}</span>
            <TabsList>
              {canEdit && <TabsTrigger value="write">{t('lessons.write')}</TabsTrigger>}
              <TabsTrigger value="preview">{t('lessons.preview')}</TabsTrigger>
            </TabsList>
          </div>
          {canEdit && (
            <TabsContent value="write" className="grid gap-1.5">
              <Textarea
                aria-label={t('lessons.content')}
                aria-describedby="lesson-md-hint"
                className="min-h-[22rem] font-mono text-[13px]"
                value={content}
                maxLength={100_000}
                onChange={(e) => setContent(e.target.value)}
              />
              <p id="lesson-md-hint" className="text-xs text-muted">
                {t('lessons.markdownHint')}
              </p>
            </TabsContent>
          )}
          <TabsContent value="preview">
            <div className="min-h-[22rem] rounded-xl border border-border bg-bg-elevated/40 p-4">
              {content.trim() ? (
                <Markdown>{content}</Markdown>
              ) : (
                <p className="text-sm text-muted">{t('lessons.emptyPreview')}</p>
              )}
            </div>
          </TabsContent>
        </Tabs>

        {extra}

        <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-4">
          <p className="text-xs text-muted" aria-live="polite">
            {dirty
              ? t('lessons.unsaved')
              : lesson.data && t('lessons.updatedAt', { time: formatRelative(lesson.data.updated_at) })}
          </p>
          {canEdit && (
            <div className="flex gap-2">
              <Button type="button" variant="danger" size="sm" onClick={() => setConfirmDelete(true)}>
                <Trash2 /> {t('lessons.deleteLesson')}
              </Button>
              <Button type="submit" size="sm" disabled={!dirty || !title.trim()} loading={update.isPending}>
                <Save /> {t('common.save')}
              </Button>
            </div>
          )}
        </div>
      </form>

      <ConfirmDialog
        open={confirmDelete}
        onOpenChange={setConfirmDelete}
        title={t('lessons.deleteLesson')}
        description={t('lessons.confirmDelete', { name: lesson.data?.title ?? '' })}
        confirmLabel={t('common.delete')}
        danger
        loading={remove.isPending}
        onConfirm={() => void doDelete()}
      />
    </DataState>
  )
}
