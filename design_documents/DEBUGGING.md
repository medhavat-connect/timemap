# Debugging & Troubleshooting Runbook: Timemap

## 1. Database Connection & Migration Issues
- **Symptom:** `sqlalchemy.exc.OperationalError: (2003, "Can't connect to MySQL server")` or PostgreSQL connection refused.
  - **Fix:** Verify `DATABASE_URL` in `.env` uses the Docker service name (`db_mysql` or `db_postgres`) rather than `127.0.0.1` when running inside Docker. Ensure the database container passes health checks (`docker compose ps`).
- **Symptom:** `Table 'timemap.users' doesn't exist` after fresh install.
  - **Fix:** Run `docker compose exec backend alembic upgrade head`.

## 2. Subscription License Errors
- **Symptom:** `License Signature Verification Failed` during `/setup`.
  - **Fix:** Confirm `MEDHAVAT_LICENSE_PUBLIC_KEY` in `.env` has intact newline formatting (`\n`) and matches the private key used by Medhavat Technologies to sign the subscription key.
- **Symptom:** `License Host Mismatch` when moving from `localhost` to a client domain.
  - **Fix:** Issue a domain-bound subscription key for the client's domain (e.g., `timesheet.client.com`) and activate it in **Admin > Subscription License**.

## 3. Frontend & API CORS / Auth Issues
- **Symptom:** Login succeeds (`200 OK`) but subsequent API calls return `401 Unauthorized` on a custom domain.
  - **Fix:** Check `APP_URL` and `ALLOWED_ORIGINS` in `.env`. Ensure `HTTPS` is enabled on the domain, because refresh cookies use the `Secure` flag (browsers block `Secure` cookies over plain HTTP on non-localhost domains).

## 4. Inspecting Logs & Audit Trails
- **Backend Application Logs:** `docker compose logs -f backend --tail=100`
- **Nginx Proxy Logs:** `docker compose logs -f nginx --tail=100`
- **Security Audit Trail:** Query the `audit_logs` table or view **Admin > Security Audit Logs** to trace any unauthorized access attempts, role changes, or timesheet approvals.
