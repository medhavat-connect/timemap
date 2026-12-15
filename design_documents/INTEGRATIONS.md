# External Application Integrations: Timemap

Timemap is built as an **open, API-first platform** so each client can connect Timemap with their existing **Payroll, HRIS (e.g., Darwinbox, Keka, BambooHR), Accounting, or ERP** software.

## 1. Inbound Integrations (External Apps -> Timemap)
External systems can securely read approved timesheets or sync employees/projects using **Scoped API Keys**.
- **Authentication Header:** `X-API-Key: mlk_live_<32_random_chars>`
- **Security:** Timemap stores only a `SHA-256` hash of the API key in the `api_keys` table; the raw key is shown only once upon creation in the Admin UI.
- **Available Integration Scopes:**
  - `timesheets:read` — Export approved timesheets for payroll processing (`GET /api/v1/timesheets?status=APPROVED`).
  - `users:sync` — Automatically provision/deactivate employees from client HRIS (`POST /api/v1/integrations/sync/users`).
  - `projects:sync` — Import active project codes from client ERP (`POST /api/v1/integrations/sync/projects`).

## 2. Outbound Webhooks (Timemap -> External Apps)
When key events occur inside Timemap, it sends a real-time HTTP `POST` JSON payload to registered client webhook URLs:
- **Supported Events:**
  - `timesheet.submitted`
  - `timesheet.approved`
  - `timesheet.adjustment_requested`
  - `leave.approved`
- **Webhook Security (HMAC-SHA256 Signature):**
  Every webhook request includes `X-Timemap-Signature: sha256=<hmac_hex>` generated using the client's webhook secret so the receiving application can verify authenticity.
- **Retry Policy:** Exponential backoff retry (`1m`, `5m`, `30m`) up to 3 attempts on non-2xx responses.

## 3. OpenAPI / Swagger Documentation
Every Timemap installation automatically exposes interactive API documentation at `/api/v1/docs` (protected by Admin login in production) so client IT teams can test integrations easily.
