# Learning Center Management System

Closed (invite-only) LMS + operations system for a private learning center.
Full specification: [SPEC.md](SPEC.md).

**Status:** Phase 1 — backend (auth, users, permissions, branches, audit, activity monitoring)
and frontend (React admin app + student cabinet) done. Phase 2 (academics) — backend done
(courses, modules, lessons, groups, membership, lesson releases, progress, group-level scope);
frontend in progress.

## Quick start (Docker)

```bash
docker compose up -d --build
```

- App: http://localhost:5173 (Vite dev server; proxies `/api` to the API container)

The API container runs `alembic upgrade head` and `python -m app.cli sync-permissions` on start.

- API: http://localhost:8000/api/v1
- Swagger: http://localhost:8000/docs (click **Authorize** and paste an access token)

Create the first owner (password is prompted, never passed as an argument):

```bash
docker compose exec api python -m app.cli create-owner --full-name "Ali Valiyev" --username ali
```

Demo data for local development (owner / admin / teacher / student, password `demo-pass-2026`):

```bash
docker compose exec api python -m app.cli seed
```

## Frontend without Docker

```bash
cd frontend
npm install
npm run dev        # http://localhost:5173, proxies /api to http://localhost:8000
npm run build      # type-check + production build
```

Stack: React 19, TypeScript, Vite, TanStack Query, react-router, Tailwind 4, radix-ui, motion,
React Three Fiber (3D scenes are lazy-loaded in their own chunk and fall back to CSS when WebGL
is unavailable or motion is reduced). The access token is kept in memory only; the session is
restored on reload from the httpOnly refresh cookie. The full frontend brief is in
[docs/FRONTEND_PROMPT.md](docs/FRONTEND_PROMPT.md).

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

Tests use **testcontainers**: Docker must be running. They start real PostgreSQL 16 and Redis 7.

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
    audit/      audit_logs and login_history (read-only API)
  cli.py      create-owner, sync-permissions, seed, generate-password
  worker.py   ARQ worker (daily purge of expired refresh tokens)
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
