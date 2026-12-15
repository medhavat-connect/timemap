# Product Requirements Document (PRD): Timemap Timesheet System

## 1. Product Overview
- **Product Name:** Timemap
- **Developer / IP Owner:** Medhavat Technologies
- **Product Type:** Self-Hosted, Single-Tenant-Per-Client Installable Timesheet & Workforce Management Web Application
- **Deployment Targets:** Localhost (on-premise intranet) and Custom Client Domains (Cloud/VPS)
- **Architecture Style:** API-First (RESTful JSON API + Webhooks) with React SPA Frontend

## 2. Core Business Objectives
1. **Per-Client Standalone Installation:** Each client receives an isolated, self-contained installation of Timemap connected to their own MySQL or PostgreSQL database.
2. **Subscription License Enforcement:** Every installation requires a cryptographically signed Subscription Key issued by Medhavat Technologies to activate and maintain access.
3. **Zero-Compromise Security & Validation:** Strict input validation, RBAC (Role-Based Access Control), JWT authentication, SQL injection protection, and audit logging across all endpoints.
4. **High Configurability:** Client Admins can configure working hours, fortnight/weekly cycles, overtime thresholds, leave types, and holidays without code changes.
5. **External Integration Ready:** Open API keys, OAuth2 client credentials, and outbound webhooks allow seamless integration with ERP, Payroll, and HRMS tools.

## 3. User Roles & Hierarchy (RBAC)
1. **Super Admin (Medhavat Technologies):**
   - Platform creator & vendor authority.
   - Manages subscription license status, system diagnostics, global feature flags, and database health.
   - Hidden from regular client employee directories.
2. **Client Admin (Organization Administrator):**
   - Full control over the client's instance.
   - Creates custom roles & permissions, manages users, sets configurable thresholds (daily/weekly max hours, overtime rules, submission deadlines), manages holidays, and generates external API keys.
3. **Manager / Approver (Configurable Role):**
   - Reviews submitted timesheets and leave requests for assigned team members.
   - Approves, rejects, or sends timesheets back with mandatory adjustment comments.
4. **Employee / Standard User (Configurable Role):**
   - Logs daily/weekly/fortnightly hours against assigned Projects/Codes.
   - Applies for leave (Annual, Casual, Sick) and views personal utilization metrics.

## 4. Functional Modules (Based on Reference UI)
### 4.1 Installation & License Activation Wizard
- First-run setup screen (`/setup`) checks `.env` and database connectivity.
- Prompts for **Medhavat Subscription Key** (`MLK-XXXX-XXXX-XXXX-XXXX`), validates signature/expiry, and creates the initial Super Admin and Client Admin accounts.

### 4.2 Executive & Employee Dashboard
- **KPI Cards:** Hours Logged (e.g., `37.50 / 40h`), Pending Approvals count, Leave Balance (`14 days`), Utilization Percentage (`93.8%`).
- **Analytics Chart:** Bar chart comparing Daily Logged Hours vs. Target Hours.
- **Upcoming Holidays Widget:** Displays next scheduled company holidays with quick link to full calendar.
- **Recent Timesheets Table:** Quick view of Fortnight/Week ID, Date Range, Total Hours, Status badge (`Pending`, `Approved`, `Rejected`, `Adjustment Requested`), and timestamp.

### 4.3 Weekly / Fortnightly Timesheet Grid
- **Progress Header:** Visual progress bar (e.g., `40 / 80 Hours (50%)`) with period switcher (`< Apr 21 – Apr 27, 2025 >`).
- **Interactive Time Matrix:** Rows = Assigned Projects/Activity Codes (e.g., Project Atlas, L&D, Bench); Columns = Days of week (`Mon`–`Sun`) + Row Total; Footer = Daily Totals + Grand Weekly Total.
- **Notes & Actions:** Optional notes field, `Save Draft` button, and `Submit for Approval` button (locks editing once submitted).

### 4.4 Leave & Holidays Management
- **Leave Balance Cards:** Distinct cards for Annual, Casual, and Sick leave balances + `Apply Leave` CTA button.
- **Leave Requests Table:** Date range (`From`, `To`), Leave Type, Status badge, and `View`/`Cancel` actions.
- **Interactive Monthly Calendar:** Highlights company holidays and approved/pending employee leaves.

### 4.5 Approvals, Adjustments & Admin Thresholds
- **Pending Submissions Queue:** Lists employee submissions awaiting review.
- **Timesheet Detail Inspector:** Shows Employee name, Fortnight ID, Week range, Total Hours, and `View Full Timesheet` modal/link.
- **Approval & Adjustment Workflow:** Approve (locks timesheet as read-only) or submit an **Adjustment Request** requiring a **Mandatory Comment** before `Send for Re-approval`.
- **Configurable Thresholds Panel (Admin):** Configure Daily Hours cap, Weekly Hours target, Overtime multiplier/cap, and Submission Deadline rules.

### 4.6 Projects, Users, Roles & Integrations
- CRUD management for Projects/Client Codes, User Directory, Dynamic Role-Permission Matrix, and API/Webhook Integrations.

## 5. Non-Functional Requirements
- **Security:** OWASP Top 10 compliance, Argon2id password hashing, HTTP-only Secure cookies + short-lived JWTs, rate limiting, CSRF protection, and immutable audit trails.
- **Validation:** Dual-layer validation (Frontend Zod schemas + Backend Pydantic strict schemas).
- **Performance:** API response time `< 200ms` for standard queries; supports 500+ concurrent users per client instance.
