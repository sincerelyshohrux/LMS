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

// ---------------------------------------------------------------------------
// Academics (backend/app/modules/academics/schemas.py)
// ---------------------------------------------------------------------------

export type GroupStatus = 'planned' | 'active' | 'finished' | 'archived'
export type MembershipStatus = 'active' | 'frozen' | 'left'

export interface Course {
  id: UUID
  title: string
  description: string | null
  duration_months: number | null
  is_active: boolean
  created_at: string
  modules_count: number
  lessons_count: number
  groups_count: number
}

export interface LessonBrief {
  id: UUID
  title: string
  position: number
}

export interface CourseModule {
  id: UUID
  title: string
  position: number
  lessons: LessonBrief[]
}

export interface CourseDetail extends Course {
  modules: CourseModule[]
}

export interface Lesson {
  id: UUID
  module_id: UUID
  title: string
  content: string
  position: number
  updated_at: string
}

export interface ScheduleSlot {
  weekday: number // ISO: 1 = Monday
  start_time: string // "HH:MM" local Tashkent time
  duration_minutes: number
}

export interface PersonBrief {
  id: UUID
  full_name: string
}

export interface CourseBrief {
  id: UUID
  title: string
}

export interface Group {
  id: UUID
  name: string
  branch_id: UUID
  course: CourseBrief
  teacher: PersonBrief
  schedule: ScheduleSlot[]
  start_date: string
  end_date: string | null
  status: GroupStatus
  monthly_fee: number
  room: string | null
  students_count: number
  released_count: number
  lessons_total: number
  created_at: string
}

export interface Member {
  id: UUID
  student: PersonBrief
  status: MembershipStatus
  joined_at: string
  left_at: string | null
}

export interface GroupLesson {
  id: UUID
  module_id: UUID
  module_title: string
  title: string
  released_at: string | null
}

export interface StudentProgress {
  student: PersonBrief
  status: MembershipStatus
  completed: number
  percent: number
}

export interface GroupProgress {
  released: number
  lessons_total: number
  expected: number
  students: StudentProgress[]
}

export interface MyGroup {
  id: UUID
  name: string
  course: CourseBrief
  teacher: PersonBrief
  schedule: ScheduleSlot[]
  room: string | null
  group_status: GroupStatus
  membership_status: MembershipStatus
  released: number
  completed: number
}

export interface MyLessonBrief {
  id: UUID
  module_title: string
  title: string
  released_at: string
  completed: boolean
}

export interface MyLesson {
  id: UUID
  module_title: string
  title: string
  content: string
  completed: boolean
}

// ---------------------------------------------------------------------------
// Media (Phase 3)
// ---------------------------------------------------------------------------

export type MediaPurpose =
  | 'lesson_video'
  | 'lesson_material'
  | 'assignment_attachment'
  | 'submission_file'
  | 'reward_image'
  | 'certificate_image'

export interface MediaFile {
  id: UUID
  original_name: string
  mime_type: string
  size: number
  purpose: MediaPurpose
  status: 'pending' | 'ready' | 'failed'
  created_at: string
  video_status?: VideoStatus | null
  duration_seconds?: number | null
}

export type VideoStatus = 'queued' | 'processing' | 'done' | 'failed'

export interface Playback {
  url: string
  expires_at: string
  /** Master playlist path relative to the API base, once HLS is ready. */
  hls: string | null
  poster_url: string | null
  duration_seconds: number | null
  video_status: VideoStatus | null
}

export interface UploadCreated {
  media: MediaFile
  upload: {
    method: 'put' | 'multipart'
    url: string | null
    headers: Record<string, string>
    part_size: number | null
    parts: { part_number: number; url: string }[]
    expires_at: string
  }
}

export interface LessonMedia {
  video: MediaFile | null
  materials: MediaFile[]
}

export interface SignedUrl {
  url: string
  expires_at: string
}

// ---------------------------------------------------------------------------
// Assignments (Phase 4)
// ---------------------------------------------------------------------------

export type SubmissionType = 'file' | 'text' | 'link'
export type SubmissionStatus = 'submitted' | 'returned' | 'graded'
export type StudentState = 'not_submitted' | SubmissionStatus

export interface Ref {
  id: UUID
  title: string
}

export interface Assignment {
  id: UUID
  group_id: UUID
  group_name: string
  lesson: Ref | null
  title: string
  description: string
  deadline: string
  max_score: number
  submission_type: SubmissionType
  allow_late: boolean
  created_at: string
  attachments: MediaFile[]
  students_total: number
  submitted_count: number
  graded_count: number
}

export interface Submission {
  id: UUID
  assignment_id: UUID
  student: PersonBrief
  version: number
  text: string | null
  link: string | null
  files: MediaFile[]
  submitted_at: string
  is_late: boolean
  status: SubmissionStatus
  score: number | null
  feedback: string | null
  graded_by: PersonBrief | null
  graded_at: string | null
}

export interface StudentSubmissionRow {
  student: PersonBrief
  membership_status: MembershipStatus
  state: StudentState
  versions: number
  latest: Submission | null
}

export interface PendingSubmission {
  submission: Submission
  assignment: Ref
  group: Ref
  max_score: number
}

export interface MyAssignment extends Omit<Assignment, 'students_total' | 'submitted_count' | 'graded_count'> {
  state: StudentState
  score: number | null
  can_submit: boolean
  blocked_reason: string | null
}

export interface MyAssignmentDetail extends MyAssignment {
  submissions: Submission[]
}

// -- attendance --------------------------------------------------------------

export type AttendanceStatus = 'present' | 'absent' | 'late' | 'excused'

export interface AttendanceCounts {
  present: number
  absent: number
  late: number
  excused: number
  percent: number | null
}

export interface DayRosterRow {
  student: PersonBrief
  membership_status: MembershipStatus | null
  status: AttendanceStatus | null
  marked_at: string | null
}

export type AttendanceLockReason =
  'DATE_IN_FUTURE' | 'DATE_BEFORE_START' | 'GROUP_CLOSED' | 'EDIT_PAST_FORBIDDEN' | 'NO_PERMISSION'

export interface DayAttendance {
  date: string
  today: string
  session_exists: boolean
  can_edit: boolean
  locked_reason: AttendanceLockReason | null
  rows: DayRosterRow[]
}

export interface StudentAttendanceRow {
  student: PersonBrief
  membership_status: MembershipStatus | null
  marks: (AttendanceStatus | null)[]
  counts: AttendanceCounts
}

export interface GroupAttendance {
  sessions: string[]
  students: StudentAttendanceRow[]
}

export interface MyGroupAttendance {
  group: { id: UUID; name: string }
  counts: AttendanceCounts
  marks: { date: string; status: AttendanceStatus }[]
}

// -- dashboard ---------------------------------------------------------------

export interface Ratio {
  numerator: number
  denominator: number
  percent: number | null
}

export interface DashboardOverview {
  days: number
  active_students: number
  active_groups: number
  assignment_completion: Ratio
  attendance: Ratio
}

export interface TrendMonth {
  month: string
  revenue: number | null
  invoiced: number | null
  attendance: number | null
  coins_earned: number
}

export interface TeacherKpi {
  teacher_id: UUID
  full_name: string
  branch_id: UUID | null
  active_groups: number
  reviews: number
  avg_review_hours: number | null
  ungraded: number
  attendance_on_time: Ratio
  releases_vs_plan: Ratio
}

// -- payments ----------------------------------------------------------------

export type PaymentMethod = 'cash' | 'card' | 'transfer'

export interface ReminderSettings {
  enabled: boolean
  day: number
  repeat_days: number
}

export interface DebtorsSummary {
  total_debt: number
  debtors: number
  top: { student: PersonRef; debt: number; months: number }[]
}
export type InvoiceStatus = 'unpaid' | 'partial' | 'paid' | 'cancelled'

export interface PaymentRow {
  id: UUID
  invoice_id: UUID
  amount: number
  method: PaymentMethod
  paid_at: string
  received_by: PersonBrief | null
  note: string | null
  voided_at: string | null
  voided_by: PersonBrief | null
  void_reason: string | null
}

export interface Invoice {
  id: UUID
  student: PersonBrief
  group: { id: UUID; name: string }
  period: string
  amount: number
  discount: number
  due: number
  paid: number
  remaining: number
  status: InvoiceStatus
  note: string | null
  created_at: string
  cancelled_at: string | null
  cancel_reason: string | null
}

export interface InvoiceDetail extends Invoice {
  payments: PaymentRow[]
}

export interface InvoiceSummary {
  period: string | null
  invoices: number
  due: number
  paid: number
  outstanding: number
  unpaid: number
  partial: number
  fully_paid: number
}

export interface MyBilling {
  outstanding: number
  invoices: InvoiceDetail[]
}

// -- quizzes -----------------------------------------------------------------

export type QuizStatus = 'draft' | 'published'
export type QuestionKind = 'single' | 'multiple' | 'text'
export type QuizReveal = 'never' | 'after_close' | 'immediately'
export type MyQuizState = 'upcoming' | 'open' | 'in_progress' | 'done' | 'closed'
export type QuizAnswer = string | string[]

export interface QuizOption {
  id: string
  text: string
  correct: boolean | null
}

export interface QuizQuestion {
  id: UUID
  position: number
  kind: QuestionKind
  prompt: string
  points: number
  options: QuizOption[]
  accepted_answers: string[] | null
}

export interface Quiz {
  id: UUID
  group_id: UUID
  group_name: string
  title: string
  description: string
  opens_at: string | null
  closes_at: string
  time_limit_minutes: number | null
  max_attempts: number
  shuffle_questions: boolean
  reveal: QuizReveal
  status: QuizStatus
  published_at: string | null
  questions_count: number
  max_score: number
  created_at: string
  students_done: number
  students_total: number
}

export interface QuizDetail extends Quiz {
  questions: QuizQuestion[]
}

export interface AttemptBrief {
  id: UUID
  attempt_no: number
  started_at: string
  expires_at: string
  submitted_at: string | null
  score: number | null
  max_score: number
}

export interface QuestionResult {
  question_id: UUID
  answer: QuizAnswer | null
  correct: boolean
  points: number
}

export interface QuizAttempt extends AttemptBrief {
  quiz_id: UUID
  student: PersonBrief
  questions: QuizQuestion[]
  answers: Record<string, QuizAnswer>
  results: QuestionResult[] | null
  server_time: string
}

export interface QuizResultRow {
  student: PersonBrief
  membership_status: MembershipStatus | null
  attempts: number
  best_score: number | null
  last_submitted_at: string | null
  in_progress: boolean
  best_attempt_id: UUID | null
}

export interface MyQuiz extends Omit<Quiz, 'students_done' | 'students_total'> {
  state: MyQuizState
  attempts_used: number
  best_score: number | null
  open_attempt_id: UUID | null
  can_start: boolean
}

export interface MyQuizDetail extends MyQuiz {
  attempts: AttemptBrief[]
}

// --- Coins and rewards (Phase 12) ------------------------------------------

export type CoinKind = 'award' | 'revoke' | 'redeem' | 'refund'
export type CoinReason = 'homework' | 'attendance' | 'activity' | 'quiz' | 'other'
export type RedemptionStatus = 'pending' | 'issued' | 'rejected' | 'cancelled'

export interface PersonRef {
  id: string
  full_name: string
}

export interface CoinTx {
  id: string
  student: PersonRef | null
  amount: number
  kind: CoinKind
  reason: CoinReason | null
  note: string | null
  group_id: string | null
  created_by: PersonRef | null
  created_at: string
  revoked: boolean
  reward_title: string | null
  /** Given by the system under the automatic rules. */
  auto: boolean
}

export interface AutoCoinRules {
  attendance: number
  homework: number
  homework_percent: number
  quiz: number
  quiz_percent: number
}

export interface MemberCoins {
  student: PersonRef
  balance: number
  earned_in_group: number
}

export interface GroupCoins {
  members: MemberCoins[]
  recent: CoinTx[]
}

export interface Reward {
  id: string
  title: string
  description: string
  price: number
  stock: number | null
  is_active: boolean
  image_id: string | null
  image_url: string | null
  created_at: string
}

export interface RewardInput {
  title: string
  description: string
  price: number
  stock: number | null
  image_id: string | null
  is_active: boolean
}

export interface Redemption {
  id: string
  student: PersonRef | null
  reward_id: string
  reward_title: string
  image_url: string | null
  price: number
  status: RedemptionStatus
  note: string | null
  decided_by: PersonRef | null
  decided_at: string | null
  created_at: string
  student_balance: number | null
}

export interface MyCoins {
  balance: number
  transactions: CoinTx[]
  redemptions: Redemption[]
}

// -- leaderboard ---------------------------------------------------------------

export type LeaderPeriod = 'month' | 'all'

export interface LeaderRow {
  rank: number
  student: PersonRef
  earned: number
  balance: number | null
}

export interface Leaderboard {
  period: LeaderPeriod
  group_id: string | null
  rows: LeaderRow[]
}

export interface GroupBoard {
  group_id: string
  group_name: string
  course_title: string
  rows: LeaderRow[]
  my_rank: number | null
  my_earned: number
}

// -- notifications -------------------------------------------------------------

export type NotificationKind =
  | 'lesson.released'
  | 'submission.new'
  | 'submission.graded'
  | 'submission.returned'
  | 'coin.awarded'
  | 'redemption.new'
  | 'reward.issued'
  | 'reward.rejected'
  | 'invoice.due'
  | 'certificate.issued'

export interface AppNotification {
  id: string
  kind: NotificationKind
  data: Record<string, string | number | null>
  link: string | null
  read_at: string | null
  created_at: string
}

export interface NotificationPage {
  items: AppNotification[]
  total: number
  unread: number
}

// -- timetable -----------------------------------------------------------------

export interface GroupRef {
  id: string
  name: string
}

export interface Clash {
  kind: 'teacher' | 'room'
  weekday: number
  start_time: string
  end_time: string
  first: GroupRef
  second: GroupRef
}

export interface TimetableGroup {
  id: string
  name: string
  course_title: string
  teacher: PersonBrief
  branch_id: string
  room: string | null
  status: GroupStatus
  start_date: string
  end_date: string | null
  schedule: ScheduleSlot[]
}

export interface Timetable {
  groups: TimetableGroup[]
  clashes: Clash[]
}

// -- progress ----------------------------------------------------------------

export interface ScoreSummary {
  due: number
  done: number
  graded: number
  average_percent: number | null
}

export interface GroupProgress {
  group_id: UUID
  group_name: string
  course_title: string
  group_status: string
  membership_status: string
  attendance: Ratio
  homework: ScoreSummary
  quizzes: ScoreSummary
  coins_earned: number
}

export interface MonthProgress {
  month: string
  attendance: number | null
  homework: number | null
  quizzes: number | null
}

export interface StudentProgress {
  student: PersonBrief
  generated_at: string
  groups: GroupProgress[]
  months: MonthProgress[]
}

// -- leads -------------------------------------------------------------------

export type LeadStatus = 'new' | 'contacted' | 'trial' | 'enrolled' | 'lost'
export type LeadSource = 'instagram' | 'telegram' | 'referral' | 'walk_in' | 'call' | 'website' | 'other'

export interface Ref {
  id: UUID
  name: string
}

export interface Lead {
  id: UUID
  full_name: string
  phone: string
  branch_id: UUID
  course: Ref | null
  status: LeadStatus
  source: LeadSource
  note: string
  trial_group: Ref | null
  trial_date: string | null
  assigned_to: PersonBrief | null
  lost_reason: string | null
  student_id: UUID | null
  created_by: PersonBrief | null
  created_at: string
  updated_at: string
}

export interface LeadEvent {
  id: UUID
  kind: 'created' | 'status' | 'note'
  from_status: LeadStatus | null
  to_status: LeadStatus | null
  text: string | null
  created_by: PersonBrief | null
  created_at: string
}

export interface LeadDetail extends Lead {
  events: LeadEvent[]
}

export interface LeadBoard {
  counts: Record<LeadStatus, number>
  conversion_90d: number | null
}

export interface LeadInput {
  full_name: string
  phone: string
  branch_id?: UUID | null
  course_id?: UUID | null
  source: LeadSource
  note: string
}

export interface LeadConverted {
  lead: LeadDetail
  created: UserCreated
  group_error: string | null
}

// -- certificates ------------------------------------------------------------

export interface CertificateRules {
  min_attendance: number
  min_score: number
}

export interface Certificate {
  id: UUID
  code: string
  student: PersonBrief | null
  student_name: string
  course_title: string
  group_id: UUID
  group_name: string
  teacher_name: string | null
  attendance_percent: number | null
  score_percent: number | null
  manual: boolean
  issued_at: string
  issued_by: PersonBrief | null
  revoked_at: string | null
  revoke_reason: string | null
  document_url: string | null
}

/** The centre's licence picture printed next to the QR code on every certificate. */
export interface CertificateDocument {
  image_id: UUID | null
  image_url: string | null
}

export interface CertificateCandidate {
  student: PersonBrief
  membership_status: string
  attendance_percent: number | null
  score_percent: number | null
  eligible: boolean
  certificate: Certificate | null
}

export interface GroupCertificates {
  rules: CertificateRules
  candidates: CertificateCandidate[]
}

export interface IssueResult {
  issued: Certificate[]
  skipped: Record<UUID, 'NOT_ELIGIBLE' | 'ALREADY_ISSUED' | 'NOT_MEMBER'>
}

export interface CertificateCheck {
  valid: boolean
  code: string
  student_name: string
  course_title: string
  group_name: string
  teacher_name: string | null
  issued_at: string
  revoked: boolean
  document_url: string | null
}
