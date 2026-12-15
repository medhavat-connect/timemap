# AGENTS.md — Antigravity IDE Execution Guide for Timemap

## 1. Project Context for AI Agents
- **Project:** Timemap (Self-hosted, license-activated Timesheet Web Application by Medhavat Technologies).
- **Stack:** React + TypeScript + Tailwind CSS (Frontend) | Python FastAPI + SQLAlchemy 2.0 + Pydantic v2 (Backend) | MySQL 8.0 & PostgreSQL 15 (Database).
- **Design System:** Apple-inspired Neumorphism (`#F4F6FA` canvas, `#1B3863` Deep Navy, `#4A3AFF` Indigo, `#00D2FF` Electric Cyan, `#0B132B` Midnight Black; 60-30-10 rule).
- **UI MCP Tool:** **Stitch MCP** is connected. Always query Stitch MCP before generating or modifying UI screens so components align with approved visual layouts.

## 2. Model Assignment Strategy (Antigravity IDE)
Delegate tasks across your three configured Gemini models based on task complexity:

1. **Gemini Carbon (Architect & Security Lead):**
   - *Use for:* System architecture, database migrations (MySQL + PostgreSQL compatibility), Ed25519 subscription license verification, JWT/RBAC security middleware, and complex approval state machines.
2. **Gemini Neon (Rapid Feature & UI Builder):**
   - *Use for:* React Neumorphic components, Stitch MCP UI synthesis, Tailwind theme tokens, interactive timesheet grid state, charts, and REST API CRUD endpoints.
3. **Gemini Hydrogen (QA, Validation & Edge-Case Auditor):**
   - *Use for:* Writing Pydantic v2 & Zod validation schemas, generating Pytest & Playwright test suites, checking SQL injection/XSS vulnerabilities, and debugging runtime errors.

## 3. Mandatory Coding & Security Rules for All Agents
1. **Never Hardcode Secrets or DB Engines:** Read all credentials and `DATABASE_URL` strictly from `.env`. Never use MySQL-only or Postgres-only SQL syntax.
2. **Dual Validation Mandatory:** Every form field must have a matching Zod schema on the frontend AND a strict Pydantic v2 validator on the backend.
3. **Strict RBAC Enforcement:** Every backend endpoint (except `/health`, `/setup/*`, `/auth/login`) must explicitly declare `Depends(require_permission("..."))`.
4. **Neumorphic Fidelity:** Follow `DESIGN.md` shadow tokens (`neu-card`, `neu-btn`, `neu-inset`) and maintain the 60-30-10 color balance. Do not introduce unapproved colors.
5. **Audit Everything:** Any mutation to `timesheets`, `roles`, `settings`, `license`, or `api_keys` must write an entry to `audit_logs`.
