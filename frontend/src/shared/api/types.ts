// Types mirror the backend schemas (backend/app/modules/*/schemas.py).

export type UUID = string
export type UserType = 'owner' | 'staff' | 'student'
export type DataScope = 'all' | 'branch' | 'own_groups' | 'self'

export interface Page<T> {
  items: T[]
  total: number
}

export interface TokenOut {
  access_token: string
  token_type: 'bearer'
  expires_in: number
  scope: 'full' | 'password_change'
}

export interface Me {
  id: UUID
  full_name: string
  phone: string | null
  username: string | null
  email: string | null
  user_type: UserType
  branch_id: UUID | null
  role_id: UUID
  role_name: string
  is_owner: boolean
  data_scope: DataScope
  can_change_password: boolean
  permissions: string[]
}

export interface RoleBrief {
  id: UUID
  name: string
}

export interface User {
  id: UUID
  full_name: string
  phone: string | null
  username: string | null
  email: string | null
  branch_id: UUID | null
  user_type: UserType
  role: RoleBrief
  is_active: boolean
  must_change_password: boolean
  last_login_at: string | null
  created_at: string
}

export interface UserCreated {
  user: User
  generated_password: string | null
}

export interface PasswordReset {
  generated_password: string | null
}

export interface Branch {
  id: UUID
  name: string
  address: string | null
  is_active: boolean
  created_at: string
}

export interface Permission {
  code: string
  category: string
  description: string
  is_dangerous: boolean
}

export interface Role {
  id: UUID
  name: string
  description: string | null
  is_system: boolean
  user_type: UserType
  data_scope: DataScope
  permissions: string[]
}

export type OverrideEffect = 'grant' | 'deny'

export interface Override {
  code: string
  effect: OverrideEffect
}

export interface UserPermissions {
  user_id: UUID
  role_id: UUID
  role_permissions: string[]
  overrides: Override[]
  effective: string[]
}

export interface UserBrief {
  id: UUID
  full_name: string
  user_type: UserType
  role_name: string
}

export interface AuditLog {
  id: number
  actor_id: UUID | null
  actor: UserBrief | null
  branch_id: UUID | null
  action: string
  entity_type: string
  entity_id: string | null
  changes: Record<string, unknown> | null
  ip: string | null
  user_agent: string | null
  request_id: string | null
  created_at: string
}

export interface LoginHistory {
  id: number
  user_id: UUID | null
  user: UserBrief | null
  attempted_identifier: string
  success: boolean
  failure_reason: string | null
  ip: string | null
  user_agent: string | null
  created_at: string
}

export interface StaffActivity {
  user_id: UUID
  full_name: string
  username: string | null
  role_name: string
  branch_id: UUID | null
  is_active: boolean
  last_login_at: string | null
  logins: number
  failed_logins: number
  actions: number
  last_action_at: string | null
}
