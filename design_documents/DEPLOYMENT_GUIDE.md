# Deployment Guide: Timemap

This guide provides complete, step-by-step instructions for deploying **Timemap** (by Medhavat Technologies) in two separate scenarios:
1. **[Part A: Deploying on Localhost](#part-a-deploying-on-localhost)** (On-premise / local machine / internal evaluation)
2. **[Part B: Deploying on a Custom Domain](#part-b-deploying-on-a-custom-domain-production-vps--cloud)** (Production cloud / VPS with HTTPS)

---

## Architecture Overview

Timemap is packaged as a multi-service Docker Compose stack (`docker-compose.yml`) connected over an isolated internal bridge network (`timemap_internal`):

| Service | Image / Build | Internal Port | Purpose |
| :--- | :--- | :--- | :--- |
| `nginx` | `nginx:1.27-alpine` | `80` (mapped to `${HOST_PORT:-8080}`), optional `443` | Reverse proxy, rate limiting, security headers, static caching |
| `frontend` | `node:20-alpine` -> `nginx:1.27-alpine` | `80` | React 19 + TypeScript + Vite SPA |
| `backend` | `python:3.12-slim` (non-root `timemap` user) | `8000` | FastAPI + Uvicorn REST API (`/api/v1`) & Ed25519 license verification |
| `db_mysql` | `mysql:8.0` (`--profile mysql`) | `3306` | Default relational database (`utf8mb4`, UTC) |
| `db_postgres` | `postgres:15-alpine` (`--profile postgres`) | `5432` | Alternative relational database (UTC) |

> **Important Security Note on Cookies:** Timemap sets `timemap_refresh_token` (`HttpOnly; Secure; SameSite=Strict`) and `timemap_csrf_token` (`Secure; SameSite=Strict`). Modern browsers allow `Secure` cookies on `http://localhost`, **but require `https://` on any custom domain**. Never serve Timemap over plain `http://` on a custom domain in production.

---

## Prerequisites

### For Docker Deployment (Recommended for Both Localhost & Domain)
- **Docker Engine** 24+ and **Docker Compose** v2+ (`docker compose version`)
- **Git** or the Timemap project archive extracted on the target host

### For Manual Localhost Deployment (Without Docker)
- **Python** 3.12+ (3.11+ supported)
- **Node.js** 20+ and **npm**
- **MySQL 8.0+** or **PostgreSQL 15+** running locally

---

## Part A: Deploying on Localhost

You can deploy Timemap on `localhost` using **Docker Compose** (recommended) or **natively without Docker**.

### Option A1: Localhost with Docker Compose (Recommended)

#### Step 1: Navigate to the Project Root
```bash
cd /path/to/Timemap
```

#### Step 2: Create the `.env` File
Copy the template file:
```bash
cp .env.example .env
```
*(On Windows PowerShell: `Copy-Item .env.example .env`)*

#### Step 3: Generate Unique Security Secrets
Generate two 64-character random hex strings for `JWT_SECRET_KEY` and `CSRF_SECRET_KEY`:
```bash
openssl rand -hex 32
openssl rand -hex 32
```
*(On Windows PowerShell without OpenSSL:*
```powershell
-join ((1..32) | ForEach-Object { "{0:x2}" -f (Get-Random -Maximum 256) })
```
*Run twice to get two distinct keys.)*

#### Step 4: Configure `.env` for Localhost
Open `.env` and verify/update the values:
```env
# Application
APP_NAME=Timemap
APP_ENV=production
APP_URL=http://localhost:8080
ALLOWED_ORIGINS=http://localhost:8080

# Security Secrets (Paste your generated 64-char hex strings)
JWT_SECRET_KEY=<64_CHAR_HEX_KEY_1>
CSRF_SECRET_KEY=<64_CHAR_HEX_KEY_2>

# Medhavat Technologies Public Key (Verifies Subscription Keys)
MEDHAVAT_LICENSE_PUBLIC_KEY="-----BEGIN PUBLIC KEY-----\nMCowBQYDK2VwAyEAr5x2W8qZ6J7mY3pL9kN4vB1cT0fH8gD5sA2eR6uI3wQ=\n-----END PUBLIC KEY-----"

# Licensing Grace Period
LICENSE_GRACE_DAYS=7

# Database Option A: MySQL (Default)
DATABASE_URL=mysql+aiomysql://timemap_user:StrongPass123!@db_mysql:3306/timemap

# Database Option B: PostgreSQL (Uncomment below and comment Option A if using PostgreSQL)
# DATABASE_URL=postgresql+asyncpg://timemap_user:StrongPass123!@db_postgres:5432/timemap
```

> **Optional Custom Localhost Port:** By default, Nginx listens on port `8080`. To use a different port (e.g., `9090`), add `HOST_PORT=9090` to `.env` and update `APP_URL` and `ALLOWED_ORIGINS` to `http://localhost:9090`.

#### Step 5: Build and Start the Containers
Choose **one** database profile:

- **With MySQL (Default):**
  ```bash
  docker compose --profile mysql up -d --build
  ```
- **With PostgreSQL:**
  ```bash
  docker compose --profile postgres up -d --build
  ```

Verify all containers are running and healthy:
```bash
docker compose ps
```

#### Step 6: Run Database Migrations
Apply the Alembic schema migrations inside the running `backend` container:
```bash
docker compose exec backend alembic upgrade head
```

#### Step 7: Verify Backend & Proxy Health
Check the health endpoint through Nginx:
```bash
curl http://localhost:8080/api/v1/health
```
You should receive a `200 OK` JSON response.

#### Step 8: Generate a Localhost License Key (Vendor / Admin Step)
If you need to issue a subscription license key bound to `localhost`, run the Medhavat license CLI from `backend/` (ensure your Ed25519 private key matches `MEDHAVAT_LICENSE_PUBLIC_KEY` in `.env`):
```bash
docker compose exec backend python -m app.cli.license_cli sign \
  --private-key /path/to/medhavat_ed25519_private.pem \
  --client-id local-001 \
  --client-name "Local Evaluation" \
  --max-users 50 \
  --domain localhost \
  --days 365
```

#### Step 9: Complete the First-Run Setup Wizard
1. Open your browser and navigate to **`http://localhost:8080/setup`**.
2. Enter:
   - **Organization / Company Name**
   - **Medhavat Subscription License Key** (bound to `localhost`)
   - **Initial Super Admin** name, email, and password
3. Submit the form. You will be redirected to **`http://localhost:8080/login`** to sign in.

---

### Option A2: Localhost Without Docker (Native Development / Manual Run)

Use this method if you want to run the backend and frontend directly on your host machine.

#### Step 1: Start a Local Database
Ensure MySQL 8.0+ or PostgreSQL 15+ is running on `localhost`, and create a database and user:
- **MySQL example:**
  ```sql
  CREATE DATABASE timemap CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
  CREATE USER 'timemap_user'@'localhost' IDENTIFIED BY 'StrongPass123!';
  GRANT ALL PRIVILEGES ON timemap.* TO 'timemap_user'@'localhost';
  FLUSH PRIVILEGES;
  ```
- **PostgreSQL example:**
  ```sql
  CREATE USER timemap_user WITH PASSWORD 'StrongPass123!';
  CREATE DATABASE timemap OWNER timemap_user;
  ```

#### Step 2: Configure `.env` for Native Localhost
Copy `.env.example` to `.env` in the project root and set:
```env
APP_NAME=Timemap
APP_ENV=development
APP_URL=http://localhost:5173
ALLOWED_ORIGINS=http://localhost:5173,http://localhost:8000

JWT_SECRET_KEY=<64_CHAR_HEX_KEY_1>
CSRF_SECRET_KEY=<64_CHAR_HEX_KEY_2>
MEDHAVAT_LICENSE_PUBLIC_KEY="-----BEGIN PUBLIC KEY-----\n...\n-----END PUBLIC KEY-----"

# Point to localhost instead of db_mysql / db_postgres:
DATABASE_URL=mysql+aiomysql://timemap_user:StrongPass123!@localhost:3306/timemap
# Or for PostgreSQL:
# DATABASE_URL=postgresql+asyncpg://timemap_user:StrongPass123!@localhost:5432/timemap
```

#### Step 3: Set Up and Start the Backend
```bash
cd backend
python -m venv .venv
```
Activate the virtual environment:
- **Linux/macOS:** `source .venv/bin/activate`
- **Windows PowerShell:** `.\.venv\Scripts\Activate.ps1`

Install dependencies, run migrations, and start Uvicorn:
```bash
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

#### Step 4: Set Up and Start the Frontend
Open a second terminal:
```bash
cd frontend
npm install
npm run dev
```
Vite runs on **`http://localhost:5173`** and automatically proxies `/api/*` requests to `http://localhost:8000` (configured in `frontend/vite.config.ts`).

#### Step 5: Initialize via `/setup`
Open **`http://localhost:5173/setup`** in your browser and complete the First-Run Setup Wizard.

---

## Part B: Deploying on a Custom Domain (Production VPS / Cloud)

Follow these steps to deploy Timemap on a custom domain (e.g., `https://timesheet.clientdomain.com`) with full HTTPS/TLS encryption.

### Step 1: Server & DNS Preparation
1. Provision a Linux server (Ubuntu 22.04/24.04 LTS or similar) with Docker Engine 24+ and Docker Compose v2+.
2. In the client's DNS provider, create an **`A` record** pointing your domain (e.g., `timesheet.clientdomain.com`) to the server's public IPv4 address.
3. Verify DNS propagation:
   ```bash
   dig +short timesheet.clientdomain.com
   ```
4. Open firewall ports **80** (HTTP, for ACME/redirect) and **443** (HTTPS):
   ```bash
   sudo ufw allow 80/tcp
   sudo ufw allow 443/tcp
   sudo ufw reload
   ```
   *(Do **not** expose ports `3306`, `5432`, or `8000` publicly; they stay internal to `timemap_internal`.)*

### Step 2: Clone / Upload Project & Configure `.env`
Place the Timemap repository on the server (e.g., `/opt/timemap`) and create `.env`:
```bash
cd /opt/timemap
cp .env.example .env
```

Generate production secrets:
```bash
openssl rand -hex 32
openssl rand -hex 32
```

Edit `.env` for your domain (replace `timesheet.clientdomain.com` and passwords with real production values):
```env
# Application
APP_NAME=Timemap
APP_ENV=production
APP_URL=https://timesheet.clientdomain.com
ALLOWED_ORIGINS=https://timesheet.clientdomain.com
HOST_PORT=80

# Security Secrets (Unique 64-char random hex strings)
JWT_SECRET_KEY=<64_CHAR_HEX_KEY_1>
CSRF_SECRET_KEY=<64_CHAR_HEX_KEY_2>

# Medhavat Technologies Public Key
MEDHAVAT_LICENSE_PUBLIC_KEY="-----BEGIN PUBLIC KEY-----\nMCowBQYDK2VwAyEAr5x2W8qZ6J7mY3pL9kN4vB1cT0fH8gD5sA2eR6uI3wQ=\n-----END PUBLIC KEY-----"
LICENSE_GRACE_DAYS=7

# Database Credentials (Use strong unique passwords in production!)
MYSQL_DATABASE=timemap
MYSQL_USER=timemap_user
MYSQL_PASSWORD=<STRONG_DB_PASSWORD>
MYSQL_ROOT_PASSWORD=<STRONG_ROOT_PASSWORD>

# Database Option A: MySQL (Default)
DATABASE_URL=mysql+aiomysql://timemap_user:<STRONG_DB_PASSWORD>@db_mysql:3306/timemap

# Database Option B: PostgreSQL (If using --profile postgres)
# POSTGRES_DB=timemap
# POSTGRES_USER=timemap_user
# POSTGRES_PASSWORD=<STRONG_DB_PASSWORD>
# DATABASE_URL=postgresql+asyncpg://timemap_user:<STRONG_DB_PASSWORD>@db_postgres:5432/timemap
```

### Step 3: Provision TLS Certificates (Let's Encrypt / Certbot)
Install Certbot on the host server and obtain a certificate **before** starting the `nginx` container (so port `80` is free for Certbot's standalone challenge):
```bash
sudo apt-get update
sudo apt-get install -y certbot
sudo certbot certonly --standalone -d timesheet.clientdomain.com
```
Certificates will be saved to:
- `/etc/letsencrypt/live/timesheet.clientdomain.com/fullchain.pem`
- `/etc/letsencrypt/live/timesheet.clientdomain.com/privkey.pem`

> **Alternative (Behind Cloud Load Balancer / Cloudflare):** If TLS is terminated externally at a cloud load balancer or reverse proxy, keep `nginx` listening on port `80` and ensure the upstream proxy forwards `X-Forwarded-Proto: https` and `Host`. `nginx/default.conf` already maps `$http_x_forwarded_proto` to `$forwarded_scheme`.

### Step 4: Enable HTTPS in `docker-compose.yml` and `nginx/default.conf`

#### 4.1 Update `docker-compose.yml`
In the `nginx` service block of `docker-compose.yml`, uncomment port `443:443` and the `/etc/letsencrypt` volume mount:
```yaml
  nginx:
    image: nginx:1.27-alpine
    restart: unless-stopped
    ports:
      - "${HOST_PORT:-80}:80"
      - "443:443"
    volumes:
      - ./nginx/default.conf:/etc/nginx/conf.d/default.conf:ro
      - /etc/letsencrypt:/etc/letsencrypt:ro
```

#### 4.2 Update `nginx/default.conf`
Replace or update `nginx/default.conf` so that:
1. Port `80` redirects all HTTP traffic to HTTPS (`return 301 https://$host$request_uri;`).
2. Port `443` terminates TLS using your Let's Encrypt certificates and proxies `/api/v1/setup/`, `/api/v1/auth/`, `/api/v1/integrations/`, `/api/`, `/assets/`, and `/` to `backend:8000` and `frontend:80`:

```nginx
server {
    listen 80;
    server_name timesheet.clientdomain.com;
    return 301 https://$host$request_uri;
}

server {
    listen 443 ssl http2;
    server_name timesheet.clientdomain.com;

    ssl_certificate     /etc/letsencrypt/live/timesheet.clientdomain.com/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/timesheet.clientdomain.com/privkey.pem;
    ssl_protocols       TLSv1.2 TLSv1.3;
    ssl_prefer_server_ciphers on;

    # Compression, security headers, client_max_body_size 10M,
    # and all location blocks (/api/v1/setup/, /api/v1/auth/,
    # /api/v1/integrations/, /api/, /assets/, /) from nginx/default.conf
}
```
*(Copy the `gzip`, `add_header`, `client_max_body_size 10M`, and all 6 `location` blocks from the existing `server` block in `nginx/default.conf` into the `listen 443 ssl http2;` block.)*

### Step 5: Build and Launch Containers
Start the stack with your chosen database profile:
- **MySQL (Default):**
  ```bash
  docker compose --profile mysql up -d --build
  ```
- **PostgreSQL:**
  ```bash
  docker compose --profile postgres up -d --build
  ```

Check container status:
```bash
docker compose ps
```

### Step 6: Run Database Migrations
```bash
docker compose exec backend alembic upgrade head
```

### Step 7: Issue Domain-Bound License Key & Complete `/setup`
1. Generate a Medhavat subscription key bound to the exact domain (`--domain timesheet.clientdomain.com`):
   ```bash
   docker compose exec backend python -m app.cli.license_cli sign \
     --private-key /path/to/medhavat_ed25519_private.pem \
     --client-id client-001 \
     --client-name "Client Organization Name" \
     --max-users 100 \
     --domain timesheet.clientdomain.com \
     --days 365
   ```
2. Open **`https://timesheet.clientdomain.com/setup`** in your browser.
3. Enter the organization name, the domain-bound license key, and the initial Super Admin credentials.
4. Once initialized, sign in at **`https://timesheet.clientdomain.com/login`**.

### Step 8: Post-Deployment Verification & SSL Renewal
- **Verify HTTPS & API health:**
  ```bash
  curl -I https://timesheet.clientdomain.com/api/v1/health
  ```
- **Automate SSL certificate renewal (cron / systemd timer):**
  When using `--standalone`, Certbot needs port `80` briefly, or you can switch to webroot renewal / stop-start nginx:
  ```bash
  sudo certbot renew --pre-hook "docker compose -f /opt/timemap/docker-compose.yml stop nginx" --post-hook "docker compose -f /opt/timemap/docker-compose.yml start nginx"
  ```

---

## Operations, Backups & Troubleshooting

### Useful Management Commands
- **View logs:** `docker compose logs -f backend nginx`
- **Restart services after `.env` changes:** `docker compose --profile mysql up -d --force-recreate`
- **Stop all services:** `docker compose --profile mysql down` *(preserves database volumes `mysql_data` / `postgres_data`)*

### Database Backups
- **MySQL:**
  ```bash
  docker compose exec -T db_mysql mysqldump -u root -p"$MYSQL_ROOT_PASSWORD" timemap > backup_$(date +%F).sql
  ```
- **PostgreSQL:**
  ```bash
  docker compose exec -T db_postgres pg_dump -U timemap_user timemap > backup_$(date +%F).sql
  ```

### Common Troubleshooting
| Issue | Cause | Resolution |
| :--- | :--- | :--- |
| Refresh / CSRF cookies not stored on custom domain | Accessing a non-`localhost` domain over plain `http://` | Cookies use `Secure=True`. Enable HTTPS on port `443` or terminate TLS at your load balancer with `X-Forwarded-Proto: https`. |
| CORS errors in browser console | `ALLOWED_ORIGINS` / `APP_URL` mismatch | Ensure `APP_URL` and `ALLOWED_ORIGINS` in `.env` exactly match the browser URL (scheme, domain, and port if non-standard). |
| License key rejected during `/setup` | Domain mismatch or wrong public key | Ensure `--domain` in the license matches `APP_URL`'s hostname (`localhost` or `timesheet.clientdomain.com`) and `MEDHAVAT_LICENSE_PUBLIC_KEY` matches the signing private key. |
| `Table 'timemap.users' doesn't exist` | Migrations not applied | Run `docker compose exec backend alembic upgrade head`. |
| `502 Bad Gateway` from Nginx | Backend still starting or crashed | Check `docker compose logs backend` and wait for the backend healthcheck (`http://127.0.0.1:8000/health`) to pass. |
