import { CalendarDays, Plus, Search, UsersRound } from 'lucide-react'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate } from 'react-router'

import { useActiveCourses, useGroups } from '@/shared/api/academics'
import type { GroupStatus } from '@/shared/api/types'
import { useAuth } from '@/shared/auth/AuthProvider'
import { DataState } from '@/shared/components/DataState'
import { AnimatedPage } from '@/shared/components/motion'
import { PageHeader } from '@/shared/components/PageHeader'
import { PAGE_SIZE, Pagination } from '@/shared/components/Pagination'
import { useDebounce } from '@/shared/hooks/useDebounce'
import { Button } from '@/shared/ui/button'
import { Card, Input, Select } from '@/shared/ui/primitives'

import { GroupFormDialog } from './GroupFormDialog'
import { formatSchedule } from './schedule'
import { GroupStatusBadge, ProgressBar } from './ui'

const STATUSES: GroupStatus[] = ['planned', 'active', 'finished', 'archived']

export function GroupsPage() {
  const { t } = useTranslation()
  const { can } = useAuth()
  const navigate = useNavigate()
  const courses = useActiveCourses()
  const [search, setSearch] = useState('')
  const [status, setStatus] = useState<GroupStatus | ''>('')
  const [courseId, setCourseId] = useState('')
  const [offset, setOffset] = useState(0)
  const [formOpen, setFormOpen] = useState(false)
  const debounced = useDebounce(search.trim(), 300)

  const groups = useGroups({
    search: debounced || undefined,
    status: status || undefined,
    course_id: courseId || undefined,
    offset,
    limit: PAGE_SIZE,
  })
  const items = groups.data?.items ?? []
  const filtered = Boolean(debounced || status || courseId)

  function reset<T>(setter: (v: T) => void) {
    return (v: T) => {
      setter(v)
      setOffset(0)
    }
  }

  return (
    <AnimatedPage>
      <PageHeader
        title={t('groups.title')}
        subtitle={t('groups.subtitle')}
        actions={
          can('group.manage') && (
            <Button onClick={() => setFormOpen(true)}>
              <Plus /> {t('groups.add')}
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
            onChange={(e) => reset(setSearch)(e.target.value)}
          />
        </div>
        {courses.data && courses.data.length > 0 && (
          <Select
            aria-label={t('groups.filterCourse')}
            className="w-52"
            value={courseId}
            onChange={(e) => reset(setCourseId)(e.target.value)}
          >
            <option value="">{`${t('groups.filterCourse')}: ${t('common.all')}`}</option>
            {courses.data.map((c) => (
              <option key={c.id} value={c.id}>
                {c.title}
              </option>
            ))}
          </Select>
        )}
        <Select
          aria-label={t('groups.filterStatus')}
          className="w-44"
          value={status}
          onChange={(e) => reset(setStatus)(e.target.value as GroupStatus | '')}
        >
          <option value="">{`${t('groups.filterStatus')}: ${t('common.all')}`}</option>
          {STATUSES.map((s) => (
            <option key={s} value={s}>
              {t(`groups.statuses.${s}`)}
            </option>
          ))}
        </Select>
      </div>

      <DataState
        query={groups}
        isEmpty={items.length === 0}
        filtered={filtered}
        onClearFilters={() => {
          setSearch('')
          setStatus('')
          setCourseId('')
          setOffset(0)
        }}
        emptyIcon={<UsersRound />}
        emptyTitle={t('groups.empty')}
      >
        <ul className="grid gap-3 lg:grid-cols-2">
          {items.map((g) => (
            <li key={g.id}>
              <Link
                to={`/groups/${g.id}`}
                className="block rounded-2xl focus-visible:ring-4 focus-visible:ring-primary/30 focus-visible:outline-none"
              >
                <Card className="grid gap-3 p-4 transition-colors hover:border-primary/40 sm:p-5">
                  <div className="flex items-start justify-between gap-3">
                    <div className="min-w-0">
                      <h2 className="font-display text-lg font-semibold">{g.name}</h2>
                      <p className="truncate text-sm text-muted">
                        {g.course.title} · {g.teacher.full_name}
                      </p>
                    </div>
                    <GroupStatusBadge status={g.status} />
                  </div>
                  <div className="flex flex-wrap gap-x-4 gap-y-1 text-xs text-muted">
                    <span className="inline-flex items-center gap-1">
                      <CalendarDays className="size-3.5" aria-hidden /> {formatSchedule(t, g.schedule)}
                    </span>
                    <span className="inline-flex items-center gap-1 tabular">
                      <UsersRound className="size-3.5" aria-hidden />{' '}
                      {t('groups.students', { count: g.students_count })}
                    </span>
                  </div>
                  <ProgressBar
                    value={g.released_count}
                    max={g.lessons_total}
                    label={t('groups.released', {
                      released: g.released_count,
                      total: g.lessons_total,
                    })}
                  />
                </Card>
              </Link>
            </li>
          ))}
        </ul>
        <Pagination offset={offset} total={groups.data?.total ?? 0} onChange={setOffset} />
      </DataState>

      <GroupFormDialog
        open={formOpen}
        group={null}
        onClose={() => setFormOpen(false)}
        onSaved={(g) => void navigate(`/groups/${g.id}`)}
      />
    </AnimatedPage>
  )
}
