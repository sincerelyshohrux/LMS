import { ArrowLeft, CheckCircle2, ChevronRight, Circle, Snowflake } from 'lucide-react'
import { useTranslation } from 'react-i18next'
import { Link, useParams, useSearchParams } from 'react-router'

import { useMyGroupLessons, useMyGroups } from '@/shared/api/academics'
import { useMyAssignments } from '@/shared/api/assignments'
import { useMyQuizzes } from '@/shared/api/quizzes'
import { MyQuizList } from '@/features/quizzes/MyQuizList'
import type { MyLessonBrief } from '@/shared/api/types'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { formatSchedule } from '@/features/groups/schedule'
import { ProgressBar } from '@/features/groups/ui'
import { formatDate } from '@/shared/lib/utils'
import { Card, Tabs, TabsContent, TabsList, TabsTrigger } from '@/shared/ui/primitives'

import { AssignmentList } from './AssignmentList'
import { CabinetShell } from './CabinetShell'

export function StudentGroupPage() {
  const { t } = useTranslation()
  const { groupId = '' } = useParams()
  const groups = useMyGroups()
  const group = groups.data?.find((g) => g.id === groupId)
  const frozen = group?.membership_status === 'frozen'
  const lessons = useMyGroupLessons(group && !frozen ? groupId : undefined)
  const list = lessons.data ?? []
  const assignments = useMyAssignments(group && !frozen ? groupId : null)
  const [params, setParams] = useSearchParams()
  const quizzes = useMyQuizzes()
  const groupQuizzes = (quizzes.data ?? []).filter((q) => q.group_id === groupId)
  const openQuizzes = groupQuizzes.filter((q) => q.state === 'open' || q.state === 'in_progress').length
  const tabParam = params.get('tab')
  const tab = tabParam === 'assignments' || tabParam === 'quizzes' ? tabParam : 'lessons'
  const openCount = (assignments.data ?? []).filter(
    (a) => a.can_submit && (a.state === 'not_submitted' || a.state === 'returned'),
  ).length

  const modules: { title: string; lessons: MyLessonBrief[] }[] = []
  for (const l of list) {
    const last = modules.at(-1)
    if (last && last.title === l.module_title) last.lessons.push(l)
    else modules.push({ title: l.module_title, lessons: [l] })
  }
  const nextUp = list.find((l) => !l.completed)?.id

  return (
    <CabinetShell>
      <Link to="/cabinet" className="inline-flex w-fit items-center gap-1.5 text-sm text-muted hover:text-text">
        <ArrowLeft className="size-4" /> {t('cabinet.backToCabinet')}
      </Link>
      <DataState
        query={groups}
        isEmpty={!group}
        emptyTitle={t('errors.GROUP_NOT_FOUND')}
        skeleton={<RowsSkeleton rows={4} />}
      >
        {group && (
          <>
            <Card glass className="grid gap-3 p-5">
              <div>
                <h1 className="font-display text-[24px] leading-tight font-semibold">{group.course.title}</h1>
                <p className="mt-1 text-sm text-muted">
                  {group.name} · {t('cabinet.teacher', { name: group.teacher.full_name })}
                </p>
                <p className="mt-1 text-xs text-muted">{formatSchedule(t, group.schedule)}</p>
              </div>
              {!frozen && (
                <ProgressBar
                  value={group.completed}
                  max={group.released}
                  tone="success"
                  label={t('cabinet.lessonsDone', {
                    completed: group.completed,
                    released: group.released,
                  })}
                />
              )}
            </Card>

            {frozen ? (
              <p className="flex items-start gap-2 rounded-xl border border-warning/40 bg-warning/10 px-3 py-2.5 text-sm">
                <Snowflake className="mt-0.5 size-4 shrink-0 text-warning" aria-hidden /> {t('cabinet.frozenNote')}
              </p>
            ) : (
              <Tabs value={tab} onValueChange={(v) => setParams({ tab: v }, { replace: true })} className="grid gap-4">
                <TabsList className="w-fit">
                  <TabsTrigger value="lessons">{t('groups.tabLessons')}</TabsTrigger>
                  <TabsTrigger value="assignments">
                    {t('assignments.my')}
                    {openCount > 0 && (
                      <span className="ml-1.5 rounded-full bg-primary px-1.5 text-[11px] text-primary-fg tabular">
                        {openCount}
                      </span>
                    )}
                  </TabsTrigger>
                  <TabsTrigger value="quizzes">
                    {t('quizzes.my')}
                    {openQuizzes > 0 && (
                      <span className="ml-1.5 rounded-full bg-primary px-1.5 text-[11px] text-primary-fg tabular">
                        {openQuizzes}
                      </span>
                    )}
                  </TabsTrigger>
                </TabsList>
                <TabsContent value="quizzes">
                  <DataState query={quizzes} isEmpty={false} skeleton={<RowsSkeleton rows={3} className="h-16" />}>
                    <MyQuizList items={groupQuizzes} emptyTitle={t('quizzes.emptyMy')} />
                  </DataState>
                </TabsContent>
                <TabsContent value="assignments">
                  <DataState query={assignments} isEmpty={false} skeleton={<RowsSkeleton rows={3} className="h-16" />}>
                    <AssignmentList items={assignments.data ?? []} emptyTitle={t('assignments.empty')} />
                  </DataState>
                </TabsContent>
                <TabsContent value="lessons">
                  <DataState
                    query={lessons}
                    isEmpty={list.length === 0}
                    emptyTitle={t('cabinet.noLessons')}
                    skeleton={<RowsSkeleton rows={5} className="h-14" />}
                  >
                    <div className="grid gap-5">
                      {modules.map((m, mi) => (
                        <section key={`${mi}-${m.title}`} aria-labelledby={`sm-${mi}`} className="grid gap-2">
                          <h2 id={`sm-${mi}`} className="text-[13px] font-semibold text-muted">
                            {m.title}
                          </h2>
                          <ol className="grid gap-2">
                            {m.lessons.map((l) => (
                              <li key={l.id}>
                                <Link
                                  to={`/cabinet/lessons/${l.id}?g=${group.id}`}
                                  className="block rounded-2xl focus-visible:ring-4 focus-visible:ring-primary/30 focus-visible:outline-none"
                                >
                                  <Card
                                    className={`flex items-center gap-3 p-4 transition-colors hover:border-primary/40 ${
                                      l.id === nextUp ? 'border-primary/50' : ''
                                    }`}
                                  >
                                    {l.completed ? (
                                      <CheckCircle2
                                        className="size-5 shrink-0 text-success"
                                        aria-label={t('cabinet.done')}
                                      />
                                    ) : (
                                      <Circle className="size-5 shrink-0 text-muted" aria-hidden />
                                    )}
                                    <div className="min-w-0 flex-1">
                                      <p className="font-medium">{l.title}</p>
                                      <p className="text-xs text-muted tabular">{formatDate(l.released_at)}</p>
                                    </div>
                                    <ChevronRight className="size-4 shrink-0 text-muted" aria-hidden />
                                  </Card>
                                </Link>
                              </li>
                            ))}
                          </ol>
                        </section>
                      ))}
                    </div>
                  </DataState>
                </TabsContent>
              </Tabs>
            )}
          </>
        )}
      </DataState>
    </CabinetShell>
  )
}
