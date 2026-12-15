# Timemap — Enterprise Timesheet & Workforce Management System
**Developed & Licensed by Medhavat Technologies**

Timemap is a self-hosted, API-first timesheet, leave, and utilization management web application designed for single-tenant deployment on client infrastructure (`localhost` or custom domains).

## Key Features
- **Per-Client Standalone Deployment:** Install independently per client on Windows/Linux servers, local networks, or cloud domains.
- **Subscription Key Licensing:** Protected by Medhavat Technologies cryptographic license keys with seat limits and expiration controls.
- **Granular RBAC:** Built-in Super Admin (Medhavat Technologies), Client Admin, Manager, and Employee roles plus custom role creation.
- **Configurable Policies:** Customize weekly/fortnightly cycles, daily/weekly hour targets, overtime rules, and submission deadlines.
- **Apple-Inspired Neumorphic UI:** Clean `#F4F6FA` soft-UI interface designed for clarity and low visual fatigue.
- **Dual Database Support:** Seamless switching between **MySQL 8.0+** and **PostgreSQL 15+**.
- **Open Integration API:** REST API keys and signed webhooks to connect with Payroll, HRIS, and ERP platforms.

## Quick Start (Docker)
1. Clone the repository and copy `.env.example` to `.env`.
2. Set `DATABASE_URL` (MySQL or PostgreSQL) and `JWT_SECRET_KEY`.
3. Run:
   ```bash
   docker compose up -d --build
   ```
4. Open `http://localhost:8080/setup` in your browser and enter your **Medhavat Technologies Subscription Key** to complete installation.
