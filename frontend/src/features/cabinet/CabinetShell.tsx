import { LogOut } from 'lucide-react'
import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { NotificationBell } from '@/features/notifications/NotificationBell'
import { useAuth } from '@/shared/auth/AuthProvider'
import { AnimatedPage } from '@/shared/components/motion'
import { LanguageSwitch } from '@/shared/components/LanguageSwitch'
import { ThemeToggle } from '@/shared/components/ThemeToggle'
import { Button } from '@/shared/ui/button'

/** Mobile-first frame shared by every student cabinet page. */
export function CabinetShell({ children }: { children: ReactNode }) {
  const { t } = useTranslation()
  const { logout } = useAuth()
  return (
    <div className="min-h-dvh">
      <div className="aurora" />
      <header className="sticky top-0 z-30 flex h-14 items-center justify-between border-b border-border/70 bg-bg/70 px-4 backdrop-blur-xl">
        <Link to="/cabinet" className="flex items-center gap-2 rounded-lg font-display font-semibold">
          <img src="/favicon.svg" alt="" className="size-7" />
          {t('app.name')}
        </Link>
        <div className="flex items-center gap-1">
          <NotificationBell />
          <LanguageSwitch />
          <ThemeToggle />
          <Button variant="ghost" size="sm" onClick={() => void logout()}>
            <LogOut /> {t('nav.logout')}
          </Button>
        </div>
      </header>
      <AnimatedPage className="mx-auto grid max-w-2xl gap-5 px-4 py-5 sm:py-8">{children}</AnimatedPage>
    </div>
  )
}
