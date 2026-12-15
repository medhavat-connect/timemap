# Feature Development & Validation Rules: Timemap

## 1. Subscription Key & License Activation
- **Validation Rules:**
  - Key format must match `MLK-[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}` or signed JWT token.
  - Signature verified against Medhavat Technologies' Ed25519 public key.
  - Host check: If license is bound to `clientdomain.com`, reject activation on unauthorized domains (unless bound to `localhost` or wildcard `*`).
  - Seat enforcement: `POST /users` checks `active_user_count < license.max_users` before creating new accounts.

## 2. Weekly / Fortnightly Timesheet Grid
- **Calculation Logic:**
  - Row Total = `SUM(hours[project, day] for day in 1..7)`
  - Daily Total = `SUM(hours[project, day] for project in assigned_projects)`
  - Fortnight Progress = `((Week 1 Total + Week 2 Total) / Fortnight Target) * 100%`
- **Validation Rules:**
  - Hours per cell must be in increments of `0.25` (15 minutes), minimum `0.00`, maximum `24.00`.
  - Sum of hours across all projects on a single calendar day cannot exceed `system_settings.max_daily_hard_cap` (default `16.00`).
  - Cannot log hours on a date marked as an `APPROVED` full-day leave.
  - Once status is `PENDING` or `APPROVED`, all `PUT /draft` requests return `403 Forbidden (Timesheet Locked)`.

## 3. Approvals & Mandatory Adjustment Workflow
- **Approve Action:** Sets `status = APPROVED`, records `approved_by` and `approved_at`, makes timesheet permanently read-only.
- **Adjustment Request Action:**
  - Frontend & Backend reject empty comments (`comment.trim().length >= 10` required).
  - Sets `status = ADJUSTMENT_REQUESTED`, notifies employee, and unlocks the grid so the employee can correct hours and re-submit.

## 4. Leave Management & Balance Deduction
- **Validation Rules:**
  - `end_date >= start_date`.
  - Automatically excludes weekends and company `holidays` when calculating `total_days`.
  - Blocks submission if `total_days > user_leave_balance[leave_type]` or if dates overlap an existing `PENDING`/`APPROVED` leave.
