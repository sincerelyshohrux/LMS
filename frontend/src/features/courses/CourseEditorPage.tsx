import {
  ArrowDown,
  ArrowLeft,
  ArrowUp,
  BookOpen,
  FileText,
  MoreHorizontal,
  Pencil,
  Plus,
  Power,
  PowerOff,
  Trash2,
} from 'lucide-react'
import { useCallback, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams, useSearchParams } from 'react-router'
import { toast } from 'sonner'

import {
  useCourse,
  useCreateLesson,
  useCreateModule,
  useDeleteModule,
  useReorderLessons,
  useReorderModules,
  useUpdateCourse,
  useUpdateModule,
} from '@/shared/api/academics'
import type { CourseDetail, CourseModule } from '@/shared/api/types'
import { useAuth } from '@/shared/auth/AuthProvider'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { AnimatedPage } from '@/shared/components/motion'
import { errorMessage } from '@/shared/i18n'
import { cn } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/dialog'
import { Menu, MenuItem, MenuSeparator } from '@/shared/ui/menu'
import { Badge, Card, EmptyState } from '@/shared/ui/primitives'
import { PromptDialog } from '@/shared/ui/prompt-dialog'

import { CourseFormDialog } from './CourseFormDialog'
import { LessonEditor } from './LessonEditor'
import { LessonMediaPanel } from './LessonMediaPanel'

function move<T>(list: T[], index: number, delta: number): T[] {
  const next = [...list]
  const [item] = next.splice(index, 1)
  if (item !== undefined) next.splice(index + delta, 0, item)
  return next
}

type Prompt =
  | { kind: 'module-new' }
  | { kind: 'module-rename'; module: CourseModule }
  | { kind: 'lesson-new'; module: CourseModule }

export function CourseEditorPage() {
  const { t } = useTranslation()
  const { courseId = '' } = useParams()
  const { can } = useAuth()
  const course = useCourse(courseId)
  const [params, setParams] = useSearchParams()
  const selectedId = params.get('lesson')
  const canEdit = can('lesson.manage')

  const [editCourse, setEditCourse] = useState(false)
  const [prompt, setPrompt] = useState<Prompt | null>(null)
  const [deleteModule, setDeleteModule] = useState<CourseModule | null>(null)
  const [pendingLesson, setPendingLesson] = useState<string | null | undefined>(undefined)
  const [dirty, setDirty] = useState(false)
  const onDirtyChange = useCallback((d: boolean) => setDirty(d), [])

  const createModule = useCreateModule()
  const updateModule = useUpdateModule()
  const removeModule = useDeleteModule()
  const reorderModules = useReorderModules()
  const reorderLessons = useReorderLessons()
  const createLesson = useCreateLesson(courseId)
  const updateCourse = useUpdateCourse()

  function selectLesson(id: string | null, force = false) {
    if (!force && dirty && id !== selectedId) {
      setPendingLesson(id)
      return
    }
    setDirty(false)
    setParams(id ? { lesson: id } : {}, { replace: !id })
  }

  async function run<T>(fn: () => Promise<T>): Promise<T | undefined> {
    try {
      return await fn()
    } catch (error) {
      toast.error(errorMessage(error))
      return undefined
    }
  }

  async function submitPrompt(value: string) {
    if (!prompt) return
    if (prompt.kind === 'module-new') {
      await run(() => createModule.mutateAsync({ courseId, title: value }))
    } else if (prompt.kind === 'module-rename') {
      await run(() => updateModule.mutateAsync({ id: prompt.module.id, title: value }))
    } else {
      const lesson = await run(() => createLesson.mutateAsync({ moduleId: prompt.module.id, title: value }))
      if (lesson) selectLesson(lesson.id, true)
    }
    setPrompt(null)
  }

  return (
    <AnimatedPage>
      <Link
        to="/courses"
        className="mb-3 inline-flex items-center gap-1.5 text-sm text-muted hover:text-text"
      >
        <ArrowLeft className="size-4" /> {t('courses.backToList')}
      </Link>
      <DataState query={course} isEmpty={false} skeleton={<RowsSkeleton rows={6} className="h-14" />}>
        {course.data && (
          <>
            <CourseHeader
              course={course.data}
              canManage={can('course.manage')}
              onEdit={() => setEditCourse(true)}
              onToggleActive={() =>
                void run(() =>
                  updateCourse.mutateAsync({ id: courseId, input: { is_active: !course.data.is_active } }),
                )
              }
            />
            {!canEdit && (
              <p className="mb-4 rounded-xl border border-border bg-surface-2/50 px-3 py-2 text-sm text-muted">
                {t('courses.readOnly')}
              </p>
            )}
            <div className="grid gap-4 lg:grid-cols-[minmax(280px,340px)_1fr]">
              <Card className={cn('h-fit p-3', selectedId && 'hidden lg:block')}>
                <div className="mb-2 flex items-center justify-between gap-2 px-2 pt-1">
                  <h2 className="font-display font-semibold">{t('courses.structure')}</h2>
                  {canEdit && (
                    <Button size="sm" variant="secondary" onClick={() => setPrompt({ kind: 'module-new' })}>
                      <Plus /> {t('courses.addModule')}
                    </Button>
                  )}
                </div>
                {course.data.modules.length === 0 ? (
                  <EmptyState icon={<BookOpen />} title={t('courses.noModules')} />
                ) : (
                  <ol className="grid gap-3">
                    {course.data.modules.map((m, mi, modules) => (
                      <li key={m.id} className="rounded-xl border border-border/70 bg-surface-2/30">
                        <div className="flex items-center gap-2 px-3 py-2">
                          <span className="text-xs text-muted tabular">{mi + 1}.</span>
                          <h3 className="min-w-0 flex-1 truncate text-sm font-semibold">{m.title}</h3>
                          {canEdit && (
                            <Menu
                              trigger={
                                <Button variant="ghost" size="icon" aria-label={`${t('common.actions')}: ${m.title}`}>
                                  <MoreHorizontal />
                                </Button>
                              }
                            >
                              <MenuItem onSelect={() => setPrompt({ kind: 'lesson-new', module: m })}>
                                <Plus /> {t('courses.addLesson')}
                              </MenuItem>
                              <MenuItem onSelect={() => setPrompt({ kind: 'module-rename', module: m })}>
                                <Pencil /> {t('courses.renameModule')}
                              </MenuItem>
                              <MenuItem
                                disabled={mi === 0}
                                onSelect={() =>
                                  void run(() =>
                                    reorderModules.mutateAsync({
                                      courseId,
                                      ids: move(modules, mi, -1).map((x) => x.id),
                                    }),
                                  )
                                }
                              >
                                <ArrowUp /> {t('courses.moveUp')}
                              </MenuItem>
                              <MenuItem
                                disabled={mi === modules.length - 1}
                                onSelect={() =>
                                  void run(() =>
                                    reorderModules.mutateAsync({
                                      courseId,
                                      ids: move(modules, mi, 1).map((x) => x.id),
                                    }),
                                  )
                                }
                              >
                                <ArrowDown /> {t('courses.moveDown')}
                              </MenuItem>
                              <MenuSeparator />
                              <MenuItem danger onSelect={() => setDeleteModule(m)}>
                                <Trash2 /> {t('courses.deleteModule')}
                              </MenuItem>
                            </Menu>
                          )}
                        </div>
                        {m.lessons.length === 0 ? (
                          <p className="px-3 pb-3 text-xs text-muted">{t('courses.noLessons')}</p>
                        ) : (
                          <ol className="grid gap-0.5 px-1.5 pb-1.5">
                            {m.lessons.map((l, li, lessons) => {
                              const active = l.id === selectedId
                              return (
                                <li key={l.id} className="group flex items-center gap-1">
                                  <button
                                    type="button"
                                    aria-current={active ? 'true' : undefined}
                                    onClick={() => selectLesson(l.id)}
                                    className={cn(
                                      'flex min-w-0 flex-1 cursor-pointer items-center gap-2 rounded-lg px-2 py-2 text-left text-sm transition-colors',
                                      active
                                        ? 'bg-primary/12 text-text ring-1 ring-primary/25'
                                        : 'text-muted hover:bg-surface-2/70 hover:text-text',
                                    )}
                                  >
                                    <FileText className={cn('size-4 shrink-0', active && 'text-primary')} />
                                    <span className="truncate">{l.title}</span>
                                  </button>
                                  {canEdit && (
                                    <span className="flex shrink-0 opacity-100 transition-opacity lg:opacity-0 lg:group-focus-within:opacity-100 lg:group-hover:opacity-100">
                                      <Button
                                        variant="ghost"
                                        size="icon"
                                        className="size-7"
                                        disabled={li === 0}
                                        aria-label={`${t('courses.moveUp')}: ${l.title}`}
                                        onClick={() =>
                                          void run(() =>
                                            reorderLessons.mutateAsync({
                                              moduleId: m.id,
                                              ids: move(lessons, li, -1).map((x) => x.id),
                                            }),
                                          )
                                        }
                                      >
                                        <ArrowUp />
                                      </Button>
                                      <Button
                                        variant="ghost"
                                        size="icon"
                                        className="size-7"
                                        disabled={li === lessons.length - 1}
                                        aria-label={`${t('courses.moveDown')}: ${l.title}`}
                                        onClick={() =>
                                          void run(() =>
                                            reorderLessons.mutateAsync({
                                              moduleId: m.id,
                                              ids: move(lessons, li, 1).map((x) => x.id),
                                            }),
                                          )
                                        }
                                      >
                                        <ArrowDown />
                                      </Button>
                                    </span>
                                  )}
                                </li>
                              )
                            })}
                          </ol>
                        )}
                        {canEdit && (
                          <button
                            type="button"
                            onClick={() => setPrompt({ kind: 'lesson-new', module: m })}
                            className="flex w-full cursor-pointer items-center gap-2 border-t border-border/60 px-3 py-2 text-xs font-medium text-muted hover:text-primary"
                          >
                            <Plus className="size-3.5" /> {t('courses.addLesson')}
                          </button>
                        )}
                      </li>
                    ))}
                  </ol>
                )}
              </Card>

              <Card className={cn('p-5', !selectedId && 'hidden lg:block')}>
                {selectedId ? (
                  <>
                    <Button variant="ghost" size="sm" className="mb-3 -ml-2 lg:hidden" onClick={() => selectLesson(null)}>
                      <ArrowLeft /> {t('courses.structure')}
                    </Button>
                    <LessonEditor
                      key={selectedId}
                      courseId={courseId}
                      lessonId={selectedId}
                      canEdit={canEdit}
                      onDirtyChange={onDirtyChange}
                      onDeleted={() => selectLesson(null, true)}
                      extra={<LessonMediaPanel lessonId={selectedId} canEdit={canEdit && can('media.upload')} />}
                    />
                  </>
                ) : (
                  <EmptyState icon={<FileText />} title={t('courses.selectLesson')} />
                )}
              </Card>
            </div>

            <CourseFormDialog open={editCourse} course={course.data} onClose={() => setEditCourse(false)} />
          </>
        )}
      </DataState>

      <PromptDialog
        open={prompt !== null}
        onOpenChange={(o) => !o && setPrompt(null)}
        title={
          prompt?.kind === 'module-new'
            ? t('courses.addModule')
            : prompt?.kind === 'module-rename'
              ? t('courses.renameModule')
              : t('courses.addLesson')
        }
        label={prompt?.kind === 'lesson-new' ? t('courses.lessonTitle') : t('courses.moduleTitle')}
        initialValue={prompt?.kind === 'module-rename' ? prompt.module.title : ''}
        submitLabel={prompt?.kind === 'module-rename' ? t('common.save') : t('common.create')}
        loading={createModule.isPending || updateModule.isPending || createLesson.isPending}
        onSubmit={(v) => void submitPrompt(v)}
      />
      <ConfirmDialog
        open={deleteModule !== null}
        onOpenChange={(o) => !o && setDeleteModule(null)}
        title={t('courses.deleteModule')}
        description={t('courses.confirmDeleteModule', { name: deleteModule?.title ?? '' })}
        confirmLabel={t('common.delete')}
        danger
        loading={removeModule.isPending}
        onConfirm={() => {
          const target = deleteModule
          if (target) void run(() => removeModule.mutateAsync(target.id)).then(() => setDeleteModule(null))
        }}
      />
      <ConfirmDialog
        open={pendingLesson !== undefined}
        onOpenChange={(o) => !o && setPendingLesson(undefined)}
        title={t('lessons.unsaved')}
        description={t('lessons.discardQuestion')}
        confirmLabel={t('lessons.discard')}
        danger
        onConfirm={() => {
          const target = pendingLesson ?? null
          setPendingLesson(undefined)
          selectLesson(target, true)
        }}
      />
    </AnimatedPage>
  )
}

function CourseHeader({
  course,
  canManage,
  onEdit,
  onToggleActive,
}: {
  course: CourseDetail
  canManage: boolean
  onEdit: () => void
  onToggleActive: () => void
}) {
  const { t } = useTranslation()
  return (
    <div className="mb-5 flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        <h1 className="font-display text-[26px] leading-tight font-semibold sm:text-[32px]">{course.title}</h1>
        {course.description && <p className="mt-1 max-w-3xl text-sm text-muted">{course.description}</p>}
        <div className="mt-2 flex flex-wrap gap-2 text-xs">
          {!course.is_active && <Badge>{t('courses.archived')}</Badge>}
          <Badge tone="primary">{t('courses.modules', { count: course.modules_count })}</Badge>
          <Badge tone="accent">{t('courses.lessons', { count: course.lessons_count })}</Badge>
          <Badge>{t('courses.groups', { count: course.groups_count })}</Badge>
          {course.duration_months && <Badge>{t('courses.months', { count: course.duration_months })}</Badge>}
        </div>
      </div>
      {canManage && (
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" size="sm" onClick={onEdit}>
            <Pencil /> {t('common.edit')}
          </Button>
          <Button variant="ghost" size="sm" onClick={onToggleActive}>
            {course.is_active ? <PowerOff /> : <Power />}{' '}
            {course.is_active ? t('courses.archive') : t('courses.restore')}
          </Button>
        </div>
      )}
    </div>
  )
}
