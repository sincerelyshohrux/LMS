import {
  Activity,
  BookOpen,
  Building2,
  ChevronDown,
  GraduationCap,
  KeyRound,
  LayoutDashboard,
  LogOut,
  Menu as MenuIcon,
  MonitorSmartphone,
  ShieldCheck,
  Target,
  Users,
  UsersRound,
  ClipboardCheck,
  Wallet,
  Gift,
  CalendarDays,
  FileSpreadsheet,
  X,
} from 'lucide-react'
import { motion } from 'motion/react'
import { Dialog as DialogPrimitive } from 'radix-ui'
import { useState, type ComponentType } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router'
import { toast } from 'sonner'

import { NotificationBell } from '@/features/notifications/NotificationBell'
import { useAuth, useMe } from '@/shared/auth/context'
import { LanguageSwitch } from '@/shared/components/LanguageSwitch'
import { ThemeToggle } from '@/shared/components/ThemeToggle'
import { cn } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { Menu, MenuItem, MenuSeparator } from '@/shared/ui/menu'
import { Avatar, Badge } from '@/shared/ui/primitives'
import { useSyncOnChange } from '@/shared/lib/useSyncOnChange'

interface NavItem {
  to: string
  label: string
  icon: ComponentType<{ className?: string }>
  permission?: string
}

function useNavItems(): NavItem[] {
  const { t } = useTranslation()
  const { can } = useAuth()
  const items: NavItem[] = [
    { to: '/', label: t('nav.dashboard'), icon: LayoutDashboard },
    { to: '/staff', label: t('nav.staff'), icon: Users, permission: 'staff.view' },
    { to: '/students', label: t('nav.students'), icon: GraduationCap, permission: 'student.view' },
    { to: '/courses', label: t('nav.courses'), icon: BookOpen, permission: 'course.view' },
    { to: '/groups', label: t('nav.groups'), icon: UsersRound, permission: 'group.view' },
    { to: '/schedule', label: t('nav.schedule'), icon: CalendarDays, permission: 'group.view' },
    { to: '/reviews', label: t('nav.reviews'), icon: ClipboardCheck, permission: 'submission.grade' },
    { to: '/leads', label: t('nav.leads'), icon: Target, permission: 'lead.view' },
    { to: '/payments', label: t('nav.payments'), icon: Wallet, permission: 'payment.view' },
    { to: '/rewards', label: t('nav.rewards'), icon: Gift, permission: 'reward.manage' },
    { to: '/reports', label: t('nav.reports'), icon: FileSpreadsheet, permission: 'group.view' },
    { to: '/branches', label: t('nav.branches'), icon: Building2, permission: 'branch.view' },
    { to: '/roles', label: t('nav.roles'), icon: ShieldCheck, permission: 'role.view' },
    { to: '/activity', label: t('nav.activity'), icon: Activity, permission: 'audit.view' },
  ]
  return items.filter((i) => !i.permission || can(i.permission))
}

function NavList({ layoutId, onNavigate }: { layoutId: string; onNavigate?: () => void }) {
  const { t } = useTranslation()
  const items = useNavItems()
  const location = useLocation()
  return (
    <nav aria-label={t('nav.mainNav')} className="grid gap-1">
      {items.map((item) => {
        const active = item.to === '/' ? location.pathname === '/' : location.pathname.startsWith(item.to)
        return (
          <NavLink
            key={item.to}
            to={item.to}
            end={item.to === '/'}
            onClick={onNavigate}
            className={cn(
              'relative flex items-center gap-3 rounded-xl px-3 py-2.5 text-[15px] font-medium transition-colors',
              active ? 'text-text' : 'text-muted hover:bg-surface-2/60 hover:text-text',
            )}
          >
            {active && (
              // One indicator that glides between items (separate ids for sidebar and drawer).
              <motion.span
                layoutId={layoutId}
                className="absolute inset-0 rounded-xl border border-primary/25 bg-primary/12"
                transition={{ type: 'spring', stiffness: 420, damping: 34 }}
              />
            )}
            <item.icon className={cn('relative size-[18px]', active && 'text-primary')} />
            <span className="relative">{item.label}</span>
          </NavLink>
        )
      })}
    </nav>
  )
}

function Brand() {
  const { t } = useTranslation()
  return (
    <Link to="/" className="flex items-center gap-3 rounded-xl px-2 py-1">
      <img src="/favicon.svg" alt="" className="size-8" />
      <span className="font-display text-lg font-semibold">{t('app.name')}</span>
    </Link>
  )
}

function AccountMenu() {
  const me = useMe()
  const { logout, logoutAll } = useAuth()
  const { t } = useTranslation()
  const navigate = useNavigate()
  return (
    <Menu
      trigger={
        <button
          type="button"
          aria-label={t('common.account')}
          className="flex cursor-pointer items-center gap-2 rounded-xl p-1 pr-2 hover:bg-surface-2"
        >
          <Avatar name={me.full_name} className="size-8" />
          <span className="hidden max-w-40 truncate text-sm font-medium sm:block">{me.full_name}</span>
          <ChevronDown className="size-4 text-muted" />
        </button>
      }
    >
      <div className="px-3 py-2">
        <p className="truncate text-sm font-medium">{me.full_name}</p>
        <p className="truncate text-xs text-muted">{me.role_name}</p>
      </div>
      <MenuSeparator />
      {me.can_change_password && (
        <MenuItem onSelect={() => navigate('/change-password')}>
          <KeyRound /> {t('nav.changePassword')}
        </MenuItem>
      )}
      <MenuItem
        onSelect={() => {
          void logoutAll().then(() => toast.success(t('auth.loggedOutAll')))
        }}
      >
        <MonitorSmartphone /> {t('nav.logoutAll')}
      </MenuItem>
      <MenuItem danger onSelect={() => void logout()}>
        <LogOut /> {t('nav.logout')}
      </MenuItem>
    </Menu>
  )
}

function MobileDrawer() {
  const { t } = useTranslation()
  const [open, setOpen] = useState(false)
  const location = useLocation()
  // Close after navigation; Radix returns focus to the trigger.
  useSyncOnChange([location.pathname], () => setOpen(false))

  return (
    <DialogPrimitive.Root open={open} onOpenChange={setOpen}>
      <DialogPrimitive.Trigger asChild>
        <Button variant="ghost" size="icon" className="lg:hidden" aria-label={t('common.menu')}>
          <MenuIcon />
        </Button>
      </DialogPrimitive.Trigger>
      <DialogPrimitive.Portal>
        <DialogPrimitive.Overlay className="fixed inset-0 z-40 bg-black/55 backdrop-blur-sm data-[state=open]:animate-[fade-in_150ms_ease-out] lg:hidden" />
        <DialogPrimitive.Content className="fixed inset-y-0 left-0 z-50 flex w-[min(18rem,85vw)] flex-col gap-6 border-r border-border bg-bg p-4 data-[state=open]:animate-[slide-in-left_260ms_cubic-bezier(0.2,0.9,0.3,1)] lg:hidden">
          <DialogPrimitive.Title className="sr-only">{t('nav.mainNav')}</DialogPrimitive.Title>
          <DialogPrimitive.Description className="sr-only">{t('app.name')}</DialogPrimitive.Description>
          <div className="flex items-center justify-between">
            <Brand />
            <DialogPrimitive.Close asChild>
              <Button variant="ghost" size="icon" aria-label={t('common.close')}>
                <X />
              </Button>
            </DialogPrimitive.Close>
          </div>
          <div className="flex-1 overflow-y-auto">
            <NavList layoutId="nav-active-mobile" onNavigate={() => setOpen(false)} />
          </div>
        </DialogPrimitive.Content>
      </DialogPrimitive.Portal>
    </DialogPrimitive.Root>
  )
}

export function AppShell() {
  const me = useMe()

  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[240px_1fr]">
      <div className="aurora" />

      <aside className="sticky top-0 hidden h-dvh flex-col gap-6 border-r border-border/70 bg-bg-elevated/60 p-4 backdrop-blur-xl lg:flex">
        <Brand />
        <div className="flex-1 overflow-y-auto">
          <NavList layoutId="nav-active" />
        </div>
      </aside>

      <div className="flex min-w-0 flex-col">
        <header className="sticky top-0 z-30 flex h-16 items-center justify-between gap-3 border-b border-border/70 bg-bg/70 px-4 backdrop-blur-xl sm:px-6 lg:px-8">
          <div className="flex min-w-0 items-center gap-2">
            <MobileDrawer />
            <Badge tone={me.is_owner ? 'primary' : 'accent'} className="truncate">
              {me.role_name}
            </Badge>
          </div>
          <div className="flex items-center gap-1">
            <NotificationBell />
            <LanguageSwitch />
            <ThemeToggle />
            <AccountMenu />
          </div>
        </header>
        <main className="mx-auto w-full max-w-7xl flex-1 p-4 sm:p-6 lg:p-8">
          <Outlet />
        </main>
      </div>
    </div>
  )
}
