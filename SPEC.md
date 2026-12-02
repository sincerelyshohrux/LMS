# Project: Learning Center Management System (LMS + Operations) — v2 (reviewed)

> v2 fixes contradictions, security gaps and missing definitions found in v1.
> Every change is tagged **[FIX-n]** and listed in "Change log" at the end.
> Items marked **[DEFAULT]** are decisions made to unblock work; the owner can change them.

## Your role
You are a senior full-stack engineer and software architect. Build a production-grade,
closed (invite-only) management system for a private learning center (o'quv markaz)
in Uzbekistan. Think about security, maintainability and scale like a senior engineer:
make deliberate decisions, explain trade-offs briefly, and do not add features that
are not in this spec without asking.

Communicate with me in Uzbek. Write all code, code comments, commit messages and
technical docs in English.

## Business context
- The center OWNER is the top administrator. Nobody can self-register.
- The owner creates staff accounts (administrators, teachers) and sets their initial
  password. Staff MUST change their password on first login and after any password
  reset by someone else. **[FIX-1]**
- Staff create student accounts and set their passwords. Students can NEVER change
  their own password; only staff can reset it.
  (Trade-off accepted by the business: staff know students' passwords.)
- Students study in GROUPS (cohorts), not directly in courses.
- Teachers publish video lessons, give assignments, grade submissions and take attendance.
- The owner must be able to monitor everything staff and teachers do (full audit trail
  plus performance KPIs).

## Tech stack
Backend:
- Python 3.12+, FastAPI, Pydantic v2, pydantic-settings
- PostgreSQL 16, SQLAlchemy 2.0 (async, typed Mapped[] models, asyncpg), Alembic
- Redis (permission cache, rate limiting, login lockout counters), ARQ for background jobs
- S3-compatible object storage (MinIO locally, S3/R2 in production)
- Password hashing: argon2id (argon2-cffi). JWT: PyJWT (HS256, secret from env).
- Tooling: ruff, mypy (strict for app/), pytest + pytest-asyncio + httpx,
  testcontainers (tests run against real PostgreSQL and Redis, not SQLite / fakes)

Frontend:
- React 18+, Vite, TypeScript (strict)
- React Router, TanStack Query, axios, React Hook Form + Zod
- Tailwind CSS + shadcn/ui
- UI language: Uzbek (Latin). Keep all strings in an i18n layer (uz first, ru later).

Infrastructure:
- Docker Compose for local dev: api, worker, postgres, redis, minio, frontend
- GitHub Actions CI: lint, type-check, tests, frontend build
- Structured JSON logging with a request ID on every log line (also propagated into ARQ jobs).
  Request/response bodies are never logged for auth and password endpoints. **[FIX-2]**

## Architecture: modular monolith
Organize the backend by business domain, not by technical layer:

    backend/app/
      main.py
      core/          config, db session, security, permissions engine, data-scope engine,
                     audit helper, error handling, pagination, logging
      modules/
        auth/        login, refresh, logout, change-password, token handling
        users/       staff, students, password reset
        branches/    branches                                   [FIX-3]
        access/      permission registry, roles (templates), user overrides
        academics/   courses, modules, lessons, groups, group membership, lesson releases, progress
        media/       uploads, signed playback URLs, file metadata
        assignments/ assignments, submissions, grading
        attendance/  sessions, attendance marks
        audit/       audit log, login history, owner dashboard and KPIs
      cli.py         management commands (create-owner, sync-permissions, seed)

Each module contains: models.py, schemas.py, service.py, router.py, and
permissions.py when needed.
Rules:
- Routers stay thin: validation, dependencies and response only. Business logic lives in services.
- Modules talk to each other only through service functions, never through another module's router.
- Every state-changing service call writes its audit entry in the SAME transaction.

## Users, login and passwords
- Login with phone number or username, plus password. Email is optional.
  - Phone is normalized to E.164 `+998XXXXXXXXX` (+998 followed by exactly 9 digits);
    input with spaces, dashes or without "+" is normalized before lookup. **[FIX-4]**
  - Username: lowercase `[a-z0-9._]{3,32}`, must not start with a digit or "+", so a
    login identifier is unambiguously phone or username. Stored lowercase.
  - `phone` and `username` are each nullable but UNIQUE; at least one is required
    (DB CHECK constraint). Uniqueness also covers deactivated users. **[DEFAULT]**
- User fields: id, branch_id (nullable only for owners), role_id, **user_type
  (owner | staff | student)** **[FIX-5]**, full_name, phone, username, email,
  password_hash, is_active, must_change_password, can_change_password, token_version,
  failed_login_count, locked_until, last_login_at, password_changed_at,
  created_by, created_at, updated_at.
  - DB CHECK: `user_type = 'student'` ⇒ `can_change_password = false AND
    must_change_password = false`. (v1 allowed a student to be created with
    must_change_password = true, which would lock them out forever because the
    limited token only works on change-password, which students cannot use.) **[FIX-6]**
- Password policy (staff and generated passwords): min 8 chars, at least one letter and
  one digit, not equal to username/phone, not equal to the current password. **[FIX-7]**
- Generated passwords: human-readable, e.g. `word-word-1234` style, ≥ 12 chars,
  generated with `secrets`. Shown ONCE in the API response, never logged, never
  stored in plaintext, never written into audit `changes`.
- Staff creation (owner, or anyone with staff.create):
  - The password is either entered manually or auto-generated.
  - must_change_password = true.
- Staff password reset: `POST /staff/{id}/reset-password` (staff.reset_password).
  Same "shown once" rule, sets must_change_password = true, increments token_version. **[FIX-1]**
- First-login flow (enforced on the BACKEND, not only in the UI):
  - If must_change_password is true, login returns ONLY a limited access token with
    scope "password_change" (TTL 10 minutes, no refresh token). **[FIX-8]**
  - A limited token is accepted ONLY by POST /auth/change-password.
    Every other endpoint returns 403 with error code PASSWORD_CHANGE_REQUIRED.
  - After a successful change, the user receives normal tokens and the flag is cleared.
- change-password requires the current password. On success token_version is
  incremented (all other sessions are logged out) and a new token pair is issued. **[FIX-9]**
- Students:
  - can_change_password = false. The change-password endpoint returns 403
    (PASSWORD_CHANGE_NOT_ALLOWED) for them.
  - Staff reset a student password via POST /students/{id}/reset-password.
    A generated password is shown ONCE in the response and is never retrievable again.
- Only password hashes are ever stored. Nobody, including the owner, can read a password.
- Tokens:
  - Claims: sub, jti, type (access | refresh | password_change), ver (token_version),
    iat, exp, iss, aud.
  - Access token: 15 minutes. Refresh token: 7 days, with rotation. Refresh tokens are
    stored in the DB by jti (refresh_tokens: jti, user_id, family_id, expires_at,
    revoked_at, replaced_by, ip, user_agent) so they can be revoked.
  - Refresh-token reuse detection: if an already-rotated refresh token is presented,
    the whole token family is revoked. **[FIX-10]**
  - token_version is embedded in tokens and checked on every request and on refresh.
    Incrementing it (password reset, own password change, deactivation, role change)
    invalidates all of that user's existing tokens.
  - Transport **[DEFAULT] [FIX-11]**: access token kept in memory on the frontend and
    sent as `Authorization: Bearer`; refresh token in an httpOnly, Secure,
    SameSite=Strict cookie with Path=/api/v1/auth. Never store tokens in localStorage.
  - Logout revokes the current refresh token; "logout everywhere" increments token_version.
- Login protection:
  - Rate limiting per IP (e.g. 20/min) and per identifier (e.g. 10/min) in Redis.
  - Lockout: after 5 consecutive failed attempts the account is locked for 15 minutes
    (counter resets on success). Locking is keyed per account, so the response for a
    locked account must not reveal whether the password was right. **[FIX-12]**
  - Error responses do not reveal whether the account exists: wrong identifier, wrong
    password and inactive account all return 401 INVALID_CREDENTIALS; locked returns
    429 ACCOUNT_LOCKED with retry_after. **[DEFAULT]**
  - All attempts (success or failure) go to login_history.

## Permissions (RBAC with per-user overrides)
- The permission registry is defined in code: code, category, Uzbek description,
  is_dangerous. It is synced to the DB by `python -m app.cli sync-permissions`, which
  also runs in the container entrypoint after `alembic upgrade head`, under a
  PostgreSQL advisory lock (v1 "sync on startup" races when several API workers start). **[FIX-13]**
  Codes removed from the registry are deleted from role_permissions/user_permissions
  in the same sync and the removal is audit-logged.
- Registry (initial):
  - student.view, student.create, student.update, student.deactivate **[FIX-14]**,
    student.reset_password
  - staff.view, staff.create, staff.update, staff.deactivate, staff.reset_password,
    staff.manage_permissions
  - branch.view, branch.manage **[FIX-3]**
  - role.view, role.manage
  - course.view, course.manage, lesson.manage, media.upload
  - group.view, group.manage, group.manage_members, lesson.release
  - assignment.manage, submission.grade
  - attendance.mark, attendance.edit_past
  - audit.view, dashboard.view
  (v1 had `student.delete` although students are soft-deleted only, and had no
  permissions for branches, membership or lesson release.)
- Students do not use the permission system for their own actions (viewing released
  lessons, submitting, marking progress). Student access is decided by user_type =
  student plus ownership/membership checks. Students cannot be given permission
  overrides; the API rejects it. **[FIX-15]**
- Roles are editable TEMPLATES stored in the DB: roles(id, name, description,
  is_system, user_type), role_permissions. Seed roles:
  Owner, Administrator, Teacher, Student (created by `sync-permissions`, not by a migration).
  - The Owner role is a system role: not editable, not deletable, and assignable only
    by an owner. Owner status comes from user_type = owner, not from a role's
    permission list. **[FIX-16]**
  - A role can only be assigned to users of the matching user_type (no "Student"
    role on staff and no staff role on a student).
- Per-user overrides live in user_permissions(user_id, permission_code,
  effect: grant | deny, created_by, created_at). Unique (user_id, permission_code).
- Effective permissions = role permissions + grants − denies (deny always wins).
- The Owner bypasses all permission checks, cannot be restricted, and at least one
  active owner must always exist. Enforced in the service with `SELECT ... FOR UPDATE`
  over active owners, so two owners cannot deactivate each other concurrently. **[FIX-17]**
- Anti-escalation **[FIX-18]**:
  - Only holders of staff.manage_permissions (by default only the owner) can change
    a user's overrides; only holders of role.manage can edit role templates.
  - A non-owner can only grant, deny, or put into a role template permissions they
    themselves hold, and can only assign a role whose every permission they hold.
  - A non-owner cannot change their own permissions or role.
  - A non-owner can only update, deactivate, reset the password of, or change the
    permissions of a staff user whose effective permissions are a subset of their own.
    Nobody except an owner can modify an owner. (v1 allowed an Administrator with
    staff.reset_password to reset the owner's password, which is an account takeover.)
- Permissions are NOT embedded in the JWT. They are resolved per request and cached in
  Redis per user. Cache key includes the role's `version` counter, so editing a role
  invalidates all its users at once; an override, role assignment or deactivation
  deletes that user's key. Changes take effect on the next request. **[FIX-19]**
- Data scope (reusable dependency + service helpers, extensible later):
  - Owner: all branches.
  - Administrator (scope "branch"): their branch.
  - Teacher (scope "own_groups"): groups where they are the teacher, and those
    groups' active/frozen members.
  - Scope is a property of the role (roles.data_scope: all | branch | own_groups),
    not hard-coded by role name. **[FIX-20]**
- Endpoint usage: dependencies=[require_permission("student.create")] plus explicit
  object-level checks in services. Out-of-scope objects return 404 (not 403) so
  existence is not leaked. **[DEFAULT]**
- Every permission or role change is audit-logged.
- Admin UI: when creating or editing staff, pick a role template; toggles are
  pre-filled from the template, can be changed per user, overrides are visually
  marked, dangerous permissions get a warning icon, and permissions the current user
  does not hold are shown disabled.

## Branches  [FIX-3]
- Branch: name, address, is_active. Exists from Phase 1 (a default branch is created
  by migration), because users.branch_id is required from day one.
- Courses are global (shared by all branches). Groups and staff/students belong to a branch.
- A student can only be added to a group of their own branch.

## Academics
- Course (program, e.g. "Python Backend, 6 months"): title, description,
  duration_months, is_active, created_by.
- Module: course, title, position. Unique (course_id, position), deferrable.
- Lesson: module, title, content (Markdown, rendered sanitized on the frontend — no raw
  HTML, to prevent XSS) **[FIX-21]**, video (media file, nullable), materials
  (lesson_materials join table → media files), position. Unique (module_id, position).
- Course content editing **[DEFAULT] [FIX-22]**: courses are shared between groups, so
  v1's "teachers edit content" conflicts with "teachers only act on own groups".
  Rule: anyone with course.manage / lesson.manage may edit any course content; the
  default Teacher role HAS lesson.manage and does NOT have course.manage (teachers edit
  modules/lessons, admins/owner create courses). All edits are audit-logged.
- Group: name (e.g. "PY-12", unique per branch), course, teacher (active staff user),
  branch, schedule, start_date, end_date (DATE, not timestamp), status
  (planned / active / finished / archived).
  - Schedule: list of {weekday 1–7, start_time, duration_minutes}. start_time is local
    wall-clock time in Asia/Tashkent (the "store in UTC" rule applies to instants,
    not to recurring local times). **[FIX-23]**
- GroupStudent: group, student, joined_at, left_at, status (active / frozen / left).
  Keep history; never hard-delete membership. Rejoining creates a new row.
  Partial unique index: one non-"left" membership per (group_id, student_id). **[FIX-24]**
- LessonRelease: group, lesson, released_at, released_by. Unique (group_id, lesson_id).
  Teachers release lessons to their group progressively. Students only see released
  lessons of groups where their membership is active **[DEFAULT]** (frozen and left
  students lose access; returning to active restores it).
  A student who joins late sees all lessons already released to the group.
- Planned release pace **[FIX-25]**: v1 KPI "lessons released vs. schedule" had no
  "schedule" to compare against. Default rule: the plan is one lesson per scheduled
  session since start_date (lessons in course order). Expected count =
  number of scheduled sessions held so far.
- Lesson progress: (student, lesson) unique, completed_at. Progress is counted per
  group as completed released lessons ÷ released lessons. **[DEFAULT]**

## Media (video lessons and files)
- Never store files in the DB or on the API server disk.
- Upload flow:
  1. Client requests an upload: `POST /media/uploads` with filename, mime type, size, purpose.
     Server validates type/size and creates MediaFile(status = pending).
  2. Server returns a presigned PUT URL, or for files > 100 MB a multipart upload
     (create → presigned part URLs → complete). **[FIX-26]**
  3. Client confirms: `POST /media/{id}/complete`. Only the uploader can confirm.
     Server does a HEAD on the object and verifies the real size and content type
     before setting status = ready (the client's declared values are untrusted).
- MediaFile(key, original_name, mime_type, size, purpose, uploaded_by, status
  (pending/ready/failed), created_at, updated_at). Object keys are random (UUID),
  never derived from user input.
- Allowed types (configurable): videos mp4/webm (max default 2 GB); materials pdf,
  docx, xlsx, pptx, zip, png, jpg (max default 50 MB). **[FIX-27]**
- An ARQ cron job deletes pending uploads older than 24 h and their objects.
- Playback and download: the backend checks access (released lesson + active group
  membership, or staff permission within data scope), then returns a short-lived signed
  GET URL (default 1 hour, max 2 hours) with Content-Disposition set.
  Note: a signed URL is shareable until it expires; that is the accepted limit.
- Config has separate internal and public S3 endpoints (`S3_ENDPOINT_URL`,
  `S3_PUBLIC_ENDPOINT_URL`): in Docker the API reaches `minio:9000`, but presigned URLs
  must use a host the browser can reach. Bucket CORS must allow PUT from the frontend
  origin. **[FIX-28]**
- Later phase: ARQ job to transcode videos to HLS with ffmpeg, plus thumbnails.

## Assignments
- Assignment: group, lesson (optional), title, description, attachments
  (assignment_attachments → media), deadline (timestamptz), max_score (> 0),
  submission_type (file / text / link), allow_late (bool), created_by.
- Submission: assignment, student, version (unique per assignment+student),
  text / link / files (submission_files → media), submitted_at, is_late (computed by the
  server), status (submitted / returned / graded), score (0..max_score, CHECK),
  feedback, graded_by, graded_at.
- Resubmission rules **[FIX-29]**:
  - Allowed when the latest version is "returned", or when it is "submitted" (not yet
    graded) and the deadline has not passed (or allow_late = true).
  - Not allowed after the latest version is "graded".
  - Submitting after the deadline when allow_late = false → 409 DEADLINE_PASSED.
  - Each resubmission creates a new version; old versions are kept read-only.
    Only the latest version is graded and counted.
- Only active members of the group can submit.
- Teachers can grade or return a submission for rework with feedback (feedback required
  on return).
- Students see their own submissions, scores and feedback; teachers see their groups'.
- Teacher view: list of ungraded (latest-version, status = submitted) submissions per
  group, oldest first.

## Attendance
- AttendanceSession(group, session_date DATE, created_by, created_at); unique
  (group_id, session_date). AttendanceMark(session, student, status: present / absent /
  late / excused, marked_by, marked_at, updated_at); unique (session_id, student_id).
- Only today's or past dates; future dates are rejected. Sessions may be created on
  days outside the regular schedule (extra lessons). **[DEFAULT]**
- Marks can be edited by the teacher on the same day; "same day" is the calendar day in
  Asia/Tashkent (UTC+5), not UTC — otherwise 00:00–05:00 local time is computed as the
  previous day. Editing past days requires attendance.edit_past. **[FIX-30]**
- Student attendance percentage per group = (present + late) ÷ (sessions with a mark
  for that student, excluding excused). **[DEFAULT]**

## Audit and owner monitoring
- audit_logs (append-only): actor_id, **branch_id** **[FIX-31]**, action
  (e.g. "student.create", "password.reset", "submission.grade", "permission.grant"),
  entity_type, entity_id, changes (JSON before/after; built from an explicit allow-list
  per entity, so password hashes, generated passwords and tokens can never appear),
  ip, user_agent, request_id, created_at.
  (v1 required filtering the activity feed by branch but audit_logs had no branch.)
- Append-only is enforced in the database, not only by having no endpoints: a trigger
  rejects UPDATE/DELETE on audit_logs and login_history. **[FIX-32]**
- Indexes: (actor_id, created_at), (entity_type, entity_id), (branch_id, created_at),
  (action, created_at).
- login_history: user_id (nullable), attempted_identifier (normalized), success,
  failure_reason (invalid_credentials / locked / inactive / rate_limited), ip,
  user_agent, created_at. Never stores the attempted password.
- Owner dashboard:
  - Activity feed filterable by staff member, action type, date range and branch.
  - Teacher KPIs (definitions **[FIX-33]**):
    - Average time to grade = avg(graded_at − submitted_at) of graded versions
      (returned counts as a review action too).
    - Ungraded submissions = latest versions with status = submitted.
    - Attendance taken on time (%) = scheduled sessions whose attendance was first
      marked on the same Tashkent day ÷ scheduled sessions held.
    - Lessons released vs. plan = released count ÷ expected count (see [FIX-25]).
  - Staff last login and activity counts.
  - Center overview: active students, active groups, assignment completion rate
    (submitted assignments ÷ (assignments with passed deadline × active members)),
    average attendance.

## API conventions
- Prefix /api/v1, plural resource nouns, proper HTTP status codes.
- Pagination: limit/offset (default limit 20, max 100) with response
  {"items": [...], "total": N}.
- Error format: {"error": {"code": "STUDENT_NOT_FOUND", "message": "...", "details": {...}}}.
  This format also applies to 422 validation errors (FastAPI's default
  RequestValidationError body is overridden) and to unhandled 500s. **[FIX-34]**
  Machine-readable codes; the frontend maps codes to Uzbek messages.
- 401 codes are distinct: TOKEN_EXPIRED (frontend refreshes), TOKEN_INVALID and
  INVALID_CREDENTIALS (frontend does not refresh). **[FIX-35]**
- OpenAPI docs grouped by module tags. Swagger must support bearer auth.
- All instants stored in UTC (timestamptz); calendar dates as DATE; recurring
  schedule times as local TIME in Asia/Tashkent. Display in Asia/Tashkent.

## Database conventions
- snake_case table names, created_at/updated_at on all mutable tables
  (append-only tables audit_logs and login_history have created_at only), created_by
  where relevant. **[FIX-36]**
- Explicit indexes for foreign keys and common filters; unique constraints where
  business rules require them.
- Soft-delete (is_active / archived) for users, groups and courses. Hard-delete only
  where safe.
- Every schema change goes through an Alembic migration with a reviewed autogenerate.

## Frontend
- Folder structure by feature: src/features/{auth,staff,students,access,branches,
  courses,groups,lessons,assignments,attendance,dashboard}, plus src/shared
  (api client, ui, hooks, i18n).
- The API client attaches the access token, refreshes it on 401 TOKEN_EXPIRED only
  (single in-flight refresh; auth endpoints are excluded from the interceptor, so a wrong
  password cannot cause a refresh loop), and handles PASSWORD_CHANGE_REQUIRED by
  redirecting to the change-password page. **[FIX-35]**
- On page reload the app calls /auth/refresh (cookie) to get a new access token.
- Route guards based on the current user's effective permissions. GET /auth/me returns
  the user, user_type, data scope and permission codes (for an owner: every registry
  code plus is_owner = true). **[FIX-37]**
- Layouts: chosen by user_type, not by role name (roles are editable):
  owner/staff panel (menu items shown by permission) and student cabinet. **[FIX-20]**
- Responsive: the student cabinet must work well on mobile.

## Testing and quality
- Tests run against real PostgreSQL and Redis (testcontainers).
- Mandatory coverage areas: login, lockout and rate limiting, first-login password
  change enforcement, student cannot change password, token invalidation via
  token_version, refresh rotation and reuse detection, permission resolution
  (template + grant − deny), anti-escalation (incl. admin cannot touch the owner),
  last-owner protection, data scope, audit entries being written and being immutable.
  - Phase 1 tests data scope at branch level; the "teacher cannot access other groups"
    test lands in Phase 2 when groups exist. **[FIX-38]**
- ruff + mypy clean, CI green before a phase is considered done.
- CLI command to create the first owner: `python -m app.cli create-owner`. The password
  is read with an interactive prompt (getpass) or from an env var, never as a CLI
  argument (shell history). The owner gets must_change_password = false. **[FIX-39]**
- Seed command for demo data, extended each phase as the models appear
  (Phase 1: branch and users of each role; Phase 2+: course, group, lessons;
  Phase 4: assignments). Refuses to run when ENV = production. **[FIX-38]**

## Delivery plan (work phase by phase; stop after each phase for my review)
1. Foundation: project scaffold, Docker Compose, config, DB, error format, logging,
   **branches (model + default branch)**, auth (login, refresh, logout, change-password,
   limited token), users (staff and students, password reset), permissions engine with
   templates and overrides, data-scope engine (branch level), audit log and login
   history, create-owner and sync-permissions CLI, seed (users), tests, CI.
   Frontend: login, forced password change, staff management with permission toggles,
   student management.
2. Academics: branch management UI, courses, modules, lessons, groups, membership,
   lesson releases, progress, group-level data scope. Frontend for each.
3. Media: presigned uploads, signed playback, the lesson video player, pending-upload cleanup.
4. Assignments: assignments, submissions with versions, grading, return for rework.
5. Attendance.
6. Owner dashboard: activity feed and KPIs.
Later (not now): payments and monthly fees, quizzes with auto-grading, Telegram bot
notifications, HLS transcoding, Russian UI, audit log partitioning/retention.

For each phase deliver: working code, Alembic migrations, tests, updated README
(how to run, env variables, architecture notes), and a short summary of decisions
made and anything left open. If something in this spec is ambiguous or conflicts,
ask before implementing.

## Open questions (need the owner's answer before the related phase)
1. Can the owner create another owner? (Default: yes, owner only.)
2. Students who are children often have no own phone. Is a parent phone field needed,
   and may two students share a phone? (Default: login phone is unique; students
   without a phone log in by username.)
3. What happens to a teacher's active groups when the teacher is deactivated?
   (Default: deactivation is blocked until groups are reassigned.)
4. Can a group have more than one teacher (assistant)? (Default: no, one teacher.)

## Change log (v1 → v2)
| Tag | Problem in v1 | Fix |
|---|---|---|
| FIX-1 | Staff password reset not defined; must_change_password only on creation | Added staff reset endpoint; flag set on every reset by someone else |
| FIX-2 | Generated passwords could leak through request/response logging | No body logging on auth/password endpoints |
| FIX-3 | users.branch_id required "from day one" but branches only in Phase 2; no branch permissions | Branch model + default branch in Phase 1, branch.* permissions, branches module |
| FIX-4 | Phone format/normalization and login identifier ambiguity | Normalization rules, username format |
| FIX-5 | No way to tell staff from students except by role name (roles are editable) | user_type field |
| FIX-6 | Student created with must_change_password=true is locked out forever | DB CHECK constraint |
| FIX-7 | No password policy | Policy added |
| FIX-8 | Limited token TTL / refresh not defined | 10 min, no refresh token |
| FIX-9 | Own password change did not revoke other sessions | token_version++ on change |
| FIX-10 | Rotation without reuse detection | Family revocation |
| FIX-11 | Refresh token storage on frontend not defined (XSS risk) | httpOnly cookie + in-memory access token |
| FIX-12 | Lockout lets anyone lock a teacher out; leak via messages | 15 min lockout, generic errors |
| FIX-13 | "Sync on startup" races with multiple workers | CLI + advisory lock |
| FIX-14 | student.delete conflicts with soft-delete | *.deactivate |
| FIX-15 | Staff could grant staff permissions to a student account | Students cannot get overrides |
| FIX-16 | Owner role editable/assignable by role.manage = escalation path | System role, owner by user_type |
| FIX-17 | "At least one owner" racy | Row lock |
| FIX-18 | Admin could reset owner's password / edit roles with perms they lack | Full anti-escalation rules |
| FIX-19 | Cache invalidation for role edits (many users) undefined | Role version in cache key |
| FIX-20 | Scope and layouts tied to role names | roles.data_scope, layouts by user_type |
| FIX-21 | Rich text without sanitizing = XSS | Markdown, sanitized |
| FIX-22 | Teachers edit shared courses vs. "own groups only" | Explicit rule |
| FIX-23 | Schedule time vs. "everything in UTC" | Local TIME for recurring schedule |
| FIX-24 | No uniqueness on active membership | Partial unique index |
| FIX-25 | KPI "released vs. schedule" had no schedule | Planned pace rule |
| FIX-26 | Multipart flow and upload verification undefined | Explicit flow, HEAD check |
| FIX-27 | Material file types/sizes undefined | Allow-list |
| FIX-28 | Presigned URLs from Docker point to unreachable host `minio` | Public endpoint config, CORS |
| FIX-29 | Resubmission after grading/deadline undefined | Rules |
| FIX-30 | "Same day" in UTC breaks 00:00–05:00 Tashkent | Tashkent calendar day |
| FIX-31 | Feed filter by branch but audit_logs had no branch_id | Column added |
| FIX-32 | Append-only enforced only by missing endpoints | DB trigger |
| FIX-33 | KPIs not defined | Formulas |
| FIX-34 | FastAPI 422 body breaks the unified error format | Handler override |
| FIX-35 | Refresh on any 401 → loop on wrong password | Distinct codes, interceptor exclusions |
| FIX-36 | updated_at on append-only tables | Excluded |
| FIX-37 | Owner bypass invisible to frontend guards | is_owner + all codes in /auth/me |
| FIX-38 | Phase 1 tests/seed required groups, courses, assignments that don't exist yet | Moved to matching phases |
| FIX-39 | create-owner password handling undefined | getpass/env, no CLI arg |
