# Testing & Quality Assurance Plan: Timemap

## 1. Automated Testing Stack
- **Backend Unit & API Integration Tests:** `pytest` + `pytest-asyncio` + `httpx.AsyncClient` (executed by **Gemini Hydrogen**).
- **Database Compatibility Matrix:** CI pipeline runs the full Pytest suite against **both MySQL 8.0 and PostgreSQL 15** containers to guarantee zero dialect bugs.
- **Frontend End-to-End (E2E) Tests:** `Playwright` covering critical user journeys.

## 2. Mandatory Test Cases Checklist

### 2.1 Licensing & Setup Tests
- [ ] Uninitialized app redirects all routes to `/setup`.
- [ ] Tampered or expired Medhavat subscription key is rejected with `403 Invalid License`.
- [ ] Creating user beyond `license.max_users` is blocked.

### 2.2 Authentication & RBAC Tests
- [ ] Employee cannot access `/api/v1/settings` or `/api/v1/approvals/pending` (`403 Forbidden`).
- [ ] Super Admin (Medhavat Technologies) can update license keys and view system health.
- [ ] 5 failed login attempts trigger temporary rate-limit lockout (`429 Too Many Requests`).

### 2.3 Timesheet & Validation Tests
- [ ] Submitting negative hours (`-2.0`) or `> 24.0` hours returns `422 Unprocessable Entity`.
- [ ] Logging hours exceeding `max_daily_hard_cap` fails validation.
- [ ] Editing an `APPROVED` timesheet returns `403 Forbidden`.
- [ ] Requesting adjustment with an empty comment fails validation; providing `>= 10` characters succeeds and unlocks timesheet.

### 2.4 Integration Tests
- [ ] Valid `X-API-Key` with `timesheets:read` fetches approved hours; missing/revoked key returns `401 Unauthorized`.
- [ ] Approving a timesheet fires an HMAC-signed `timesheet.approved` webhook payload.
