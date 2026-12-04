# Learning Center Management System

Closed (invite-only) LMS + operations system for a private learning center.
Full specification: [SPEC.md](SPEC.md).

**Status:** Phase 1 — backend (auth, users, permissions, branches, audit, activity monitoring)
and frontend (React admin app + student cabinet) done. Phase 2 (academics: courses, modules,
lessons, groups, membership, lesson releases, progress, group-level scope) done. Phase 3
(media: direct-to-storage uploads, lesson video and materials, signed playback) done. Phase 4
(assignments: versioned submissions, grading, return for rework, teacher review queue) done.
Phase 5 (attendance: daily marks, past-day edit rule, per-student percentages) done.
Phase 6 (owner dashboard: centre overview and teacher KPIs next to the activity feed) done.
Phase 7 (payments: monthly invoices per group fee, payments, discounts, voiding) done.
Phase 8 (quizzes: timed attempts with auto-grading, question editor, results) done.
Phase 9 (video: HLS transcoding in several qualities, poster images, adaptive player) done.
Phase 10 (Russian UI with a language switcher) done.
Phase 11 (audit log: monthly partitions and retention) done.
Phase 12 (coins and prizes: teachers award coins, students spend them on prizes) done.
Phase 13 (coin leaderboard, in-app notifications, Excel reports, weekly timetable with
teacher/room clash warnings) done.
Phase 14 (payment reminders and a debtors widget, automatic coins by admin-set rules,
monthly trend charts on the dashboard) done.
Phase 15 (student progress reports, leads CRM, course certificates with public
verification, daily backups, browser error monitoring, Playwright end-to-end tests and a
security hardening pass) done.

## How to run (macOS, step by step)

Everything runs in Docker: PostgreSQL, Redis, S3 storage, the API, two background workers
and the frontend. Nothing else needs to be installed for a normal run.

**1. Install once**

- [Docker Desktop](https://www.docker.com/products/docker-desktop/) (Apple silicon or Intel)
- Git (`xcode-select --install` if `git` is missing)

**2. Get the code**

```bash
git clone <repository-url> LMS
```

```bash
cd LMS
```

**3. Start Docker Desktop**, wait until it says "running" (or from the terminal):

```bash
open -a Docker
```

**4. Build and start everything** (the first build takes a few minutes):

```bash
docker compose up -d --build
```

Check that all services are up (`api` becomes healthy after migrations run):

```bash
docker compose ps
```

**5. Add demo data** (owner / admin / teacher / student, password `demo-pass-2026`):

```bash
docker compose exec api python -m app.cli seed
```

Or create a real owner account instead (the password is asked for, never passed on the
command line):

```bash
docker compose exec api python -m app.cli create-owner --full-name "Ali Valiyev" --username ali
```

**6. Open the app:** http://localhost:5173 and sign in (for the demo: username `owner`,
password `demo-pass-2026`).

| What | Where |
|---|---|
| App (frontend) | http://localhost:5173 |
| API | http://localhost:8000/api/v1 |
| Swagger (API docs) | http://localhost:8000/docs (click **Authorize**, paste an access token) |
| Storage console | http://localhost:9001 (`lms-local` / `lms-local-secret`) |

On start the API runs `alembic upgrade head`, `python -m app.cli sync-permissions` and
`python -m app.cli init-storage` (bucket and CORS rules) by itself.

**Everyday commands**

Follow the logs (Ctrl+C to stop following):

```bash
docker compose logs -f api worker transcoder
```

Stop everything (data is kept):

```bash
docker compose down
```

Start again later:

```bash
docker compose up -d
```

After `git pull`, rebuild so new dependencies and migrations are applied:

```bash
docker compose up -d --build
```

Start over with an empty database and storage (deletes all local data):

```bash
docker compose down -v
```

Services: `postgres`, `redis`, `storage` (S3-compatible), `api`, `worker` (cron jobs:
invoices, cleanup, audit partitions), `transcoder` (lesson videos to HLS with ffmpeg, which
the backend image includes) and `frontend` (Vite dev server; proxies `/api` to the API).

## Backups and restore

`scripts/backup.sh` writes `backups/<timestamp>/` with a PostgreSQL dump (`db.dump`, custom
format), an archive of the stored files (`storage.tar.gz`) and `SHA256SUMS`. It checks that the
dump is readable and deletes backup folders older than 14 days. The stack must be running.

```bash
scripts/backup.sh
```

Options: `BACKUP_DIR=/Volumes/External/lms-backups` (keep copies off the machine too) and
`BACKUP_KEEP_DAYS=30`. Backups contain personal data: the folders are created with `chmod 700`
and `backups/` is git-ignored.

### Offsite copies (encrypted)

A backup on the same machine dies with the machine. With the variables below, `backup.sh` also
packs the night's backup into one AES-256 encrypted archive (`<timestamp>.tar.enc` plus a
`.sha256`) and copies it to an external disk, an S3-compatible bucket, or both. Nothing leaves
the machine unencrypted: without a passphrase file the offsite step refuses to run.

```bash
# once: a random passphrase, readable only by you. Keep a copy OFF this machine (a password
# manager): without it the offsite archives cannot be opened.
openssl rand -base64 32 > ~/.lms-backup-pass && chmod 600 ~/.lms-backup-pass
```

| Variable | Meaning |
| --- | --- |
| `BACKUP_PASSPHRASE_FILE` | file holding the passphrase (required for offsite copies) |
| `OFFSITE_DIR` | external disk or mounted share, e.g. `/Volumes/Backup/lms`; old archives beyond `OFFSITE_KEEP_DAYS` (60) are deleted |
| `OFFSITE_S3_URI` | e.g. `s3://my-bucket/lms` (AWS S3, Backblaze B2, Cloudflare R2, ...) |
| `OFFSITE_S3_ENDPOINT` | the provider's S3 endpoint; omit for AWS |
| `AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_DEFAULT_REGION` | bucket credentials, from the environment |

Give the bucket key permission to upload only (no delete), and set the retention as a lifecycle
rule on the bucket (for example: delete objects after 90 days). The upload runs the official
`amazon/aws-cli` image, so nothing extra is installed.
For the nightly cron job put the variables in a file readable only by you
(`~/.lms-backup.env`, `chmod 600`, lines like `export OFFSITE_DIR=...`) and start the cron
line with `. ~/.lms-backup.env &&`.

To restore from an offsite archive, decrypt it into a folder first:

```bash
BACKUP_PASSPHRASE_FILE=~/.lms-backup-pass scripts/backup-decrypt.sh /Volumes/Backup/lms/20261204-030000.tar.enc
scripts/restore.sh backups/20261204-030000
```

Run it every night at 03:00 with cron (`crontab -e`, one line; use your own path):

```bash
0 3 * * * cd /Users/<you>/Loyihalar/LMS && PATH=/usr/local/bin:/opt/homebrew/bin:$PATH scripts/backup.sh >> backups/backup.log 2>&1
```

Restore (asks you to type `restore`; stops the app, replaces the database and, unless
`--db-only`, the stored files, then starts everything again):

```bash
scripts/restore.sh backups/20261204-030000
```

If the code is newer than the backup, apply migrations afterwards:
`docker compose exec api alembic upgrade head`. Test a restore now and then: a backup you have
never restored is only a hope.

## Load test

`scripts/loadtest.sh` measures how many people the API serves at once, on a separate copy:
it creates the database `lms_load`, fills it with a centre of realistic size (2000 students,
100 groups, three months of attendance, payments and homework), starts a second API on
`127.0.0.1:8001` with 4 worker processes and runs [k6](https://k6.io) (official Docker image)
inside the stack's network. The demo database and the dev API are not touched.

```bash
scripts/loadtest.sh                     # 300 users for 2 minutes
VUS=1500 DURATION=1m scripts/loadtest.sh
scripts/loadtest.sh --reset             # rebuild the load-test database first
```

About 75% of the virtual users are students going through their cabinet, 20% teachers and 5%
administrators, each pausing 1-3 s between pages. The report (per-page timings, errors) is
saved in `loadtest-results/` (git-ignored). The run fails if more than 1% of requests fail or
the 95th percentile of page responses exceeds 500 ms.

Measured on a MacBook (4 API workers, everything in Docker Desktop, December 2026):

| Users at once | Requests/s | Errors | Median | 95th percentile |
| --- | --- | --- | --- | --- |
| 300 | ~150 | 0% | 3 ms | 9 ms |
| 1500 | ~700 | 0% | 20-40 ms | 150 ms - 1.2 s (CPU-bound; varies with the machine's load) |

## End-to-end tests (Playwright)

They drive the real app in Google Chrome (already installed on the Mac, nothing to download)
against the running stack with the demo data (`python -m app.cli seed`):

```bash
cd frontend
npm run e2e
```

Covered: wrong password, pages without a session, no token in browser storage, an
administrator adding a lead and moving it along, the main staff pages loading without
errors, a teacher not seeing leads, the student cabinet and progress report (desktop and
phone size), a student blocked from staff pages, and the public certificate check. The lead
test leaves an "E2E Sinov" lead marked as lost. `E2E_BASE_URL`, `E2E_PASSWORD` and
`E2E_CHANNEL=chromium` (after `npx playwright install chromium`) change the defaults.

## Error monitoring

No outside service is needed. Unhandled server errors and browser crashes (caught by the
route error screen and global `error` / `unhandledrejection` handlers) are written to the
JSON log and kept in Redis (last 300). Owners and anyone with `audit.view` see them on
Activity → Errors. A browser report holds the error text, a short stack and the page path
only (query strings and fragments are cut off on both sides; no form data or tokens).
`POST /client-errors` works without a session (a crash can happen on the login page) but only
from the app's own origin, rate-limited per IP and with size limits. `GET /health` checks the
database and Redis and suits an uptime monitor.

## Frontend without Docker

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173, proxies /api to http://localhost:8000
npm run build      # type-check + production build
npm run i18n:check # ru.ts has every uz.ts key, plural form and placeholder
```

Stack: React 19, TypeScript, Vite, TanStack Query, react-router, Tailwind 4, radix-ui, motion,
React Three Fiber (3D scenes are lazy-loaded in their own chunk and fall back to CSS when WebGL
is unavailable or motion is reduced). The access token is kept in memory only; the session is
restored on reload from the httpOnly refresh cookie. The full frontend brief is in
[docs/FRONTEND_PROMPT.md](docs/FRONTEND_PROMPT.md).

UI languages: Uzbek (Latin, default) and Russian. All strings live in
`src/shared/i18n/uz.ts` and `ru.ts`; keys used with `{{count}}` have Russian plural forms
(`_one`, `_few`, `_many`, `_other`). The language switcher is in the header (and on the login
page); the choice is stored in `localStorage` as `lms.lang` (a UI preference only) and sets
`<html lang>`. Dates, relative times ("5 минут назад") and the currency suffix follow the
language; times stay in Tashkent time. Permission names are translated by code
(`permNames.*`), with the backend's Uzbek description as a fallback for new codes. Names
that users type (roles, branches, courses) are data and are not translated.

## Running the backend without Docker

```bash
cd backend
cp .env.example .env          # then edit DATABASE_URL / REDIS_URL / JWT_SECRET
uv sync
uv run alembic upgrade head
uv run python -m app.cli sync-permissions
uv run uvicorn app.main:app --reload
```

## Quality checks

```bash
cd backend
uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest
```

Tests use **testcontainers**: Docker must be running. They start real PostgreSQL 16, Redis 7 and
RustFS (S3 storage).

## Environment variables

| Variable | Default | Notes |
|---|---|---|
| `ENV` | `local` | `local` / `test` / `production`. Swagger is disabled in production. |
| `DATABASE_URL` | `postgresql+asyncpg://lms:lms@localhost:5432/lms` | asyncpg driver |
| `REDIS_URL` | `redis://localhost:6379/0` | rate limiting, permission cache, ARQ |
| `JWT_SECRET` | — (required) | at least 32 characters |
| `ACCESS_TOKEN_TTL_MINUTES` | `15` | |
| `REFRESH_TOKEN_TTL_DAYS` | `7` | |
| `PASSWORD_CHANGE_TOKEN_TTL_MINUTES` | `10` | limited first-login token |
| `REFRESH_COOKIE_SECURE` | `true` | must stay `true` in production (HTTPS) |
| `CORS_ORIGINS` | `["http://localhost:5173"]` | JSON list |
| `LOGIN_MAX_FAILURES` / `LOGIN_LOCKOUT_MINUTES` | `5` / `15` | per-account lockout |
| `LOGIN_RATE_PER_IP_PER_MINUTE` / `LOGIN_RATE_PER_IDENTIFIER_PER_MINUTE` | `20` / `10` | Redis fixed window |
| `PERMISSION_CACHE_TTL_SECONDS` | `300` | |
| `LOG_LEVEL` | `INFO` | |
| `S3_ENDPOINT_URL` | `http://localhost:9000` | storage address the API uses (`http://storage:9000` in Docker) |
| `S3_PUBLIC_ENDPOINT_URL` | `http://localhost:9000` | address in presigned URLs; must be reachable by browsers |
| `S3_ACCESS_KEY` / `S3_SECRET_KEY` | local dev values | the secret must be set in production |
| `S3_BUCKET` / `S3_REGION` | `lms-media` / `us-east-1` | |
| `MEDIA_UPLOAD_URL_TTL_SECONDS` | `10800` | presigned PUT lifetime (5 min – 12 h) |
| `MEDIA_DOWNLOAD_URL_TTL_SECONDS` | `3600` | signed GET lifetime (1 min – 2 h) |
| `MEDIA_MULTIPART_THRESHOLD_BYTES` / `MEDIA_PART_SIZE_BYTES` | 100 MB / 16 MB | multipart above the threshold |
| `MEDIA_VIDEO_MAX_BYTES` / `MEDIA_MATERIAL_MAX_BYTES` | 2 GB / 50 MB | |
| `MEDIA_VIDEO_TYPES` / `MEDIA_MATERIAL_TYPES` | mp4, webm / pdf, docx, xlsx, pptx, zip, png, jpg | JSON lists of MIME types |
| `MEDIA_PENDING_TTL_HOURS` | `24` | unfinished uploads are purged after this |
| `MEDIA_TRANSCODE_ENABLED` | `true` | queue lesson videos for HLS processing |
| `MEDIA_FFMPEG_PATH` / `MEDIA_FFPROBE_PATH` | `ffmpeg` / `ffprobe` | used by the transcoder only |
| `MEDIA_HLS_SEGMENT_SECONDS` | `6` | HLS segment length (2–20) |
| `MEDIA_TRANSCODE_TIMEOUT_SECONDS` | `14400` | per ffmpeg run; stalled jobs are rescued after this |
| `MEDIA_TRANSCODE_MAX_ATTEMPTS` | `3` | then the video is marked `failed` (staff can retry) |
| `MEDIA_TRANSCODE_CONCURRENCY` | `1` | videos one transcoder process encodes at once |
| `AUDIT_PARTITIONS_AHEAD` | `3` | future months of audit/login partitions kept ready |
| `AUDIT_RETENTION_MONTHS` | `24` | audit log months kept besides the current one (`0` = forever) |
| `LOGIN_HISTORY_RETENTION_MONTHS` | `12` | login history months kept (`0` = forever) |
| `MAX_REQUEST_BODY_BYTES` | 2 MiB | larger API request bodies get `413 PAYLOAD_TOO_LARGE` (files go straight to storage) |
| `PUBLIC_RATE_PER_IP_PER_MINUTE` | `30` | certificate check and browser error reports |
| `REFRESH_RATE_PER_IP_PER_MINUTE` | `60` | `POST /auth/refresh` |
| `NOTIFICATION_RETENTION_DAYS` | `90` | In-app notifications older than this are deleted nightly (03:30 UTC) |

## Architecture notes

Modular monolith, organised by business domain:

```
backend/app/
  core/       config, db, errors, JSON logging + request id, security (argon2id, JWT),
              permissions engine, data-scope rules, audit helper, pagination, redis
  modules/
    auth/       login, refresh (rotation + reuse detection), logout, change-password, /me
    users/      staff and students, activate/deactivate, password reset
    access/     permission registry, role templates, per-user overrides
    branches/   branches
    academics/  courses, modules, lessons, groups, membership, releases, progress, cabinet
    media/      uploads to S3 storage, verification, signed URLs, lesson video and materials,
                HLS transcoding (video.py, transcode.py) and signed playlists
    assignments/ assignments, versioned submissions, grading, return for rework, review queue
    attendance/ daily attendance sessions and marks, group matrix, student percentages
    payments/   monthly invoices, payments, discounts, cancellation and voiding
    quizzes/    quizzes, questions, timed attempts, auto-grading and results
    audit/      audit_logs and login_history (read-only API)
    progress/   per-student progress report (attendance, homework, quizzes, coins by month)
    leads/      leads CRM: statuses, notes and history, conversion to a student account
    certificates/ completion rules, issuing and revoking, public verification by code
    monitoring/ server and browser error log (Redis), browser error intake
  cli.py      create-owner, sync-permissions, seed, generate-password, init-storage
  worker.py   ARQ worker (daily purge of expired refresh tokens, hourly purge of stale uploads,
              daily monthly-invoice run, video sweeper every 10 min) and the separate
              VideoWorkerSettings for the `lms:video` queue
```

Key decisions:

- **Tokens.** Access token (15 min) is sent as a Bearer header and should be kept in memory by
  the frontend. The refresh token (7 days) lives in an httpOnly, `SameSite=Strict` cookie
  scoped to `/api/v1/auth`, is stored in the DB by `jti`, rotated on every use, and reusing an
  already-rotated token revokes the whole token family. `token_version` in every token is
  bumped on password reset/change, deactivation and role change, which kills all sessions.
- **First login.** When `must_change_password` is set, login returns only a limited
  `password_change` token (no refresh token). Every endpoint except
  `POST /auth/change-password` answers `403 PASSWORD_CHANGE_REQUIRED`.
- **Students** can never change their own password (DB check constraint also guarantees they
  are never forced to). Staff reset it; a generated password is returned once.
- **Permissions** = role template + grants − denies, resolved per request and cached in Redis.
  The cache entry is tied to the role's `version`, so editing a role template applies to all
  holders instantly; override changes delete the user's entry after commit.
- **Anti-escalation.** Non-owners can only hand out (grant, deny, assign via role) permissions
  they hold and data scopes no wider than their own, cannot manage themselves, cannot manage
  users with more permissions, and nobody but an owner can touch an owner. The last active
  owner cannot be deactivated (row-locked check).
- **Branches.** Several branches are supported. Only center-wide users (`data_scope = all`)
  with `branch.manage` — the Owner and the **Head Administrator** role — can create, edit or
  deactivate branches; a branch-scoped Administrator cannot, even if granted `branch.manage`.
  Deactivating a branch ends all sessions of its users and blocks their logins.
- **Activity monitoring.** Admins with `audit.view` see logins (success, failure reason, IP,
  device) and actions of everyone in their scope, plus a per-staff summary
  (`GET /activity/staff?days=`). Owner activity is visible only to owners.
- **Data scope** comes from `roles.data_scope` (`all` / `branch` / `own_groups` / `self`).
  Out-of-scope objects return 404. `own_groups` (teachers) sees the groups they teach and the
  students with a current (active or frozen) membership in those groups.
- **Academics.** Courses are global; groups belong to a branch, and a student can only join a
  group of their own branch. Course/module/lesson positions use deferred unique constraints so
  `PUT .../order` can reorder in one transaction. Teachers edit lessons (`lesson.manage`) but do
  not create courses (`course.manage`). A released lesson cannot be deleted.
- **Membership** history is never deleted: leaving sets `status = left` + `left_at`, rejoining
  adds a new row (partial unique index: one current membership per group and student).
- **Student cabinet** (`/me/groups`, `/me/lessons/{id}`) shows only lessons released to groups
  where the membership is `active`; frozen or left students lose access. Lesson content is
  Markdown and must be rendered sanitized (no raw HTML).
- **Planned pace.** `GET /groups/{id}/progress` returns `expected` = scheduled sessions held so
  far (local Asia/Tashkent time, capped by the course length), next to `released`.
- **Open questions, defaults applied:** a teacher with planned/active groups cannot be
  deactivated (`TEACHER_HAS_OPEN_GROUPS`); a group has exactly one teacher; a user with current
  groups cannot be moved to another branch (`USER_HAS_OPEN_GROUPS`).
- **Audit.** State-changing services write `audit_logs` in the same transaction. Changes are
  built from allow-listed fields and scrubbed of anything secret-looking. A DB trigger rejects
  `UPDATE`/`DELETE` on `audit_logs` and `login_history`.
- **Errors** always use `{"error": {"code", "message", "details"}}`, including 422 validation
  errors (submitted values are never echoed back) and 500s.
- **Media.** Files never pass through the API or the database. `POST /media/uploads` registers
  a `pending` file and returns a presigned PUT (or, above 100 MB, one presigned URL per
  multipart part). The browser uploads straight to storage, then `POST /media/{id}/complete`
  (uploader only) checks the stored object — size, content type and leading magic bytes — and
  marks it `ready`; a mismatch marks it `failed` and deletes the object. Object keys are random
  UUIDs. Playback and downloads use `GET /media/{id}/url`: staff need `course.view` (or be the
  uploader); students only get files attached to a lesson released to a group where their
  membership is active. URLs live 1 h (max 2 h) and carry a `Content-Disposition` with the
  original name. Official MinIO images are no longer published, so Docker uses RustFS; any
  S3-compatible storage works.
- **Video (HLS).** A verified lesson video is queued (`video_status`: queued → processing →
  done, or failed after `MEDIA_TRANSCODE_MAX_ATTEMPTS`). The transcoder
  (`arq app.worker.VideoWorkerSettings`, own queue `lms:video`, so hour-long encodes never
  delay housekeeping) downloads the original to a temporary directory, probes it, encodes
  H.264/AAC renditions from the ladder 360p / 720p / 1080p (never upscaled; tiny sources get
  one rendition at their own size; rotated phone videos keep their orientation), takes a
  poster frame, uploads everything under `hls/<key>/` and deletes the temporary files. The
  original keeps playing until HLS is done, and stays the fallback. A sweeper in the main
  worker re-enqueues queued videos (retries wait at least 2 minutes) and returns jobs a
  crashed worker left in `processing`. Videos uploaded before this phase are queued by
  migration 0008. Playback: `GET /media/{id}/playback` (same access rules as downloads)
  returns the signed original, the poster and, once done, the master playlist path. The
  player loads `GET /media/{id}/hls/master.m3u8` and `/hls/{rendition}/index.m3u8` from the
  API with its in-memory token (hls.js); the rendition playlist comes back with every segment
  replaced by a signed storage URL (same lifetime as downloads), so the bucket stays private
  and the token never goes to storage. When signatures expire mid-lesson the player fetches
  fresh ones and resumes. Browsers without Media Source Extensions play the original file.
  Staff with `lesson.manage` can retry a failed video (`POST /media/{id}/reprocess`).
- **Assignments.** An assignment belongs to a group (optionally to one of its course lessons)
  and takes a file, text or link answer. Staff reach it through the group, so the group's data
  scope applies. Every submission is a new immutable version (`unique(assignment, student,
  version)`); only the latest one is graded or returned. A student may send a new version
  while the latest is not graded and the deadline has not passed (or `allow_late`), and always
  after the teacher returned it for rework; nothing is accepted after a grade. `is_late` is set
  by the server. Returning requires feedback. Submission files are `submission_file` uploads
  that only the student who uploaded them can attach; staff open them only within the group's
  scope, classmates never. `GET /submissions/pending` is the teacher queue (latest versions
  waiting for a grade, oldest first). Deadlines are entered and shown in Tashkent time.
- **Attendance.** One session per group per calendar day (`unique(group, date)`), one mark
  per student (`present`, `late`, `absent`, `excused`). "Today" is the Asia/Tashkent date.
  Future dates and dates before the group start are rejected; days outside the schedule
  (extra lessons) are allowed. Teachers (`attendance.mark`) mark and correct today only; past
  days need `attendance.edit_past` (administrators). The day roster is the active members
  plus anyone already marked that day, so students who left keep their history. Percentage =
  (present + late) / (present + late + absent); excused marks do not count. Every change is
  written to the audit log as `attendance.mark`.
- **Payments.** A group has a `monthly_fee` (whole so'm, 0 = free). Invoices are issued per
  (student, group, month) for active members of active groups whose fee is above zero; frozen
  members and students who joined after the month ended are skipped. The worker runs the
  current month daily at 06:30 Tashkent (idempotent, so it catches up after downtime); staff
  with `invoice.manage` may also issue a month (up to next month) or a single invoice by hand,
  e.g. for a late joiner. An invoice copies the fee, so later fee changes never rewrite it; a
  discount lowers what is due but never below what is already paid. Payments (`cash`, `card`,
  `transfer`) never exceed what is left; the invoice row is locked while one is recorded.
  Nothing financial is deleted: invoices are cancelled (only while nothing is paid; a
  cancelled month may be re-issued by hand) and payments voided, both with a reason and an
  audit entry. Permissions: `payment.view`, `payment.create`, `invoice.manage`
  (administrators) and `payment.void` (head administrator and owner). Existing databases keep
  their editable roles as they are, so the owner grants these permissions to the
  Administrator role on the Roles page. Students see their own invoices and live payments in
  the cabinet (`GET /me/billing`), without staff names.
- **Quizzes.** A quiz belongs to a group and has a window (`opens_at` optional, `closes_at`),
  an optional time limit (1-600 minutes), 1-20 attempts, optional question shuffling and a
  reveal rule for correct answers (`never`, `after_close`, `immediately`). Questions are
  single choice, multiple choice (all-or-nothing) or short text (compared after trimming,
  collapsing spaces and case-folding against a list of accepted answers). Questions can only
  be edited while the quiz is a draft; a quiz that students took can no longer be unpublished
  or deleted. An attempt expires at `min(closes_at, started_at + time limit)`; answers are
  autosaved, a submission up to 30 s late is still accepted, and an expired attempt is graded
  from its saved answers the next time it is read. Correct answers never leave the API while
  an attempt is open. The student timer uses the server clock (`server_time`). Permission:
  `quiz.manage` (teachers; existing databases grant it on the Roles page), results need
  `group.view` within the data scope.
- **Owner dashboard.** `GET /dashboard/overview` and `GET /dashboard/teachers`
  (`dashboard.view`, optional `days` window and, for centre-wide viewers, `branch_id`; the
  data scope always applies). The activity feed (`/audit-logs`, filterable by staff member,
  action, date range and branch) and staff logins (`/activity/staff`) come from Phase 1.
  Definitions (SPEC FIX-33): active students = active student accounts; assignment
  completion = submitted (assignment, student) pairs / (assignments whose deadline passed in
  the window x active members); average attendance as above; review time = avg(graded or
  returned − submitted) of the teacher's reviews in the window (a return uses the version's
  update time, as it has no `graded_at`); ungraded = latest versions still `submitted` in the
  teacher's open groups; attendance on time = scheduled days before today in the window whose
  attendance was first saved on that Tashkent day / those days; releases vs plan = released /
  min(held sessions, course lessons) over active groups.
- **Audit log partitions and retention.** `audit_logs` and `login_history` are partitioned
  by UTC month (`audit_logs_p2026_12`, ...) plus a `_default` partition, so inserts never
  fail. The worker creates the next `AUDIT_PARTITIONS_AHEAD` months on start and nightly
  (02:30 UTC); rows that fell into the default partition are moved into proper months
  (detach, create, re-insert with the same ids). Retention drops whole months older than
  the window. That is the only way rows ever leave these tables (the append-only trigger
  still rejects UPDATE/DELETE on every partition), and each drop is itself audit-logged as
  `audit.retention`. Run it by hand with
  `docker compose exec api python -m app.cli audit-partitions`.
- **Coins and prizes.** Off until someone with `reward.manage` switches it on at `/rewards`
  (`center_settings.coins_enabled`); while off, nobody sees coins and the API answers
  `COINS_DISABLED`. Teachers (`coin.award`) give 1-100 coins to active members of their
  planned/active groups for homework, attendance or activity, and may take their own award
  back while the coins are unspent. A balance is never stored: it is the sum of the
  append-only `coin_transactions` ledger (award, revoke, redeem, refund), and every change
  locks the student's row so two requests cannot overspend. Staff publish prizes with a
  picture (`reward_image` uploads: PNG/JPEG/WebP up to 5 MB), a price and an optional stock.
  A student's request takes the coins and one item at once; staff then mark it issued or
  reject it with a reason (coins and stock come back), and a student may cancel while it is
  pending. `reward.manage` is in the Administrator template; the owner can give it to any
  other staff role from the Roles page. Migration 0010 grants it to existing roles that
  have `invoice.manage`, and `coin.award` to roles that have `submission.grade`.
- **Coin leaderboard.** "Earned" = awards minus revoked awards; spending on prizes never
  lowers a place. Staff with `coin.award` or `reward.manage` see `/rewards/leaderboard`
  (this month or all time, centre-wide or one group) limited to the students in their scope;
  students see the top 10 of each of their groups and their own place, without balances.
- **Notifications.** `notifications` rows store a `kind`, the values to fill in and an
  in-app link (opaque ids only); the frontend renders the text in the reader's language.
  They are written in the same transaction as the change they report: lesson released
  (students), work submitted (teacher), graded/returned (student), coins awarded (student),
  prize requested (staff with `reward.manage` covering the student's branch), prize issued
  or rejected (student). The bell polls the unread count every 30 s.
- **Excel reports** (`/reports/*.xlsx`): payments of a month and debtors (`payment.view`),
  a group's monthly attendance and grades (`group.view`), all within the caller's scope,
  headers in uz or ru. Files are built by a small dependency-free writer
  (`app/core/xlsx.py`) and downloaded through the API client, so no token goes into a URL.
- **Timetable.** Groups have an optional `room`. `/schedule` lists planned/active groups by
  weekday and flags clashes: the same teacher (any branch) or the same room (same branch,
  case-insensitive) at overlapping times while the groups' date ranges overlap. The group
  form calls `/schedule/check` while editing and shows the clashes as a warning; saving is
  never blocked. Students see their own week at `/cabinet/schedule`.
- **Payment reminders.** Off by default; staff with `invoice.manage` switch them on on the
  Payments page (stored in `center_settings`, key `payment_reminders`). A daily job (04:00 UTC,
  09:00 Tashkent) sends each student who owes money one in-app notification with the total:
  this month's invoices from the chosen day of the month, older ones at once, repeating
  every N days while the debt stays (0 = once). `invoices.reminded_at` keeps track. "Remind
  now" sends to every debtor in scope, skipping anyone reminded in the last 24 hours.
  `/invoices/debtors` (`payment.view`) gives the total debt and the top debtors for the
  dashboard widget.
- **Automatic coins.** Rules set by `reward.manage` (key `auto_coins`): coins for a "present"
  mark (late does not count), for a graded homework at or above a percent of the maximum,
  and for a quiz attempt at or above a percent. Each award carries a `source` key
  (`att:`/`hw:`/`quiz:`) so it is given once; changing the mark or grading lower takes it
  back unless the coins were already spent. Quiz coins are never taken back. Nothing is
  given while coins are off or the group is closed. Awards have no giver (`created_by` NULL)
  and show as "automatic".
- **Trends.** `/dashboard/trends?months=6` (`dashboard.view`, scoped like the other KPIs):
  money received (by payment date, Tashkent month) and invoiced (by billed month) - only for
  viewers with `payment.view` - attendance percent and coins earned per month. The charts are
  hand-written SVG (no chart library) with a hover tooltip and a table view.
- **Student progress.** `GET /students/{id}/progress?months=6` (`student.view`, only the
  groups in the viewer's scope) and `GET /me/progress`: per group attendance, homework (latest
  version, graded score / max), quizzes (best finished attempt of published quizzes that
  closed or were taken) and coins earned, plus a month-by-month line. Months follow Tashkent
  time. The page prints as a monthly report (print styles show only the report).
- **Leads.** `leads` (branch, phone, wanted course, source, assignee, trial group/date) move
  `new → contacted → trial → enrolled`, or `lost` with a reason; `lead_events` keeps the
  history (created, status changes, notes). Staff see the leads of the branches in their data
  scope (`lead.view`, `lead.manage`; teachers have neither). A second open lead with the same
  phone in the branch is refused. Converting needs `student.create` (and
  `group.manage_members` to add to a group): it creates the student account (the generated
  password is shown once), links it to the lead and tries to add it to the group; a failed
  group join is reported without undoing the account. Migration 0013 grants the new
  permissions to roles that have `student.create`.
- **Certificates.** Rules in `center_settings` (`certificate_rules`: minimum attendance and
  minimum score, where score = mean of the homework and quiz averages). On a group's
  Certificates tab staff with `certificate.manage` issue them to eligible members, or to anyone
  with "issue anyway" (marked as manual), and revoke with a reason; one live certificate per
  student and group. The certificate keeps a copy of the names and results and gets a random
  code (`IM-XXXX-XXXX`, about 40 bits). `GET /certificates/verify/{code}` is public and
  rate-limited and returns only validity, the names on the certificate and the date; the page
  `/verify/<code>` shows it without login. Students find theirs in the cabinet and get a
  notification. Migration 0013 grants `certificate.manage` to roles that have `group.manage`.
- **Security hardening (phase 15).** Request bodies are capped (`413`); `/auth/refresh` and
  the public endpoints are rate-limited per IP; production start-up refuses default or weak
  settings (JWT secret, database password, storage keys, insecure cookie, non-HTTPS CORS
  origins). A test walks every route and checks it needs a token except the intended public
  ones. Reviewed and unchanged: argon2id hashing, login lockout, refresh rotation with reuse
  detection, origin checks, security headers, no tokens in browser storage, sanitized
  Markdown, safe file names, no formulas in Excel cells, and `npm audit` / `pip-audit` with no
  known vulnerabilities.
