# API Specification: Timemap (`/api/v1`)

## 1. Conventions & Standards
- **Base URL:** `/api/v1`
- **Content-Type:** `application/json`
- **Authentication:**
  - **Web App Users:** `Authorization: Bearer <access_token>` (15-min TTL) + `HttpOnly` Refresh Cookie.
  - **External Apps:** `X-API-Key: mlk_live_xxxxxxxxxxxx` with scoped permissions.
- **Standard Envelope:**
  ```json
  {
    "success": true,
    "data": { ... },
    "meta": { "page": 1, "per_page": 20, "total": 45 },
    "error": null
  }
  ```

## 2. Core Endpoints

### 2.1 Setup & Subscription Licensing
- `GET /setup/status` — Returns `{ initialized: boolean, license_status: string }`.
- `POST /setup/initialize` — First-time install: validates license key, creates Super Admin & Client Admin.
- `GET /license` — View active license details (seats used/max, expiry date).
- `POST /license/activate` — Upload/paste new Medhavat Technologies subscription key.

### 2.2 Authentication & RBAC
- `POST /auth/login` — Email/password login -> returns JWT + user profile + permissions list.
- `POST /auth/refresh` — Rotates refresh cookie and issues new access token.
- `POST /auth/logout` — Revokes refresh token in blacklist.
- `GET /roles` | `POST /roles` | `PATCH /roles/{id}` — Create/edit dynamic roles and permission arrays.
- `GET /users` | `POST /users` | `PATCH /users/{id}` — User CRUD (enforces license `max_users` seat cap).

### 2.3 Dashboard & Analytics
- `GET /dashboard/summary?period=current` — Returns KPI metrics (`hours_logged`, `target_hours`, `pending_approvals`, `leave_balance`, `utilization_pct`), daily bar chart series, upcoming holidays, and recent timesheets.

### 2.4 Timesheets
- `GET /timesheets?week_start=YYYY-MM-DD` — Fetches or initializes weekly timesheet grid with assigned projects.
- `PUT /timesheets/{id}/draft` — Validates and saves hours matrix + optional notes.
- `POST /timesheets/{id}/submit` — Validates business rules (e.g., max daily cap, non-negative hours) and transitions status to `PENDING`.
- `GET /approvals/pending` — Lists timesheets awaiting manager/admin review.
- `POST /approvals/{id}/approve` — Locks timesheet as `APPROVED` and triggers `timesheet.approved` webhook.
- `POST /approvals/{id}/request-adjustment` — Requires `{ "comment": "..." }` (min 10 chars); sets status to `ADJUSTMENT_REQUESTED` so employee can edit and resubmit.

### 2.5 Leave & Holidays
- `GET /leaves/balances` — Returns Annual, Casual, and Sick leave balances.
- `GET /leaves/requests` | `POST /leaves/requests` — List or submit leave request (validates balance & overlapping dates).
- `PATCH /leaves/requests/{id}/review` — Approve or reject leave request.
- `GET /holidays` | `POST /holidays` | `DELETE /holidays/{id}` — Manage company holiday calendar.

### 2.6 Configuration & External Integrations
- `GET /settings` | `PATCH /settings` — Admin configurable thresholds (Daily Hours, Weekly Hours, Overtime, Submission Deadline, Cycle Type).
- `GET /integrations/api-keys` | `POST /integrations/api-keys` | `DELETE /integrations/api-keys/{id}` — Manage external integration API keys.
- `GET /integrations/webhooks` | `POST /integrations/webhooks` — Register outbound webhooks (`timesheet.approved`, `leave.approved`, `user.created`).
