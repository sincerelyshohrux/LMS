import { BookOpen, Layers, Plus, Search, UsersRound } from 'lucide-react'
import { motion } from 'motion/react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import { useCourses } from '@/shared/api/academics'
import { useAuth } from '@/shared/auth/context'
import { DataState } from '@/shared/components/DataState'
import { AnimatedPage, TiltCard } from '@/shared/components/motion'
import { staggerChild, staggerParent } from '@/shared/components/motion-variants'
import { PageHeader } from '@/shared/components/PageHeader'
import { PAGE_SIZE, Pagination } from '@/shared/components/Pagination'
import { useDebounce } from '@/shared/hooks/useDebounce'
import { Button } from '@/shared/ui/button'
import { Badge, Card, Input, Select, Skeleton } from '@/shared/ui/primitives'

import { CourseFormDialog } from './CourseFormDialog'

type ActiveFilter = '' | 'true' | 'false'

export function CoursesPage() {
  const { t } = useTranslation()
  const { can } = useAuth()
  const navigate = useNavigate()
  const [search, setSearch] = useState('')
  const [active, setActive] = useState<ActiveFilter>('')
  const [offset, setOffset] = useState(0)
  const [formOpen, setFormOpen] = useState(false)
  const debounced = useDebounce(search.trim(), 300)

  const courses = useCourses({
    search: debounced || undefined,
    is_active: active === '' ? undefined : active === 'true',
    offset,
    limit: PAGE_SIZE,
  })
  const filtered = Boolean(debounced) || active !== ''
  const items = courses.data?.items ?? []

  return (
    <AnimatedPage>
      <PageHeader
        title={t('courses.title')}
        subtitle={t('courses.subtitle')}
        actions={
          can('course.manage') && (
            <Button onClick={() => setFormOpen(true)}>
              <Plus /> {t('courses.add')}
            </Button>
          )
        }
      />

      <div className="mb-4 flex flex-wrap gap-2">
        <div className="relative min-w-56 flex-1">
          <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted" />
          <Input
            aria-label={t('common.search')}
            placeholder={t('common.search')}
            className="pl-9"
            value={search}
            onChange={(e) => {
              setSearch(e.target.value)
              setOffset(0)
            }}
          />
        </div>
        <Select
          aria-label={t('groups.filterStatus')}
          className="w-44"
          value={active}
          onChange={(e) => {
            setActive(e.target.value as ActiveFilter)
            setOffset(0)
          }}
        >
          <option value="">{t('common.all')}</option>
          <option value="true">{t('common.active')}</option>
          <option value="false">{t('courses.archived')}</option>
        </Select>
      </div>

      <DataState
        query={courses}
        isEmpty={items.length === 0}
        filtered={filtered}
        onClearFilters={() => {
          setSearch('')
          setActive('')
          setOffset(0)
        }}
        emptyIcon={<BookOpen />}
        emptyTitle={t('courses.empty')}
        skeleton={
          <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3">
            {Array.from({ length: 3 }, (_, i) => (
              <Skeleton key={i} className="h-44 rounded-2xl" />
            ))}
          </div>
        }
      >
        <motion.ul
          variants={staggerParent}
          initial="hidden"
          animate="show"
          className="grid gap-4 sm:grid-cols-2 xl:grid-cols-3"
        >
          {items.map((c) => (
            <motion.li key={c.id} variants={staggerChild}>
              <TiltCard className="h-full">
                <Link
                  to={`/courses/${c.id}`}
                  className="block h-full rounded-2xl focus-visible:ring-4 focus-visible:ring-primary/30 focus-visible:outline-none"
                >
                  <Card className="relative flex h-full flex-col gap-4 overflow-hidden p-5 transition-colors hover:border-primary/40">
                    <div className="absolute -top-12 -right-12 size-36 rounded-full bg-gradient-to-br from-primary/20 to-accent/15 blur-2xl" />
                    <div className="relative flex items-start justify-between gap-3">
                      <div className="rounded-xl bg-primary/12 p-2.5 text-primary">
                        <BookOpen className="size-5" />
                      </div>
                      {!c.is_active && <Badge>{t('courses.archived')}</Badge>}
                    </div>
                    <div className="relative min-w-0">
                      <h2 className="font-display text-lg font-semibold">{c.title}</h2>
                      {c.description && <p className="mt-1 line-clamp-2 text-sm text-muted">{c.description}</p>}
                    </div>
                    <div className="relative mt-auto flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted tabular">
                      <span className="inline-flex items-center gap-1">
                        <Layers className="size-3.5" aria-hidden /> {t('courses.modules', { count: c.modules_count })}
                      </span>
                      <span>{t('courses.lessons', { count: c.lessons_count })}</span>
                      <span className="inline-flex items-center gap-1">
                        <UsersRound className="size-3.5" aria-hidden /> {t('courses.groups', { count: c.groups_count })}
                      </span>
                      {c.duration_months && <span>{t('courses.months', { count: c.duration_months })}</span>}
                    </div>
                  </Card>
                </Link>
              </TiltCard>
            </motion.li>
          ))}
        </motion.ul>
        <Pagination offset={offset} total={courses.data?.total ?? 0} onChange={setOffset} />
      </DataState>

      <CourseFormDialog
        open={formOpen}
        course={null}
        onClose={() => setFormOpen(false)}
        onSaved={(c) => void navigate(`/courses/${c.id}`)}
      />
    </AnimatedPage>
  )
}
