// Load test: students, teachers and staff using the app at the same time.
// Run through scripts/loadtest.sh (it seeds a separate database and starts a separate API).
//
// VUS (default 300) virtual users ramp up over a minute and stay for DURATION (default 2m).
// Roughly 75% are students in their cabinet, 20% teachers, 5% administrators. Each one
// pauses 1-3 s between pages like a person would.
import http from 'k6/http'
import { check, sleep } from 'k6'

const BASE = (__ENV.BASE_URL || 'http://host.docker.internal:8001') + '/api/v1'
const PASSWORD = 'load-pass-2026'
const VUS = Number(__ENV.VUS || 300)
const DURATION = __ENV.DURATION || '2m'
const STUDENTS = 400 // distinct student logins used (out of 2000)
const TEACHERS = 20

const PAGES = [
  'auth.me', 'me.groups', 'me.progress', 'me.attendance', 'me.billing', 'me.assignments',
  'me.coins', 'me.leaderboard', 'me.notifications', 'me.unread', 'me.certificates',
  'groups.list', 'group.one', 'group.students', 'group.attendance', 'group.assignments',
  'group.progress', 'group.coins', 'submissions.pending', 'schedule',
  'dashboard.overview', 'dashboard.trends', 'dashboard.teachers', 'students.search',
  'invoices.debtors', 'invoices.summary', 'rewards.leaderboard',
]

export const options = {
  scenarios: {
    people: {
      executor: 'ramping-vus',
      startVUs: 0,
      stages: [
        { duration: '1m', target: VUS },
        { duration: DURATION, target: VUS },
        { duration: '15s', target: 0 },
      ],
    },
  },
  thresholds: Object.assign(
    {
      http_req_failed: ['rate<0.01'],
      'http_req_duration{kind:page}': ['p(95)<500'],
    },
    // One entry per page so the summary lists each page's timings.
    Object.fromEntries(PAGES.map((p) => [`http_req_duration{name:${p}}`, ['p(95)<1000']])),
  ),
  summaryTrendStats: ['avg', 'med', 'p(95)', 'p(99)', 'max'],
}

function login(identifier, password = PASSWORD) {
  const r = http.post(`${BASE}/auth/login`, JSON.stringify({ identifier, password }), {
    headers: { 'content-type': 'application/json', origin: 'http://localhost:5173' },
    tags: { name: 'auth.login' },
  })
  if (r.status !== 200) throw new Error(`login ${identifier}: ${r.status} ${r.body}`)
  return r.json('access_token')
}

export function setup() {
  const pad = (n, w) => String(n).padStart(w, '0')
  const students = []
  for (let i = 1; i <= STUDENTS; i++) students.push(login(`lt-s${pad(i * 5, 4)}`))
  const teachers = []
  for (let i = 1; i <= TEACHERS; i++) teachers.push(login(`lt-t${pad(i, 2)}`))
  return { students, teachers, admin: login('admin', 'demo-pass-2026') }
}

function get(token, path, name) {
  const r = http.get(`${BASE}${path}`, {
    headers: { authorization: `Bearer ${token}` },
    tags: { name, kind: 'page' },
  })
  check(r, { [`${name} 200`]: (x) => x.status === 200 })
  if (r.status !== 200) console.warn(`${name} -> ${r.status} ${r.error || ''} ${String(r.body).slice(0, 200)}`)
  return r
}

const pause = () => sleep(1 + Math.random() * 2)

function student(token) {
  get(token, '/auth/me', 'auth.me')
  get(token, '/me/notifications/unread-count', 'me.unread')
  get(token, '/me/groups', 'me.groups')
  pause()
  get(token, '/me/progress', 'me.progress')
  pause()
  get(token, '/me/assignments', 'me.assignments')
  pause()
  get(token, '/me/attendance', 'me.attendance')
  pause()
  get(token, '/me/billing', 'me.billing')
  pause()
  get(token, '/me/coins', 'me.coins')
  get(token, '/me/leaderboard', 'me.leaderboard')
  pause()
  get(token, '/me/notifications', 'me.notifications')
  get(token, '/me/certificates', 'me.certificates')
  pause()
}

function teacher(token) {
  get(token, '/auth/me', 'auth.me')
  const groups = get(token, '/groups?limit=20', 'groups.list')
  const items = groups.status === 200 ? groups.json('items') : []
  pause()
  if (items.length) {
    const id = items[Math.floor(Math.random() * items.length)].id
    get(token, `/groups/${id}`, 'group.one')
    get(token, `/groups/${id}/students`, 'group.students')
    pause()
    get(token, `/groups/${id}/attendance`, 'group.attendance')
    pause()
    get(token, `/groups/${id}/assignments`, 'group.assignments')
    pause()
    get(token, `/groups/${id}/progress`, 'group.progress')
    pause()
    get(token, `/groups/${id}/coins`, 'group.coins')
  }
  get(token, '/submissions/pending', 'submissions.pending')
  pause()
  get(token, '/schedule', 'schedule')
  pause()
}

function admin(token) {
  get(token, '/auth/me', 'auth.me')
  get(token, '/dashboard/overview', 'dashboard.overview')
  pause()
  get(token, '/dashboard/trends', 'dashboard.trends')
  get(token, '/dashboard/teachers', 'dashboard.teachers')
  pause()
  get(token, `/students?search=${encodeURIComponent("O'quvchi 1")}&limit=20`, 'students.search')
  pause()
  get(token, '/invoices/debtors', 'invoices.debtors')
  get(token, '/invoices/summary', 'invoices.summary')
  pause()
  get(token, '/groups?limit=20', 'groups.list')
  get(token, '/rewards/leaderboard', 'rewards.leaderboard')
  pause()
}

export default function (data) {
  const roll = __VU % 20
  if (roll === 0) admin(data.admin)
  else if (roll <= 4) teacher(data.teachers[__VU % data.teachers.length])
  else student(data.students[__VU % data.students.length])
}
