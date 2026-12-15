# Setup & Client Deployment Guide: Timemap

This guide explains how Medhavat Technologies installs Timemap for each client on either **Localhost** or a **Production Domain**.

## 1. Prerequisites
- Docker Engine 24+ & Docker Compose v2+ (Recommended)
- *Or for Manual Install:* Python 3.11+, Node.js 20+, and MySQL 8.0+ (or PostgreSQL 15+).

## 2. Environment Configuration (`.env`)
Copy `.env.example` to `.env` and configure per client:

```env
# Application
APP_NAME=Timemap
APP_ENV=production
APP_URL=http://localhost:8080          # Change to https://timesheet.clientdomain.com for domain install
ALLOWED_ORIGINS=http://localhost:8080

# Security Secrets (Generate unique 64-char random strings per client!)
JWT_SECRET_KEY=REPLACE_WITH_64_CHAR_RANDOM_HEX
CSRF_SECRET_KEY=REPLACE_WITH_64_CHAR_RANDOM_HEX

# Medhavat Technologies Public Key (Verifies Subscription Keys)
MEDHAVAT_LICENSE_PUBLIC_KEY="-----BEGIN PUBLIC KEY-----\n...\n-----END PUBLIC KEY-----"

# Database Option A: MySQL (Default)
DATABASE_URL=mysql+aiomysql://timemap_user:StrongPass123!@db_mysql:3306/timemap

# Database Option B: PostgreSQL (Uncomment to use PostgreSQL instead)
# DATABASE_URL=postgresql+asyncpg://timemap_user:StrongPass123!@db_postgres:5432/timemap
```

## 3. Deploying on Localhost (On-Premise Client Server)
1. Place the `timemap` package on the client's local server.
2. Start services using MySQL:
   ```bash
   docker compose --profile mysql up -d --build
   ```
   *(Or for PostgreSQL: `docker compose --profile postgres up -d --build`)*
3. Run database migrations:
   ```bash
   docker compose exec backend alembic upgrade head
   ```
4. Navigate to `http://localhost:8080/setup` and enter the client's **Medhavat Subscription Key**.

## 4. Deploying on a Custom Domain (Cloud / VPS)
1. Point client DNS `A` record (`timesheet.clientdomain.com`) to the server IP.
2. Update `APP_URL=https://timesheet.clientdomain.com` in `.env`.
3. Provision free TLS certificates via Certbot/Let's Encrypt and enable SSL in `nginx/default.conf`.
4. Launch containers and complete the `/setup` wizard via `https://timesheet.clientdomain.com/setup`.
