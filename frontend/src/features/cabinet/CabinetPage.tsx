import { BookOpen, CalendarCheck, ChevronRight, Mail, Phone, Snowflake, User, type LucideIcon } from 'lucide-react'
import { motion } from 'motion/react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { formatSchedule } from '@/features/groups/schedule'
import { ProgressBar } from '@/features/groups/ui'
import { useMyGroups } from '@/shared/api/academics'
import { useMyAssignments } from '@/shared/api/assignments'
import { useMe } from '@/shared/auth/AuthProvider'
import { DataState, RowsSkeleton } from '@/shared/components/DataState'
import { staggerChild, staggerParent } from '@/shared/components/motion'
import { KnowledgeCoreScene } from '@/shared/three'
import { Avatar, Badge, Card } from '@/shared/ui/primitives'

import { AssignmentList } from './AssignmentList'
import { CabinetShell } from './CabinetShell'

/** A module that arrives in a later phase: visibly inactive, not clickable. */
function UpcomingModule({ icon: Icon, label }: { icon: LucideIcon; label: string }) {
  const { t } = useTranslation()
  return (
    <motion.li variants={staggerChild}>
      <Card className="flex items-center gap-4 p-4 opacity-70" aria-disabled>
        <div className="rounded-xl bg-surface-2 p-2.5 text-muted">
          <Icon className="size-5" />
        </div>
        <span className="flex-1 font-medium">{label}</span>
        <Badge>{t('common.soon')}</Badge>
      </Card>
    </motion.li>
  )
}

function ProfileRow({ icon: Icon, label, value }: { icon: LucideIcon; label: string; value: string }) {
  return (
    <div className="flex items-center gap-3 py-2.5">
      <Icon className="size-4 shrink-0 text-muted" aria-hidden />
      <dt className="sr-only">{label}</dt>
      <dd className="min-w-0 truncate">{value}</dd>
    </div>
  )
}

/** Mobile-first student cabinet. Students see only their own data. */
export function CabinetPage() {
  const { t } = useTranslation()
  const groups = useMyGroups()
  const assignments = useMyAssignments()
  // Work still to do: open for submission and not yet sent (or sent back), nearest first.
  const upcoming = (assignments.data ?? [])
    .filter((a) => a.can_submit && (a.state === 'not_submitted' || a.state === 'returned'))
    .slice(0, 5)
  const me = useMe()
  const firstName = me.full_name.split(' ')[0] ?? me.full_name

  return (
    <CabinetShell>
      <Card glass className="relative overflow-hidden">
        <div className="grid grid-cols-[1fr_auto] items-center gap-2 p-5">
          <div>
            <h1 className="font-display text-[26px] leading-tight font-semibold">
              {t('cabinet.hello', { name: firstName })}
            </h1>
            <p className="mt-1 text-sm text-muted">{t('cabinet.subtitle')}</p>
          </div>
          <KnowledgeCoreScene className="h-28 w-28 sm:h-32 sm:w-36" />
        </div>
      </Card>

      <Card className="p-5">
        <h2 className="mb-2 font-display text-xl font-semibold">{t('cabinet.profile')}</h2>
        <div className="mb-2 flex items-center gap-3">
          <Avatar name={me.full_name} className="size-12" />
          <div className="min-w-0">
            <p className="truncate font-medium">{me.full_name}</p>
            <p className="text-sm text-muted">{me.role_name}</p>
          </div>
        </div>
        <dl className="divide-y divide-border/60">
          {me.username && <ProfileRow icon={User} label={t('staff.username')} value={`@${me.username}`} />}
          {me.phone && <ProfileRow icon={Phone} label={t('staff.phone')} value={me.phone} />}
          {me.email && <ProfileRow icon={Mail} label={t('staff.email')} value={me.email} />}
        </dl>
        {!me.can_change_password && <p className="mt-3 text-xs text-muted">{t('cabinet.passwordNote')}</p>}
      </Card>

      <section aria-labelledby="groups-title" className="grid gap-3">
        <h2 id="groups-title" className="font-display text-xl font-semibold">
          {t('cabinet.myGroups')}
        </h2>
        <DataState
          query={groups}
          isEmpty={(groups.data ?? []).length === 0}
          emptyIcon={<BookOpen />}
          emptyTitle={t('cabinet.noGroups')}
          skeleton={<RowsSkeleton rows={2} className="h-24" />}
        >
          <ul className="grid gap-3">
            {(groups.data ?? []).map((g) => (
              <li key={g.id}>
                <Link
                  to={`/cabinet/groups/${g.id}`}
                  className="block rounded-2xl focus-visible:ring-4 focus-visible:ring-primary/30 focus-visible:outline-none"
                >
                  <Card className="grid gap-3 p-4 transition-colors hover:border-primary/40">
                    <div className="flex items-start gap-3">
                      <div className="rounded-xl bg-primary/12 p-2.5 text-primary">
                        <BookOpen className="size-5" />
                      </div>
                      <div className="min-w-0 flex-1">
                        <p className="font-medium">{g.course.title}</p>
                        <p className="truncate text-xs text-muted">
                          {g.name} · {formatSchedule(t, g.schedule)}
                        </p>
                      </div>
                      <ChevronRight className="mt-1 size-4 shrink-0 text-muted" aria-hidden />
                    </div>
                    {g.membership_status === 'frozen' ? (
                      <p className="flex items-center gap-2 text-xs text-warning">
                        <Snowflake className="size-3.5" aria-hidden /> {t('groups.memberStatuses.frozen')}
                      </p>
                    ) : (
                      <ProgressBar
                        value={g.completed}
                        max={g.released}
                        tone="success"
                        label={t('cabinet.lessonsDone', {
                          completed: g.completed,
                          released: g.released,
                        })}
                      />
                    )}
                  </Card>
                </Link>
              </li>
            ))}
          </ul>
        </DataState>
      </section>

      <section aria-labelledby="upcoming-title" className="grid gap-3">
        <h2 id="upcoming-title" className="font-display text-xl font-semibold">
          {t('assignments.upcoming')}
        </h2>
        <DataState query={assignments} isEmpty={false} skeleton={<RowsSkeleton rows={2} className="h-16" />}>
          <AssignmentList items={upcoming} emptyTitle={t('assignments.noUpcoming')} />
        </DataState>
      </section>

      <motion.ul variants={staggerParent} initial="hidden" animate="show" className="grid gap-3">
        <UpcomingModule icon={CalendarCheck} label={t('cabinet.attendance')} />
      </motion.ul>
    </CabinetShell>
  )
}
