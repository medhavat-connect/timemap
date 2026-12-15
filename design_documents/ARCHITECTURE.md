# System Architecture: Timemap

## 1. High-Level Architecture Overview
Timemap follows a decoupled **3-Tier API-First Architecture** packaged via Docker Compose (and native scripts) so Medhavat Technologies can deploy isolated instances on a client's `localhost` server or cloud domain (`timesheet.clientdomain.com`).

```text
+-------------------------------------------------------------------+
|                        CLIENT BROWSER / EXTERNAL APPS             |
|   [ React 19 + TypeScript SPA ]     [ External ERP / Payroll ]    |
+-----------------|-------------------------------|-----------------+
                  | HTTPS / REST JSON             | REST + API Key / Webhooks
                  v                               v
+-------------------------------------------------------------------+
|                  NGINX REVERSE PROXY & SSL TERMINATION            |
|        (Rate Limiting, Security Headers, Static Asset Cache)      |
+---------------------------------|---------------------------------+
                                  |
                                  v
+-------------------------------------------------------------------+
|                 PYTHON BACKEND (FastAPI + Pydantic v2)            |
|  +-------------------+  +-------------------+  +---------------+  |
|  | Auth & RBAC Guard |  | License Validator |  | Webhook Queue |  |
|  +-------------------+  +-------------------+  +---------------+  |
|  |                 SQLAlchemy 2.0 Async ORM Layer              |  |
+---------------------------------|---------------------------------+
                                  |
                 +----------------+----------------+
                 v                                 v
    +-------------------------+       +-------------------------+
    |   MySQL 8.0+ (Default)  |  OR   | PostgreSQL 15+ (Option) |
    +-------------------------+       +-------------------------+
```

## 2. Database Abstraction Layer (MySQL + PostgreSQL Portability)
- **ORM:** SQLAlchemy 2.0 + Alembic migrations.
- **Driver Switching via `.env`:**
  - MySQL: `DATABASE_URL=mysql+aiomysql://user:pass@host:3306/timemap_db`
  - PostgreSQL: `DATABASE_URL=postgresql+asyncpg://user:pass@host:5432/timemap_db`
- **Cross-DB Compatibility Rules:**
  - Use `CHAR(36)` / SQLAlchemy `Uuid(as_uuid=True)` for primary keys (works natively on both MySQL and PostgreSQL).
  - Use `JSON` column type (supported in MySQL 8.0+ and PostgreSQL 15+).
  - Avoid database-specific raw SQL; strictly use SQLAlchemy expressions.

## 3. Subscription Licensing Architecture (Medhavat Technologies)
- **Offline + Online Hybrid Verification:**
  - Medhavat Technologies generates an **Ed25519 cryptographically signed license key** containing: `client_id`, `client_name`, `max_users`, `issued_at`, `expires_at`, `allowed_domain_or_localhost`, and `features`.
  - Timemap verifies the signature locally using Medhavat's embedded **Ed25519 Public Key** (so localhost/air-gapped clients work without constant internet), with optional periodic heartbeat checks when online.
  - **Grace Period & Enforcement:** If expired or user count exceeds `max_users`, non-admin users see a clean "Subscription Renewal Required" notice while Super Admin/Admin retain access to enter a renewed key.

## 4. Folder Structure
```text
timemap/
├── backend/
│   ├── alembic/                  # Database schema migrations
│   ├── app/
│   │   ├── api/v1/               # Versioned REST endpoints
│   │   ├── core/                 # Config, Security, JWT, License Validator
│   │   ├── db/                   # Session factory (MySQL/Postgres agnostic)
│   │   ├── models/               # SQLAlchemy ORM models
│   │   ├── schemas/              # Pydantic v2 strict validation schemas
│   │   ├── services/             # Business logic (Timesheet, Leave, Webhooks)
│   │   └── main.py               # FastAPI entrypoint
│   ├── tests/                    # Pytest unit & integration suites
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── api/                  # Typed Axios client + interceptors
│   │   ├── components/           # Neumorphic UI primitives (Card, Button, Input)
│   │   ├── context/              # AuthContext, LicenseContext, ThemeContext
│   │   ├── pages/                # Dashboard, Timesheet, Leave, Approvals, Admin
│   │   └── validation/           # Zod schemas mirroring backend rules
│   └── package.json
├── docs/                         # All 15 project blueprint documents
├── nginx/                        # Reverse proxy & security headers config
├── docker-compose.yml            # One-command deployment
└── .env.example                  # Environment configuration template
```
