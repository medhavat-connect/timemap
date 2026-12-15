# Database Schema Specification: Timemap

## 1. Database Compatibility Notes
All tables use `UUID` (`CHAR(36)`) primary keys, UTC `DATETIME` timestamps, foreign key constraints with explicit `ON DELETE` rules, and composite indexes so schemas deploy identically on **MySQL 8.0+** and **PostgreSQL 15+**.

## 2. Core Entity-Relationship Overview
- `system_license` (1) — Stores active Medhavat Technologies subscription key & decoded claims.
- `system_settings` (1) — Stores configurable client rules (daily/weekly hour caps, overtime rules, cycle type).
- `roles` (1) <---> (*) `users` — Dynamic RBAC roles with JSON permission arrays.
- `users` (1) <---> (*) `timesheets` (1) <---> (*) `timesheet_entries` — Weekly/Fortnightly grids linked to `projects`.
- `users` (1) <---> (*) `leave_requests` & `leave_balances` — Leave tracking alongside `holidays`.
- `api_keys` & `webhook_subscriptions` — External application integrations.
- `audit_logs` — Immutable security & compliance trail.

## 3. Table Definitions

### 3.1 `system_license`
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `CHAR(36)` | `PRIMARY KEY` | UUID |
| `license_key` | `TEXT` | `NOT NULL` | Signed JWT/Ed25519 license string |
| `client_name` | `VARCHAR(150)` | `NOT NULL` | Licensed organization name |
| `max_users` | `INT` | `NOT NULL` | Seat limit |
| `bound_host` | `VARCHAR(255)` | `NULL` | Domain or `localhost` |
| `expires_at` | `DATETIME` | `NOT NULL` | UTC expiration timestamp |
| `status` | `VARCHAR(20)` | `NOT NULL` | `ACTIVE`, `GRACE`, `EXPIRED` |
| `activated_at` | `DATETIME` | `NOT NULL` | Activation timestamp |

### 3.2 `system_settings`
| Column | Type | Constraints | Description |
| :--- | :--- | :--- | :--- |
| `id` | `INT` | `PRIMARY KEY` | Singleton `1` |
| `company_name` | `VARCHAR(150)` | `NOT NULL` | Display name |
| `cycle_type` | `VARCHAR(20)` | `DEFAULT 'FORTNIGHT'` | `WEEKLY` or `FORTNIGHT` |
| `daily_max_hours` | `DECIMAL(4,2)` | `DEFAULT 8.00` | Standard daily target |
| `weekly_target_hours` | `DECIMAL(5,2)` | `DEFAULT 40.00` | Standard weekly target |
| `overtime_allowed` | `BOOLEAN` | `DEFAULT TRUE` | Allow logging above target |
| `max_daily_hard_cap` | `DECIMAL(4,2)` | `DEFAULT 16.00` | Hard validation cap per day |
| `submission_deadline_day` | `VARCHAR(20)` | `DEFAULT 'FRIDAY'` | Deadline rule |

### 3.3 `roles` & `users`
- **`roles`:** `id (PK)`, `name (VARCHAR 50, UNIQUE)`, `description (VARCHAR 255)`, `permissions (JSON)` (e.g., `["timesheet:create", "timesheet:approve", "users:manage"]`), `is_system_role (BOOLEAN)`.
- **`users`:** `id (PK)`, `employee_code (VARCHAR 30, UNIQUE)`, `full_name (VARCHAR 120)`, `email (VARCHAR 180, UNIQUE, INDEX)`, `password_hash (VARCHAR 255)`, `role_id (FK -> roles.id)`, `manager_id (FK -> users.id, NULL)`, `is_super_admin (BOOLEAN, DEFAULT FALSE)`, `is_active (BOOLEAN, DEFAULT TRUE)`, `created_at (DATETIME)`, `updated_at (DATETIME)`.

### 3.4 `projects` & `project_assignments`
- **`projects`:** `id (PK)`, `code (VARCHAR 20, UNIQUE)`, `name (VARCHAR 120)`, `client_name (VARCHAR 120, NULL)`, `is_billable (BOOLEAN)`, `status (VARCHAR 20)` (`ACTIVE`, `ARCHIVED`).
- **`project_assignments`:** `id (PK)`, `user_id (FK)`, `project_id (FK)`, `UNIQUE(user_id, project_id)`.

### 3.5 `timesheets` & `timesheet_entries`
- **`timesheets`:** `id (PK)`, `user_id (FK)`, `period_code (VARCHAR 20)` (e.g., `F24-2026`), `week_start_date (DATE)`, `week_end_date (DATE)`, `total_hours (DECIMAL 5,2)`, `status (VARCHAR 25)` (`DRAFT`, `PENDING`, `APPROVED`, `ADJUSTMENT_REQUESTED`), `notes (TEXT, NULL)`, `adjustment_comment (TEXT, NULL)`, `submitted_at (DATETIME, NULL)`, `approved_by (FK -> users.id, NULL)`, `approved_at (DATETIME, NULL)`.
  - *Constraint:* `UNIQUE(user_id, week_start_date)` prevents duplicate timesheets for the same week.
- **`timesheet_entries`:** `id (PK)`, `timesheet_id (FK ON DELETE CASCADE)`, `project_id (FK)`, `work_date (DATE)`, `hours (DECIMAL 4,2)` (`CHECK (hours >= 0 AND hours <= 24)`), `task_note (VARCHAR 255, NULL)`.
  - *Constraint:* `UNIQUE(timesheet_id, project_id, work_date)`.

### 3.6 `leave_balances`, `leave_requests` & `holidays`
- **`leave_balances`:** `id (PK)`, `user_id (FK)`, `year (INT)`, `annual_days (DECIMAL 4,1)`, `casual_days (DECIMAL 4,1)`, `sick_days (DECIMAL 4,1)`.
- **`leave_requests`:** `id (PK)`, `user_id (FK)`, `leave_type (VARCHAR 20)` (`ANNUAL`, `CASUAL`, `SICK`), `start_date (DATE)`, `end_date (DATE)`, `total_days (DECIMAL 4,1)`, `reason (TEXT)`, `status (VARCHAR 20)` (`PENDING`, `APPROVED`, `REJECTED`, `CANCELLED`), `reviewed_by (FK, NULL)`.
- **`holidays`:** `id (PK)`, `holiday_date (DATE, UNIQUE)`, `name (VARCHAR 120)`, `is_optional (BOOLEAN)`.

### 3.7 `api_keys`, `webhook_subscriptions` & `audit_logs`
- **`api_keys`:** `id (PK)`, `name (VARCHAR 100)`, `key_prefix (VARCHAR 12)`, `key_hash (VARCHAR 255)`, `scopes (JSON)`, `is_active (BOOLEAN)`, `last_used_at (DATETIME, NULL)`.
- **`webhook_subscriptions`:** `id (PK)`, `event_type (VARCHAR 60)`, `target_url (VARCHAR 500)`, `secret_hash (VARCHAR 255)`, `is_active (BOOLEAN)`.
- **`audit_logs`:** `id (PK)`, `actor_id (CHAR 36, NULL)`, `action (VARCHAR 80)`, `entity_type (VARCHAR 50)`, `entity_id (CHAR 36)`, `ip_address (VARCHAR 45)`, `payload_diff (JSON)`, `created_at (DATETIME, INDEX)`.
