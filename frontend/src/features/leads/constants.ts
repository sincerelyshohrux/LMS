import type { LeadSource, LeadStatus } from '@/shared/api/types'

export const STATUSES: LeadStatus[] = ['new', 'contacted', 'trial', 'enrolled', 'lost']
export const SOURCES: LeadSource[] = ['instagram', 'telegram', 'referral', 'walk_in', 'call', 'website', 'other']
