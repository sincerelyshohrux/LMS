import { BookOpen, CalendarCheck, ClipboardList, LogOut, Mail, Phone, User, type LucideIcon } from 'lucide-react'
import { motion } from 'motion/react'
import { useTranslation } from 'react-i18next'

import { useAuth, useMe } from '@/shared/auth/AuthProvider'
import { AnimatedPage, staggerChild, staggerParent } from '@/shared/components/motion'
import { ThemeToggle } from '@/shared/components/ThemeToggle'
import { KnowledgeCoreScene } from '@/shared/three'
import { Button } from '@/shared/ui/button'
import { Avatar, Badge, Card } from '@/shared/ui/primitives'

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
  const { logout } = useAuth()
  const me = useMe()
  const firstName = me.full_name.split(' ')[0] ?? me.full_name

  return (
    <div className="min-h-dvh">
      <div className="aurora" />
      <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-border/70 bg-bg/70 px-4 backdrop-blur-xl">
        <span className="flex items-center gap-2 font-display font-semibold">
          <img src="/favicon.svg" alt="" className="size-7" />
          {t('app.name')}
        </span>
        <div className="flex items-center gap-1">
          <ThemeToggle />
          <Button variant="ghost" size="sm" onClick={() => void logout()}>
            <LogOut /> {t('nav.logout')}
          </Button>
        </div>
      </header>

      <AnimatedPage className="mx-auto grid max-w-2xl gap-5 px-4 py-5 sm:py-8">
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

        <section aria-labelledby="modules-title" className="grid gap-3">
          <h2 id="modules-title" className="font-display text-xl font-semibold">
            {t('cabinet.lessonsSoon')}
          </h2>
          <motion.ul variants={staggerParent} initial="hidden" animate="show" className="grid gap-3">
            <UpcomingModule icon={BookOpen} label={t('cabinet.courses')} />
            <UpcomingModule icon={ClipboardList} label={t('cabinet.assignments')} />
            <UpcomingModule icon={CalendarCheck} label={t('cabinet.attendance')} />
          </motion.ul>
        </section>
      </AnimatedPage>
    </div>
  )
}
