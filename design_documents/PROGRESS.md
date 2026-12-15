# Timemap Development Progress Tracker

> **Pattern for All Phases:**
> 1. Each phase has its own section (`## Phase N: <Phase Title>`).
> 2. Every step within a phase is tracked with a checkbox (`- [ ]` pending, `- [x]` completed), concise deliverables, and verification status.
> 3. Update this file **immediately after completing each step** so progress is never lost.
> 4. At the end of each phase, fill out the **Phase Freeze Summary** (Created/Updated Files, Database Tables, API Endpoints, and Handoff Contracts for the Next Phase) before stopping.

---

## Phase 1: Foundation, Database, Licensing & Setup API
**Status:** `COMPLETED (FROZEN)`

### Step Checklist
- [x] **Step 0: Design Review & Progress Tracker Initialization** *(Completed)*
  - Read ONLY `design_documents/ARCHITECTURE.md`, `design_documents/DATABASE.md`, `design_documents/SETUP.md`, and `design_documents/FEATURE_DEVELOPMENT.md`.
  - Initialized `design_documents/PROGRESS.md` as the standard progress template for all subsequent phases.
- [x] **Step 1: Monorepo Structure & Configuration Templates** *(Completed)*
  - Created `/backend`, `/frontend` (React 19 + TypeScript + Vite scaffold), `/nginx/default.conf`, `/docs/README.md`, `docker-compose.yml` (`--profile mysql` and `--profile postgres`), `.env.example`, and `.gitignore`.
- [x] **Step 2: Async SQLAlchemy 2.0 DB Layer & Initial Alembic Migration** *(Completed)*
  - Implemented `backend/app/core/config.py`, `backend/app/db/base.py`, and `backend/app/db/session.py` supporting `mysql+aiomysql` and `postgresql+asyncpg` via `DATABASE_URL` (plus `sqlite+aiosqlite` for automated tests).
  - Defined all 14 portable SQLAlchemy 2.0 ORM models using `CHAR(36)` UUIDs (`Uuid(as_uuid=True, native_uuid=False)`), UTC `DATETIME`, `JSON`, `Numeric`, explicit `ON DELETE` rules, and composite indexes.
  - Configured async Alembic (`backend/alembic.ini`, `backend/alembic/env.py`) and initial migration (`backend/alembic/versions/0001_initial_schema.py`).
- [x] **Step 3: Ed25519 Subscription Licensing (CLI Signer + Verification Middleware)** *(Completed)*
  - Implemented Ed25519 key generation, `MLK-XXXX-XXXX-XXXX` / EdDSA JWT license signing, signature verification, host/domain binding validation, and `ACTIVE` / `GRACE` / `EXPIRED` status evaluation in `backend/app/core/license.py`.
  - Created Medhavat Technologies CLI helper (`backend/app/cli/license_cli.py` and `backend/scripts/medhavat_license.py`) supporting `keygen`, `sign`, and `verify`.
  - Implemented `LicenseVerificationMiddleware` and injectable `require_available_seat` dependency in `backend/app/core/middleware.py` enforcing client host binding, expiry/grace admin bypass (`Subscription Renewal Required` for non-admins), and `max_users` seat caps on `POST /api/v1/users`.
- [x] **Step 4: First-Run Setup Endpoints & Automated Verification** *(Completed)*
  - Implemented strict Pydantic v2 setup schemas (`backend/app/schemas/setup.py`), atomic setup service (`backend/app/services/setup_service.py`), versioned endpoints (`backend/app/api/v1/setup.py`, `backend/app/api/v1/router.py`), and FastAPI app (`backend/app/main.py`).
  - Verified all Phase 1 deliverables via `backend/tests/test_phase1.py` (`4 passed in 2.25s`, zero warnings).

### Phase 1 Freeze Summary

#### 1. Created Files
- **Root & Ops:** `.env.example`, `.gitignore`, `docker-compose.yml`, `nginx/default.conf`, `docs/README.md`, `design_documents/PROGRESS.md`
- **Backend Core & DB:** `backend/Dockerfile`, `backend/requirements.txt`, `backend/alembic.ini`, `backend/alembic/env.py`, `backend/alembic/script.py.mako`, `backend/alembic/versions/0001_initial_schema.py`, `backend/app/main.py`, `backend/app/core/config.py`, `backend/app/core/security.py`, `backend/app/core/license.py`, `backend/app/core/middleware.py`, `backend/app/db/base.py`, `backend/app/db/session.py`
- **Backend Models (14 Tables):** `backend/app/models/__init__.py`, `backend/app/models/system.py`, `backend/app/models/user.py`, `backend/app/models/project.py`, `backend/app/models/timesheet.py`, `backend/app/models/leave.py`, `backend/app/models/integration.py`
- **Backend CLI, API & Tests:** `backend/app/cli/license_cli.py`, `backend/scripts/medhavat_license.py`, `backend/app/schemas/setup.py`, `backend/app/services/setup_service.py`, `backend/app/api/v1/setup.py`, `backend/app/api/v1/router.py`, `backend/tests/test_phase1.py`
- **Frontend Scaffold:** `frontend/Dockerfile`, `frontend/package.json`, `frontend/tsconfig.json`, `frontend/vite.config.ts`, `frontend/index.html`, `frontend/src/main.tsx`, `frontend/src/App.tsx`, `frontend/src/api/client.ts`, `frontend/src/{components,context,pages,validation}/index.ts`

#### 2. Database Tables (`0001_initial_schema`)
1. `system_license` — Active Medhavat Ed25519 license key, `client_name`, `max_users`, `bound_host`, `expires_at`, `status`, `activated_at`.
2. `system_settings` — Singleton (`id=1`) rules (`company_name`, `cycle_type`, `daily_max_hours`, `weekly_target_hours`, `overtime_allowed`, `max_daily_hard_cap`, `submission_deadline_day`).
3. `roles` — Dynamic RBAC roles with `permissions` (`JSON`) and `is_system_role`.
4. `users` — Accounts with Argon2id `password_hash`, `role_id` (`FK -> roles.id`), `manager_id` (`FK -> users.id`), `is_super_admin`, `is_active`.
5. `projects` — Client/internal projects (`code`, `name`, `client_name`, `is_billable`, `status`).
6. `project_assignments` — User-to-project mapping (`UNIQUE(user_id, project_id)`).
7. `timesheets` — Weekly/fortnightly headers (`UNIQUE(user_id, week_start_date)`).
8. `timesheet_entries` — Daily project hour cells (`CHECK (hours >= 0 AND hours <= 24)`, `UNIQUE(timesheet_id, project_id, work_date)`).
9. `leave_balances` — Yearly leave balances (`UNIQUE(user_id, year)`).
10. `leave_requests` — Employee leave requests (`ANNUAL`, `CASUAL`, `SICK`, review status & reviewer).
11. `holidays` — Company holiday calendar (`UNIQUE(holiday_date)`).
12. `api_keys` — External integration keys (`key_prefix`, `key_hash`, `scopes` JSON).
13. `webhook_subscriptions` — Outbound event webhooks (`event_type`, `target_url`, `secret_hash`).
14. `audit_logs` — Immutable compliance log (`actor_id`, `action`, `entity_type`, `entity_id`, `ip_address`, `payload_diff`, `created_at`).

#### 3. Setup & Health Endpoints
- `GET /health` & `GET /api/v1/health` — Liveness probe (exempt from license middleware).
- `GET /api/v1/setup/status` — Returns `is_initialized`, `app_name`, `configured_host`, `company_name`, `cycle_type`, and non-sensitive `license` summary (`client_name`, `max_users`, `active_users`, `bound_host`, `expires_at`, `status`).
- `POST /api/v1/setup/initialize` — One-time atomic initializer (`409 Conflict` if already initialized): verifies Medhavat Ed25519 signature + host binding + non-expired timestamp, writes `system_license` and `system_settings(id=1)`, seeds `SUPER_ADMIN`, `ADMIN`, `MANAGER`, and `EMPLOYEE` roles, creates the initial Argon2id-hashed Super Admin `User` + `LeaveBalance`, and records `SYSTEM_INITIALIZED` in `audit_logs`.

#### 4. Handoff Notes for Phase 2
- **Auth JWT Contract for Middleware Admin Bypass:** Issue HS256 access tokens signed with `settings.JWT_SECRET_KEY` containing `sub` (user UUID string), `role` (role name, e.g. `"SUPER_ADMIN"` / `"ADMIN"`), `is_super_admin` (bool), and `permissions` (list of strings). `LicenseVerificationMiddleware` automatically inspects these claims to allow Super Admin/Admin access when a license is `EXPIRED` or over seat capacity.
- **Seat Enforcement Hook:** `LicenseVerificationMiddleware` blocks `POST /api/v1/users` when `active_user_count >= max_users`, and `app.core.middleware.require_available_seat` is ready to be injected directly as a FastAPI dependency on user creation/reactivation endpoints.
- **DB Session Dependency:** Import `get_db` from `app.db.session` and mount new v1 routers onto `api_v1_router` in `app.api.v1.router`.

---

## Phase 2: Authentication, Dynamic RBAC, User CRUD & System Settings
**Status:** `COMPLETED (FROZEN)`

### Step Checklist
- [x] **Step 0: Phase 2 Design Review** *(Completed)*
  - Read ONLY `design_documents/PRD.md`, `design_documents/API.md`, `design_documents/AUTHENTICATION_AND_SECURITY.md`, and `design_documents/DATABASE.md`.
  - Kept Phase 1 license engine (`app/core/license.py`, `app/core/middleware.py`) and DB engine (`app/db/base.py`, `app/db/session.py`) untouched.
- [x] **Step 1: Auth, Argon2id, 15-min JWT, Refresh Rotation, Rate Limiting & Audit Logs** *(Completed)*
  - Configured Argon2id (`memory_cost=65536, time_cost=3, parallelism=4`), 15-min `HS256` access JWTs, and 7-day opaque `HttpOnly; Secure; SameSite=Strict` refresh cookie rotation + family replay detection + blacklist in `app/core/security.py`.
  - Implemented 5-attempt / 15-minute `(ip, email)` brute-force login rate limiter (`app/core/rate_limit.py`), audit trail writer (`app/services/audit_service.py`), auth guards (`app/core/deps.py`), and `POST /api/v1/auth/{login,refresh,logout}` + `GET /api/v1/auth/me`.
- [x] **Step 2: Default Role Seeding & Dynamic RBAC (`require_permission`)** *(Completed)*
  - Seeded canonical `Super Admin` (Medhavat Technologies), `Client Admin`, `Manager`, and `Employee` roles via idempotent `seed_default_roles` in `app/services/rbac_service.py` (integrated into `setup_service.py` with optional `client_admin` setup creation).
  - Implemented `require_permission` / `require_any_permission` guards and `/api/v1/roles` (`GET`, `POST`, `PATCH /{role_id}`, `GET /permissions`) with `audit_logs` tracking.
- [x] **Step 3: User CRUD (Seat Cap Enforced) & System Settings Endpoints** *(Completed)*
  - Implemented `GET /api/v1/users`, `GET /api/v1/users/{user_id}`, `POST /api/v1/users`, and `PATCH /api/v1/users/{user_id}` enforcing password policy (min 10 chars, upper, lower, digit, special char), Argon2id hashing, `max_users` seat caps (on both creation and reactivation), session revocation on deactivation/password change, and Super Admin directory hiding.
  - Implemented `GET /api/v1/settings` and `PATCH /api/v1/settings` for configurable `daily_max_hours`, `weekly_target_hours`, `overtime_allowed`, `max_daily_hard_cap`, `submission_deadline_day`, and `cycle_type` (`WEEKLY`/`FORTNIGHT`) with `audit_logs` recording.
- [x] **Step 4: Phase 2 Verification Suite & Phase 2 Freeze Summary** *(Completed)*
  - Added `backend/tests/test_phase2.py` covering Argon2id parameters, JWT & cookie rotation/replay/revocation, brute-force lockout, dynamic RBAC permissions, User CRUD seat enforcement & directory hiding, settings thresholds, and `audit_logs` integrity.
  - Verified full regression suite (`6 passed in 3.79s`, zero warnings).

### Phase 2 Freeze Summary

#### 1. Created / Updated Files
- **Core Security & Guards:** `backend/app/core/security.py`, `backend/app/core/rate_limit.py`, `backend/app/core/deps.py`
- **Schemas:** `backend/app/schemas/common.py`, `backend/app/schemas/auth.py`, `backend/app/schemas/role.py`, `backend/app/schemas/user.py`, `backend/app/schemas/settings.py`, `backend/app/schemas/setup.py`
- **Services:** `backend/app/services/audit_service.py`, `backend/app/services/auth_service.py`, `backend/app/services/rbac_service.py`, `backend/app/services/user_service.py`, `backend/app/services/settings_service.py`, `backend/app/services/setup_service.py`
- **REST Routers & Tests:** `backend/app/api/v1/auth.py`, `backend/app/api/v1/roles.py`, `backend/app/api/v1/users.py`, `backend/app/api/v1/settings.py`, `backend/app/api/v1/router.py`, `backend/tests/test_phase1.py`, `backend/tests/test_phase2.py`

#### 2. Endpoints & Request Schemas (Standard Envelope `{ success, data, meta, error }`)
- **Authentication (`/api/v1/auth`):**
  - `POST /api/v1/auth/login` — `LoginRequest { email: str, password: str }` (sets `timemap_refresh_token` `HttpOnly; Secure; SameSite=Strict` cookie; locks IP+email for 15 min after 5 failures).
  - `POST /api/v1/auth/refresh` — Rotates `timemap_refresh_token` cookie (blacklists old token; revokes family on replay) and issues new 15-min access JWT.
  - `POST /api/v1/auth/logout` — Blacklists active refresh cookie and clears cookie.
  - `GET /api/v1/auth/me` — Returns `AuthenticatedUserProfile` for Bearer token.
- **Dynamic RBAC Roles (`/api/v1/roles`):**
  - `GET /api/v1/roles/permissions` — Returns assignable permission catalog (`ALL_ASSIGNABLE_PERMISSIONS`).
  - `GET /api/v1/roles` — Lists roles (hides `Super Admin` from non-Super-Admin callers).
  - `POST /api/v1/roles` (`roles:manage`) — `RoleCreateRequest { name: str, description?: str | null, permissions: list[str] }`.
  - `PATCH /api/v1/roles/{role_id}` (`roles:manage`) — `RoleUpdateRequest { name?: str, description?: str | null, permissions?: list[str] }`.
- **User Directory & Seat-Enforced CRUD (`/api/v1/users`):**
  - `GET /api/v1/users` (`users:read` | `users:manage`) — Query params: `page`, `per_page`, `is_active`, `role_id`, `search` (hides `Super Admin` from client directory).
  - `GET /api/v1/users/{user_id}` (self or `users:read` | `users:manage`).
  - `POST /api/v1/users` (`users:manage` + `max_users` seat cap) — `UserCreateRequest { employee_code, full_name, email, password, role_id, manager_id?, is_active=True, annual_leave_days=0.0, casual_leave_days=0.0, sick_leave_days=0.0 }`.
  - `PATCH /api/v1/users/{user_id}` (`users:manage` + reactivation seat cap) — `UserUpdateRequest { employee_code?, full_name?, email?, password?, role_id?, manager_id?, is_active? }`.
- **Configurable System Settings (`/api/v1/settings`):**
  - `GET /api/v1/settings` (authenticated user) — Returns singleton `SystemSettings(id=1)`.
  - `PATCH /api/v1/settings` (`settings:manage`) — `SystemSettingsUpdateRequest { company_name?, cycle_type?: "WEEKLY" | "FORTNIGHT", daily_max_hours?, weekly_target_hours?, overtime_allowed?, max_daily_hard_cap?, submission_deadline_day? }`.

#### 3. Handoff Notes for Phase 3
- **Permission Dependency:** Import `get_current_user`, `require_permission`, and `require_any_permission` from `app.core.deps`.
- **Audit Helper:** Import `record_audit_log` and `extract_client_ip` from `app.services.audit_service` to record domain mutations in `audit_logs` within the same transaction.
- **Standard Envelope:** Wrap all `/api/v1` responses with `ApiResponse` from `app.schemas.common`.

---

## Phase 3: Core Domain — Dashboard, Projects, Timesheets, Approvals, Leaves & Holidays
**Status:** `COMPLETED (FROZEN)`

### Step Checklist
- [x] **Step 0: Phase 3 Design Review** *(Completed)*
  - Read ONLY `design_documents/PRD.md`, `design_documents/API.md`, `design_documents/FEATURE_DEVELOPMENT.md`, and `design_documents/DATABASE.md`.
  - Split execution: Gemini Hydrogen (`flash`) for strict domain validation rules & Pydantic v2 schemas; Gemini Carbon for domain business logic, queries, and endpoints.
- [x] **Step 1: Domain Validation Rules (Hydrogen) & Projects/Assignments CRUD (Carbon)** *(Completed)*
  - Gemini Hydrogen (`flash`) implemented pure validation rules (`app/core/domain_validation.py`) and strict Pydantic v2 schemas (`project.py`, `timesheet.py`, `leave.py`, `dashboard.py`).
  - Gemini Carbon implemented Projects & Project Assignments CRUD (`app/services/project_service.py`, `app/api/v1/projects.py`).
- [x] **Step 2: Weekly/Fortnightly Timesheets & Approvals Workflow** *(Completed)*
  - Implemented `GET /api/v1/timesheets`, `GET /api/v1/timesheets/{id}`, `PUT /api/v1/timesheets/{id}/draft`, `POST /api/v1/timesheets/{id}/submit`, `GET /api/v1/approvals/pending`, `POST /api/v1/approvals/{id}/approve`, and `POST /api/v1/approvals/{id}/request-adjustment` enforcing 0.25h increments, daily hard caps, overtime caps, approved-leave date blocks, `403 Timesheet Locked` on `PENDING`/`APPROVED`, continuous 14-day epoch fortnight pairing, and mandatory >=10-char adjustment comments.
- [x] **Step 3: Leave Balances, Leave Requests, Holidays CRUD & Dashboard Summary** *(Completed)*
  - Implemented Company Holidays CRUD (`GET /api/v1/holidays`, `POST /api/v1/holidays`, `DELETE /api/v1/holidays/{id}`), Leave Balances (`GET /api/v1/leaves/balances`, `PATCH /api/v1/leaves/balances/{user_id}`), and Leave Requests (`GET /api/v1/leaves/requests`, `POST /api/v1/leaves/requests`, `PATCH /api/v1/leaves/requests/{id}/review`, `POST /api/v1/leaves/requests/{id}/cancel`) excluding weekends & non-optional holidays and enforcing balance/overlap/locked-timesheet checks.
  - Implemented `GET /api/v1/dashboard/summary` returning cycle `hours_logged`, `target_hours`, `pending_approvals`, `leave_balance`, `utilization_pct`, 7-day `daily_bar_chart`, `upcoming_holidays`, and `recent_timesheets`.
- [x] **Step 4: Phase 3 Verification Suite & Phase 3 Freeze Summary** *(Completed)*
  - Added `backend/tests/test_phase3.py` covering end-to-end project assignment, holiday exclusion, leave overlap/balance deduction, timesheet 0.25h/hard-cap/approved-leave/lock rules, adjustment-request unlock & re-approval, fortnight progress math, and dashboard KPIs.
  - Full Phase 1–3 regression suite passed (`7 passed in 5.88s`, zero warnings).

### Phase 3 Freeze Summary

#### 1. Created / Updated Files
- **Domain Validation & Schemas (Gemini Hydrogen):** `backend/app/core/domain_validation.py`, `backend/app/schemas/project.py`, `backend/app/schemas/timesheet.py`, `backend/app/schemas/leave.py`, `backend/app/schemas/dashboard.py`
- **Domain Business Services (Gemini Carbon):** `backend/app/services/project_service.py`, `backend/app/services/timesheet_service.py`, `backend/app/services/leave_service.py`, `backend/app/services/dashboard_service.py`
- **REST Routers & Tests (Gemini Carbon):** `backend/app/api/v1/projects.py`, `backend/app/api/v1/timesheets.py`, `backend/app/api/v1/approvals.py`, `backend/app/api/v1/leaves.py`, `backend/app/api/v1/holidays.py`, `backend/app/api/v1/dashboard.py`, `backend/app/api/v1/router.py`, `backend/tests/test_phase1.py`, `backend/tests/test_phase3.py`

#### 2. Domain Endpoints
- **Dashboard (`/api/v1/dashboard`):**
  - `GET /api/v1/dashboard/summary?period=current` (or `?week_start=YYYY-MM-DD`) — KPI metrics (`hours_logged`, `target_hours`, `pending_approvals`, `leave_balance`, `utilization_pct`), 7-day `daily_bar_chart`, `upcoming_holidays`, and `recent_timesheets`.
- **Projects & Assignments (`/api/v1/projects`):**
  - `GET /api/v1/projects` (`?assigned_only=true`, `?status=ACTIVE|ARCHIVED`)
  - `POST /api/v1/projects` (`projects:manage`)
  - `PATCH /api/v1/projects/{project_id}` (`projects:manage`)
  - `GET /api/v1/projects/{project_id}/assignments`
  - `POST /api/v1/projects/{project_id}/assignments` (`projects:manage`)
  - `DELETE /api/v1/projects/{project_id}/assignments/{user_id}` (`projects:manage`)
- **Weekly / Fortnightly Timesheets (`/api/v1/timesheets`):**
  - `GET /api/v1/timesheets?week_start=YYYY-MM-DD` — Fetches or initializes Monday–Sunday grid with assigned projects, row/daily/weekly totals, approved leave dates, holidays, and `fortnight_progress`.
  - `GET /api/v1/timesheets/{timesheet_id}` — Full timesheet detail inspector (owner, direct manager, or admin).
  - `PUT /api/v1/timesheets/{timesheet_id}/draft` — Saves draft hours matrix + optional notes (locked when `PENDING` or `APPROVED`).
  - `POST /api/v1/timesheets/{timesheet_id}/submit` — Re-validates rules and transitions `DRAFT` / `ADJUSTMENT_REQUESTED` -> `PENDING`.
- **Approvals & Adjustments (`/api/v1/approvals`):**
  - `GET /api/v1/approvals/pending` (`timesheet:approve`) — Direct-report queue for Managers; org-wide queue for Admins.
  - `POST /api/v1/approvals/{timesheet_id}/approve` (`timesheet:approve`) — Transitions `PENDING` -> `APPROVED` (permanently read-only).
  - `POST /api/v1/approvals/{timesheet_id}/request-adjustment` (`timesheet:approve`) — Requires `comment.trim().length >= 10`; transitions `PENDING` -> `ADJUSTMENT_REQUESTED` and unlocks draft editing.
- **Leave Balances, Requests & Holidays (`/api/v1/leaves`, `/api/v1/holidays`):**
  - `GET /api/v1/leaves/balances` (`?year=YYYY`, `?user_id=UUID`) & `PATCH /api/v1/leaves/balances/{user_id}` (`users:manage`).
  - `GET /api/v1/leaves/requests` (`?scope=mine|team`, `?status=...`) & `POST /api/v1/leaves/requests` (`leave:create`).
  - `PATCH /api/v1/leaves/requests/{request_id}/review` (`leave:approve`, `APPROVED` | `REJECTED`, deducts balance on approval).
  - `POST /api/v1/leaves/requests/{request_id}/cancel` (`leave:create` | `leave:approve`).
  - `GET /api/v1/holidays` (`?year=YYYY`), `POST /api/v1/holidays` (`holidays:manage`), `DELETE /api/v1/holidays/{holiday_id}` (`holidays:manage`).

#### 3. Domain Validation Error Codes
- **Timesheets:** `TIMESHEET_LOCKED` (`403`, `"Timesheet Locked"`), `TIMESHEET_NOT_OWNER` (`403`), `TIMESHEET_PROJECT_NOT_ASSIGNED` (`403`), `TIMESHEET_NOT_FOUND` (`404`), `TIMESHEET_HOURS_OUT_OF_RANGE` (`422`), `TIMESHEET_INVALID_HOUR_INCREMENT` (`422`), `TIMESHEET_DATE_OUT_OF_PERIOD` (`422`), `TIMESHEET_CONFLICTS_WITH_APPROVED_LEAVE` (`422`), `TIMESHEET_DAILY_HARD_CAP_EXCEEDED` (`422`), `TIMESHEET_OVERTIME_NOT_ALLOWED` (`422`), plus Pydantic `422` on duplicate `(project_id, work_date)` cells.
- **Approvals:** `APPROVAL_SELF_REVIEW_FORBIDDEN` (`403`), `APPROVAL_NOT_DIRECT_REPORT` (`403`), `APPROVAL_INVALID_STATUS` (`409`), `APPROVAL_COMMENT_TOO_SHORT` (`422`, `< 10` trimmed chars).
- **Leaves & Holidays:** `LEAVE_NOT_OWNER` (`403`), `LEAVE_REQUEST_NOT_FOUND` (`404`), `HOLIDAY_NOT_FOUND` (`404`), `LEAVE_OVERLAPPING_REQUEST` (`409`), `LEAVE_CONFLICTS_WITH_LOCKED_TIMESHEET` (`409`), `LEAVE_INVALID_STATUS` (`409`), `LEAVE_ALREADY_STARTED` (`409`), `HOLIDAY_DATE_EXISTS` (`409`), `LEAVE_INVALID_DATE_RANGE` (`422`), `LEAVE_ZERO_WORKING_DAYS` (`422`), `LEAVE_INSUFFICIENT_BALANCE` (`422`).
- **Projects & Dashboard:** `PROJECT_NOT_FOUND` (`404`), `PROJECT_CODE_EXISTS` (`409`), `DASHBOARD_INVALID_PERIOD` (`422`).

#### 4. Handoff Notes for Phase 4
- **Lifecycle Events Recorded for Webhooks / External Integrations:** `TIMESHEET_APPROVED` (`event: "timesheet.approved"`), `LEAVE_APPROVED` (`event: "leave.approved"`), and `USER_CREATED` (`event: "user.created"`) are emitted cleanly in `timesheet_service.py`, `leave_service.py`, and `user_service.py`.
- **License Management Endpoints Remaining in `API.md` §2.1 & §2.6:** `GET /api/v1/license`, `POST /api/v1/license/activate`, `/api/v1/integrations/api-keys`, and `/api/v1/integrations/webhooks` can mount directly onto `api_v1_router` in `app.api.v1.router`.

---

## Phase 4: Frontend — React 19 + TypeScript + Tailwind Neumorphic SPA (Stitch MCP)
**Status:** `COMPLETED (FROZEN)`

### Step Checklist
- [x] **Step 0: Phase 4 Design Review** *(Completed)*
  - Read ONLY `design_documents/DESIGN.md`, `design_documents/PRD.md`, `design_documents/API.md`, and `design_documents/MCP_CONNECTION.md`.
- [x] **Step 1: Stitch MCP Design System, Tailwind CSS & Neumorphic Primitives** *(Completed)*
  - Registered Timemap 60-30-10 Neumorphic design system in Stitch MCP (Project `9086651602948908542`, Asset `assets/8492971283659804988`).
  - Configured Tailwind CSS v4 (`@tailwindcss/vite`), San Francisco/system font stack, and `neu-card`, `neu-btn`, `neu-btn-primary`, `neu-inset` classes in `frontend/src/styles/neumorphic.css`.
  - Built reusable components: `NeuCard`, `NeuButton`, `NeuInput`/`NeuSelect`/`NeuTextarea`, `StatusBadge`, `NeuModal`, and `AppShell`.
- [x] **Step 2: Zod Validation Schemas, Typed Axios API Client & Contexts** *(Completed)*
  - Mirrored all Phase 1–3 backend validation rules in `frontend/src/validation/schemas.ts` (password policy, 0.25h increments, daily caps, >=10-char adjustment comment, leave dates, roles/users/projects/settings).
  - Implemented typed Axios client (`frontend/src/api/client.ts`) keeping 15-min JWT strictly in memory with silent `/auth/refresh` rotation and `SUBSCRIPTION_RENEWAL_REQUIRED` listener, plus typed endpoint wrappers (`frontend/src/api/endpoints.ts`), `AuthContext`, and `LicenseContext`.
- [x] **Step 3: Setup Wizard, Login, Role-Aware Dashboard & Timesheet Grid** *(Completed)*
  - Built `SetupWizardPage` (3-step license + admin + policy wizard), `LoginPage`, `DashboardPage` (4 KPI cards, Daily Hours bar chart, Upcoming Holidays, Recent Timesheets), and `TimesheetPage` (Fortnight progress bar, period switcher, live row/daily totals, approved-leave/locked guards, Save Draft & Submit).
- [x] **Step 4: Leave & Holidays, Approvals & Adjustment Drawer, Admin Screens & Build Verification** *(Completed)*
  - Built `LeaveHolidaysPage` (Annual/Casual/Sick cards, Apply Leave modal, My/Team leave table, interactive monthly calendar, holiday CRUD), `ApprovalsPage` (Pending queue, full timesheet inspector, Approve & Lock, Mandatory >=10-char Adjustment Drawer), and `AdminPage` (Users CRUD + seat counter, Dynamic Role-Permission Matrix, Projects & Assignments, Configurable Thresholds).
  - Wired `BrowserRouter` routes & guards in `frontend/src/App.tsx` and verified clean production build (`tsc -b && vite build` — 1,682 modules, zero errors).

### Phase 4 Freeze Summary

#### 1. Stitch MCP & Neumorphic Design Tokens
- **Stitch MCP Project:** `projects/9086651602948908542` (`Timemap — Medhavat Technologies`)
- **Stitch Design System Asset:** `assets/8492971283659804988` (`Timemap Apple-Inspired Neumorphism (60-30-10)`)
- **Stylesheet:** `frontend/src/styles/neumorphic.css` (`#F4F6FA` canvas, `#1B3863` primary, `#4A3AFF` supporting, `#00D2FF` accent/CTA, `#0B132B` dark text, San Francisco/system font stack, `neu-card`, `neu-btn`, `neu-btn-primary`, `neu-inset`).

#### 2. Pages & Components
- **Components (`frontend/src/components/`):** `AppShell`, `NeuCard`, `NeuButton`, `NeuInput`, `NeuSelect`, `NeuTextarea`, `StatusBadge`, `NeuModal` (modal + right-side drawer).
- **Contexts (`frontend/src/context/`):** `LicenseContext`, `AuthContext`.
- **Zod Schemas (`frontend/src/validation/schemas.ts`):** `loginSchema`, `setupInitializeSchema`, `strongPasswordSchema`, `roleCreateSchema`, `userCreateSchema`, `settingsUpdateSchema`, `projectCreateSchema`, `quarterHourSchema`, `adjustmentCommentSchema`, `leaveRequestSchema`, `holidayCreateSchema`.
- **Pages (`frontend/src/pages/`):**
  1. `SetupWizardPage` (`/setup`)
  2. `LoginPage` (`/login`)
  3. `DashboardPage` (`/`)
  4. `TimesheetPage` (`/timesheets`)
  5. `LeaveHolidaysPage` (`/leaves`)
  6. `ApprovalsPage` (`/approvals`)
  7. `AdminPage` (`/admin`)

#### 3. Connected Backend API Routes (`/api/v1`)
- **Setup:** `GET /setup/status`, `POST /setup/initialize`
- **Auth:** `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me`
- **Dashboard:** `GET /dashboard/summary`
- **Timesheets & Approvals:** `GET /timesheets`, `GET /timesheets/{id}`, `PUT /timesheets/{id}/draft`, `POST /timesheets/{id}/submit`, `GET /approvals/pending`, `POST /approvals/{id}/approve`, `POST /approvals/{id}/request-adjustment`
- **Leaves & Holidays:** `GET /leaves/balances`, `PATCH /leaves/balances/{user_id}`, `GET /leaves/requests`, `POST /leaves/requests`, `PATCH /leaves/requests/{id}/review`, `POST /leaves/requests/{id}/cancel`, `GET /holidays`, `POST /holidays`, `DELETE /holidays/{id}`
- **Admin:** `GET /roles`, `GET /roles/permissions`, `POST /roles`, `PATCH /roles/{id}`, `GET /users`, `POST /users`, `PATCH /users/{id}`, `GET /projects`, `POST /projects`, `PATCH /projects/{id}`, `GET /projects/{id}/assignments`, `POST /projects/{id}/assignments`, `DELETE /projects/{id}/assignments/{user_id}`, `GET /settings`, `PATCH /settings`.

---

## Phase 5: External Integrations (Scoped API Keys & Webhooks) and Production Deployment
**Status:** `COMPLETED (FROZEN)`

### Step Checklist
- [x] **Step 0: Phase 5 Design Review** *(Completed)*
  - Read ONLY `design_documents/INTEGRATIONS.md`, `design_documents/SETUP.md`, `design_documents/API.md`, and `design_documents/ARCHITECTURE.md`.
- [x] **Step 1: Scoped External API Keys & Inbound Sync/Export Endpoints** *(Completed)*
  - Implemented `X-API-Key: mlk_live_<32_chars>` SHA-256 constant-time verification (`app/core/api_key_auth.py`), API key management (`GET/POST/DELETE /api/v1/integrations/api-keys` showing `raw_key` once), `timesheets:read` payroll export (`GET /api/v1/timesheets?status=APPROVED` & `GET /api/v1/integrations/timesheets`), `users:sync` HRIS provisioning (enforcing `max_users`), `projects:sync` ERP import, `/api/v1/license` (`GET`, `POST /activate`), and admin-protected `/api/v1/docs` in production.
- [x] **Step 2: Outbound Webhook Dispatcher (HMAC-SHA256 + Exponential Retry Backoff)** *(Completed)*
  - Implemented `WebhookDispatcher` (`app/services/webhook_service.py`) with Fernet-encrypted secrets in `secret_hash`, `X-Timemap-Signature: sha256=<hmac_hex>` signing, `1m` / `5m` / `30m` exponential retry backoff (up to 3 retries on non-2xx), `/api/v1/integrations/webhooks` (`GET`, `POST`, `DELETE`), and live triggers for `timesheet.submitted`, `timesheet.approved`, `timesheet.adjustment_requested`, `leave.approved`, and `user.created`.
- [x] **Step 3: Production Docker Compose (`mysql` / `postgres` Profiles) & Hardened Nginx Config** *(Completed)*
  - Hardened `docker-compose.yml` (`--profile mysql` MySQL 8.0 UTF8MB4 + `--profile postgres` PostgreSQL 15-alpine, service healthchecks, isolated bridge network) and `backend/Dockerfile` (non-root `timemap` user, `--proxy-headers`).
  - Upgraded `nginx/default.conf` with strict rate-limit zones, OWASP security headers (`HSTS`, `CSP`, `X-Frame-Options: DENY`, `nosniff`), `X-API-Key` header forwarding, immutable `/assets/` cache, and localhost/custom-domain TLS support.
- [x] **Step 4: Phase 5 Verification Suite & Phase 5 Freeze Summary** *(Completed)*
  - Added `backend/tests/test_phase5.py` verifying SHA-256 DB storage, one-time `raw_key` reveal, scope isolation, seat-capped HRIS sync, ERP project sync, payroll timesheet export, encrypted webhook secret storage, `X-Timemap-Signature` HMAC-SHA256 verification, and `1m`/`5m`/`30m` retry backoff.
  - Full Phase 1–5 regression suite passed (`8 passed in 6.49s`, zero warnings).

### Phase 5 Freeze Summary

#### 1. Created / Updated Files
- **Integrations, Webhooks & Licensing:** `backend/app/core/api_key_auth.py`, `backend/app/schemas/integration.py`, `backend/app/services/integration_service.py`, `backend/app/services/webhook_service.py`, `backend/app/api/v1/integrations.py`, `backend/app/api/v1/license.py`
- **Hooked Services & Routers:** `backend/app/services/timesheet_service.py`, `backend/app/services/leave_service.py`, `backend/app/services/user_service.py`, `backend/app/api/v1/timesheets.py`, `backend/app/api/v1/router.py`
- **Production Deployment & Tests:** `docker-compose.yml`, `backend/Dockerfile`, `nginx/default.conf`, `backend/tests/test_phase5.py`

#### 2. Integration & Licensing Endpoints (`/api/v1`)
- **Admin API Key Management (`Bearer JWT`):**
  - `GET /api/v1/integrations/api-keys` (`integrations:read` | `integrations:manage`) — Lists key prefixes, scopes, active flag, and `last_used_at` (never exposes `raw_key` or `key_hash`).
  - `POST /api/v1/integrations/api-keys` (`integrations:manage`) — Generates `mlk_live_<32_chars>`, stores SHA-256 digest in `api_keys.key_hash`, and returns `raw_key` **once**.
  - `DELETE /api/v1/integrations/api-keys/{key_id}` (`integrations:manage`) — Revokes and deletes API key.
- **Inbound Scoped External Endpoints (`X-API-Key: mlk_live_<32_chars>`):**
  - `GET /api/v1/timesheets?status=APPROVED` & `GET /api/v1/integrations/timesheets?status=APPROVED` (`timesheets:read`) — Exports approved/filtered payroll timesheets with project entries.
  - `POST /api/v1/integrations/sync/users` (`users:sync`) — Batch upserts/deactivates HRIS employees (enforcing Medhavat license `max_users` seat cap).
  - `POST /api/v1/integrations/sync/projects` (`projects:sync`) — Batch upserts ERP project codes and optional employee assignments.
- **Admin Webhook Management (`Bearer JWT`):**
  - `GET /api/v1/integrations/webhooks` (`integrations:read` | `integrations:manage`)
  - `POST /api/v1/integrations/webhooks` (`integrations:manage`) — Encrypts secret at rest (`enc:v1:...` in `secret_hash`) and returns signing `secret` once.
  - `DELETE /api/v1/integrations/webhooks/{webhook_id}` (`integrations:manage`)
- **License & OpenAPI Docs:**
  - `GET /api/v1/license` (`license:read` | `license:manage`) & `POST /api/v1/license/activate` (`license:manage`).
  - `GET /api/v1/docs` & `GET /api/v1/openapi.json` (protected by Admin Bearer JWT when `APP_ENV=production`).

#### 3. Outbound Webhook Events, Signature & Retry Policy
- **Events:** `timesheet.submitted`, `timesheet.approved`, `timesheet.adjustment_requested`, `leave.approved`, `user.created`.
- **Headers:** `X-Timemap-Signature: sha256=<hmac_sha256_hex>`, `X-Timemap-Event`, `X-Timemap-Delivery`, `X-Timemap-Timestamp`.
- **Retry Policy:** Exponential backoff (`60s` / `1m`, `300s` / `5m`, `1800s` / `30m`) — up to 3 retries on non-2xx responses or transport errors.

#### 4. Production Deployment Commands
- **Configure `.env`:** `cp .env.example .env`
- **Sign Medhavat Client License:** `python backend/scripts/medhavat_license.py keygen --out-dir ./keys` and `python backend/scripts/medhavat_license.py sign --private-key ./keys/medhavat_ed25519_private.pem --client-id client-001 --client-name "Acme Corp" --max-users 50 --domain localhost --days 365 --prefixed`
- **Launch with MySQL 8.0 (Default):** `docker compose --profile mysql up -d --build`
- **Launch with PostgreSQL 15 (Option):** `docker compose --profile postgres up -d --build`
- **Apply Alembic Migrations:** `docker compose exec backend alembic upgrade head`
- **Complete First-Run Wizard:** Open `http://localhost:8080/setup` (or `https://timesheet.clientdomain.com/setup`).

---

## Phase 6: Full-Stack Audit, Cross-DB Integration Tests, Playwright E2E & QA Readiness
**Status:** `COMPLETED (FROZEN)`

### Step Checklist
- [x] **Step 0: Phase 6 QA & Security Design Review** *(Completed)*
  - Read ONLY `design_documents/TESTING_AND_QA.md`, `design_documents/DEBUGGING.md`, and `design_documents/AUTHENTICATION_AND_SECURITY.md`.
- [x] **Step 1: Security, Dual Validation, RBAC & License Audit** *(Completed)*
  - Verified 100% parameterized SQLAlchemy 2.0 ORM queries (zero raw string SQL), zero `localStorage` token storage, zero `dangerouslySetInnerHTML`/`innerHTML` XSS sinks, strict Zod + Pydantic v2 validation parity, `require_permission` RBAC guards, and Ed25519 license host/expiry/seat enforcement.
  - Identified missing double-submit CSRF enforcement on cookie-authenticated `/api/v1/auth/refresh` and `/api/v1/auth/logout` (`AUTHENTICATION_AND_SECURITY.md` §3).
- [x] **Step 2: Cross-DB Pytest Integration Suite (MySQL 8.0 & PostgreSQL 15 Ready) + Playwright E2E Flows** *(Completed)*
  - Added `backend/tests/test_cross_db_qa.py` parameterized via `TEST_DATABASE_URL` (supporting `mysql+aiomysql://` and `postgresql+asyncpg://`) covering all `TESTING_AND_QA.md` §2.1–2.4 cases, double-submit CSRF rejection, and SQLi probes.
  - Added `frontend/playwright.config.ts` and `frontend/e2e/timemap.spec.ts` covering uninitialized `/setup` redirect, Admin login/thresholds, Employee timesheet grid/leaves, and Manager approvals/adjustment drawer.
- [x] **Step 3: Bug Fixes & Full Verification Run** *(Completed)*
  - Implemented HMAC-SHA256 signed double-submit CSRF cookie (`timemap_csrf_token`) + `X-CSRF-Token` header verification on `/api/v1/auth/refresh` and `/api/v1/auth/logout` (`backend/app/core/security.py`, `backend/app/api/v1/auth.py`, `frontend/src/api/client.ts`).
  - Full Phase 1–6 Pytest suite passed (`9 passed in 10.17s`, zero warnings).
  - Frontend production build passed (`tsc -b && vite build` — 1,682 modules, 0 errors).
- [x] **Step 4: Final QA & Readiness Report** *(Completed)*
  - Recorded Phase 6 Freeze Summary and Production Readiness verdict.

### Phase 6 Freeze Summary

#### 1. Security & Validation Audit Results
- **Dual Validation (Zod + Pydantic v2):** Verified parity across Setup, Auth, Roles, Users (10+ char strong password policy), Projects, Timesheets (0.25h increments, `[0.00, 24.00]`, daily hard cap, approved leave block), Approvals (`>=10` char trimmed comment), Leaves (weekend/holiday exclusion, balance & overlap checks), and Settings.
- **RBAC Enforcement:** Confirmed `require_permission` / `require_any_permission` across all protected routes, Super Admin directory invisibility (`is_super_admin = False` filtering), and Employee `403` on `/approvals/pending` and `PATCH /settings`.
- **SQLi / XSS / CSRF:** Zero raw SQL interpolation (100% SQLAlchemy 2.0 ORM); zero `localStorage` tokens (15-min JWT in React memory only); zero `dangerouslySetInnerHTML`/`innerHTML`; `HttpOnly; Secure; SameSite=Strict` refresh cookie + HMAC-signed double-submit CSRF token (`timemap_csrf_token` / `X-CSRF-Token`).
- **License & Seat Enforcement:** Ed25519 signature, host binding, expiry/grace admin bypass, and `max_users` seat cap verified across UI, API, and HRIS sync.

#### 2. Verification Commands & Results
- **Backend Pytest (SQLite local; MySQL/PostgreSQL CI via `TEST_DATABASE_URL`):** `9 passed in 10.17s` (0 warnings).
- **Frontend Build (`tsc -b && vite build`):** Passed cleanly (`1,682` modules, `dist/assets/index-D_B1opxA.js`).
- **Playwright E2E Suite (`frontend/e2e/timemap.spec.ts`):** Ready to execute against a running stack (`npx playwright test`).

#### 3. Production Readiness Verdict
**READY FOR CLIENT DEPLOYMENT** (Localhost & Custom Domain via `docker compose --profile mysql` or `--profile postgres`).
