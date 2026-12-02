# Frontend Prompt — "Ilm Markaz" LMS (Phase 1)

Use this prompt to rebuild or extend the frontend with an AI assistant or a frontend developer.
It describes the whole product, the backend contract, and the rules that must not be broken.
The current implementation lives in `frontend/`. Keep it as the baseline and improve on it.

---

## 1. Role and goal

You are a senior frontend engineer and product designer. Build a **modern, systematic,
production-quality admin + student web app** for "Ilm Markaz", a closed, invite-only
Learning Management System for a private education center in Uzbekistan that has several branches.

The UI must feel premium. Linear, Vercel, Raycast and Arc are good references:
- glassmorphism surfaces on a deep dark background, with a full light theme
- subtle aurora/gradient lighting
- tasteful **3D elements** (React Three Fiber)
- fluid motion (spring physics, shared layout transitions, staggered lists, 3D tilt cards)

Motion must stay calm and fast: it supports the content and never blocks it.

## 2. Tech stack (keep these versions or newer)

- React 19 + TypeScript (strict, `noUncheckedIndexedAccess`) + Vite
- react-router (data router: `createBrowserRouter`), with lazy-loaded route chunks
- TanStack Query 5 for all server state. No global client store unless truly needed.
- axios API client
- react-hook-form + zod 4 for every form
- Tailwind CSS 4 with design tokens declared as CSS variables (`@theme inline`)
- radix-ui primitives: Dialog, AlertDialog, DropdownMenu, Tabs, Switch, Label, Tooltip
- class-variance-authority + tailwind-merge for component variants
- motion (`motion/react`) for animation
- three + @react-three/fiber + @react-three/drei for 3D. Always lazy-load it in its own chunk.
- lucide-react icons, sonner toasts
- i18next: Uzbek (Latin) is the default. Russian will be added later, so never hard-code UI strings.

## 3. Non-negotiable security rules

1. **The access token is kept in memory only.** Never put it in localStorage, sessionStorage
   or IndexedDB, and never log it.
2. The refresh token is an `httpOnly; SameSite=Strict` cookie at path `/api/v1/auth`. The frontend
   never reads it.
   - Send requests with `withCredentials: true`.
   - On page load, call `POST /auth/refresh` to restore the session.
3. Refresh must be single-flight.
   - When a request fails with `401 TOKEN_EXPIRED`, refresh once and retry the request.
   - If the refresh fails, end the session, clear the whole query cache, and show "Session ended".
4. A login may return `scope: "password_change"`. When it does, redirect to `/change-password`
   and allow nothing else until the password is changed.
5. **Generated passwords are shown exactly once.**
   - Show them in a dialog with a copy button.
   - Keep the value only in component state. Never cache it, store it, or put it in a URL.
6. The UI hides what the user can't do (`can(permission)`), but the backend is the real
   authority. Always handle 403/404 gracefully.
7. Never put personal data in URLs, apart from IDs.
8. Same-origin deployment: the frontend proxies `/api` to the backend, so the cookie works and
   CORS stays strict.

## 4. Backend contract (FastAPI, base `/api/v1`)

Every error has this shape:

```json
{"error": {"code": "STRING_CODE", "message": "...", "details": {}}}
```

Map `code` to an i18n string (`errors.<CODE>`). Never show the raw backend message to end users.

Lists are paginated: `?offset=&limit=` and the response is `{ items: T[], total: number }`.

| Area | Endpoints |
|---|---|
| Auth | `POST /auth/login {identifier, password}` → `{access_token, expires_in, scope}`; `POST /auth/refresh`; `POST /auth/logout`; `POST /auth/logout-all`; `POST /auth/change-password {current_password, new_password}`; `GET /auth/me` |
| Staff | `GET/POST /staff`, `GET/PATCH /staff/{id}`, `POST /staff/{id}/activate`, `POST /staff/{id}/deactivate`, `POST /staff/{id}/reset-password` |
| Students | same shape under `/students` (no `role_id`) |
| Permissions | `GET /permissions` (registry); `GET/PUT /staff/{id}/permissions {overrides: [{code, effect: grant\|deny}]}` |
| Roles | `GET/POST /roles`, `GET/PATCH/DELETE /roles/{id}` |
| Branches | `GET/POST /branches`, `GET/PATCH /branches/{id}` (`is_active` toggles the branch) |
| Monitoring | `GET /audit-logs?actor_id&action&branch_id&date_from&date_to`; `GET /login-history?user_id&success&date_from&date_to`; `GET /activity/staff?days=` |

Key fields:
- `Me` has `user_type` (owner | staff | student), `role_name`, `data_scope` (all | branch | own_groups | self), `permissions[]`, `is_owner` and `can_change_password`.
- `create` returns `{ user, generated_password | null }`.

Business rules the UI must reflect:

**Roles**
- Owner: everything.
- Head Administrator: all branches; can create branches.
- Administrator: own branch only.
- Teacher: own groups.
- Student: self only.

**Branches.** Only users with `data_scope = all` **and** the `branch.manage` permission may
create, edit or deactivate branches. Deactivating a branch logs out every user in it; confirm with a
strong warning first.

**Anti-escalation.** You can only grant permissions you hold yourself, and you cannot manage
yourself or an owner. Disable those toggles and controls, and explain why in a tooltip.

**Staff form**
- A phone (`+998…`) or a username is required.
- Pick a role template, then optionally override individual permissions.

**Students** cannot change their own password; an admin resets it.

**Activity monitoring** answers "who logged in when, from what device and IP, and what did they
do". Owner activity is hidden from non-owners.

## 5. Information architecture

**Public routes**
- `/login`: split layout.
  - Left: an interactive 3D hero (floating geometric "knowledge" core, orbit rings, sparkles, pointer parallax).
  - Right: a glass login card with a show/hide password toggle, a shake on error, and a note that the system is closed.
- `/change-password`: forced mode (first login or after a reset) and voluntary mode. Includes a live strength meter and the policy hints.

**Staff app** (sidebar shell)
- Desktop: animated active indicator (`layoutId`).
- Mobile: spring drawer.
- Top bar: role badge, theme toggle, user card with change password and logout.

| Route | Permission | Content |
|---|---|---|
| `/` | — | Hero card with a 3D orb and greeting; 3D tilt stat cards (staff, students, active branches, logins in 24h); recent actions feed |
| `/staff` | `staff.view` | Search (debounced), status and branch filters, table, row action menu (edit, permissions, view history, reset password, activate/deactivate), create/edit dialog, password-once dialog |
| `/students` | `student.view` | Same as staff, without roles or permissions |
| `/branches` | `branch.view` | Grid of 3D tilt branch cards; create/edit/deactivate (center-wide only) |
| `/roles` | `role.view` | Left list (animated selection); right side: grouped permission switches, dangerous ones flagged, system roles locked |
| `/activity` | `audit.view` | Tabs: staff summary (period 1/7/30/90 days, logins, failed logins, action bars) · login history (result, failure reason, IP, device parsed from the user agent) · audit log (filter by action, expandable JSON diff). Clicking a staff row filters the other tabs by that user via URL params. |

**Student app**
- `/cabinet`: mobile-first, with a 3D orb hero, upcoming modules (courses, assignments, attendance) and a profile card.

## 6. Design system

**Color tokens** (HSL CSS variables, dark is the default):
`bg, bg-elevated, surface, surface-2, border, text, muted, primary (violet), accent (cyan), success, warning, danger, ring`.
The light theme overrides the same tokens via `:root.light`. Apply the theme before first paint
(a tiny inline script) so there is no flash.

**Typography**
- Inter for UI text; Space Grotesk for display headings.
- Use tabular numbers for statistics.

**Surfaces**
- `.glass`: translucent, with `backdrop-blur` and a 1px border.
- `.aurora`: animated gradient background.
- `.gradient-text`.

**Components** (`shared/ui`):
- Button: primary gradient with glow, secondary, outline, ghost, danger; sizes sm/md/lg/icon; `loading`; `asChild`.
- Form controls: Input, Select, Field (label, error, hint), Switch.
- Surfaces and display: Card, Badge (tones), Avatar (deterministic gradient from the name), Skeleton, EmptyState.
- Navigation and overlays: Tabs, Table, Dialog (md/lg/xl), ConfirmDialog, Menu, Pagination.

**Motion**
- Page enter: fade + 14px rise.
- Lists: stagger of 30–60 ms.
- Dialogs: pop-in with a spring.
- Cards: 3D pointer tilt with glare.
- Honour `prefers-reduced-motion` everywhere, 3D scenes included (render them static).

**3D**
- Lazy-load every scene behind a WebGL support check, with an error boundary that falls back
  to a CSS glow.
- Cap DPR at 1.5 and use `frameloop="demand"` when motion is reduced.
- Never block the first paint or the login form.

**Accessibility**
- Everything is reachable by keyboard, with visible focus rings.
- Icon-only buttons have `aria-label`.
- Error messages use `role="alert"`.
- Contrast is at least WCAG AA in both themes.

**Responsive**: target widths are 360px (phone), 768px (tablet) and 1280px+ (desktop). Tables
scroll horizontally on phones; dialogs become nearly full-screen.

## 7. Code structure

```
src/
  app/            App.tsx (providers), router.tsx (lazy routes + guards)
  features/       auth, layout, dashboard, people, branches, roles, activity, cabinet
  shared/
    api/          client.ts (axios + refresh), types.ts (mirrors backend schemas), queries.ts (TanStack hooks)
    auth/         AuthProvider (status: loading|anonymous|password_change|authenticated, can()), guards
    ui/           design-system primitives
    components/   PageHeader, Pagination, ThemeToggle, motion helpers
    three/        lazy 3D scenes
    i18n/         uz.ts (all strings), errorMessage()
    lib/          cn, Tashkent-time date formatting, Uzbek relative time
```

**Rules**
- Use the strict TypeScript settings and do not use `any`.
- Every server call goes through `shared/api/queries.ts`.
- Each mutation invalidates the affected query keys.
- Every string goes through i18n.
- Times are shown in the `Asia/Tashkent` zone.
- Relative time is in Uzbek: "hozirgina", "5 daqiqa oldin".

## 8. Ideas for further modernization (pick and propose before building)

- Command palette (⌘K): jump to pages, search people, quick actions.
- A dashboard login heatmap or sparkline chart per staff member (e.g. with visx or Recharts, themed with the tokens).
- Real-time activity feed (SSE or WebSocket) with a "live" pulse indicator.
- View Transitions API for route changes; shared-element avatar transitions between list and detail.
- A richer 3D hero: an instanced "campus" of branch blocks that light up per active branch.
- A per-user detail drawer: profile, permission diff against the role, and a sessions timeline.
- Skeleton-to-content morphing, optimistic toggles for activate/deactivate, and undo toasts.
- Russian locale and a language switcher.
- PWA install for the student cabinet.

## 9. Definition of done

- `npm run build` passes with no type errors. The initial JS chunk stays small, with three.js in its own lazily loaded chunk.
- Login, session restore on reload, password-change flow, and logout work against the real backend.
- Every page works at 360px and 1280px, in the dark and light themes.
- Nothing sensitive is stored in browser storage.
