# Project Implementation Plan: Timemap

## Phase 1: Foundation, Database & Licensing Core (Days 1–3)
- **Lead Model:** Gemini Carbon
- **Deliverables:**
  1. Initialize monorepo (`/backend`, `/frontend`, `/nginx`, `/docs`).
  2. Configure SQLAlchemy 2.0 async engine supporting both `mysql+aiomysql` and `postgresql+asyncpg`.
  3. Create Alembic initial migration for all 13 tables in `DATABASE.md`.
  4. Implement Medhavat Technologies **Ed25519 License Key Generator CLI** (internal vendor tool) and **License Verification Middleware** inside Timemap.
  5. Build `/setup` first-run installation wizard API and UI.

## Phase 2: Authentication, RBAC & Admin Configuration (Days 4–6)
- **Lead Models:** Gemini Carbon + Gemini Hydrogen
- **Deliverables:**
  1. Argon2id password hashing, JWT Access/Refresh token rotation, and account lockout protection.
  2. Seed default roles (`Super Admin`, `Client Admin`, `Manager`, `Employee`) and dynamic Role-Permission editor.
  3. Build User Directory CRUD enforcing license seat limits (`max_users`).
  4. Build Configurable Thresholds module (`system_settings` API + UI).

## Phase 3: Neumorphic UI System & Core Modules (Days 7–11)
- **Lead Model:** Gemini Neon (with Stitch MCP)
- **Deliverables:**
  1. Implement Tailwind theme tokens (`#1B3863`, `#4A3AFF`, `#00D2FF`, `#F4F6FA`, `#0B132B`) and CSS Neumorphic utilities (`neu-card`, `neu-btn`, `neu-inset`).
  2. Build **Dashboard** (4 KPI cards, Weekly Hours bar chart, Upcoming Holidays, Recent Timesheets).
  3. Build **Weekly/Fortnightly Timesheet Grid** (live row/column auto-summation, draft save, submit lock).
  4. Build **Leave & Holidays** (balance cards, apply leave modal, interactive monthly calendar).

## Phase 4: Approvals, Adjustment Workflow & Integrations (Days 12–14)
- **Lead Models:** Gemini Neon + Gemini Carbon
- **Deliverables:**
  1. Build **Approvals & Adjustments** screen with `Approve` lock and `Adjustment Request` (mandatory comment validation).
  2. Build **External Integrations** module (API Key generation with SHA-256 hashing + Outbound Webhook dispatcher with HMAC signatures).

## Phase 5: Security Hardening, QA & Deployment Packaging (Days 15–17)
- **Lead Model:** Gemini Hydrogen
- **Deliverables:**
  1. Full Pytest backend test suite + Playwright end-to-end UI tests.
  2. Security audit (OWASP headers, rate limiting, SQLi/XSS fuzzing).
  3. Finalize `docker-compose.yml` (MySQL & PostgreSQL profiles) and client installation guide.
