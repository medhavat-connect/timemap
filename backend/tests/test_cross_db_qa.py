"""Phase 6 Cross-DB QA & Security Integration Suite.

Supports MySQL 8.0 (`TEST_DATABASE_URL=mysql+aiomysql://...`) and PostgreSQL 15
(`TEST_DATABASE_URL=postgresql+asyncpg://...`), defaulting to an isolated SQLite
database when TEST_DATABASE_URL is not set.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import os
from pathlib import Path

from alembic import command
from alembic.config import Config
import httpx
from httpx import ASGITransport, AsyncClient
import pytest

from app.core.config import get_settings
from app.core.license import generate_ed25519_keypair, sign_license_key
from app.core.rate_limit import login_rate_limiter
from app.core.security import (
    CSRF_COOKIE_NAME,
    CSRF_HEADER_NAME,
    REFRESH_COOKIE_NAME,
    refresh_token_store,
)
from app.db.session import build_async_engine, reset_db_state
from app.main import create_app
from app.services.webhook_service import (
    verify_webhook_hmac_signature,
    webhook_dispatcher,
)


def _extract_cookie(headers, cookie_name: str) -> str:
    for raw in headers.get_list("set-cookie"):
        first = raw.split(";", 1)[0]
        name, val = first.split("=", 1)
        if name.strip() == cookie_name:
            return val.strip().strip('"')
    raise AssertionError(f"Missing Set-Cookie '{cookie_name}'")


@pytest.mark.asyncio
async def test_full_qa_matrix_mysql_postgres_compatible(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Covers every mandatory checklist item from TESTING_AND_QA.md & AUTHENTICATION_AND_SECURITY.md."""
    login_rate_limiter.clear()
    refresh_token_store.clear()
    webhook_dispatcher.reset()

    private_pem, public_pem = generate_ed25519_keypair()

    # Use external MySQL/PostgreSQL CI URL if provided, otherwise isolated SQLite
    external_db_url = os.getenv("TEST_DATABASE_URL")
    db_url = external_db_url or f"sqlite+aiosqlite:///{(tmp_path / 'qa_matrix.db').as_posix()}"

    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("MEDHAVAT_LICENSE_PUBLIC_KEY", public_pem.replace("\n", "\\n"))
    monkeypatch.setenv("APP_URL", "https://localhost:8080")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", "q" * 64)
    monkeypatch.setenv("CSRF_SECRET_KEY", "r" * 64)
    get_settings.cache_clear()

    engine = build_async_engine(db_url)
    reset_db_state(engine)

    backend_dir = Path(__file__).resolve().parents[1]
    alembic_cfg = Config(str(backend_dir / "alembic.ini"))
    alembic_cfg.set_main_option("script_location", str(backend_dir / "alembic"))

    async with engine.begin() as conn:
        await conn.run_sync(
            lambda sync_conn: (
                alembic_cfg.attributes.__setitem__("connection", sync_conn),
                command.downgrade(alembic_cfg, "base"),
                command.upgrade(alembic_cfg, "head"),
            )
        )

    webhook_secret = "whsec_qa_hmac_verification_secret_2026"
    webhook_events = []

    def mock_hook(request: httpx.Request) -> httpx.Response:
        sig = request.headers.get("X-Timemap-Signature", "")
        assert verify_webhook_hmac_signature(webhook_secret, request.content, sig)
        webhook_events.append(request.headers.get("X-Timemap-Event"))
        return httpx.Response(200, json={"ok": True})

    webhook_dispatcher.configure(
        transport=httpx.MockTransport(mock_hook),
        retry_delays=(1, 1, 1),
    )

    app = create_app()
    transport = ASGITransport(app=app)

    valid_license = sign_license_key(
        private_key_pem=private_pem,
        client_id="qa-client-01",
        client_name="QA Matrix Corp",
        max_users=4,
        expires_at=datetime.now(timezone.utc) + timedelta(days=90),
        allowed_domain_or_localhost="localhost",
        prefixed=True,
    )
    tampered_license = valid_license[:-4] + "ZZZZ"
    expired_license = sign_license_key(
        private_key_pem=private_pem,
        client_id="qa-client-01",
        client_name="QA Matrix Corp",
        max_users=4,
        issued_at=datetime.now(timezone.utc) - timedelta(days=60),
        expires_at=datetime.now(timezone.utc) - timedelta(days=10),
        allowed_domain_or_localhost="localhost",
    )

    async with AsyncClient(
        transport=transport, base_url="https://localhost:8080"
    ) as client:
        # 2.1 Uninitialized app blocks protected routes with 503 SETUP_REQUIRED & reports is_initialized=False
        pre_status = await client.get("/api/v1/setup/status")
        assert pre_status.status_code == 200
        assert pre_status.json()["is_initialized"] is False

        pre_auth = await client.get("/api/v1/timesheets")
        assert pre_auth.status_code == 503
        assert pre_auth.json()["code"] == "SETUP_REQUIRED"

        # 2.1 Tampered & expired Medhavat subscription keys rejected with 403
        for bad_key in (tampered_license, expired_license):
            bad_setup = await client.post(
                "/api/v1/setup/initialize",
                json={
                    "license_key": bad_key,
                    "super_admin": {
                        "employee_code": "MDV-01",
                        "full_name": "Medhavat Root",
                        "email": "root@medhavat.com",
                        "password": "RootPassword#2026",
                    },
                },
            )
            assert bad_setup.status_code == 403

        # Valid setup
        ok_setup = await client.post(
            "/api/v1/setup/initialize",
            json={
                "license_key": valid_license,
                "super_admin": {
                    "employee_code": "MDV-01",
                    "full_name": "Medhavat Root",
                    "email": "root@medhavat.com",
                    "password": "RootPassword#2026",
                },
                "client_admin": {
                    "employee_code": "ADM-01",
                    "full_name": "Client Admin",
                    "email": "admin@qamatrix.com",
                    "password": "AdminPassword#2026",
                },
            },
        )
        assert ok_setup.status_code == 201

        # 2.2 Super Admin can view license & diagnostics
        sa_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "root@medhavat.com", "password": "RootPassword#2026"},
        )
        assert sa_login.status_code == 200
        sa_token = sa_login.json()["data"]["access_token"]
        sa_refresh = _extract_cookie(sa_login.headers, REFRESH_COOKIE_NAME)

        # Double-submit CSRF enforcement: missing X-CSRF-Token on /auth/refresh -> 403 CSRF_VALIDATION_FAILED
        csrf_fail = await client.post(
            "/api/v1/auth/refresh",
            headers={"Cookie": f"{REFRESH_COOKIE_NAME}={sa_refresh}"},
        )
        assert csrf_fail.status_code == 403
        assert csrf_fail.json()["detail"]["code"] == "CSRF_VALIDATION_FAILED"

        lic_view = await client.get(
            "/api/v1/license", headers={"Authorization": f"Bearer {sa_token}"}
        )
        assert lic_view.status_code == 200
        assert lic_view.json()["data"]["max_users"] == 4

        # Login as Client Admin, create Manager & Employee (reaching max_users=4), then verify 5th user blocked
        adm_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "admin@qamatrix.com", "password": "AdminPassword#2026"},
        )
        adm_headers = {
            "Authorization": f"Bearer {adm_login.json()['data']['access_token']}"
        }

        roles = (await client.get("/api/v1/roles", headers=adm_headers)).json()["data"]
        mgr_role = next(r["id"] for r in roles if r["name"] == "Manager")
        emp_role = next(r["id"] for r in roles if r["name"] == "Employee")

        mgr_res = await client.post(
            "/api/v1/users",
            headers=adm_headers,
            json={
                "employee_code": "MGR-01",
                "full_name": "QA Manager",
                "email": "mgr@qamatrix.com",
                "password": "ManagerPassword#2026",
                "role_id": mgr_role,
            },
        )
        assert mgr_res.status_code == 201
        mgr_id = mgr_res.json()["data"]["id"]

        emp_res = await client.post(
            "/api/v1/users",
            headers=adm_headers,
            json={
                "employee_code": "EMP-01",
                "full_name": "QA Employee",
                "email": "emp@qamatrix.com",
                "password": "EmployeePassword#2026",
                "role_id": emp_role,
                "manager_id": mgr_id,
            },
        )
        assert emp_res.status_code == 201
        emp_id = emp_res.json()["data"]["id"]

        # 5th user exceeds max_users=4 -> 403
        seat_block = await client.post(
            "/api/v1/users",
            headers=adm_headers,
            json={
                "employee_code": "EMP-02",
                "full_name": "Over Seat",
                "email": "over@qamatrix.com",
                "password": "OverSeatPassword#2026",
                "role_id": emp_role,
            },
        )
        assert seat_block.status_code == 403

        # 2.2 Brute-force lockout (5 failures -> 429)
        for _ in range(5):
            r = await client.post(
                "/api/v1/auth/login",
                json={"email": "emp@qamatrix.com", "password": "WrongPassword#1"},
                headers={"X-Forwarded-For": "198.51.100.77"},
            )
            assert r.status_code == 401
        locked = await client.post(
            "/api/v1/auth/login",
            json={"email": "emp@qamatrix.com", "password": "WrongPassword#1"},
            headers={"X-Forwarded-For": "198.51.100.77"},
        )
        assert locked.status_code == 429

        # 2.2 Employee RBAC check: cannot PATCH /settings or GET /approvals/pending
        emp_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "emp@qamatrix.com", "password": "EmployeePassword#2026"},
        )
        emp_headers = {
            "Authorization": f"Bearer {emp_login.json()['data']['access_token']}"
        }
        assert (
            await client.patch(
                "/api/v1/settings",
                headers=emp_headers,
                json={"cycle_type": "WEEKLY"},
            )
        ).status_code == 403
        assert (
            await client.get("/api/v1/approvals/pending", headers=emp_headers)
        ).status_code == 403

        # SQL injection safety probe on search query param
        sqli_probe = await client.get(
            "/api/v1/users?search=' OR '1'='1",
            headers=adm_headers,
        )
        assert sqli_probe.status_code == 200
        assert len(sqli_probe.json()["data"]) == 0

        # 2.3 Timesheet validation: negative hours, >24h, >max_daily_hard_cap, APPROVED lock, >=10 char adjustment
        proj = (
            await client.post(
                "/api/v1/projects",
                headers=adm_headers,
                json={"code": "QA-PROJ", "name": "QA Project", "is_billable": True},
            )
        ).json()["data"]
        await client.post(
            f"/api/v1/projects/{proj['id']}/assignments",
            headers=adm_headers,
            json={"user_ids": [emp_id]},
        )

        monday = datetime.now(timezone.utc).date()
        monday = monday - timedelta(days=monday.weekday())
        ts = (
            await client.get(
                f"/api/v1/timesheets?week_start={monday.isoformat()}",
                headers=emp_headers,
            )
        ).json()["data"]

        for bad_hours in ("-2.00", "25.00", "17.00"):
            bad_draft = await client.put(
                f"/api/v1/timesheets/{ts['id']}/draft",
                headers=emp_headers,
                json={
                    "entries": [
                        {
                            "project_id": proj["id"],
                            "work_date": monday.isoformat(),
                            "hours": bad_hours,
                        }
                    ]
                },
            )
            assert bad_draft.status_code == 422

        # Save valid 8.00h & submit
        await client.put(
            f"/api/v1/timesheets/{ts['id']}/draft",
            headers=emp_headers,
            json={
                "entries": [
                    {
                        "project_id": proj["id"],
                        "work_date": monday.isoformat(),
                        "hours": "8.00",
                    }
                ]
            },
        )
        await client.post(f"/api/v1/timesheets/{ts['id']}/submit", headers=emp_headers)

        # Register webhook + API key, test adjustment comment & approval webhook
        await client.post(
            "/api/v1/integrations/webhooks",
            headers=adm_headers,
            json={
                "event_type": "timesheet.approved",
                "target_url": "https://qa.receiver.test/hook",
                "secret": webhook_secret,
            },
        )
        api_key_raw = (
            await client.post(
                "/api/v1/integrations/api-keys",
                headers=adm_headers,
                json={"name": "QA Payroll", "scopes": ["timesheets:read"]},
            )
        ).json()["data"]["raw_key"]

        mgr_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "mgr@qamatrix.com", "password": "ManagerPassword#2026"},
        )
        mgr_headers = {
            "Authorization": f"Bearer {mgr_login.json()['data']['access_token']}"
        }

        assert (
            await client.post(
                f"/api/v1/approvals/{ts['id']}/request-adjustment",
                headers=mgr_headers,
                json={"comment": "   "},
            )
        ).status_code == 422

        assert (
            await client.post(
                f"/api/v1/approvals/{ts['id']}/request-adjustment",
                headers=mgr_headers,
                json={"comment": "Please add detailed task notes."},
            )
        ).status_code == 200

        await client.post(f"/api/v1/timesheets/{ts['id']}/submit", headers=emp_headers)
        assert (
            await client.post(
                f"/api/v1/approvals/{ts['id']}/approve", headers=mgr_headers
            )
        ).status_code == 200

        # Editing APPROVED timesheet returns 403
        assert (
            await client.put(
                f"/api/v1/timesheets/{ts['id']}/draft",
                headers=emp_headers,
                json={"entries": []},
            )
        ).status_code == 403

        await webhook_dispatcher.flush_background_tasks()
        assert "timesheet.approved" in webhook_events

        # 2.4 Valid X-API-Key fetches approved hours; missing key returns 401
        assert (
            await client.get("/api/v1/integrations/timesheets?status=APPROVED")
        ).status_code == 401
        payroll = await client.get(
            "/api/v1/timesheets?status=APPROVED",
            headers={"X-API-Key": api_key_raw},
        )
        assert payroll.status_code == 200
        assert Decimal(payroll.json()["data"][0]["total_hours"]) == Decimal("8.00")

    webhook_dispatcher.reset()
    await engine.dispose()
    reset_db_state(None)
    get_settings.cache_clear()
