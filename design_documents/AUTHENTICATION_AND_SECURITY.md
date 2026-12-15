# Authentication, Security & Validation Blueprint: Timemap

## 1. Authentication & Session Security
- **Password Hashing:** `Argon2id` (memory_cost=65536, time_cost=3, parallelism=4).
- **Password Policy (Enforced via Pydantic & Zod):** Minimum 10 characters, at least 1 uppercase, 1 lowercase, 1 number, and 1 special character.
- **Token Architecture:**
  - **Access Token:** Short-lived JWT (`15 minutes`), signed with `HS256`/`RS256`, stored in React memory (never `localStorage` to prevent XSS token theft).
  - **Refresh Token:** Opaque cryptographically random token (`7 days`), stored in an `HttpOnly`, `Secure`, `SameSite=Strict` cookie with token rotation on every refresh.
- **Brute-Force Protection:** Redis/in-memory rate limiter locks login for 15 minutes after 5 failed attempts per IP + email pair.

## 2. Role-Based Access Control (RBAC)
- **Super Admin (Medhavat Technologies):** Identified by `is_super_admin = True`. Has unrestricted access to `/license`, `/system/diagnostics`, `/roles`, and `/settings`.
- **Permission Guard Example (FastAPI):**
  ```python
  def require_permission(permission: str):
      async def dependency(current_user: User = Depends(get_current_user)):
          if current_user.is_super_admin:
              return current_user
          if permission not in current_user.role.permissions:
              raise HTTPException(status_code=403, detail="Insufficient permissions")
          return current_user
      return dependency
  ```

## 3. Input Validation & Injection Defense
- **SQL Injection:** 100% parameterized queries via SQLAlchemy ORM; raw string interpolation is strictly forbidden.
- **XSS & CSRF:**
  - React auto-escapes DOM output; rich text notes sanitized via `DOMPurify`.
  - Double-submit CSRF token required on state-changing cookie-authenticated requests.
- **Security Headers (Nginx):**
  - `Strict-Transport-Security: max-age=63072000; includeSubDomains`
  - `X-Content-Type-Options: nosniff`
  - `X-Frame-Options: DENY`
  - `Content-Security-Policy: default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:;`
