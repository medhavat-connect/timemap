"""Phase 5 Verification Suite: Scoped SHA-256 API Keys, HRIS/ERP Sync, Payroll Export, HMAC-SHA256 Webhooks & Retry Backoff."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal
import hashlib
import json
from pathlib import Path
from typing import Dict, List

from alembic import command
from alembic.config import Config
import httpx
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.license import generate_ed25519_keypair, sign_license_key
from app.core.rate_limit import login_rate_limiter
from app.core.security import refresh_token_store
from app.db.session import build_async_engine, get_session_factory, reset_db_state
from app.main import create_app
from app.models.integration import ApiKey, WebhookSubscription
from app.services.webhook_service import (
    WEBHOOK_RETRY_DELAYS_SECONDS,
    verify_webhook_hmac_signature,
    webhook_dispatcher,
)


@pytest.mark.asyncio
async def test_phase5_scoped_api_keys_sync_webhooks_and_retry_backoff(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    login_rate_limiter.clear()
    refresh_token_store.clear()
    webhook_dispatcher.reset()

    private_pem, public_pem = generate_ed25519_keypair()
    db_file = tmp_path / "timemap_phase5_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"

    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("MEDHAVAT_LICENSE_PUBLIC_KEY", public_pem.replace("\n", "\\n"))
    monkeypatch.setenv("APP_URL", "https://localhost:8080")
    monkeypatch.setenv("APP_ENV", "production")
    monkeypatch.setenv("JWT_SECRET_KEY", "f" * 64)
    monkeypatch.setenv("CSRF_SECRET_KEY", "9" * 64)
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
                command.upgrade(alembic_cfg, "head"),
            )
        )

    # Configure deterministic mock HTTP receiver + sleep recorder for outbound webhooks
    webhook_secret = "whsec_medhavat_client_shared_secret_2026"
    received_webhooks: List[Dict[str, object]] = []
    recorded_sleeps: List[float] = []
    flaky_attempts = {"count": 0}

    async def fake_sleep(seconds: float) -> None:
        recorded_sleeps.append(seconds)

    def mock_webhook_receiver(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        sig = request.headers.get("X-Timemap-Signature", "")
        event_name = request.headers.get("X-Timemap-Event", "")
        raw_bytes = request.content

        assert sig.startswith("sha256=")
        assert verify_webhook_hmac_signature(webhook_secret, raw_bytes, sig) is True

        if url.endswith("/hooks/flaky"):
            flaky_attempts["count"] += 1
            if flaky_attempts["count"] < 3:
                return httpx.Response(502, json={"error": "upstream gateway error"})
            received_webhooks.append(
                {"event": event_name, "payload": json.loads(raw_bytes.decode("utf-8"))}
            )
            return httpx.Response(200, json={"received": True})

        if url.endswith("/hooks/always-fail"):
            return httpx.Response(500, json={"error": "down"})

        received_webhooks.append(
            {"event": event_name, "payload": json.loads(raw_bytes.decode("utf-8"))}
        )
        return httpx.Response(200, json={"ok": True})

    webhook_dispatcher.configure(
        transport=httpx.MockTransport(mock_webhook_receiver),
        sleep_fn=fake_sleep,
        retry_delays=WEBHOOK_RETRY_DELAYS_SECONDS,  # (60, 300, 1800) = 1m, 5m, 30m
    )

    app = create_app()
    transport = ASGITransport(app=app)

    # Initial license with max_users=4 (Super Admin + Client Admin + 2 synced seats)
    initial_license = sign_license_key(
        private_key_pem=private_pem,
        client_id="medhavat-phase5",
        client_name="Orbit Payroll Corp",
        max_users=4,
        expires_at=datetime.now(timezone.utc) + timedelta(days=365),
        allowed_domain_or_localhost="localhost",
        prefixed=True,
    )

    today = datetime.now(timezone.utc).date()
    monday = today - timedelta(days=today.weekday()) + timedelta(days=14)

    async with AsyncClient(
        transport=transport, base_url="https://localhost:8080"
    ) as client:
        # 1. Initialize system
        init_resp = await client.post(
            "/api/v1/setup/initialize",
            json={
                "license_key": initial_license,
                "super_admin": {
                    "employee_code": "MDV-0001",
                    "full_name": "Medhavat Root",
                    "email": "root@medhavat.com",
                    "password": "RootPassword#2026",
                },
                "client_admin": {
                    "employee_code": "ADM-0001",
                    "full_name": "Neha Kapoor",
                    "email": "neha.admin@orbit.com",
                    "password": "AdminPassword#2026",
                },
                "settings": {"company_name": "Orbit Payroll Corp"},
            },
        )
        assert init_resp.status_code == 201

        # Production /api/v1/docs requires Admin login
        anon_docs = await client.get("/api/v1/docs")
        assert anon_docs.status_code == 401

        admin_login = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "neha.admin@orbit.com",
                "password": "AdminPassword#2026",
            },
        )
        admin_headers = {
            "Authorization": f"Bearer {admin_login.json()['data']['access_token']}"
        }

        authed_docs = await client.get("/api/v1/docs", headers=admin_headers)
        assert authed_docs.status_code == 200

        # 2. Scoped API Key Creation (SHA-256 hashed in DB, shown once)
        projects_key_resp = await client.post(
            "/api/v1/integrations/api-keys",
            headers=admin_headers,
            json={
                "name": "SAP ERP Project Sync",
                "scopes": ["projects:sync"],
            },
        )
        assert projects_key_resp.status_code == 201
        projects_raw_key = projects_key_resp.json()["data"]["raw_key"]
        projects_key_id = projects_key_resp.json()["data"]["id"]
        assert projects_raw_key.startswith("mlk_live_")
        assert len(projects_raw_key) == len("mlk_live_") + 32

        # Verify DB stores SHA-256 hash, NEVER raw key, and GET list omits raw_key
        async with get_session_factory()() as session:
            db_key = (
                await session.execute(
                    select(ApiKey).where(ApiKey.id == projects_key_row_uuid(projects_key_id))
                )
            ).scalar_one()
            assert db_key.key_hash != projects_raw_key
            assert (
                db_key.key_hash
                == hashlib.sha256(projects_raw_key.encode("utf-8")).hexdigest()
            )
            assert db_key.key_prefix == projects_raw_key[:12]

        list_keys_resp = await client.get(
            "/api/v1/integrations/api-keys", headers=admin_headers
        )
        assert list_keys_resp.status_code == 200
        assert "raw_key" not in list_keys_resp.json()["data"][0]
        assert "key_hash" not in list_keys_resp.json()["data"][0]

        # Create full HRIS + Payroll API key (`users:sync`, `timesheets:read`)
        hris_payroll_resp = await client.post(
            "/api/v1/integrations/api-keys",
            headers=admin_headers,
            json={
                "name": "Darwinbox HRIS & Payroll",
                "scopes": ["users:sync", "timesheets:read"],
            },
        )
        hris_raw_key = hris_payroll_resp.json()["data"]["raw_key"]

        # 3. Scope Enforcement: `projects:sync` key blocked from `/integrations/sync/users`
        wrong_scope_resp = await client.post(
            "/api/v1/integrations/sync/users",
            headers={"X-API-Key": projects_raw_key},
            json={
                "users": [
                    {
                        "employee_code": "HR-01",
                        "full_name": "Blocked User",
                        "email": "blocked@orbit.com",
                    }
                ]
            },
        )
        assert wrong_scope_resp.status_code == 403
        assert (
            wrong_scope_resp.json()["detail"]["code"] == "API_KEY_INSUFFICIENT_SCOPE"
        )

        # 4. HRIS Users Sync (`users:sync`) + Seat Cap Enforcement (`max_users=4`, currently 2 active)
        over_seat_sync = await client.post(
            "/api/v1/integrations/sync/users",
            headers={"X-API-Key": hris_raw_key},
            json={
                "users": [
                    {
                        "employee_code": "EMP-101",
                        "full_name": "Emp One",
                        "email": "e1@orbit.com",
                    },
                    {
                        "employee_code": "EMP-102",
                        "full_name": "Emp Two",
                        "email": "e2@orbit.com",
                    },
                    {
                        "employee_code": "EMP-103",
                        "full_name": "Emp Three",
                        "email": "e3@orbit.com",
                    },
                ]
            },
        )
        assert over_seat_sync.status_code == 403
        assert (
            over_seat_sync.json()["detail"]["code"] == "LICENSE_SEAT_LIMIT_REACHED"
        )

        # Upgrade license to max_users=10 via POST /api/v1/license/activate!
        upgraded_license = sign_license_key(
            private_key_pem=private_pem,
            client_id="medhavat-phase5",
            client_name="Orbit Payroll Corp",
            max_users=10,
            expires_at=datetime.now(timezone.utc) + timedelta(days=365),
            allowed_domain_or_localhost="localhost",
            prefixed=True,
        )
        act_resp = await client.post(
            "/api/v1/license/activate",
            headers=admin_headers,
            json={"license_key": upgraded_license},
        )
        assert act_resp.status_code == 200
        assert act_resp.json()["data"]["max_users"] == 10

        valid_hris_sync = await client.post(
            "/api/v1/integrations/sync/users",
            headers={"X-API-Key": hris_raw_key},
            json={
                "users": [
                    {
                        "employee_code": "MGR-100",
                        "full_name": "Siddharth Nair",
                        "email": "sid.mgr@orbit.com",
                        "role_name": "Manager",
                    },
                    {
                        "employee_code": "EMP-101",
                        "full_name": "Meera Iyer",
                        "email": "meera.emp@orbit.com",
                        "role_name": "Employee",
                        "manager_employee_code": "MGR-100",
                    },
                ]
            },
        )
        assert valid_hris_sync.status_code == 200
        assert valid_hris_sync.json()["data"]["created"] == 2

        # 5. ERP Projects Sync (`projects:sync`) assigning Meera (`EMP-101`) to `ORBIT-CORE`
        erp_sync = await client.post(
            "/api/v1/integrations/sync/projects",
            headers={"X-API-Key": projects_raw_key},
            json={
                "projects": [
                    {
                        "code": "ORBIT-CORE",
                        "name": "Orbit Core Platform",
                        "client_name": "Enterprise Payroll",
                        "is_billable": True,
                        "status": "ACTIVE",
                        "assigned_employee_codes": ["EMP-101"],
                    }
                ]
            },
        )
        assert erp_sync.status_code == 200
        assert erp_sync.json()["data"]["created"] == 1

        # 6. Register Outbound Webhooks (`timesheet.submitted`, `timesheet.adjustment_requested`,
        #    `timesheet.approved` on flaky endpoint to test 1m/5m retry recovery, `leave.approved`,
        #    and `user.created` on always-fail endpoint to test 1m/5m/30m 3-retry exhaustion!)
        for evt, path in [
            ("timesheet.submitted", "https://hooks.client.test/hooks/ok"),
            ("timesheet.adjustment_requested", "https://hooks.client.test/hooks/ok"),
            ("timesheet.approved", "https://hooks.client.test/hooks/flaky"),
            ("leave.approved", "https://hooks.client.test/hooks/ok"),
            ("user.created", "https://hooks.client.test/hooks/always-fail"),
        ]:
            wh_resp = await client.post(
                "/api/v1/integrations/webhooks",
                headers=admin_headers,
                json={
                    "event_type": evt,
                    "target_url": path,
                    "secret": webhook_secret,
                },
            )
            assert wh_resp.status_code == 201

        # Confirm webhook secret is encrypted at rest in DB (`enc:v1:...`), never plaintext!
        async with get_session_factory()() as session:
            subs = (await session.execute(select(WebhookSubscription))).scalars().all()
            assert len(subs) == 5
            for s in subs:
                assert s.secret_hash.startswith("enc:v1:")
                assert webhook_secret not in s.secret_hash

        # Set passwords for synced Manager & Employee so they can run the timesheet/leave workflow
        users_list = (
            await client.get("/api/v1/users", headers=admin_headers)
        ).json()["data"]
        uid_by_code = {u["employee_code"]: u["id"] for u in users_list}

        await client.patch(
            f"/api/v1/users/{uid_by_code['MGR-100']}",
            headers=admin_headers,
            json={"password": "ManagerPassword#2026"},
        )
        await client.patch(
            f"/api/v1/users/{uid_by_code['EMP-101']}",
            headers=admin_headers,
            json={"password": "EmployeePassword#2026"},
        )
        await client.patch(
            f"/api/v1/leaves/balances/{uid_by_code['EMP-101']}",
            headers=admin_headers,
            json={"year": monday.year, "annual_days": "10.0"},
        )

        mgr_token = (
            await client.post(
                "/api/v1/auth/login",
                json={
                    "email": "sid.mgr@orbit.com",
                    "password": "ManagerPassword#2026",
                },
            )
        ).json()["data"]["access_token"]
        emp_token = (
            await client.post(
                "/api/v1/auth/login",
                json={
                    "email": "meera.emp@orbit.com",
                    "password": "EmployeePassword#2026",
                },
            )
        ).json()["data"]["access_token"]

        mgr_headers = {"Authorization": f"Bearer {mgr_token}"}
        emp_headers = {"Authorization": f"Bearer {emp_token}"}

        # Trigger `timesheet.submitted` -> `timesheet.adjustment_requested` -> `timesheet.approved` (with 1m, 5m retries!)
        ts_grid = (
            await client.get(
                f"/api/v1/timesheets?week_start={monday.isoformat()}",
                headers=emp_headers,
            )
        ).json()["data"]
        ts_id = ts_grid["id"]
        proj_id = ts_grid["rows"][0]["project_id"]

        await client.put(
            f"/api/v1/timesheets/{ts_id}/draft",
            headers=emp_headers,
            json={
                "entries": [
                    {
                        "project_id": proj_id,
                        "work_date": monday.isoformat(),
                        "hours": "8.00",
                        "task_note": "Payroll integration build",
                    }
                ]
            },
        )
        await client.post(f"/api/v1/timesheets/{ts_id}/submit", headers=emp_headers)
        await client.post(
            f"/api/v1/approvals/{ts_id}/request-adjustment",
            headers=mgr_headers,
            json={"comment": "Please confirm billable client code before approval."},
        )
        await client.post(f"/api/v1/timesheets/{ts_id}/submit", headers=emp_headers)
        await client.post(f"/api/v1/approvals/{ts_id}/approve", headers=mgr_headers)

        # Trigger `leave.approved`
        leave_friday = monday + timedelta(days=4)
        lv_req = (
            await client.post(
                "/api/v1/leaves/requests",
                headers=emp_headers,
                json={
                    "leave_type": "ANNUAL",
                    "start_date": leave_friday.isoformat(),
                    "end_date": leave_friday.isoformat(),
                    "reason": "Personal appointment",
                },
            )
        ).json()["data"]
        await client.patch(
            f"/api/v1/leaves/requests/{lv_req['id']}/review",
            headers=mgr_headers,
            json={"status": "APPROVED"},
        )

        # Trigger `user.created` against `/hooks/always-fail` to verify full 3-retry backoff (60s, 300s, 1800s)
        roles = (await client.get("/api/v1/roles", headers=admin_headers)).json()[
            "data"
        ]
        emp_role_id = next(r["id"] for r in roles if r["name"] == "Employee")
        await client.post(
            "/api/v1/users",
            headers=admin_headers,
            json={
                "employee_code": "EMP-102",
                "full_name": "Arvind Menon",
                "email": "arvind@orbit.com",
                "password": "ArvindPassword#2026",
                "role_id": emp_role_id,
            },
        )

        # Flush background webhook delivery tasks
        await webhook_dispatcher.flush_background_tasks()

        delivered_event_types = [w["event"] for w in received_webhooks]
        assert "timesheet.submitted" in delivered_event_types
        assert "timesheet.adjustment_requested" in delivered_event_types
        assert "timesheet.approved" in delivered_event_types
        assert "leave.approved" in delivered_event_types

        # Verify flaky endpoint succeeded on attempt 3 after [60, 300] (1m, 5m) backoff,
        # and always-fail exhausted 3 retries [60, 300, 1800] (1m, 5m, 30m) = 4 attempts total!
        history_by_event = {
            h.event_type: h for h in webhook_dispatcher.delivery_history
        }
        assert history_by_event["timesheet.approved"].succeeded is True
        assert history_by_event["timesheet.approved"].attempts_made == 3
        assert history_by_event["timesheet.approved"].backoff_delays_used == [60, 300]

        assert history_by_event["user.created"].succeeded is False
        assert history_by_event["user.created"].attempts_made == 4
        assert history_by_event["user.created"].backoff_delays_used == [60, 300, 1800]

        # 7. Payroll Export via `X-API-Key` (`timesheets:read`) on BOTH `/api/v1/timesheets?status=APPROVED`
        #    and `/api/v1/integrations/timesheets?status=APPROVED`
        export_via_timesheets = await client.get(
            "/api/v1/timesheets?status=APPROVED",
            headers={"X-API-Key": hris_raw_key},
        )
        assert export_via_timesheets.status_code == 200
        exported_rows = export_via_timesheets.json()["data"]
        assert len(exported_rows) == 1
        assert exported_rows[0]["employee_code"] == "EMP-101"
        assert Decimal(exported_rows[0]["total_hours"]) == Decimal("8.00")
        assert exported_rows[0]["entries"][0]["project_code"] == "ORBIT-CORE"

        export_via_integrations = await client.get(
            "/api/v1/integrations/timesheets?status=APPROVED",
            headers={"X-API-Key": hris_raw_key},
        )
        assert export_via_integrations.status_code == 200
        assert len(export_via_integrations.json()["data"]) == 1

        # 8. Deleting API key immediately revokes access (`401 API_KEY_INVALID`)
        del_key = await client.delete(
            f"/api/v1/integrations/api-keys/{projects_key_id}",
            headers=admin_headers,
        )
        assert del_key.status_code == 200

        revoked_probe = await client.post(
            "/api/v1/integrations/sync/projects",
            headers={"X-API-Key": projects_raw_key},
            json={
                "projects": [
                    {"code": "REVOKED", "name": "Should Fail", "is_billable": True}
                ]
            },
        )
        assert revoked_probe.status_code == 401
        assert revoked_probe.json()["detail"]["code"] == "API_KEY_INVALID"

    webhook_dispatcher.reset()
    await engine.dispose()
    reset_db_state(None)
    get_settings.cache_clear()


def projects_key_row_uuid(raw_id: str):
    import uuid

    return uuid.UUID(raw_id)
