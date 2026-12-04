import {
  History,
  KeyRound,
  LineChart,
  MoreHorizontal,
  Pencil,
  Plus,
  Power,
  PowerOff,
  Search,
  ShieldCheck,
  UserRound,
} from 'lucide-react'
import { motion } from 'motion/react'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'
import { toast } from 'sonner'

import { useBranches, usePeople, useResetPassword, useSetPersonActive, type PeopleKind } from '@/shared/api/queries'
import type { User } from '@/shared/api/types'
import { useAuth } from '@/shared/auth/context'
import { AnimatedPage } from '@/shared/components/motion'
import {} from '@/shared/components/motion-variants'
import { PageHeader } from '@/shared/components/PageHeader'
import { PAGE_SIZE, Pagination } from '@/shared/components/Pagination'
import { useDebounce } from '@/shared/hooks/useDebounce'
import { errorMessage } from '@/shared/i18n'
import { formatDateTime, formatRelative } from '@/shared/lib/utils'
import { Button } from '@/shared/ui/button'
import { ConfirmDialog } from '@/shared/ui/dialog'
import { Menu, MenuItem, MenuSeparator } from '@/shared/ui/menu'
import { DataState } from '@/shared/components/DataState'
import { Avatar, Badge, Card, Input, Select, Table, Td, Th } from '@/shared/ui/primitives'

import { GeneratedPasswordDialog } from './GeneratedPasswordDialog'
import { PermissionEditorDialog } from './PermissionEditorDialog'
import { PersonFormDialog } from './PersonFormDialog'

type Confirm = { type: 'deactivate' | 'reset'; user: User } | null

export function PeoplePage({ kind }: { kind: PeopleKind }) {
  const { t } = useTranslation()
  const { me, can } = useAuth()
  const isStaff = kind === 'staff'
  const perm = isStaff ? 'staff' : 'student'
  const ns = isStaff ? 'staff' : 'students'

  const [search, setSearch] = useState('')
  const [status, setStatus] = useState<'' | 'true' | 'false'>('')
  const [branchId, setBranchId] = useState('')
  const [offset, setOffset] = useState(0)
  const debounced = useDebounce(search, 300)

  const showBranchFilter = me?.data_scope === 'all' && can('branch.view')
  const branches = useBranches()
  const branchName = useMemo(() => new Map((branches.data ?? []).map((b) => [b.id, b.name])), [branches.data])

  const people = usePeople(kind, {
    search: debounced,
    is_active: status === '' ? undefined : status === 'true',
    branch_id: branchId || undefined,
    offset,
    limit: PAGE_SIZE,
  })

  const setActive = useSetPersonActive(kind)
  const resetPassword = useResetPassword(kind)

  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState<User | null>(null)
  const [permsFor, setPermsFor] = useState<User | null>(null)
  const [confirm, setConfirm] = useState<Confirm>(null)
  const [shownPassword, setShownPassword] = useState<{ name: string; password: string } | null>(null)

  async function runConfirm() {
    if (!confirm) return
    try {
      if (confirm.type === 'deactivate') {
        await setActive.mutateAsync({ id: confirm.user.id, active: false })
        toast.success(t('staff.updated'))
      } else {
        const result = await resetPassword.mutateAsync(confirm.user.id)
        if (result.generated_password) {
          setShownPassword({ name: confirm.user.full_name, password: result.generated_password })
        }
      }
      setConfirm(null)
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }

  async function activate(user: User) {
    try {
      await setActive.mutateAsync({ id: user.id, active: true })
      toast.success(t('staff.updated'))
    } catch (error) {
      toast.error(errorMessage(error))
    }
  }

  const rows = people.data?.items ?? []
  const filtersActive = debounced !== '' || status !== '' || branchId !== ''
  function clearFilters() {
    setSearch('')
    setStatus('')
    setBranchId('')
    setOffset(0)
  }
  const isSelf = (u: User) => u.id === me?.id

  return (
    <AnimatedPage>
      <PageHeader
        title={t(`${ns}.title`)}
        subtitle={t(`${ns}.subtitle`)}
        actions={
          can(`${perm}.create`) && (
            <Button
              onClick={() => {
                setEditing(null)
                setFormOpen(true)
              }}
            >
              <Plus /> {t(`${ns}.add`)}
            </Button>
          )
        }
      />

      <Card className="overflow-hidden">
        <div className="flex flex-wrap gap-3 border-b border-border p-4">
          <div className="relative min-w-56 flex-[2_1_16rem]">
            <Search className="pointer-events-none absolute top-1/2 left-3 size-4 -translate-y-1/2 text-muted" />
            <Input
              value={search}
              onChange={(e) => {
                setSearch(e.target.value)
                setOffset(0)
              }}
              placeholder={t('common.search')}
              className="pl-9"
              aria-label={t('common.search')}
            />
          </div>
          <Select
            value={status}
            onChange={(e) => {
              setStatus(e.target.value as typeof status)
              setOffset(0)
            }}
            className="flex-[1_1_10rem] sm:max-w-44"
            aria-label={t('staff.status')}
          >
            <option value="">{t('common.all')}</option>
            <option value="true">{t('common.active')}</option>
            <option value="false">{t('common.inactive')}</option>
          </Select>
          {showBranchFilter && (
            <Select
              value={branchId}
              onChange={(e) => {
                setBranchId(e.target.value)
                setOffset(0)
              }}
              className="flex-[1_1_12rem] sm:max-w-56"
              aria-label={t('staff.branch')}
            >
              <option value="">{t('common.all')}</option>
              {(branches.data ?? []).map((b) => (
                <option key={b.id} value={b.id}>
                  {b.name}
                </option>
              ))}
            </Select>
          )}
        </div>

        <DataState
          query={people}
          isEmpty={rows.length === 0}
          filtered={filtersActive}
          onClearFilters={clearFilters}
          emptyIcon={<UserRound />}
        >
          <div className="overflow-x-auto">
            <Table>
              <thead>
                <tr>
                  <Th>{t('staff.fullName')}</Th>
                  {isStaff && <Th>{t('staff.role')}</Th>}
                  {showBranchFilter && <Th>{t('staff.branch')}</Th>}
                  <Th>{t('staff.lastLogin')}</Th>
                  <Th>{t('staff.status')}</Th>
                  <Th className="w-12">
                    <span className="sr-only">{t('common.actions')}</span>
                  </Th>
                </tr>
              </thead>
              <motion.tbody
                initial="hidden"
                animate="show"
                variants={{ show: { transition: { staggerChildren: 0.03 } } }}
              >
                {rows.map((u) => (
                  <motion.tr
                    key={u.id}
                    variants={{ hidden: { opacity: 0, x: -8 }, show: { opacity: 1, x: 0 } }}
                    className="border-t border-border/60 transition-colors hover:bg-surface-2/40"
                  >
                    <Td>
                      <div className="flex items-center gap-3">
                        <Avatar name={u.full_name} />
                        <div className="min-w-0">
                          <p className="truncate font-medium">{u.full_name}</p>
                          <p className="truncate text-xs text-muted">
                            {[u.phone, u.username && `@${u.username}`].filter(Boolean).join(' · ')}
                          </p>
                        </div>
                      </div>
                    </Td>
                    {isStaff && (
                      <Td>
                        <Badge tone={u.user_type === 'owner' ? 'accent' : 'primary'}>{u.role.name}</Badge>
                      </Td>
                    )}
                    {showBranchFilter && (
                      <Td className="text-muted">{u.branch_id ? (branchName.get(u.branch_id) ?? '—') : '—'}</Td>
                    )}
                    <Td className="text-muted" title={formatDateTime(u.last_login_at)}>
                      {u.last_login_at ? formatRelative(u.last_login_at) : t('staff.neverLoggedIn')}
                    </Td>
                    <Td>
                      <Badge tone={u.is_active ? 'success' : 'neutral'}>
                        {u.is_active ? t('common.active') : t('common.inactive')}
                      </Badge>
                    </Td>
                    <Td>
                      {!isSelf(u) && u.user_type !== 'owner' && (
                        <Menu
                          trigger={
                            <Button variant="ghost" size="icon" aria-label={t('common.actions')}>
                              <MoreHorizontal />
                            </Button>
                          }
                        >
                          {can(`${perm}.update`) && (
                            <MenuItem
                              onSelect={() => {
                                setEditing(u)
                                setFormOpen(true)
                              }}
                            >
                              <Pencil /> {t('common.edit')}
                            </MenuItem>
                          )}
                          {isStaff && (
                            <MenuItem onSelect={() => setPermsFor(u)}>
                              <ShieldCheck /> {t('staff.permissions')}
                            </MenuItem>
                          )}
                          {!isStaff && (
                            <MenuItem asChild>
                              <Link to={`/students/${u.id}/progress`}>
                                <LineChart /> {t('progress.open')}
                              </Link>
                            </MenuItem>
                          )}
                          {isStaff && can('audit.view') && (
                            <MenuItem asChild>
                              <Link to={`/activity?user=${u.id}`}>
                                <History /> {t('activity.viewHistory')}
                              </Link>
                            </MenuItem>
                          )}
                          {can(`${perm}.reset_password`) && (
                            <MenuItem onSelect={() => setConfirm({ type: 'reset', user: u })}>
                              <KeyRound /> {t('staff.resetPassword')}
                            </MenuItem>
                          )}
                          {can(`${perm}.deactivate`) && (
                            <>
                              <MenuSeparator />
                              {u.is_active ? (
                                <MenuItem danger onSelect={() => setConfirm({ type: 'deactivate', user: u })}>
                                  <PowerOff /> {t('staff.deactivate')}
                                </MenuItem>
                              ) : (
                                <MenuItem onSelect={() => void activate(u)}>
                                  <Power /> {t('staff.activate')}
                                </MenuItem>
                              )}
                            </>
                          )}
                        </Menu>
                      )}
                    </Td>
                  </motion.tr>
                ))}
              </motion.tbody>
            </Table>
          </div>
        </DataState>
        <Pagination offset={offset} total={people.data?.total ?? 0} onChange={setOffset} />
      </Card>

      <PersonFormDialog
        kind={kind}
        open={formOpen}
        person={editing}
        onClose={() => setFormOpen(false)}
        onCreated={(user, password) => {
          setFormOpen(false)
          if (password) setShownPassword({ name: user.full_name, password })
        }}
      />
      {isStaff && <PermissionEditorDialog user={permsFor} onClose={() => setPermsFor(null)} />}
      <ConfirmDialog
        open={confirm !== null}
        onOpenChange={(o) => !o && setConfirm(null)}
        title={confirm?.type === 'reset' ? t('staff.resetPassword') : t('staff.deactivate')}
        description={
          confirm
            ? t(confirm.type === 'reset' ? 'staff.confirmReset' : 'staff.confirmDeactivate', {
                name: confirm.user.full_name,
              })
            : ''
        }
        danger={confirm?.type === 'deactivate'}
        loading={setActive.isPending || resetPassword.isPending}
        onConfirm={() => void runConfirm()}
      />
      <GeneratedPasswordDialog
        password={shownPassword?.password ?? null}
        userName={shownPassword?.name ?? ''}
        onClose={() => setShownPassword(null)}
      />
    </AnimatedPage>
  )
}
