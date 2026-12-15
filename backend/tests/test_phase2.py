"""Phase 2 Verification Suite: Auth, Argon2id, Refresh Rotation, Rate Limiting, Dynamic RBAC, User CRUD, Settings & Audit Logs."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict

from alembic import command
from alembic.config import Config
from httpx import ASGITransport, AsyncClient
import pytest
from sqlalchemy import select

from app.core.config import get_settings
from app.core.license import generate_ed25519_keypair, sign_license_key
from app.core.rate_limit import login_rate_limiter
from app.core.security import (
    CSRF_COOKIE_NAME,
    CSRF_HEADER_NAME,
    REFRESH_COOKIE_NAME,
    hash_password,
    refresh_token_store,
)
from app.db.session import build_async_engine, get_session_factory, reset_db_state
from app.main import create_app
from app.models.integration import AuditLog


def test_argon2id_cost_parameters() -> None:
    hashed = hash_password("Secur3#Passw0rd!")
    assert hashed.startswith("$argon2id$v=19$m=65536,t=3,p=4$")


def _extract_cookie_value(headers, cookie_name: str) -> str:
    for header_val in headers.get_list("set-cookie"):
        first_pair = header_val.split(";", 1)[0]
        name, val = first_pair.split("=", 1)
        if name.strip() == cookie_name:
            return val.strip().strip('"')
    raise AssertionError(f"Cookie {cookie_name} not found in Set-Cookie headers")


@pytest.mark.asyncio
async def test_phase2_auth_rbac_users_settings_and_audit_logs(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    login_rate_limiter.clear()
    refresh_token_store.clear()

    private_pem, public_pem = generate_ed25519_keypair()
    db_file = tmp_path / "timemap_phase2_test.db"
    db_url = f"sqlite+aiosqlite:///{db_file.as_posix()}"

    monkeypatch.setenv("DATABASE_URL", db_url)
    monkeypatch.setenv("MEDHAVAT_LICENSE_PUBLIC_KEY", public_pem.replace("\n", "\\n"))
    monkeypatch.setenv("APP_URL", "https://localhost:8080")
    monkeypatch.setenv("JWT_SECRET_KEY", "b" * 64)
    monkeypatch.setenv("CSRF_SECRET_KEY", "c" * 64)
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

    app = create_app()
    transport = ASGITransport(app=app)

    # License with max_users=3 (1 Super Admin + 1 Client Admin + 1 additional seat)
    license_key = sign_license_key(
        private_key_pem=private_pem,
        client_id="medhavat-phase2",
        client_name="Nexa Systems Pvt Ltd",
        max_users=3,
        expires_at=datetime.now(timezone.utc) + timedelta(days=365),
        allowed_domain_or_localhost="localhost",
        prefixed=True,
    )

    async with AsyncClient(
        transport=transport, base_url="https://localhost:8080"
    ) as client:
        # 1. Initialize instance with both Super Admin and Client Admin
        init_resp = await client.post(
            "/api/v1/setup/initialize",
            json={
                "license_key": license_key,
                "super_admin": {
                    "employee_code": "MDV-0001",
                    "full_name": "Medhavat Platform Root",
                    "email": "root@medhavat.com",
                    "password": "RootPassword#2026",
                },
                "client_admin": {
                    "employee_code": "EMP-0001",
                    "full_name": "Priya Kulkarni",
                    "email": "priya.admin@nexa.com",
                    "password": "AdminPassword#2026",
                },
                "settings": {
                    "company_name": "Nexa Systems",
                    "cycle_type": "FORTNIGHT",
                },
            },
        )
        assert init_resp.status_code == 201, init_resp.text
        init_data = init_resp.json()
        super_admin_id = init_data["super_admin_id"]
        assert set(init_data["seeded_roles"]) == {
            "Super Admin",
            "Client Admin",
            "Manager",
            "Employee",
        }

        # 2. Client Admin login -> 15-min JWT + HttpOnly/Secure/SameSite=Strict refresh cookie
        login_resp = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "priya.admin@nexa.com",
                "password": "AdminPassword#2026",
            },
        )
        assert login_resp.status_code == 200, login_resp.text
        login_env = login_resp.json()
        assert login_env["success"] is True
        assert login_env["data"]["expires_in"] == 900
        assert login_env["data"]["user"]["role_name"] == "Client Admin"
        client_admin_token = login_env["data"]["access_token"]

        set_cookie_raw = login_resp.headers.get("set-cookie", "")
        assert REFRESH_COOKIE_NAME in set_cookie_raw
        assert "httponly" in set_cookie_raw.lower()
        assert "secure" in set_cookie_raw.lower()
        assert "samesite=strict" in set_cookie_raw.lower()
        first_refresh_token = _extract_cookie_value(
            login_resp.headers, REFRESH_COOKIE_NAME
        )
        first_csrf_token = _extract_cookie_value(
            login_resp.headers, CSRF_COOKIE_NAME
        )

        # 3. Refresh token rotation + replay theft detection (with double-submit CSRF)
        refresh_resp = await client.post(
            "/api/v1/auth/refresh",
            headers={
                "Cookie": f"{REFRESH_COOKIE_NAME}={first_refresh_token}; {CSRF_COOKIE_NAME}={first_csrf_token}",
                CSRF_HEADER_NAME: first_csrf_token,
            },
        )
        assert refresh_resp.status_code == 200, refresh_resp.text
        second_refresh_token = _extract_cookie_value(
            refresh_resp.headers, REFRESH_COOKIE_NAME
        )
        second_csrf_token = _extract_cookie_value(
            refresh_resp.headers, CSRF_COOKIE_NAME
        )
        assert second_refresh_token != first_refresh_token

        # Replaying the already-rotated first refresh token revokes the entire token family!
        client.cookies.clear()
        replay_resp = await client.post(
            "/api/v1/auth/refresh",
            headers={
                "Cookie": f"{REFRESH_COOKIE_NAME}={first_refresh_token}; {CSRF_COOKIE_NAME}={second_csrf_token}",
                CSRF_HEADER_NAME: second_csrf_token,
            },
        )
        assert replay_resp.status_code == 401
        assert replay_resp.json()["detail"]["code"] == "AUTH_REFRESH_REPLAY_DETECTED"

        # Even the second refresh token in that compromised family is now revoked
        client.cookies.clear()
        family_revoked_resp = await client.post(
            "/api/v1/auth/refresh",
            headers={
                "Cookie": f"{REFRESH_COOKIE_NAME}={second_refresh_token}; {CSRF_COOKIE_NAME}={second_csrf_token}",
                CSRF_HEADER_NAME: second_csrf_token,
            },
        )
        assert family_revoked_resp.status_code == 401

        # Re-login and test explicit logout blacklisting
        relogin_resp = await client.post(
            "/api/v1/auth/login",
            json={
                "email": "priya.admin@nexa.com",
                "password": "AdminPassword#2026",
            },
        )
        third_refresh_token = _extract_cookie_value(
            relogin_resp.headers, REFRESH_COOKIE_NAME
        )
        third_csrf_token = _extract_cookie_value(
            relogin_resp.headers, CSRF_COOKIE_NAME
        )
        client_admin_token = relogin_resp.json()["data"]["access_token"]

        logout_resp = await client.post(
            "/api/v1/auth/logout",
            headers={
                "Authorization": f"Bearer {client_admin_token}",
                "Cookie": f"{REFRESH_COOKIE_NAME}={third_refresh_token}; {CSRF_COOKIE_NAME}={third_csrf_token}",
                CSRF_HEADER_NAME: third_csrf_token,
            },
        )
        assert logout_resp.status_code == 200

        client.cookies.clear()
        post_logout_refresh = await client.post(
            "/api/v1/auth/refresh",
            headers={
                "Cookie": f"{REFRESH_COOKIE_NAME}={third_refresh_token}; {CSRF_COOKIE_NAME}={third_csrf_token}",
                CSRF_HEADER_NAME: third_csrf_token,
            },
        )
        assert post_logout_refresh.status_code == 401
        assert post_logout_refresh.json()["detail"]["code"] == "AUTH_REFRESH_REVOKED"

        # 4. Brute-force rate limiter: 5 failed attempts -> 6th attempt returns 429 for 15 minutes
        for _ in range(5):
            fail_resp = await client.post(
                "/api/v1/auth/login",
                json={"email": "brute.target@nexa.com", "password": "WrongPassword!1"},
                headers={"X-Forwarded-For": "203.0.113.42"},
            )
            assert fail_resp.status_code == 401

        locked_resp = await client.post(
            "/api/v1/auth/login",
            json={"email": "brute.target@nexa.com", "password": "WrongPassword!1"},
            headers={"X-Forwarded-For": "203.0.113.42"},
        )
        assert locked_resp.status_code == 429
        assert locked_resp.json()["detail"]["code"] == "AUTH_ACCOUNT_TEMP_LOCKED"
        assert int(locked_resp.headers["Retry-After"]) > 0

        # 5. Dynamic RBAC Roles: list roles (Super Admin hidden from Client Admin), create & patch custom role
        admin_headers = {"Authorization": f"Bearer {client_admin_token}"}
        roles_resp = await client.get("/api/v1/roles", headers=admin_headers)
        assert roles_resp.status_code == 200
        roles_by_name: Dict[str, dict] = {
            r["name"]: r for r in roles_resp.json()["data"]
        }
        assert "Super Admin" not in roles_by_name
        assert {"Client Admin", "Manager", "Employee"}.issubset(roles_by_name.keys())

        create_role_resp = await client.post(
            "/api/v1/roles",
            headers=admin_headers,
            json={
                "name": "Team Lead",
                "description": "Project lead with user directory view",
                "permissions": ["timesheet:read", "timesheet:create"],
            },
        )
        assert create_role_resp.status_code == 201, create_role_resp.text
        team_lead_role_id = create_role_resp.json()["data"]["id"]

        # 6. Password policy & User CRUD + Seat cap enforcement (max_users=3; currently 2 active users)
        weak_user_resp = await client.post(
            "/api/v1/users",
            headers=admin_headers,
            json={
                "employee_code": "EMP-0002",
                "full_name": "Weak Pass User",
                "email": "weak@nexa.com",
                "password": "nouppercaseorspecial1",
                "role_id": team_lead_role_id,
            },
        )
        assert weak_user_resp.status_code == 422

        emp_create_resp = await client.post(
            "/api/v1/users",
            headers=admin_headers,
            json={
                "employee_code": "EMP-0002",
                "full_name": "Rohan Deshmukh",
                "email": "rohan.lead@nexa.com",
                "password": "RohanLead#2026",
                "role_id": team_lead_role_id,
                "annual_leave_days": "18.0",
                "casual_leave_days": "6.0",
                "sick_leave_days": "6.0",
            },
        )
        assert emp_create_resp.status_code == 201, emp_create_resp.text
        rohan_id = emp_create_resp.json()["data"]["id"]

        # Now active_users == 3 == max_users -> 4th user blocked with 403 LICENSE_SEAT_LIMIT_REACHED
        fourth_user_resp = await client.post(
            "/api/v1/users",
            headers=admin_headers,
            json={
                "employee_code": "EMP-0003",
                "full_name": "Fourth User",
                "email": "fourth@nexa.com",
                "password": "FourthUser#2026",
                "role_id": roles_by_name["Employee"]["id"],
            },
        )
        assert fourth_user_resp.status_code == 403
        assert fourth_user_resp.json()["code"] == "LICENSE_SEAT_LIMIT_REACHED"

        # Super Admin is hidden from Client Admin's user directory & direct lookup
        users_list_resp = await client.get("/api/v1/users", headers=admin_headers)
        assert users_list_resp.status_code == 200
        listed_emails = {u["email"] for u in users_list_resp.json()["data"]}
        assert "root@medhavat.com" not in listed_emails
        assert {"priya.admin@nexa.com", "rohan.lead@nexa.com"} == listed_emails

        hidden_sa_resp = await client.get(
            f"/api/v1/users/{super_admin_id}", headers=admin_headers
        )
        assert hidden_sa_resp.status_code == 404

        # 7. Test require_permission dynamically on Rohan (Team Lead lacks users:read initially, then granted!)
        rohan_login = await client.post(
            "/api/v1/auth/login",
            json={"email": "rohan.lead@nexa.com", "password": "RohanLead#2026"},
        )
        rohan_headers = {
            "Authorization": f"Bearer {rohan_login.json()['data']['access_token']}"
        }

        rohan_denied_users = await client.get("/api/v1/users", headers=rohan_headers)
        assert rohan_denied_users.status_code == 403
        assert (
            rohan_denied_users.json()["detail"]["detail"] == "Insufficient permissions"
        )

        # Grant "users:read" dynamically to Team Lead role -> Rohan can immediately list users!
        patch_role_resp = await client.patch(
            f"/api/v1/roles/{team_lead_role_id}",
            headers=admin_headers,
            json={
                "permissions": ["timesheet:read", "timesheet:create", "users:read"],
            },
        )
        assert patch_role_resp.status_code == 200

        rohan_allowed_users = await client.get("/api/v1/users", headers=rohan_headers)
        assert rohan_allowed_users.status_code == 200

        # 8. Settings endpoints: Rohan can GET /settings, blocked from PATCH /settings; Client Admin updates settings
        get_settings_resp = await client.get("/api/v1/settings", headers=rohan_headers)
        assert get_settings_resp.status_code == 200
        assert get_settings_resp.json()["data"]["cycle_type"] == "FORTNIGHT"

        rohan_patch_settings = await client.patch(
            "/api/v1/settings",
            headers=rohan_headers,
            json={"cycle_type": "WEEKLY"},
        )
        assert rohan_patch_settings.status_code == 403

        # Invalid cap (max_daily_hard_cap < daily_max_hours) rejected with 422
        bad_cap_resp = await client.patch(
            "/api/v1/settings",
            headers=admin_headers,
            json={"daily_max_hours": "9.00", "max_daily_hard_cap": "8.00"},
        )
        assert bad_cap_resp.status_code == 422

        good_settings_resp = await client.patch(
            "/api/v1/settings",
            headers=admin_headers,
            json={
                "cycle_type": "WEEKLY",
                "daily_max_hours": "8.50",
                "weekly_target_hours": "42.50",
                "overtime_allowed": False,
                "max_daily_hard_cap": "12.00",
                "submission_deadline_day": "MONDAY",
            },
        )
        assert good_settings_resp.status_code == 200
        updated_settings = good_settings_resp.json()["data"]
        assert updated_settings["cycle_type"] == "WEEKLY"
        assert updated_settings["daily_max_hours"] == "8.50"
        assert updated_settings["weekly_target_hours"] == "42.50"
        assert updated_settings["overtime_allowed"] is False
        assert updated_settings["max_daily_hard_cap"] == "12.00"
        assert updated_settings["submission_deadline_day"] == "MONDAY"

        # 9. Deactivating Rohan frees a seat; creating 4th user succeeds; reactivating Rohan when full fails with 403!
        deactivate_resp = await client.patch(
            f"/api/v1/users/{rohan_id}",
            headers=admin_headers,
            json={"is_active": False},
        )
        assert deactivate_resp.status_code == 200
        assert deactivate_resp.json()["data"]["is_active"] is False

        # Deactivated user's existing JWT is immediately rejected
        deactivated_probe = await client.get("/api/v1/auth/me", headers=rohan_headers)
        assert deactivated_probe.status_code == 401

        new_emp_resp = await client.post(
            "/api/v1/users",
            headers=admin_headers,
            json={
                "employee_code": "EMP-0003",
                "full_name": "Sneha Patil",
                "email": "sneha@nexa.com",
                "password": "SnehaPatil#2026",
                "role_id": roles_by_name["Employee"]["id"],
            },
        )
        assert new_emp_resp.status_code == 201

        reactivate_full_resp = await client.patch(
            f"/api/v1/users/{rohan_id}",
            headers=admin_headers,
            json={"is_active": True},
        )
        assert reactivate_full_resp.status_code == 403
        assert (
            reactivate_full_resp.json()["detail"]["code"]
            == "LICENSE_SEAT_LIMIT_REACHED"
        )

    # 10. Verify immutable audit_logs recorded every lifecycle & security event
    async with get_session_factory()() as session:
        logs = (await session.execute(select(AuditLog))).scalars().all()
        recorded_actions = {log.action for log in logs}
        expected_actions = {
            "SYSTEM_INITIALIZED",
            "AUTH_LOGIN_SUCCESS",
            "AUTH_LOGIN_FAILED",
            "AUTH_LOGIN_LOCKED",
            "AUTH_TOKEN_REFRESHED",
            "AUTH_REFRESH_REJECTED",
            "AUTH_LOGOUT",
            "ROLE_CREATED",
            "ROLE_UPDATED",
            "USER_CREATED",
            "USER_DEACTIVATED",
            "SETTINGS_UPDATED",
        }
        assert expected_actions.issubset(recorded_actions)

        # Confirm no raw passwords or password hashes leaked into audit payload_diff
        serialized_diffs = str([log.payload_diff for log in logs])
        assert "AdminPassword#2026" not in serialized_diffs
        assert "$argon2id$" not in serialized_diffs

    await engine.dispose()
    reset_db_state(None)
    get_settings.cache_clear()
